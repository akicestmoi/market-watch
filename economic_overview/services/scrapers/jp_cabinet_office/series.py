"""Cabinet Office ESRI series scrape dispatch."""

from cachetools.func import ttl_cache

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.japan_economics import (
    JP_CAO_COFOG_ROW_KEY_BY_TICKER,
    JP_CAO_DEBT_OUTSTANDING_TICKER,
    JP_CAO_DI_COLUMN_BY_TICKER,
    JP_CAO_GGO_FINANCING_ACCOUNT_TICKER,
    JP_CAO_GGO_NET_ACQUISITION_FINANCIAL_ASSETS_TICKER,
    JP_CAO_GGO_NET_INCURRENCE_LIABILITIES_TICKER,
    JP_CAO_GGO_OTHER_REVENUE_TICKER,
    JP_CAO_GGO_REVENUE_TICKER,
    JP_CAO_GGO_ROW_LABEL_BY_TICKER,
    JP_CAO_GGO_SOCIAL_CONTRIBUTIONS_TICKER,
    JP_CAO_GGO_TAXES_TICKER,
    JP_CAO_GGO_TICKERS,
    JP_CAO_HH_CONSUMPTION_RATIO_TICKER,
    JP_CAO_HH_SAVING_RATIO_TICKER,
    JP_CAO_KAKEI_COLUMN_BY_TICKER,
    JP_CAO_MACHINERY_ORDERS_TICKER,
    JP_CAO_NOMINAL_GDP_TICKER,
    JP_CAO_NOMINAL_HH_CONSUMPTION_TICKER,
    JP_CAO_NOMINAL_HH_DI_TICKER,
    JP_CAO_NOMINAL_HH_SAVING_TICKER,
    JP_CAO_NOMINAL_SA_CSV_FILENAME_PREFIX,
    JP_CAO_REAL_SA_COLUMN_BY_TICKER,
    JP_CAO_SHOUHI_COLUMN_BY_TICKER,
)
from economic_overview.services.scrapers.common import (
    ScrapingResult,
    calculate_ratio_scraping_results_as_percent,
    filter_scraping_results_by_target_period,
    subtract_scraping_results_by_period,
)
from economic_overview.services.scrapers.jp_cabinet_office.downloads import (
    download_japan_cabinet_office_cofog,
    download_japan_cabinet_office_csv,
    download_japan_cabinet_office_di_column,
    download_japan_cabinet_office_ggd_outstanding,
    download_japan_cabinet_office_ggo_row,
    download_japan_cabinet_office_kakei_column,
    download_japan_cabinet_office_real_sa_column,
    download_japan_cabinet_office_shouhi_column,
    filter_japan_cabinet_office_download_results,
    scrape_japan_cabinet_office_machinery_orders_from_estat,
)


def _unsupported_frequency_result(
    frequency: EconomicPublicationFrequencyChoices,
    *,
    context: str,
) -> list[ScrapingResult]:
    """Return one error result for an unsupported scrape frequency."""
    return [
        ScrapingResult(
            period=None,
            data_value=None,
            comment=(
                f"Unsupported frequency for Japan Cabinet Office {context} "
                f"scrape: {frequency}"
            ),
        )
    ]


def _scrape_japan_cabinet_office_cofog_outlays_for_ticker(
    ticker: str,
    cofog_row_key: str,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult]:
    """Scrape Supporting Table 7 COFOG outlays for one mapped ticker."""
    if frequency != EconomicPublicationFrequencyChoices.ANNUAL:
        return _unsupported_frequency_result(frequency=frequency, context="COFOG")
    parsed: list[ScrapingResult] = download_japan_cabinet_office_cofog(
        row_key=cofog_row_key
    )
    return filter_japan_cabinet_office_download_results(
        parsed=parsed,
        target_period=target_period,
        frequency=frequency,
        empty_comment=(
            f"No Japan Cabinet Office COFOG outlay values found for {ticker}."
        ),
    )


def _scrape_japan_cabinet_office_shouhi_survey_for_ticker(
    shouhi_column: int,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult]:
    """Scrape one Consumer Confidence Survey SA column for a mapped ticker."""
    if frequency != EconomicPublicationFrequencyChoices.MONTHLY:
        return _unsupported_frequency_result(frequency=frequency, context="scrape")
    parsed: list[ScrapingResult] = download_japan_cabinet_office_shouhi_column(
        column_index=shouhi_column
    )
    return filter_japan_cabinet_office_download_results(
        parsed=parsed,
        target_period=target_period,
        frequency=frequency,
        empty_comment=(
            "No Japan Cabinet Office Consumer Confidence Survey values found."
        ),
    )


