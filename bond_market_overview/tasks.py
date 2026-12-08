"""Celery tasks for sovereign bond auctions and bond holders."""

import logging
from datetime import date
from typing import Required, TypedDict

import redis.lock

from bond_market_overview.services.bond_auctions import (
    BondAuctionIngestionRunResult,
    get_lock_key_for_bond_auction_calendar_ingestion,
    get_lock_key_for_bond_auction_results_ingestion,
    get_lookback_start_for_bond_auction_results,
    get_window_end_for_bond_auction_calendar,
    ingest_bond_auctions,
)
from bond_market_overview.services.bond_holders import (
    BondHolderIngestionRunResult,
    ingest_bond_holders,
)
from bond_market_overview.services.config import BOND_HOLDER_HISTORY_START
from core.models import OperationOutcomeChoices
from core.services.calendar import (
    get_local_today,
    get_market_watch_ingest_as_of_date,
)
from core.services.locks import (
    ResourceLocked,
    release_redis_lock,
    try_acquire_redis_lock,
)
from management.services.celery_tasks.decorators import scheduled_task

logger: logging.Logger = logging.getLogger(name=__name__)


class _CeleryTaskResult(TypedDict, total=False):
    """Standard Celery task status payload returned to the broker UI."""

    status: Required[str]
    message: Required[str]
    date: str


def _get_bond_auction_results_ingestion_task_result(
    *,
    as_of: date,
    run_result: BondAuctionIngestionRunResult,
) -> _CeleryTaskResult:
    """Return SUCCESS or PARTIAL from scraped auctions still missing results."""
    missing_bond_labels: list[str] = [
        missing_label
        for location_result in run_result["results"]
        for missing_label in location_result["missing_bond_labels"]
    ]
    if missing_bond_labels:
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.PARTIAL.value,
            message=(
                "Bond auction results partially ingested "
                f"(missing results: {', '.join(missing_bond_labels)})."
            ),
            date=as_of.isoformat(),
        )
    return _CeleryTaskResult(
        status=OperationOutcomeChoices.SUCCESS.value,
        message=(
            "Bond auction results ingested successfully "
            f"({len(run_result['results'])} locations)."
        ),
        date=as_of.isoformat(),
    )


@scheduled_task()
def scheduled_bond_auction_results_ingestion(
    as_of_lag: int = 1,
) -> _CeleryTaskResult:
    """Pull recent auction results ending at T-1 plus a lag lookback.

    Runs every morning at 08:00 (with the calendar ingest), and again at 14:00.
    MOF / Fiscal Data often lag auction day, so the window reaches back
    several weeks from the chosen as-of date.
    """
    as_of: date = get_market_watch_ingest_as_of_date(as_of_lag=as_of_lag)
    lock_key: str = get_lock_key_for_bond_auction_results_ingestion(as_of=as_of)
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping bond auction results ingestion for %s: already in progress.",
            as_of.isoformat(),
        )
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message=(
                "Bond auction results ingestion already in progress for "
                f"{as_of.isoformat()}."
            ),
            date=as_of.isoformat(),
        )
    try:
        logger.info("Ingesting bond auction results as of %s", as_of.isoformat())
        start_date: date = get_lookback_start_for_bond_auction_results(as_of=as_of)
        run_result: BondAuctionIngestionRunResult = ingest_bond_auctions(
            start_date=start_date,
            end_date=as_of,
        )
        return _get_bond_auction_results_ingestion_task_result(
            as_of=as_of,
            run_result=run_result,
        )
    except Exception as exc:
        logger.error("Error in bond auction results ingestion task: %s", exc)
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@scheduled_task()
def scheduled_bond_auction_calendar_ingestion() -> _CeleryTaskResult:
    """Refresh upcoming US / FR / JP auction calendars and announcements.

    Runs every morning at 08:00 with the rest of the day-ingest set.
    """
    today: date = get_local_today()
    start_date: date = today
    end_date: date = get_window_end_for_bond_auction_calendar(as_of=today)
    lock_key: str = get_lock_key_for_bond_auction_calendar_ingestion()
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            msg="Skipping bond auction calendar ingestion: already in progress."
        )
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message="Bond auction calendar ingestion already in progress.",
            date=today.isoformat(),
        )
    try:
        logger.info(
            "Ingesting bond auction calendars from %s to %s",
            start_date,
            end_date,
        )
        run_result: BondAuctionIngestionRunResult = ingest_bond_auctions(
            start_date=start_date,
            end_date=end_date,
        )
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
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


@scheduled_task()
def scheduled_bond_holders_ingest() -> _CeleryTaskResult:
    """Refresh who holds US, French, and Japanese sovereign debt.

    Runs on calendar day 1 at 08:30 with the monthly cleanup and update jobs.
    The window starts in 2000 so later revisions overwrite stored amounts.
    """
    today: date = get_local_today()
    try:
        run_result: BondHolderIngestionRunResult = ingest_bond_holders(
            start_date=BOND_HOLDER_HISTORY_START,
            end_date=today,
        )
    except ResourceLocked:
        logger.warning("Skipping bond holder ingestion: already in progress.")
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message="Bond holder ingestion already in progress.",
            date=today.isoformat(),
        )
    except Exception as error:
        logger.error("Error in bond holder ingestion task: %s", error)
        raise
    return _CeleryTaskResult(
        status=OperationOutcomeChoices.SUCCESS.value,
        message=(
            "Bond holders ingested successfully "
            f"({len(run_result['results'])} locations)."
        ),
        date=today.isoformat(),
    )
