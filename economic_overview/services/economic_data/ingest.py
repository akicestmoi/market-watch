"""Scrape and ingest economic indicator observations."""

import logging
from datetime import date, datetime, timedelta
from typing import NamedTuple, Protocol, TypedDict

from django.db.models import QuerySet
from django.utils import timezone

from core.services.cache import (
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME,
    VersionedRedisCacheName,
    bump_versioned_redis_cache,
)
from core.services.concurrency import map_concurrently
from core.services.orm import upsert_with_logs
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataModel,
    EconomicDataUpdateLogModel,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.common import (
    ECONOMIC_DATA_LOOKBACK_PERIODS_BY_FREQUENCY,
    INDICATOR_TICKERS_TO_SKIP_DURING_INGEST,
)
from economic_overview.services.economic_data.indicators import (
    get_economic_indicators_to_update,
)
from economic_overview.services.publication import update_publication_schedules
from economic_overview.services.scrapers.banque_de_france import (
    get_data_from_banque_de_france,
)
from economic_overview.services.scrapers.bea import get_data_from_bea
from economic_overview.services.scrapers.boj import get_data_from_boj
from economic_overview.services.scrapers.census import get_data_from_census
from economic_overview.services.scrapers.common import ScrapingResult
from economic_overview.services.scrapers.conference_board import (
    get_data_from_conference_board,
)
from economic_overview.services.scrapers.ecb import get_data_from_ecb
from economic_overview.services.scrapers.eurostat.series import get_data_from_eurostat
from economic_overview.services.scrapers.fred import get_data_from_fred
from economic_overview.services.scrapers.imf import get_data_from_imf
from economic_overview.services.scrapers.insee import get_data_from_insee
from economic_overview.services.scrapers.ism import get_data_from_ism
from economic_overview.services.scrapers.jp_cabinet_office.series import (
    get_data_from_japan_cabinet_office,
)
from economic_overview.services.scrapers.meti import get_data_from_meti
from economic_overview.services.scrapers.mlit import get_data_from_mlit
from economic_overview.services.scrapers.mof import get_data_from_mof
from economic_overview.services.scrapers.nahb import get_data_from_nahb
from economic_overview.services.scrapers.oecd import get_data_from_oecd
from economic_overview.services.scrapers.stat_of_jp import get_data_from_stat_of_jp
from economic_overview.services.scrapers.trading_economics import (
    get_data_from_trading_economics,
)
from economic_overview.services.scrapers.univ_michigan import (
    get_data_from_univ_michigan,
)
from economic_overview.services.scrapers.wid import get_data_from_wid

logger: logging.Logger = logging.getLogger(name=__name__)


class _EconomicDataScraper(Protocol):
    """Callable that scrapes observations for one economic indicator."""

    def __call__(
        self,
        ticker: str,
        target_period: str | None,
        frequency: EconomicPublicationFrequencyChoices,
        location: EconomicDataLocationChoices,
    ) -> list[ScrapingResult]:
        """Return scraped observations for 'ticker'."""
        ...