def _scrape_japan_cabinet_office_di_indexes_for_ticker(
    di_column: int,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult]:
    """Scrape one Indexes of Business Conditions CI column for a mapped ticker."""
    if frequency != EconomicPublicationFrequencyChoices.MONTHLY:
        return _unsupported_frequency_result(frequency=frequency, context="scrape")
    parsed: list[ScrapingResult] = download_japan_cabinet_office_di_column(
        column_index=di_column
    )
    return filter_japan_cabinet_office_download_results(
        parsed=parsed,
        target_period=target_period,
        frequency=frequency,
        empty_comment=(
            "No Japan Cabinet Office Indexes of Business Conditions values found."
        ),
    )


def _scrape_japan_cabinet_office_machinery_orders_for_ticker(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult]:
    """Scrape private machinery orders (excl. volatile) from e-Stat."""
    if frequency != EconomicPublicationFrequencyChoices.MONTHLY:
        return _unsupported_frequency_result(frequency=frequency, context="scrape")
    parsed: list[ScrapingResult] = (
        scrape_japan_cabinet_office_machinery_orders_from_estat()
    )
    if not parsed:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No Japan Cabinet Office Machinery Orders values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=parsed,
        target_period=target_period,
        frequency=frequency,
    )


def _scrape_japan_cabinet_office_household_saving_ratio_for_ticker(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult]:
    """Compute household saving ratio from kakei saving and disposable income."""
    saving_amount_series: list[ScrapingResult] = get_data_from_japan_cabinet_office(
        ticker=JP_CAO_NOMINAL_HH_SAVING_TICKER,
        target_period=target_period,
        frequency=frequency,
    )
    disposable_income_series: list[ScrapingResult] = get_data_from_japan_cabinet_office(
        ticker=JP_CAO_NOMINAL_HH_DI_TICKER,
        target_period=target_period,
        frequency=frequency,
    )
    saving_ratio_series: list[ScrapingResult] = (
        calculate_ratio_scraping_results_as_percent(
            numerator_series=saving_amount_series,
            denominator_series=disposable_income_series,
        )
    )
    if not saving_ratio_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "No Japan Cabinet Office household saving-ratio values found."
                ),
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=saving_ratio_series,
        target_period=target_period,
        frequency=frequency,
    )


def _scrape_japan_cabinet_office_ggo_other_revenue_for_ticker(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult]:
    """Compute GGO other revenue as total revenue minus taxes and contributions."""
    other_revenue_series: list[ScrapingResult] = get_data_from_japan_cabinet_office(
        ticker=JP_CAO_GGO_REVENUE_TICKER,
        target_period=target_period,
        frequency=frequency,
    )
    # Subtract one input at a time so only periods present in every input stay.
    for revenue_component_ticker in (
        JP_CAO_GGO_TAXES_TICKER,
        JP_CAO_GGO_SOCIAL_CONTRIBUTIONS_TICKER,
    ):
        other_revenue_series = subtract_scraping_results_by_period(
            left_series=other_revenue_series,
            right_series=get_data_from_japan_cabinet_office(
                ticker=revenue_component_ticker,
                target_period=target_period,
                frequency=frequency,
            ),
        )
    if not other_revenue_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No Japan Cabinet Office GGO other-revenue values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=other_revenue_series,
        target_period=target_period,
        frequency=frequency,
    )


def _scrape_japan_cabinet_office_ggo_financing_account_for_ticker(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult]:
    """Compute GGO financing account as net liabilities minus net financial assets."""
    financing_account_series: list[ScrapingResult] = (
        subtract_scraping_results_by_period(
            left_series=get_data_from_japan_cabinet_office(
                ticker=JP_CAO_GGO_NET_INCURRENCE_LIABILITIES_TICKER,
                target_period=target_period,
                frequency=frequency,
            ),
            right_series=get_data_from_japan_cabinet_office(
                ticker=JP_CAO_GGO_NET_ACQUISITION_FINANCIAL_ASSETS_TICKER,
                target_period=target_period,
                frequency=frequency,
            ),
        )
    )
    if not financing_account_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=("No Japan Cabinet Office GGO financing-account values found."),
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=financing_account_series,
        target_period=target_period,
        frequency=frequency,
    )


def _scrape_japan_cabinet_office_household_consumption_ratio_for_ticker(
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult]:
    """Compute household consumption ratio from kakei spend and disposable income."""
    consumption_amount_series: list[ScrapingResult] = (
        get_data_from_japan_cabinet_office(
            ticker=JP_CAO_NOMINAL_HH_CONSUMPTION_TICKER,
            target_period=target_period,
            frequency=frequency,
        )
    )
    disposable_income_series: list[ScrapingResult] = get_data_from_japan_cabinet_office(
        ticker=JP_CAO_NOMINAL_HH_DI_TICKER,
        target_period=target_period,
        frequency=frequency,
    )
    consumption_ratio_series: list[ScrapingResult] = (
        calculate_ratio_scraping_results_as_percent(
            numerator_series=consumption_amount_series,
            denominator_series=disposable_income_series,
        )
    )
    if not consumption_ratio_series:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "No Japan Cabinet Office household consumption-ratio values found."
                ),
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=consumption_ratio_series,
        target_period=target_period,
        frequency=frequency,
    )


