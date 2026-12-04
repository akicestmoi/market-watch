"""Celery tasks for economic overview features."""

import logging
from datetime import date
from typing import Required, TypedDict

import redis.lock
from django.db.models import QuerySet

from core.models import OperationOutcomeChoices
from core.services.calendar import get_local_today, get_market_watch_ingest_as_of_date
from core.services.locks import release_redis_lock, try_acquire_redis_lock
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
)
from economic_overview.services.economic_data.indicators import (
    delete_economic_data_update_logs_before_date,
    get_economic_indicators_to_update,
    get_lock_key_for_economic_data_ingestion,
    get_schedule_not_synced_indicators,
)
from economic_overview.services.economic_data.ingest import ingest_economic_data
from economic_overview.services.economic_data.monthly_update import (
    MonthlyUpdateReport,
    run_monthly_publication_update,
)
from economic_overview.services.industry_profitability import (
    IndustryProfitabilityIngestReport,
    ingest_industry_profitability,
)
from economic_overview.services.publication import update_publication_schedules
from economic_overview.services.trade_ranking import (
    TradeRankingIngestReport,
    ingest_trade_rankings,
)
from management.services.celery_tasks.decorators import scheduled_task

logger: logging.Logger = logging.getLogger(name=__name__)


class _CeleryTaskResult(TypedDict, total=False):
    """Standard Celery task status payload returned to the broker UI."""

    status: Required[str]
    message: Required[str]
    date: str
    indicator_not_updated: list[str]
    schedule_not_updated: list[str]


def _ingest_due_economic_data_and_schedules(
    *,
    as_of: date,
    due_before: date,
) -> _CeleryTaskResult:
    """Ingest due indicators and roll due plus not-synced publication schedules."""
    due_indicators: QuerySet[EconomicIndicatorInformationModel] = (
        get_economic_indicators_to_update(
            due_before=due_before,
        )
    )
    schedule_not_synced_indicators: QuerySet[EconomicIndicatorInformationModel] = (
        get_schedule_not_synced_indicators()
    )
    if not due_indicators.exists() and not schedule_not_synced_indicators.exists():
        logger.info("No economic indicators to update found for %s", as_of)
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            message="No economic indicators to update found.",
            date=as_of.isoformat(),
        )
    indicator_not_updated: list[str] = []
    if due_indicators.exists():
        updated_indicators: list[str] = [
            indicator.full_name for indicator in due_indicators
        ]
        logger.info(
            "Ingesting economic data: %s for %s",
            updated_indicators,
            as_of.isoformat(),
        )
        indicator_not_updated = ingest_economic_data(
            indicators=due_indicators,
            use_frequency_lookback=False,
        )
    # Schedule rolls cover due indicators and any NOT_SYNCED retries.
    indicators_for_schedule_update: QuerySet[EconomicIndicatorInformationModel] = (
        EconomicIndicatorInformationModel.objects.filter(
            id__in=due_indicators.values_list("id", flat=True)
        )
        | schedule_not_synced_indicators
    )
    schedule_not_updated: list[str] = update_publication_schedules(
        indicators=indicators_for_schedule_update
    )
    return _CeleryTaskResult(
        status=(
            OperationOutcomeChoices.PARTIAL.value
            if indicator_not_updated or schedule_not_updated
            else OperationOutcomeChoices.SUCCESS.value
        ),
        message="Economic data ingested successfully.",
        date=as_of.isoformat(),
        indicator_not_updated=indicator_not_updated,
        schedule_not_updated=schedule_not_updated,
    )


@scheduled_task()
def scheduled_economic_data_and_schedule_update(
    as_of_lag: int = 1,
) -> _CeleryTaskResult:
    """Ingest due economic indicators and roll their publication schedules.

    Runs at 08:00 and again at 14:00 for Market Watch T-1. Upserts only the
    newest period per indicator; the weekly lookback job covers revisions.
    """
    as_of: date = get_market_watch_ingest_as_of_date(as_of_lag=as_of_lag)
    # Exclusive upper bound: schedules dated today are skipped until T+1.
    due_before: date = get_local_today()
    lock_key: str = get_lock_key_for_economic_data_ingestion()
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping economic data ingestion for %s: already in progress.",
            as_of.isoformat(),
        )
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message="Economic data ingestion already in progress.",
            date=as_of.isoformat(),
        )

    try:
        return _ingest_due_economic_data_and_schedules(
            as_of=as_of,
            due_before=due_before,
        )
    except Exception as exc:
        logger.error("Error in economic data ingestion task: %s", str(exc))
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@scheduled_task()
def scheduled_economic_data_update_logs_cleanup() -> _CeleryTaskResult:
    """Delete economic data update logs older than the prior calendar month.

    Runs on calendar day 1 at 08:30 each month.
    """
    today: date = get_local_today()
    logs_date: date = (
        date(year=today.year - 1, month=12, day=1)
        if today.month == 1
        else date(year=today.year, month=today.month - 1, day=1)
    )
    try:
        logger.info(msg=f"Cleaning up economic data update logs for {logs_date}")
        delete_economic_data_update_logs_before_date(logs_date=logs_date)
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            message=f"Economic data update logs deleted successfully for {logs_date}",
            date=logs_date.isoformat(),
        )
    except Exception as e:
        logger.error(msg=f"Error in economic data update logs cleanup task: {str(e)}")
        raise