SOURCE_SCRAP_MAP: dict[EconomicDataSourceChoices, _EconomicDataScraper] = {
    EconomicDataSourceChoices.INSEE: lambda ticker, target_period, frequency, location: (
        get_data_from_insee(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.EUROSTAT: lambda ticker, target_period, frequency, location: (
        get_data_from_eurostat(
            ticker=ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
    ),
    EconomicDataSourceChoices.FRED: lambda ticker, target_period, frequency, location: (
        get_data_from_fred(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.UNIV_MICHIGAN: (
        lambda ticker, target_period, frequency, location: get_data_from_univ_michigan(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.JP_CABINET_OFFICE: lambda ticker, target_period, frequency, location: (
        get_data_from_japan_cabinet_office(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.STAT_OF_JP: lambda ticker, target_period, frequency, location: (
        get_data_from_stat_of_jp(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.MLIT: lambda ticker, target_period, frequency, location: (
        get_data_from_mlit(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.METI: lambda ticker, target_period, frequency, location: (
        get_data_from_meti(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.BOJ: lambda ticker, target_period, frequency, location: (
        get_data_from_boj(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.MOF: lambda ticker, target_period, frequency, location: (
        get_data_from_mof(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.ECB: lambda ticker, target_period, frequency, location: (
        get_data_from_ecb(
            ticker=ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
    ),
    EconomicDataSourceChoices.IMF: lambda ticker, target_period, frequency, location: (
        get_data_from_imf(
            ticker=ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
    ),
    EconomicDataSourceChoices.OECD: lambda ticker, target_period, frequency, location: (
        get_data_from_oecd(
            ticker=ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
    ),
    EconomicDataSourceChoices.BEA: lambda ticker, target_period, frequency, location: (
        get_data_from_bea(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.BANQUE_DE_FRANCE: (
        lambda ticker, target_period, frequency, location: (
            get_data_from_banque_de_france(
                ticker=ticker, target_period=target_period, frequency=frequency
            )
        )
    ),
    EconomicDataSourceChoices.NAHB: lambda ticker, target_period, frequency, location: (
        get_data_from_nahb(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.ISM: lambda ticker, target_period, frequency, location: (
        get_data_from_ism(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.CONFERENCE_BOARD: (
        lambda ticker, target_period, frequency, location: (
            get_data_from_conference_board(
                ticker=ticker, target_period=target_period, frequency=frequency
            )
        )
    ),
    EconomicDataSourceChoices.CENSUS: lambda ticker, target_period, frequency, location: (
        get_data_from_census(
            ticker=ticker, target_period=target_period, frequency=frequency
        )
    ),
    EconomicDataSourceChoices.TRADING_ECONOMICS: (
        lambda ticker, target_period, frequency, location: (
            get_data_from_trading_economics(
                ticker=ticker, target_period=target_period, frequency=frequency
            )
        )
    ),
    EconomicDataSourceChoices.WID: lambda ticker, target_period, frequency, location: (
        get_data_from_wid(
            ticker=ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
    ),
}


def _get_scrapable_ticker_for_indicator(
    indicator: EconomicIndicatorInformationModel,
) -> str | None:
    """Return ticker when scraping may run; None for stubs or skip-list tickers."""
    ticker: str = indicator.ticker.strip()
    if not ticker:
        return None
    if ticker in INDICATOR_TICKERS_TO_SKIP_DURING_INGEST:
        return None
    return ticker


def _get_economic_data(
    indicator: EconomicIndicatorInformationModel,
    period: str | None = None,
) -> list[ScrapingResult] | None:
    """Scrape values for one indicator.

    Pass 'period' to ask the scraper for one period; omit it for the full series
    (newest-first). Returns None when the source has no scraper.
    """
    ticker: str | None = _get_scrapable_ticker_for_indicator(indicator=indicator)
    # No ticker = intentionally unwired location stub (recap shows —).
    if ticker is None:
        return []
    scraping_function: _EconomicDataScraper | None = SOURCE_SCRAP_MAP.get(
        EconomicDataSourceChoices(value=indicator.source)
    )
    if not scraping_function:
        return None
    logger.info(
        msg=f"Scraping economic data for indicator: {indicator.full_name}",
    )
    return scraping_function(
        ticker,
        period,
        EconomicPublicationFrequencyChoices(value=indicator.frequency),
        EconomicDataLocationChoices(value=indicator.location),
    )


def _get_scraping_result_for_logged_upsert(
    economic_data: list[ScrapingResult] | None,
) -> ScrapingResult:
    """Pick one scraped value for a logged upsert (newest / period match)."""
    if economic_data:
        # Scrapers return newest-first or a single filtered value; index 0 is
        # what latest / specific ingest upsert.
        return economic_data[0]
    return ScrapingResult(
        period=None,
        data_value=None,
        comment=(
            "No scraping function found."
            if economic_data is None
            else "No value found."
        ),
    )


def _list_scraping_results_to_upsert(
    economic_data: list[ScrapingResult] | None,
    period_count: int,
) -> list[ScrapingResult]:
    """Return the newest scraped periods to upsert (or one logged miss)."""
    if not economic_data:
        return [_get_scraping_result_for_logged_upsert(economic_data=economic_data)]
    # Scrapers return newest-first; take the recent window for overwrites.
    return economic_data[:period_count]


def _upsert_economic_data_item(
    indicator: EconomicIndicatorInformationModel,
    period: date | None,
    data_value: float | None,
    comment: str | None,
) -> bool:
    """Upsert one economic data item and return whether a value was stored."""
    is_success: bool = data_value is not None
    upsert_with_logs(
        model=EconomicDataModel,
        log_model=EconomicDataUpdateLogModel,
        lookup_kwargs={"indicator": indicator, "period": period},
        updates={
            "logs": f"Automated data update on {indicator.ticker}.",
            "data_value": data_value,
            "comment": comment,
        },
        logging_on_fields=["data_value"],
        none_skip_fields=["data_value"],
    )
    return is_success


def _upsert_scraped_periods_for_indicator(
    indicator: EconomicIndicatorInformationModel,
    economic_data: list[ScrapingResult] | None,
    period_count: int,
) -> bool:
    """Upsert up to 'period_count' newest scraped values; True if any stored."""
    scraping_results: list[ScrapingResult] = _list_scraping_results_to_upsert(
        economic_data=economic_data,
        period_count=period_count,
    )
    stored_any_value: bool = False
    for scraping_result in scraping_results:
        is_success: bool = _upsert_economic_data_item(
            indicator=indicator,
            period=scraping_result.get("period"),
            data_value=scraping_result.get("data_value"),
            comment=scraping_result.get("comment"),
        )
        if is_success:
            stored_any_value = True
    return stored_any_value


def ingest_economic_data(
    indicators: (
        list[EconomicIndicatorInformationModel]
        | QuerySet[EconomicIndicatorInformationModel]
    ),
    *,
    use_frequency_lookback: bool,
) -> list[str]:
    """Ingest economic data for all indicators.

    When 'use_frequency_lookback' is False, only the newest period is kept.
    When True, the weekly revision window from
    'ECONOMIC_DATA_LOOKBACK_PERIODS_BY_FREQUENCY' is upserted.
    """
    indicator_list: list[EconomicIndicatorInformationModel] = [
        indicator
        for indicator in indicators
        if _get_scrapable_ticker_for_indicator(indicator=indicator) is not None
    ]
    scraped_economic_data: list[list[ScrapingResult] | None] = map_concurrently(
        function=_get_economic_data,
        items=indicator_list,
    )
    economic_data_not_updated: list[str] = []
    for indicator, economic_data in zip(
        indicator_list, scraped_economic_data, strict=True
    ):
        period_count: int = 1
        if use_frequency_lookback:
            period_count = ECONOMIC_DATA_LOOKBACK_PERIODS_BY_FREQUENCY.get(
                EconomicPublicationFrequencyChoices(value=indicator.frequency),
                1,
            )
        is_success: bool = _upsert_scraped_periods_for_indicator(
            indicator=indicator,
            economic_data=economic_data,
            period_count=period_count,
        )
        if not is_success:
            economic_data_not_updated.append(indicator.full_name)
    bump_versioned_redis_cache(
        namespace=VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.ECONOMIC_DISPLAY
        ]
    )
    return economic_data_not_updated


class EconomicPublicationDayIngestResult(TypedDict):
    """Outcome of ingesting indicators scheduled to publish on one calendar day."""

    date: str
    updated_indicators: list[str]
    indicator_not_updated: list[str]
    schedule_not_updated: list[str]


def ingest_economic_data_for_publication_day(
    publication_day: date,
    *,
    update_schedule: bool = True,
) -> EconomicPublicationDayIngestResult:
    """Ingest indicators whose publication slot falls on 'publication_day'.

    Selects schedules with 'current_publication_date' on that calendar day
    (plus any calendar-mode indicators still missing a publication date), scrapes
    their latest values, and optionally rolls publication schedules afterward.
    """
    due_before: date = publication_day + timedelta(days=1)
    indicators: list[EconomicIndicatorInformationModel] = list(
        get_economic_indicators_to_update(
            start_date=publication_day,
            due_before=due_before,
        )
    )
    if not indicators:
        return EconomicPublicationDayIngestResult(
            date=publication_day.isoformat(),
            updated_indicators=[],
            indicator_not_updated=[],
            schedule_not_updated=[],
        )
    indicator_not_updated: list[str] = ingest_economic_data(
        indicators=indicators,
        use_frequency_lookback=False,
    )
    schedule_not_updated: list[str] = []
    if update_schedule:
        schedule_not_updated = update_publication_schedules(indicators=indicators)
    return EconomicPublicationDayIngestResult(
        date=publication_day.isoformat(),
        updated_indicators=[indicator.full_name for indicator in indicators],
        indicator_not_updated=indicator_not_updated,
        schedule_not_updated=schedule_not_updated,
    )


class SpecificEconomicDataNotUpdatedItem(TypedDict):
    """Specific Economic Data Not Updated."""

    indicator: str
    period: str


class _SpecificEconomicDataRequest(NamedTuple):
    """One indicator plus the period string to scrape for specific ingest."""

    indicator: EconomicIndicatorInformationModel
    period: str


def _get_economic_data_for_period(
    request: _SpecificEconomicDataRequest,
) -> list[ScrapingResult] | None:
    """Scrape one indicator for a specific period."""
    return _get_economic_data(indicator=request.indicator, period=request.period)


def ingest_specific_economic_data(
    indicators: (
        list[EconomicIndicatorInformationModel]
        | QuerySet[EconomicIndicatorInformationModel]
    ),
    periods: list[list[str]],
) -> list[SpecificEconomicDataNotUpdatedItem]:
    """Ingest specific economic data for indicators and target periods."""
    scrape_requests: list[_SpecificEconomicDataRequest] = [
        _SpecificEconomicDataRequest(indicator=indicator, period=target_period)
        for indicator, period_list in zip(indicators, periods, strict=True)
        for target_period in period_list
    ]
    scraped_economic_data: list[list[ScrapingResult] | None] = map_concurrently(
        function=_get_economic_data_for_period,
        items=scrape_requests,
    )
    economic_data_not_updated: list[SpecificEconomicDataNotUpdatedItem] = []
    for request, economic_data in zip(
        scrape_requests, scraped_economic_data, strict=True
    ):
        scraping_result: ScrapingResult = _get_scraping_result_for_logged_upsert(
            economic_data=economic_data
        )
        is_success: bool = _upsert_economic_data_item(
            indicator=request.indicator,
            period=scraping_result.get("period"),
            data_value=scraping_result.get("data_value"),
            comment=scraping_result.get("comment"),
        )
        if not is_success:
            economic_data_not_updated.append(
                SpecificEconomicDataNotUpdatedItem(
                    indicator=request.indicator.full_name,
                    period=request.period,
                )
            )
    bump_versioned_redis_cache(
        namespace=VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.ECONOMIC_DISPLAY
        ]
    )
    return economic_data_not_updated


class _EconomicDataBulkItem(NamedTuple):
    """One period value prepared for a historical bulk upsert (no change logs)."""

    period: date
    data_value: float
    comment: str | None


def _filter_economic_data_items_within_range(
    economic_data: list[ScrapingResult],
    *,
    start_date: date,
    end_date: date,
) -> list[_EconomicDataBulkItem]:
    """Keep scraped values whose period falls in '[start_date, end_date]'."""
    items: list[_EconomicDataBulkItem] = []
    for economic_data_item in economic_data:
        period: date | None = economic_data_item.get("period")
        data_value: float | None = economic_data_item.get("data_value")
        if period is None or data_value is None:
            continue
        if not (start_date <= period <= end_date):
            continue
        items.append(
            _EconomicDataBulkItem(
                period=period,
                data_value=data_value,
                comment=economic_data_item.get("comment") or "",
            )
        )
    return items


def _bulk_upsert_economic_data(
    indicator: EconomicIndicatorInformationModel,
    economic_data: list[_EconomicDataBulkItem],
) -> int:
    """Insert or update many observations for one indicator without per-row logs.

    Historical backfills use this instead of 'upsert_with_logs' so one scrape
    window is not one SELECT/UPDATE per period. Daily latest ingest stays on
    the logged path.
    """
    if not economic_data:
        return 0
    observation_periods: list[date] = [item.period for item in economic_data]
    # Usage of dict: keys are observation periods; values are existing DB values.
    existing_by_period: dict[date, EconomicDataModel] = {
        economic_data.period: economic_data
        for economic_data in EconomicDataModel.objects.filter(
            indicator=indicator,
            period__in=observation_periods,
        )
        if economic_data.period is not None
    }
    now: datetime = timezone.now()
    economic_data_to_create: list[EconomicDataModel] = []
    economic_data_to_update: list[EconomicDataModel] = []
    for item in economic_data:
        existing_economic_data: EconomicDataModel | None = existing_by_period.get(
            item.period
        )
        if existing_economic_data is None:
            economic_data_to_create.append(
                EconomicDataModel(
                    indicator=indicator,
                    period=item.period,
                    data_value=item.data_value,
                    comment=item.comment,
                )
            )
            continue
        if existing_economic_data.data_value == item.data_value and (
            existing_economic_data.comment or None
        ) == (item.comment or None):
            continue
        existing_economic_data.data_value = item.data_value
        existing_economic_data.comment = item.comment
        existing_economic_data.last_modified = now
        economic_data_to_update.append(existing_economic_data)
    if economic_data_to_create:
        EconomicDataModel.objects.bulk_create(objs=economic_data_to_create)
    if economic_data_to_update:
        EconomicDataModel.objects.bulk_update(
            objs=economic_data_to_update,
            fields=["data_value", "comment", "last_modified"],
        )
    return len(economic_data_to_create) + len(economic_data_to_update)


def ingest_historical_economic_data(
    indicators: (
        list[EconomicIndicatorInformationModel]
        | QuerySet[EconomicIndicatorInformationModel]
    ),
    start_date: date,
    end_date: date,
) -> list[SpecificEconomicDataNotUpdatedItem]:
    """Ingest all economic data in [start_date, end_date] for each indicator."""
    window_label: str = f"{start_date.isoformat()}/{end_date.isoformat()}"
    indicator_list: list[EconomicIndicatorInformationModel] = [
        indicator
        for indicator in indicators
        if _get_scrapable_ticker_for_indicator(indicator=indicator) is not None
    ]
    scraped_economic_data: list[list[ScrapingResult] | None] = map_concurrently(
        function=_get_economic_data,
        items=indicator_list,
    )
    economic_data_not_updated: list[SpecificEconomicDataNotUpdatedItem] = []
    for indicator, economic_data in zip(
        indicator_list, scraped_economic_data, strict=True
    ):
        if economic_data is not None:
            filtered_data: list[_EconomicDataBulkItem] = (
                _filter_economic_data_items_within_range(
                    economic_data=economic_data,
                    start_date=start_date,
                    end_date=end_date,
                )
            )
            upserted_count: int = _bulk_upsert_economic_data(
                indicator=indicator,
                economic_data=filtered_data,
            )
            if upserted_count > 0:
                continue

        economic_data_not_updated.append(
            SpecificEconomicDataNotUpdatedItem(
                indicator=indicator.full_name,
                period=window_label,
            )
        )
    bump_versioned_redis_cache(
        namespace=VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.ECONOMIC_DISPLAY
        ]
    )
    return economic_data_not_updated