def _scrape_japan_cabinet_office_quarterly_series_for_ticker(
    ticker: str,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult]:
    """Download and filter one quarterly SNA / SDDS Plus / kakei series."""
    real_sa_column: int | None = JP_CAO_REAL_SA_COLUMN_BY_TICKER.get(ticker)
    kakei_column: int | None = JP_CAO_KAKEI_COLUMN_BY_TICKER.get(ticker)
    parsed: list[ScrapingResult]
    if real_sa_column is not None:
        parsed = download_japan_cabinet_office_real_sa_column(
            column_index=real_sa_column
        )
    elif kakei_column is not None:
        parsed = download_japan_cabinet_office_kakei_column(column_index=kakei_column)
    elif ticker == JP_CAO_NOMINAL_GDP_TICKER:
        parsed = download_japan_cabinet_office_csv(
            csv_filename_prefix=JP_CAO_NOMINAL_SA_CSV_FILENAME_PREFIX
        )
    elif ticker == JP_CAO_DEBT_OUTSTANDING_TICKER:
        parsed = download_japan_cabinet_office_ggd_outstanding()
    elif ticker in JP_CAO_GGO_TICKERS:
        parsed = download_japan_cabinet_office_ggo_row(
            row_label=JP_CAO_GGO_ROW_LABEL_BY_TICKER[ticker]
        )
    else:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Unsupported JP_CABINET_OFFICE ticker: {ticker}",
            )
        ]
    return filter_japan_cabinet_office_download_results(
        parsed=parsed,
        target_period=target_period,
        frequency=frequency,
        empty_comment="No Japan Cabinet Office values found.",
    )


def _scrape_japan_cabinet_office_derived_quarterly_for_ticker(
    ticker: str,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult] | None:
    """Scrape a derived quarterly ratio / residual ticker, or return None if not one."""
    if ticker == JP_CAO_HH_SAVING_RATIO_TICKER:
        return _scrape_japan_cabinet_office_household_saving_ratio_for_ticker(
            target_period=target_period,
            frequency=frequency,
        )
    if ticker == JP_CAO_GGO_OTHER_REVENUE_TICKER:
        return _scrape_japan_cabinet_office_ggo_other_revenue_for_ticker(
            target_period=target_period,
            frequency=frequency,
        )
    if ticker == JP_CAO_GGO_FINANCING_ACCOUNT_TICKER:
        return _scrape_japan_cabinet_office_ggo_financing_account_for_ticker(
            target_period=target_period,
            frequency=frequency,
        )
    if ticker == JP_CAO_HH_CONSUMPTION_RATIO_TICKER:
        return _scrape_japan_cabinet_office_household_consumption_ratio_for_ticker(
            target_period=target_period,
            frequency=frequency,
        )
    return None


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_data_from_japan_cabinet_office(
    ticker: str,
    target_period: str | None = None,
    frequency: EconomicPublicationFrequencyChoices = (
        EconomicPublicationFrequencyChoices.QUARTERLY
    ),
) -> list[ScrapingResult]:
    """Scrape one Cabinet Office ESRI series and optionally filter to 'target_period'."""
    cofog_row_key: str | None = JP_CAO_COFOG_ROW_KEY_BY_TICKER.get(ticker)
    if cofog_row_key is not None:
        return _scrape_japan_cabinet_office_cofog_outlays_for_ticker(
            ticker=ticker,
            cofog_row_key=cofog_row_key,
            target_period=target_period,
            frequency=frequency,
        )

    shouhi_column: int | None = JP_CAO_SHOUHI_COLUMN_BY_TICKER.get(ticker)
    if shouhi_column is not None:
        return _scrape_japan_cabinet_office_shouhi_survey_for_ticker(
            shouhi_column=shouhi_column,
            target_period=target_period,
            frequency=frequency,
        )

    di_column: int | None = JP_CAO_DI_COLUMN_BY_TICKER.get(ticker)
    if di_column is not None:
        return _scrape_japan_cabinet_office_di_indexes_for_ticker(
            di_column=di_column,
            target_period=target_period,
            frequency=frequency,
        )

    if ticker == JP_CAO_MACHINERY_ORDERS_TICKER:
        return _scrape_japan_cabinet_office_machinery_orders_for_ticker(
            target_period=target_period,
            frequency=frequency,
        )

    if frequency != EconomicPublicationFrequencyChoices.QUARTERLY:
        return _unsupported_frequency_result(frequency=frequency, context="scrape")

    derived_series: list[ScrapingResult] | None = (
        _scrape_japan_cabinet_office_derived_quarterly_for_ticker(
            ticker=ticker,
            target_period=target_period,
            frequency=frequency,
        )
    )
    if derived_series is not None:
        return derived_series

    return _scrape_japan_cabinet_office_quarterly_series_for_ticker(
        ticker=ticker,
        target_period=target_period,
        frequency=frequency,
    )
