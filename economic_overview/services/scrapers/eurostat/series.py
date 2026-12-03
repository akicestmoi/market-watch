"""Eurostat series fetch and derived composite tickers."""

import logging
from typing import NamedTuple

import requests
from cachetools.func import ttl_cache
from pydantic import ValidationError

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from economic_overview.models.common import EconomicDataLocationChoices
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.eurostat import (
    EUROSTAT_API_DEFAULT_PARAMS,
    EUROSTAT_CORPORATE_GFCF_SECTOR_TICKERS,
    EUROSTAT_CORPORATE_GFCF_TICKER,
    EUROSTAT_GEO_FOR_EU_LOCATION,
    EUROSTAT_GG_ASSET_TRANSACTIONS_TICKER,
    EUROSTAT_GG_DEBT_SECURITY_TRANSACTIONS_TICKER,
    EUROSTAT_GG_FINANCING_ACCOUNT_TICKER,
    EUROSTAT_GG_LOAN_TRANSACTIONS_TICKER,
    EUROSTAT_GG_OTHER_LIABILITY_TRANSACTIONS_TICKER,
    EUROSTAT_GG_OTHER_REVENUE_TICKER,
    EUROSTAT_GG_REVENUE_SCA_TICKER,
    EUROSTAT_GG_SOCIAL_CONTRIBUTIONS_TICKER,
    EUROSTAT_GG_TAX_REVENUE_COMPONENT_TICKERS,
    EUROSTAT_GG_TAX_REVENUE_TICKER,
    EUROSTAT_GG_TOTAL_LIABILITY_TRANSACTIONS_TICKER,
    EUROSTAT_HH_CONSUMPTION_RATIO_TICKER,
    EUROSTAT_HH_FCE_DEFLATOR_TICKER,
    EUROSTAT_HH_PENSION_ADJ_TICKER,
    EUROSTAT_HH_SAVING_RATIO_TICKER,
    EUROSTAT_NET_EXPORTS_EXPORT_TICKER,
    EUROSTAT_NET_EXPORTS_IMPORT_TICKER,
    EUROSTAT_NET_EXPORTS_TICKER,
    EUROSTAT_NET_OPERATING_SURPLUS_CFC_TICKER,
    EUROSTAT_NET_OPERATING_SURPLUS_GROSS_TICKER,
    EUROSTAT_NET_OPERATING_SURPLUS_TICKER,
    EUROSTAT_NOMINAL_HH_CONSUMPTION_TICKER,
    EUROSTAT_NOMINAL_HH_GDHI_TICKER,
    EUROSTAT_NOMINAL_HH_SAVING_TICKER,
    EUROSTAT_PALMA_BOTTOM_DECILE_TICKERS,
    EUROSTAT_PALMA_TICKER,
    EUROSTAT_PALMA_TOP_DECILE_TICKER,
    EUROSTAT_REAL_HH_GDHI_TICKER,
    EUROSTAT_SERIES_TEMPLATES,
    EUROSTAT_STATISTICS_API_BASE_URL,
    EurostatQueryParams,
    EurostatSeriesTemplate,
    EurostatTickerParams,
)
from economic_overview.services.scrapers.common import (
    ScrapingResult,
    calculate_ratio_scraping_results_as_percent,
    deflate_scraping_results_by_period,
    divide_scraping_results_by_period,
    filter_scraping_results_by_target_period,
    subtract_scraping_results_by_period,
    sum_scraping_results_by_period,
)
from economic_overview.services.scrapers.eurostat.common import (
    EUROSTAT_JSONSTAT_ADAPTER,
    EurostatJsonStatPayload,
    parse_eurostat_jsonstat_values,
)

logger: logging.Logger = logging.getLogger(name=__name__)


def _build_eurostat_request_params(
    series_id: str, location: str
) -> EurostatTickerParams | None:
    """Build Statistics API dataset + filters for a configured Eurostat series."""
    template: EurostatSeriesTemplate | None = next(
        (
            series_template
            for series_template in EUROSTAT_SERIES_TEMPLATES
            if series_template.series_id == series_id
        ),
        None,
    )
    if template is None:
        return None
    if location == EconomicDataLocationChoices.EU.value:
        geo: str = template.eu_geo or EUROSTAT_GEO_FOR_EU_LOCATION
        params: EurostatQueryParams = {**template.params, "geo": geo}
        if template.eu_params is not None:
            params = {**params, **template.eu_params}
    else:
        params = {**template.params, "geo": location}
    return EurostatTickerParams(dataset=template.dataset, params=params)


