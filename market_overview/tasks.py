"""Celery tasks for market price ingestion, holidays, and log cleanup."""

import logging
from datetime import date, timedelta
from typing import Required, TypedDict

import redis.lock
from celery import shared_task

import market_analysis.tasks as market_analysis_tasks
import market_overview.services.bond_auctions as bond_auctions
import market_overview.services.holidays as holidays
import market_overview.services.market_data as market_data
import market_overview.services.price_ingestion as price_ingestion
import market_overview.services.sector_analysis as sector_analysis
from core.services.calendar import (
    get_local_today,
    get_market_watch_as_of_date,
    get_previous_business_day,
)
from core.services.locks import release_redis_lock, try_acquire_redis_lock
from market_overview.services.bond_auctions import BondAuctionIngestionRunResult
from market_overview.services.config import HOLIDAY_COUNTRIES
from market_overview.services.earnings_watchlist.watchlist_companies_listings import (
    get_lock_key_for_earnings_watchlist_ingestion,
)
from market_overview.services.earnings_watchlist.watchlist_update import (
    EarningsWatchlistRunResult,
    ingest_earnings_watchlist,
)
from market_overview.services.price_ingestion import (
    IngestionNotUpdatedResult,
    MarketData,
)
from market_overview.services.sector_analysis import SectorAnalysisIngestionResult

logger: logging.Logger = logging.getLogger(name=__name__)


class _CeleryTaskResult(TypedDict, total=False):
    """Standard Celery task status payload returned to the broker UI."""

    status: Required[str]
    message: Required[str]
    date: str
    asset_not_updated: list[str]
    asset_not_updated_holiday: list[str]


@shared_task
def scheduled_market_data_ingestion(two_bdays_ago: bool = False) -> _CeleryTaskResult:
    """
    Celery task to ingest market data.
    This task will be scheduled to run 3 times a day.
    """
    match two_bdays_ago:
        case True:
            price_date: date = get_previous_business_day(
                as_of=get_market_watch_as_of_date()
            )
        case False:
            price_date = get_market_watch_as_of_date()

    lock_key: str = price_ingestion.get_lock_key_for_market_price_ingestion(
        price_date=price_date
    )
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping market data ingestion for %s: already in progress.",
            price_date.isoformat(),
        )
        return _CeleryTaskResult(
            status="skipped",
            message=(
                f"Market data ingestion already in progress for {
                    price_date.isoformat()
                }"
            ),
            date=price_date.isoformat(),
        )

    try:
        logger.info(msg=f"Ingesting market data for {price_date}")
        prices_to_ingest: list[MarketData] = price_ingestion.get_market_data(
            target_date=price_date
        )
        ingestion_result: IngestionNotUpdatedResult = (
            price_ingestion.ingest_market_data(market_data=prices_to_ingest)
        )
        market_analysis_tasks.schedule_market_analysis_after_ingestion(
            price_date=price_date
        )
        return _CeleryTaskResult(
            status="success",
            message=f"Market data ingested successfully for {price_date}",
            date=price_date.isoformat(),
            asset_not_updated=ingestion_result["asset_not_updated"],
            asset_not_updated_holiday=ingestion_result["asset_not_updated_holiday"],
        )

    except Exception as e:
        logger.error(msg=f"Error in market data ingestion task: {str(e)}")
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@shared_task
def scheduled_price_update_logs_cleanup() -> _CeleryTaskResult:
    """
    Celery task to clean up price update logs.
    This task will be scheduled to run daily.
    """
    today: date = get_local_today()
    logs_date: date = (
        date(year=today.year - 1, month=12, day=1)
        if today.month == 1
        else date(year=today.year, month=today.month - 1, day=1)
    )
    try:
        logger.info(msg=f"Cleaning up price update logs for {logs_date}")
        market_data.delete_price_update_logs_before_date(logs_date=logs_date)
        return _CeleryTaskResult(
            status="success",
            message=f"Price update logs deleted successfully for {logs_date}",
            date=logs_date.isoformat(),
        )
    except Exception as e:
        logger.error(msg=f"Error in price update logs cleanup task: {str(e)}")
        raise


