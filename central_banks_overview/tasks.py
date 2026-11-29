"""Celery tasks for STIR prices, CB data, and meetings ingestion."""

import logging
from datetime import date, timedelta
from typing import Required, TypedDict

import redis.lock
from celery import shared_task

import central_banks_overview.services.central_banks_meetings as central_banks_meetings
import central_banks_overview.services.stir_prices_ingestion as stir_prices_ingestion
from central_banks_overview.models import CentralBankChoices
from central_banks_overview.services.scrapers.common import StirFutures
from core.services.calendar import (
    get_local_today,
    get_market_watch_as_of_date,
    get_previous_business_day,
)
from core.services.locks import release_redis_lock, try_acquire_redis_lock

logger: logging.Logger = logging.getLogger(name=__name__)


class _CeleryTaskResult(TypedDict, total=False):
    """Standard Celery task status payload returned to the broker UI."""

    status: Required[str]
    message: Required[str]
    date: str
    stir_futures_updated: list[str]


@shared_task
def scheduled_stir_prices_ingestion(two_bdays_ago: bool = False) -> _CeleryTaskResult:
    """Ingest STIR futures prices for the as-of date (or two business days ago)."""
    match two_bdays_ago:
        case True:
            price_date: date = get_previous_business_day(
                as_of=get_market_watch_as_of_date()
            )
        case False:
            price_date = get_market_watch_as_of_date()

    lock_key: str = stir_prices_ingestion.get_lock_key_for_stir_price_ingestion(
        price_date=price_date
    )
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping STIR Futures prices ingestion for %s: already in progress.",
            price_date.isoformat(),
        )
        return _CeleryTaskResult(
            status="skipped",
            message=(
                "STIR Futures prices ingestion already in progress for "
                f"{price_date.isoformat()}"
            ),
            date=price_date.isoformat(),
        )

    try:
        logger.info(f"Ingesting STIR Futures prices for {price_date}")
        stir_futures_prices: list[StirFutures] = (
            stir_prices_ingestion.extract_all_stir_futures_prices(price_date=price_date)
        )
        stir_futures_updated: list[StirFutures] = (
            stir_prices_ingestion.ingest_stir_futures_prices(
                stir_futures_prices=stir_futures_prices
            )
        )
        return _CeleryTaskResult(
            status="success",
            message=f"STIR Futures prices successfully ingested for {price_date}",
            stir_futures_updated=[
                f"{stir_future_price['short_name']}.{stir_future_price['maturity']}"
                for stir_future_price in stir_futures_updated
            ],
            date=price_date.isoformat(),
        )

    except Exception as ingest_error:
        logger.error(
            f"Error in STIR Futures prices ingestion task: {str(ingest_error)}"
        )
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@shared_task
def scheduled_stir_futures_price_update_logs_cleanup() -> _CeleryTaskResult:
    """Delete STIR futures price-update logs older than the prior calendar month."""
    today: date = get_local_today()
    logs_date: date = (
        date(year=today.year - 1, month=12, day=1)
        if today.month == 1
        else date(year=today.year, month=today.month - 1, day=1)
    )
    try:
        logger.info(f"Cleaning up stir futures price update logs for {logs_date}")
        stir_prices_ingestion.delete_stir_futures_price_update_logs_before_date(
            logs_date=logs_date
        )
        return _CeleryTaskResult(
            status="success",
            message=(
                f"Stir futures price update logs deleted successfully for {logs_date}"
            ),
            date=logs_date.isoformat(),
        )
    except Exception as cleanup_error:
        logger.error(
            f"Error in stir futures price update logs cleanup task: "
            f"{str(cleanup_error)}"
        )
        raise


@shared_task
def scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings() -> (
    _CeleryTaskResult
):
    """Run past-meeting key-rate ingest, calendar refresh, and STIR price cleanup."""
    days_to_keep: int = 7
    processed_central_banks: list[str] = []
    try:
        for central_bank in CentralBankChoices:
            logger.info(f"Checking Central Bank: {central_bank.label}")

            # Meetings: stamp key rates for past meetings still pending ingest,
            # then refresh the stored calendar.
            if not central_banks_meetings.has_past_meeting(central_bank=central_bank):
                logger.info(
                    "No past meeting for Central Bank: %s. Skipping cleanup.",
                    central_bank.label,
                )
                continue

            central_banks_meetings.ingest_pending_decision_day_key_rates(
                central_bank=central_bank
            )
            central_banks_meetings.ingest_central_bank_meeting_dates(
                central_bank=central_bank
            )

            # STIR cleanup: drop prices older than the keep window for this bank.
            price_date: date = get_local_today() - timedelta(days=days_to_keep)
            processed_central_banks.append(
                f"{central_bank.value} - {price_date.isoformat()}"
            )
            logger.info(
                f"Cleaning up stir futures prices for Central Bank: "
                f"{central_bank.label} on {price_date}"
            )
            stir_prices_ingestion.delete_stir_futures_prices_before_date(
                central_bank=central_bank, price_date=price_date
            )

        return _CeleryTaskResult(
            status="success",
            message=(
                "No central banks with past meetings to process"
                if not processed_central_banks
                else f"Past-meeting cleanup completed for {processed_central_banks}"
            ),
        )
    except Exception as cleanup_error:
        logger.error(f"Error in stir futures prices cleanup task: {str(cleanup_error)}")
        raise