def _get_eurostat_palma_ratio_data(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Combine Palma-ratio decile series into one percentage series."""
    top_decile_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_PALMA_TOP_DECILE_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    bottom_decile_series_list: list[list[ScrapingResult]] = [
        get_data_from_eurostat(
            ticker=bottom_decile_ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
        for bottom_decile_ticker in EUROSTAT_PALMA_BOTTOM_DECILE_TICKERS
    ]
    bottom_forty_series: list[ScrapingResult] = sum_scraping_results_by_period(
        series_list=bottom_decile_series_list
    )
    palma_series: list[ScrapingResult] = divide_scraping_results_by_period(
        numerator_series=top_decile_series, denominator_series=bottom_forty_series
    )
    if not palma_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No Eurostat Palma-ratio values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=palma_series, target_period=target_period, frequency=frequency
    )


def _get_eurostat_gg_financing_account_data(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Subtract government asset transactions from total liability transactions."""
    liability_transactions_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_GG_TOTAL_LIABILITY_TRANSACTIONS_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    asset_transactions_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_GG_ASSET_TRANSACTIONS_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    financing_account_series: list[ScrapingResult] = (
        subtract_scraping_results_by_period(
            left_series=liability_transactions_series,
            right_series=asset_transactions_series,
        )
    )
    if not financing_account_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No government financing-account values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=financing_account_series,
        target_period=target_period,
        frequency=frequency,
    )


def _get_eurostat_gg_tax_revenue_data(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Sum configured government tax-revenue component series."""
    tax_component_series_list: list[list[ScrapingResult]] = [
        get_data_from_eurostat(
            ticker=tax_component_ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
        for tax_component_ticker in EUROSTAT_GG_TAX_REVENUE_COMPONENT_TICKERS
    ]
    tax_revenue_series: list[ScrapingResult] = sum_scraping_results_by_period(
        series_list=tax_component_series_list
    )
    if not tax_revenue_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No Eurostat government tax-revenue values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=tax_revenue_series,
        target_period=target_period,
        frequency=frequency,
    )


def _get_eurostat_gg_other_revenue_data(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Derive government other revenue from total SCA revenue minus taxes and D61."""
    total_revenue_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_GG_REVENUE_SCA_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    tax_revenue_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_GG_TAX_REVENUE_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    social_contributions_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_GG_SOCIAL_CONTRIBUTIONS_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    taxes_and_social_series: list[ScrapingResult] = sum_scraping_results_by_period(
        series_list=[tax_revenue_series, social_contributions_series]
    )
    other_revenue_series: list[ScrapingResult] = subtract_scraping_results_by_period(
        left_series=total_revenue_series, right_series=taxes_and_social_series
    )
    if not other_revenue_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No Eurostat government other-revenue values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=other_revenue_series,
        target_period=target_period,
        frequency=frequency,
    )


def _get_eurostat_gg_other_liability_transactions_data(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Subtract F.3 and F.4 liability flows from total government liability flows."""
    total_liability_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_GG_TOTAL_LIABILITY_TRANSACTIONS_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    debt_security_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_GG_DEBT_SECURITY_TRANSACTIONS_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    loan_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_GG_LOAN_TRANSACTIONS_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    f3_and_f4_series: list[ScrapingResult] = sum_scraping_results_by_period(
        series_list=[debt_security_series, loan_series]
    )
    other_liability_series: list[ScrapingResult] = subtract_scraping_results_by_period(
        left_series=total_liability_series, right_series=f3_and_f4_series
    )
    if not other_liability_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "No Eurostat government other-liability transaction values found."
                ),
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=other_liability_series,
        target_period=target_period,
        frequency=frequency,
    )


def _get_eurostat_hh_saving_or_consumption_ratio_data(
    ticker: str,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Return household saving or consumption ratio using pension-adjusted income."""
    numerator_ticker: str = (
        EUROSTAT_NOMINAL_HH_SAVING_TICKER
        if ticker == EUROSTAT_HH_SAVING_RATIO_TICKER
        else EUROSTAT_NOMINAL_HH_CONSUMPTION_TICKER
    )
    numerator_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=numerator_ticker,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    income_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_NOMINAL_HH_GDHI_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    pension_adj_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_HH_PENSION_ADJ_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    adjusted_income_series: list[ScrapingResult] = sum_scraping_results_by_period(
        series_list=[income_series, pension_adj_series]
    )
    ratio_series: list[ScrapingResult] = calculate_ratio_scraping_results_as_percent(
        numerator_series=numerator_series, denominator_series=adjusted_income_series
    )
    if not ratio_series:
        missing_label: str = (
            "saving-ratio"
            if ticker == EUROSTAT_HH_SAVING_RATIO_TICKER
            else "consumption-ratio"
        )
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"No Eurostat household {missing_label} values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=ratio_series, target_period=target_period, frequency=frequency
    )