@shared_task
def scheduled_sector_analysis_ingestion(
    two_bdays_ago: bool = False,
) -> _CeleryTaskResult:
    """
    Scrape single-name moves and store sector / subsector day aggregates.

    Runs every calendar morning for the previous one or two business days.
    """
    match two_bdays_ago:
        case True:
            price_date: date = get_previous_business_day(
                as_of=get_market_watch_as_of_date()
            )
        case False:
            price_date = get_market_watch_as_of_date()

    lock_key: str = sector_analysis.get_lock_key_for_sector_analysis_ingestion(
        start_date=price_date
    )
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping sector analysis ingestion for %s: already in progress.",
            price_date.isoformat(),
        )
        return _CeleryTaskResult(
            status="skipped",
            message=(
                "Sector analysis ingestion already in progress for "
                f"{price_date.isoformat()}"
            ),
            date=price_date.isoformat(),
        )

    try:
        logger.info("Ingesting sector analysis for %s", price_date)
        results: list[SectorAnalysisIngestionResult] = (
            sector_analysis.ingest_all_equity_index_subsector_daily_moves(
                target_date=price_date
            )
        )
        return _CeleryTaskResult(
            status="success",
            message=f"Sector analysis ingested successfully for {price_date}",
            date=price_date.isoformat(),
            asset_not_updated=[
                ticker
                for result in results
                for ticker in (
                    result["names_missing_weight"] + result["names_missing_return"]
                )
            ],
        )
    except Exception as e:
        logger.error("Error in sector analysis ingestion task: %s", str(e))
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@shared_task
def scheduled_earnings_watchlist_ingestion() -> _CeleryTaskResult:
    """
    Ingest Yahoo earnings (update, weights, and T+1 roll).

    Runs every calendar morning after sector-analysis ingestion.
    """
    as_of: date = get_market_watch_as_of_date()
    lock_key: str = get_lock_key_for_earnings_watchlist_ingestion()
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            msg="Skipping earnings watchlist ingestion: already in progress."
        )
        return _CeleryTaskResult(
            status="skipped",
            message="Earnings watchlist ingestion already in progress.",
            date=as_of.isoformat(),
        )
    try:
        logger.info("Ingesting earnings watchlist for %s", as_of)
        result: EarningsWatchlistRunResult = ingest_earnings_watchlist(as_of=as_of)
        return _CeleryTaskResult(
            status="success",
            message="Earnings watchlist ingested and weights refreshed successfully.",
            date=result["as_of"],
            asset_not_updated=result["tickers_failed"],
        )
    except Exception as e:
        logger.error("Error in earnings watchlist ingestion task: %s", str(e))
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@shared_task
def scheduled_bond_auction_calendar_ingestion() -> _CeleryTaskResult:
    """
    Refresh upcoming US / FR / JP auction calendars and announcements.

    Runs every calendar morning before the results lookback ingest.
    """
    today: date = get_local_today()
    start_date: date = today
    end_date: date = bond_auctions.get_window_end_for_bond_auction_calendar(as_of=today)
    lock_key: str = bond_auctions.get_lock_key_for_bond_auction_calendar_ingestion()
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            msg="Skipping bond auction calendar ingestion: already in progress."
        )
        return _CeleryTaskResult(
            status="skipped",
            message="Bond auction calendar ingestion already in progress.",
            date=today.isoformat(),
        )
    try:
        logger.info(
            "Ingesting bond auction calendars from %s to %s",
            start_date,
            end_date,
        )
        run_result: BondAuctionIngestionRunResult = bond_auctions.ingest_bond_auctions(
            start_date=start_date,
            end_date=end_date,
        )
        return _CeleryTaskResult(
            status="success",
            message=(
                "Bond auction calendars ingested successfully "
                f"({len(run_result['results'])} locations)."
            ),
            date=today.isoformat(),
        )
    except Exception as error:
        logger.error("Error in bond auction calendar ingestion task: %s", error)
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@shared_task
def scheduled_bond_auction_results_ingestion(
    two_bdays_ago: bool = False,
) -> _CeleryTaskResult:
    """
    Pull recent auction results ending at T-1 (or T-2) plus a lag lookback.

    Runs every calendar morning after the calendar ingest so official revisions stick.
    MOF / Fiscal Data often lag auction day, so the window reaches back several
    weeks from the chosen as-of date.
    """
    match two_bdays_ago:
        case True:
            as_of: date = get_previous_business_day(as_of=get_market_watch_as_of_date())
        case False:
            as_of = get_market_watch_as_of_date()
    start_date: date = bond_auctions.get_lookback_start_for_bond_auction_results(
        as_of=as_of
    )
    end_date: date = as_of
    lock_key: str = bond_auctions.get_lock_key_for_bond_auction_results_ingestion(
        as_of=as_of
    )
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping bond auction results ingestion for %s: already in progress.",
            as_of.isoformat(),
        )
        return _CeleryTaskResult(
            status="skipped",
            message=(
                "Bond auction results ingestion already in progress for "
                f"{as_of.isoformat()}."
            ),
            date=as_of.isoformat(),
        )
    try:
        logger.info(
            "Ingesting bond auction results from %s to %s",
            start_date,
            end_date,
        )
        run_result: BondAuctionIngestionRunResult = bond_auctions.ingest_bond_auctions(
            start_date=start_date,
            end_date=end_date,
        )
        return _CeleryTaskResult(
            status="success",
            message=(
                "Bond auction results ingested successfully "
                f"({len(run_result['results'])} locations)."
            ),
            date=as_of.isoformat(),
        )
    except Exception as error:
        logger.error("Error in bond auction results ingestion task: %s", error)
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@shared_task
def scheduled_holidays_ingestion() -> _CeleryTaskResult:
    """
    Celery task to ingest holidays.
    This task will be scheduled to run monthly.
    """
    today: date = get_local_today()
    before_date: date = today - timedelta(days=30)
    try:
        for country in HOLIDAY_COUNTRIES:
            holidays.ingest_one_year_holidays(
                holiday_start_date=today, location=country
            )
        holidays.delete_holidays_before_date(holiday_date=before_date)
        return _CeleryTaskResult(
            status="success",
            message="Holidays successfully ingested.",
        )
    except Exception as e:
        logger.error(msg=f"Error in holidays ingestion task: {str(e)}")
        raise
