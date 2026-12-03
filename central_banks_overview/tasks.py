"""Celery tasks for STIR prices, CB meeting cleanup, and STIR log cleanup."""

import logging
from datetime import date, timedelta
from typing import Required, TypedDict

import redis.lock

from central_banks_overview.models import CentralBankChoices
from central_banks_overview.services.central_banks_meetings import (
    has_past_meeting,
    ingest_central_bank_meeting_dates,
    ingest_pending_decision_day_key_rates,
)
from central_banks_overview.services.scrapers.common import StirFutures
from central_banks_overview.services.stir_prices_ingestion import (
    delete_stir_futures_price_update_logs_before_date,
    delete_stir_futures_prices_before_date,
    extract_all_stir_futures_prices,
    get_lock_key_for_stir_price_ingestion,
    ingest_stir_futures_prices,
)
from core.models import OperationOutcomeChoices
from core.services.calendar import get_local_today, get_market_watch_ingest_as_of_date
from core.services.locks import release_redis_lock, try_acquire_redis_lock
from management.services.celery_tasks.decorators import scheduled_task

logger: logging.Logger = logging.getLogger(name=__name__)


class _CeleryTaskResult(TypedDict, total=False):
    """Standard Celery task status payload returned to the broker UI."""

    status: Required[str]
    message: Required[str]
    date: str
    stir_futures_updated: list[str]
    scraped_count: int
    ingested_count: int


@scheduled_task()
def scheduled_stir_prices_ingestion(as_of_lag: int = 1) -> _CeleryTaskResult:
    """Ingest STIR futures prices for the Market Watch as-of from 'as_of_lag'.

    'as_of_lag' is business days before today (1 is T-1, 2 is T-2). Runs at 08:00
    for T-1 and T-2, and again at 14:00 for T-1.
    """
    price_date: date = get_market_watch_ingest_as_of_date(as_of_lag=as_of_lag)
    lock_key: str = get_lock_key_for_stir_price_ingestion(price_date=price_date)
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping STIR Futures prices ingestion for %s: already in progress.",
            price_date.isoformat(),
        )
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message=(
                "STIR Futures prices ingestion already in progress for "
                f"{price_date.isoformat()}"
            ),
            date=price_date.isoformat(),
        )

    try:
        logger.info("Ingesting STIR Futures prices for %s", price_date.isoformat())
        scraped: list[StirFutures] = extract_all_stir_futures_prices(
            price_date=price_date
        )
        stir_futures_updated: list[StirFutures] = ingest_stir_futures_prices(
            stir_futures_prices=scraped
        )
        scraped_count: int = len(scraped)
        ingested_count: int = len(stir_futures_updated)
        return _CeleryTaskResult(
            status=(
                OperationOutcomeChoices.PARTIAL.value
                if scraped_count > ingested_count
                else OperationOutcomeChoices.SUCCESS.value
            ),
            message=f"STIR Futures prices successfully ingested for {price_date}",
            date=price_date.isoformat(),
            stir_futures_updated=[
                f"{stir_future_price['short_name']}.{stir_future_price['maturity']}"
                for stir_future_price in stir_futures_updated
            ],
            scraped_count=scraped_count,
            ingested_count=ingested_count,
        )
    except Exception as exc:
        logger.error("Error in STIR Futures prices ingestion task: %s", str(exc))
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@scheduled_task()
def scheduled_stir_futures_price_update_logs_cleanup() -> _CeleryTaskResult:
    """Delete STIR futures price-update logs older than the prior calendar month.

    Runs on calendar day 1 at 08:30 each month.
    """
    today: date = get_local_today()
    logs_date: date = (
        date(year=today.year - 1, month=12, day=1)
        if today.month == 1
        else date(year=today.year, month=today.month - 1, day=1)
    )
    try:
        logger.info(f"Cleaning up stir futures price update logs for {logs_date}")
        delete_stir_futures_price_update_logs_before_date(logs_date=logs_date)
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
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


@scheduled_task()
def scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings() -> (
    _CeleryTaskResult
):
    """Run past-meeting key-rate ingest, calendar refresh, and STIR price cleanup.

    Runs every morning at 08:00. For each central bank with a past meeting still pending,
    updates decision-day key rates, refreshes the meeting calendar, then drops STIR
    prices older than the keep window.
    """
    days_to_keep: int = 7
    processed_central_banks: list[str] = []
    try:
        for central_bank in CentralBankChoices:
            logger.info(f"Checking Central Bank: {central_bank.label}")

            # Updates key rates for past meetings still pending ingest, then
            # refresh the stored calendar.
            if not has_past_meeting(central_bank=central_bank):
                logger.info(
                    "No past meeting for Central Bank: %s. Skipping cleanup.",
                    central_bank.label,
                )
                continue

            ingest_pending_decision_day_key_rates(central_bank=central_bank)
            ingest_central_bank_meeting_dates(central_bank=central_bank)

            # Drop STIR prices older than the keep window for this bank.
            price_date: date = get_local_today() - timedelta(days=days_to_keep)
            processed_central_banks.append(
                f"{central_bank.value} - {price_date.isoformat()}"
            )
            logger.info(
                f"Cleaning up stir futures prices for Central Bank: "
                f"{central_bank.label} on {price_date}"
            )
            delete_stir_futures_prices_before_date(
                central_bank=central_bank, price_date=price_date
            )

        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            message=(
                "No central banks with past meetings to process"
                if not processed_central_banks
                else f"Past-meeting cleanup completed for {processed_central_banks}"
            ),
        )
    except Exception as cleanup_error:
        logger.error(f"Error in stir futures prices cleanup task: {str(cleanup_error)}")
        raise