def _get_eurostat_real_hh_gdhi_data(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Deflate nominal household gross disposable income by the HH deflator."""
    nominal_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_NOMINAL_HH_GDHI_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    deflator_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_HH_FCE_DEFLATOR_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    real_income_series: list[ScrapingResult] = deflate_scraping_results_by_period(
        nominal_series=nominal_series,
        deflator_series=deflator_series,
        deflator_is_index_base_100=True,
    )
    if not real_income_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No Eurostat real household GDHI values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=real_income_series,
        target_period=target_period,
        frequency=frequency,
    )


def _get_eurostat_net_operating_surplus_data(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Subtract consumption of fixed capital from gross operating surplus."""
    gross_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_NET_OPERATING_SURPLUS_GROSS_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    cfc_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_NET_OPERATING_SURPLUS_CFC_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    net_series: list[ScrapingResult] = subtract_scraping_results_by_period(
        left_series=gross_series, right_series=cfc_series
    )
    if not net_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No Eurostat net operating surplus values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=net_series, target_period=target_period, frequency=frequency
    )


def _get_eurostat_corporate_gfcf_data(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Sum corporate gross fixed capital formation across S.11 and S.12 sectors."""
    sector_series_list: list[list[ScrapingResult]] = [
        get_data_from_eurostat(
            ticker=sector_ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
        for sector_ticker in EUROSTAT_CORPORATE_GFCF_SECTOR_TICKERS
    ]
    summed_series: list[ScrapingResult] = sum_scraping_results_by_period(
        series_list=sector_series_list
    )
    if not summed_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No Eurostat corporate GFCF values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=summed_series, target_period=target_period, frequency=frequency
    )


def _get_eurostat_net_exports_data(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Subtract chain-linked imports from chain-linked exports."""
    export_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_NET_EXPORTS_EXPORT_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    import_series: list[ScrapingResult] = get_data_from_eurostat(
        ticker=EUROSTAT_NET_EXPORTS_IMPORT_TICKER,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    net_exports_series: list[ScrapingResult] = subtract_scraping_results_by_period(
        left_series=export_series, right_series=import_series
    )
    if not net_exports_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No Eurostat real net-exports values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=net_exports_series,
        target_period=target_period,
        frequency=frequency,
    )


class _EurostatJsonStatFetchResult(NamedTuple):
    """Eurostat JSON-stat payload or an error comment from the Statistics API."""

    payload: EurostatJsonStatPayload | None
    error_comment: str | None


def _request_eurostat_statistics_jsonstat_payload(
    ticker_params: EurostatTickerParams,
) -> _EurostatJsonStatFetchResult:
    """GET one Eurostat dataset and return JSON-stat payload or an error comment."""
    eurostat_url: str = f"{EUROSTAT_STATISTICS_API_BASE_URL}{ticker_params['dataset']}"
    # Usage of dict: built for requests.get(params=...); keys are API query names.
    eurostat_request_params: dict[str, str] = {
        "format": EUROSTAT_API_DEFAULT_PARAMS["format"],
        "lang": EUROSTAT_API_DEFAULT_PARAMS["lang"],
    }
    for param_key, param_value in ticker_params["params"].items():
        assert isinstance(param_value, str)
        eurostat_request_params[param_key] = param_value
    response: requests.Response = requests.get(
        url=eurostat_url,
        params=eurostat_request_params,
        timeout=60,
    )
    if response.status_code >= 400:
        logger.warning(msg=f"Error scraping Eurostat data: {response.text}")
        return _EurostatJsonStatFetchResult(payload=None, error_comment=response.text)
    try:
        payload: EurostatJsonStatPayload = EUROSTAT_JSONSTAT_ADAPTER.validate_python(
            response.json(),
        )
        return _EurostatJsonStatFetchResult(payload=payload, error_comment=None)
    except (ValueError, ValidationError) as exc:
        return _EurostatJsonStatFetchResult(
            payload=None, error_comment=f"Invalid Eurostat JSON-stat: {exc}"
        )


def _fetch_eurostat_direct_series_data(
    ticker: str,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Fetch one configured Eurostat series from the Statistics API."""
    ticker_params: EurostatTickerParams | None = _build_eurostat_request_params(
        series_id=ticker, location=location
    )
    if ticker_params is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Unsupported Eurostat ticker: {ticker}",
            )
        ]

    fetch_result: _EurostatJsonStatFetchResult = (
        _request_eurostat_statistics_jsonstat_payload(ticker_params=ticker_params)
    )
    if fetch_result.error_comment is not None or fetch_result.payload is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=fetch_result.error_comment or "No Eurostat JSON-stat payload.",
            )
        ]
    payload: EurostatJsonStatPayload = fetch_result.payload

    economic_data: list[ScrapingResult] = parse_eurostat_jsonstat_values(
        payload=payload
    )
    if not economic_data:
        return [
            ScrapingResult(
                period=None, data_value=None, comment="No Eurostat values found."
            )
        ]
    # Parse may return a single empty error result; index 0 is that result.
    if economic_data[0]["data_value"] is None and economic_data[0]["period"] is None:
        return economic_data

    return filter_scraping_results_by_target_period(
        economic_data=economic_data, target_period=target_period, frequency=frequency
    )


def _scrape_eurostat_derived_ticker(
    *,
    ticker: str,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult] | None:
    """Dispatch derived Eurostat tickers, or None when ticker needs the direct API."""
    if ticker == EUROSTAT_PALMA_TICKER:
        return _get_eurostat_palma_ratio_data(
            target_period=target_period, frequency=frequency, location=location
        )
    if ticker == EUROSTAT_GG_FINANCING_ACCOUNT_TICKER:
        return _get_eurostat_gg_financing_account_data(
            target_period=target_period, frequency=frequency, location=location
        )
    if ticker == EUROSTAT_GG_TAX_REVENUE_TICKER:
        return _get_eurostat_gg_tax_revenue_data(
            target_period=target_period, frequency=frequency, location=location
        )
    if ticker == EUROSTAT_GG_OTHER_REVENUE_TICKER:
        return _get_eurostat_gg_other_revenue_data(
            target_period=target_period, frequency=frequency, location=location
        )
    if ticker == EUROSTAT_GG_OTHER_LIABILITY_TRANSACTIONS_TICKER:
        return _get_eurostat_gg_other_liability_transactions_data(
            target_period=target_period, frequency=frequency, location=location
        )
    if ticker in {
        EUROSTAT_HH_SAVING_RATIO_TICKER,
        EUROSTAT_HH_CONSUMPTION_RATIO_TICKER,
    }:
        return _get_eurostat_hh_saving_or_consumption_ratio_data(
            ticker=ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
    if ticker == EUROSTAT_REAL_HH_GDHI_TICKER:
        return _get_eurostat_real_hh_gdhi_data(
            target_period=target_period, frequency=frequency, location=location
        )
    if ticker == EUROSTAT_NET_OPERATING_SURPLUS_TICKER:
        return _get_eurostat_net_operating_surplus_data(
            target_period=target_period, frequency=frequency, location=location
        )
    if ticker == EUROSTAT_CORPORATE_GFCF_TICKER:
        return _get_eurostat_corporate_gfcf_data(
            target_period=target_period, frequency=frequency, location=location
        )
    if ticker == EUROSTAT_NET_EXPORTS_TICKER:
        return _get_eurostat_net_exports_data(
            target_period=target_period, frequency=frequency, location=location
        )
    return None


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_data_from_eurostat(
    ticker: str,
    target_period: str | None = None,
    frequency: EconomicPublicationFrequencyChoices = (
        EconomicPublicationFrequencyChoices.MONTHLY
    ),
    location: str = "",
) -> list[ScrapingResult]:
    """Get Eurostat economic data (all periods, or a single matching period).

    Derived tickers are built from sibling helpers; direct series use the
    configured Statistics API dataset and indicator 'location' as geo. Periods
    are 'YYYY-MM', 'YYYY-Qn', or annual 'YYYY'.

    Source: https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/
    """
    if frequency not in (
        EconomicPublicationFrequencyChoices.MONTHLY,
        EconomicPublicationFrequencyChoices.QUARTERLY,
        EconomicPublicationFrequencyChoices.ANNUAL,
    ):
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Unsupported frequency for Eurostat scrape: {frequency}",
            )
        ]
    derived_scrape: list[ScrapingResult] | None = _scrape_eurostat_derived_ticker(
        ticker=ticker,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
    if derived_scrape is not None:
        return derived_scrape
    return _fetch_eurostat_direct_series_data(
        ticker=ticker,
        target_period=target_period,
        frequency=frequency,
        location=location,
    )
