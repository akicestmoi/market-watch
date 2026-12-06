"""Celery tasks for market prices, sector, earnings, holidays, and cleanup."""

import logging
from datetime import date, timedelta
from typing import NamedTuple, Required, TypedDict

import redis.lock

from core.models import LocationChoices, OperationOutcomeChoices
from core.services.calendar import (
    get_local_today,
    get_market_watch_ingest_as_of_date,
)
from core.services.locks import release_redis_lock, try_acquire_redis_lock
from management.services.celery_tasks.decorators import scheduled_task
from market_overview.models.common import EquityIndexChoices
from market_overview.services.earnings_watchlist.watchlist_companies_listings import (
    get_lock_key_for_earnings_watchlist_ingestion,
)
from market_overview.services.earnings_watchlist.watchlist_update import (
    EarningsWatchlistRunResult,
    ingest_earnings_watchlist,
)
from market_overview.services.holidays import (
    delete_holidays_before_date,
    ingest_one_year_holidays,
)
from market_overview.services.market_data import delete_price_update_logs_before_date
from market_overview.services.price_ingestion import (
    IngestionNotUpdatedResult,
    MarketData,
    get_lock_key_for_market_price_ingestion,
    get_market_data,
    ingest_market_data,
)
from market_overview.services.sector_analysis import (
    SectorAnalysisIngestionResult,
    cleanup_exited_index_members,
    get_lock_key_for_sector_analysis_ingestion,
    ingest_all_equity_index_subsector_daily_moves,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class _CeleryTaskResult(TypedDict, total=False):
    """Standard Celery task status payload returned to the broker UI."""

    status: Required[str]
    message: Required[str]
    date: str
    asset_not_updated: list[str]
    asset_not_updated_holiday: list[str]
    equity_indexes: list[str]
    equity_indexes_without_data: list[str]


@scheduled_task()
def scheduled_market_prices_ingestion(
    as_of_lag: int = 1,
) -> _CeleryTaskResult:
    """Ingest market prices for the as-of date (T-1 or T-2 by as_of_lag).

    Runs at 08:00 for T-1 and T-2, and again at 14:00 for T-1.
    """
    price_date: date = get_market_watch_ingest_as_of_date(as_of_lag=as_of_lag)
    lock_key: str = get_lock_key_for_market_price_ingestion(price_date=price_date)
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping market data ingestion for %s: already in progress.",
            price_date.isoformat(),
        )
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message=(
                "Market data ingestion already in progress for "
                f"{price_date.isoformat()}"
            ),
            date=price_date.isoformat(),
        )

    try:
        logger.info("Ingesting market data for %s", price_date.isoformat())
        prices_to_ingest: list[MarketData] = get_market_data(target_date=price_date)
        ingestion_result: IngestionNotUpdatedResult = ingest_market_data(
            market_data=prices_to_ingest
        )
        asset_not_updated: list[str] = ingestion_result["asset_not_updated"]
        asset_not_updated_holiday: list[str] = ingestion_result[
            "asset_not_updated_holiday"
        ]
        return _CeleryTaskResult(
            status=(
                OperationOutcomeChoices.PARTIAL.value
                if asset_not_updated or asset_not_updated_holiday
                else OperationOutcomeChoices.SUCCESS.value
            ),
            message=f"Market data ingested successfully for {price_date}",
            date=price_date.isoformat(),
            asset_not_updated=asset_not_updated,
            asset_not_updated_holiday=asset_not_updated_holiday,
        )
    except Exception as exc:
        logger.error("Error in market data ingestion task: %s", str(exc))
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


class _SectorAnalysisIndexIngestionResult(NamedTuple):
    """Equity indexes that stored a day, and indexes that stored nothing."""

    equity_indexes: list[str]
    equity_indexes_without_data: list[str]


def _list_equity_indexes_from_sector_results(
    results: list[SectorAnalysisIngestionResult],
) -> _SectorAnalysisIndexIngestionResult:
    """Return saved equity indexes, then indexes that stored nothing that day."""
    saved_equity_indexes: set[str] = {
        sector_result["equity_index"].value for sector_result in results
    }
    return _SectorAnalysisIndexIngestionResult(
        equity_indexes=[
            equity_index.value
            for equity_index in EquityIndexChoices
            if equity_index.value in saved_equity_indexes
        ],
        equity_indexes_without_data=[
            equity_index.value
            for equity_index in EquityIndexChoices
            if equity_index.value not in saved_equity_indexes
        ],
    )


def _get_sector_analysis_ingestion_task_result(
    price_date: date,
) -> _CeleryTaskResult:
    """Ingest every equity index for one date and summarize what was stored."""
    results: list[SectorAnalysisIngestionResult] = (
        ingest_all_equity_index_subsector_daily_moves(target_date=price_date)
    )
    index_ingestion_result: _SectorAnalysisIndexIngestionResult = (
        _list_equity_indexes_from_sector_results(results=results)
    )
    if not results:
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message=f"No usable sector-analysis data for {price_date.isoformat()}",
            date=price_date.isoformat(),
            equity_indexes=index_ingestion_result.equity_indexes,
            equity_indexes_without_data=index_ingestion_result.equity_indexes_without_data,
        )
    asset_not_updated: list[str] = [
        ticker
        for sector_result in results
        for ticker in (
            sector_result["names_missing_weight"]
            + sector_result["names_missing_return"]
        )
    ]
    return _CeleryTaskResult(
        status=(
            OperationOutcomeChoices.PARTIAL.value
            if asset_not_updated or index_ingestion_result.equity_indexes_without_data
            else OperationOutcomeChoices.SUCCESS.value
        ),
        message=f"Sector analysis ingested successfully for {price_date}",
        date=price_date.isoformat(),
        asset_not_updated=asset_not_updated,
        equity_indexes=index_ingestion_result.equity_indexes,
        equity_indexes_without_data=index_ingestion_result.equity_indexes_without_data,
    )