@scheduled_task()
def scheduled_economic_monthly_publication_update() -> MonthlyUpdateReport:
    """Update indicators that have no official release calendar.

    Runs on calendar day 1 at 08:30 (including weekends). Returns how many
    indicators updated or failed.
    """
    lock_key: str = "economic_overview:monthly_publication_update"
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(msg="Skipping monthly publication update: already in progress.")
        return MonthlyUpdateReport(
            as_of=get_local_today().isoformat(),
            status=OperationOutcomeChoices.SKIPPED,
            message="Monthly publication update already in progress.",
            checked=0,
            updated=[],
            failed=[],
            results=[],
        )

    try:
        return run_monthly_publication_update()
    except Exception as exc:
        logger.error(msg=f"Error in monthly publication update: {exc}")
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@scheduled_task()
def scheduled_industry_profitability_ingest() -> IndustryProfitabilityIngestReport:
    """Ingest industry profitability data for each configured country.

    Runs on calendar day 1 at 08:30 (including weekends). Returns a per-location
    success / partial / error report.
    """
    lock_key: str = "economic_overview:industry_profitability_ingest"
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            msg="Skipping industry profitability ingest: already in progress."
        )
        return IndustryProfitabilityIngestReport(
            as_of=get_local_today().isoformat(),
            status=OperationOutcomeChoices.SKIPPED,
            message="Industry profitability ingest already in progress.",
            results=[],
        )

    try:
        return ingest_industry_profitability()
    except Exception as exc:
        logger.error(msg=f"Error in industry profitability ingest: {exc}")
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@scheduled_task()
def scheduled_economic_data_lookback_reingest() -> _CeleryTaskResult:
    """Look for any economic data revisions and apply updates.

    Runs every Monday at 08:30 (Europe/Paris). Uses the frequency lookback window
    (monthly 6, quarterly / annual 2). Due-day ingest keeps only the newest period.
    """
    today: date = get_local_today()
    lock_key: str = get_lock_key_for_economic_data_ingestion()
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping economic data lookback reingest for %s: already in progress.",
            today.isoformat(),
        )
        return _CeleryTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message="Economic data ingestion already in progress.",
            date=today.isoformat(),
        )

    try:
        indicators: QuerySet[EconomicIndicatorInformationModel] = (
            EconomicIndicatorInformationModel.objects.all()
        )
        not_updated: list[str] = ingest_economic_data(
            indicators=indicators,
            use_frequency_lookback=True,
        )
        return _CeleryTaskResult(
            status=(
                OperationOutcomeChoices.PARTIAL.value
                if not_updated
                else OperationOutcomeChoices.SUCCESS.value
            ),
            message=(
                "Economic data lookback reingest finished. "
                f"Not updated: {len(not_updated)}."
            ),
            date=today.isoformat(),
            indicator_not_updated=not_updated,
        )
    except Exception as exc:
        logger.error(msg=f"Error in economic data lookback reingest: {exc}")
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@scheduled_task()
def scheduled_trade_ranking_ingest() -> TradeRankingIngestReport:
    """Ingest trade rankings for every trade type (US / FR / JP).

    Runs on calendar day 1 at 08:30 (including weekends). Returns a per-location
    success / error report.
    """
    lock_key: str = "economic_overview:trade_ranking_ingest"
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(msg="Skipping trade ranking ingest: already in progress.")
        return TradeRankingIngestReport(
            as_of=get_local_today().isoformat(),
            status=OperationOutcomeChoices.SKIPPED,
            message="Trade ranking ingest already in progress.",
            results=[],
        )

    try:
        return ingest_trade_rankings()
    except Exception as exc:
        logger.error(msg=f"Error in trade ranking ingest: {exc}")
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)