@scheduled_task()
def scheduled_sector_analysis_ingestion(
    as_of_lag: int = 1,
) -> _CeleryTaskResult:
    """Scrape single-name moves and store sector / subsector day aggregates.

    Runs at 08:00 for T-1 and T-2, and again at 14:00 for T-1.
    """
    price_date: date = get_market_watch_ingest_as_of_date(as_of_lag=as_of_lag)
    lock_key: str = get_lock_key_for_sector_analysis_ingestion(start_date=price_date)
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping sector analysis ingestion for %s: already in progress.",
            price_date.isoformat(),
        )
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message=(
                "Sector analysis ingestion already in progress for "
                f"{price_date.isoformat()}"
            ),
            date=price_date.isoformat(),
        )

    try:
        logger.info("Ingesting sector analysis for %s", price_date.isoformat())
        return _get_sector_analysis_ingestion_task_result(price_date=price_date)
    except Exception as exc:
        logger.error("Error in sector analysis ingestion task: %s", str(exc))
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@scheduled_task()
def scheduled_earnings_watchlist_ingestion(
    as_of_lag: int = 1,
) -> _CeleryTaskResult:
    """Update earnings results and weights from Yahoo Finance.

    Runs at 08:00 for T-1 and T-2, and again at 14:00 for T-1.
    """
    as_of: date = get_market_watch_ingest_as_of_date(as_of_lag=as_of_lag)
    lock_key: str = get_lock_key_for_earnings_watchlist_ingestion(as_of=as_of)
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping earnings watchlist ingestion for %s: already in progress.",
            as_of.isoformat(),
        )
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message=(
                "Earnings watchlist ingestion already in progress for "
                f"{as_of.isoformat()}."
            ),
            date=as_of.isoformat(),
        )
    try:
        logger.info("Ingesting earnings watchlist for %s", as_of.isoformat())
        earnings_result: EarningsWatchlistRunResult = ingest_earnings_watchlist(
            as_of=as_of
        )
        asset_not_updated: list[str] = earnings_result["tickers_failed"]
        return _CeleryTaskResult(
            status=(
                OperationOutcomeChoices.PARTIAL.value
                if asset_not_updated
                else OperationOutcomeChoices.SUCCESS.value
            ),
            message="Earnings watchlist ingested and weights refreshed successfully.",
            date=earnings_result["as_of"],
            asset_not_updated=asset_not_updated,
        )
    except Exception as exc:
        logger.error("Error in earnings watchlist ingestion task: %s", str(exc))
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@scheduled_task()
def scheduled_price_update_logs_cleanup() -> _CeleryTaskResult:
    """Delete price update logs older than the prior calendar month.

    Runs on calendar day 1 at 08:30 each month.
    """
    today: date = get_local_today()
    logs_date: date = (
        date(year=today.year - 1, month=12, day=1)
        if today.month == 1
        else date(year=today.year, month=today.month - 1, day=1)
    )
    try:
        logger.info(msg=f"Cleaning up price update logs for {logs_date}")
        delete_price_update_logs_before_date(logs_date=logs_date)
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            message=f"Price update logs deleted successfully for {logs_date}",
            date=logs_date.isoformat(),
        )
    except Exception as e:
        logger.error(msg=f"Error in price update logs cleanup task: {e!s}")
        raise


@scheduled_task()
def scheduled_index_members_cleanup() -> _CeleryTaskResult:
    """Drop index members exited more than one month ago and regenerate JSON.

    Runs on calendar day 1 at 08:30. Uses Paris calendar today as the cleanup
    as-of (same running-date basis as the other monthly cleanups).
    """
    today: date = get_local_today()
    try:
        cleanup_result = cleanup_exited_index_members(as_of=today)
        deleted_tickers: list[str] = cleanup_result["deleted_tickers"]
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            message=(
                "Index members cleanup finished. "
                f"Deleted {len(deleted_tickers)} exited "
                f"name(s); regenerated "
                f"{cleanup_result['regenerated_members']} entries."
            ),
            date=today.isoformat(),
            asset_not_updated=deleted_tickers,
        )
    except Exception as exc:
        logger.error("Error in index members cleanup task: %s", str(exc))
        raise


@scheduled_task()
def scheduled_holidays_ingestion() -> _CeleryTaskResult:
    """Ingest holidays for every supported country and drop past ones.

    Runs on calendar day 1 at 08:30 each month. Keeps roughly the last 30 days of
    holiday rows and refreshes a year ahead from today.
    """
    today: date = get_local_today()
    before_date: date = today - timedelta(days=30)
    try:
        for country in LocationChoices.main_coverage():
            ingest_one_year_holidays(holiday_start_date=today, location=country)
        delete_holidays_before_date(holiday_date=before_date)
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            message="Holidays successfully ingested.",
        )
    except Exception as e:
        logger.error(msg=f"Error in holidays ingestion task: {e!s}")
        raise
