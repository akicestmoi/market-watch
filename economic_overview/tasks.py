"""Celery tasks for economic overview features."""

import logging
from datetime import date
from typing import Required, TypedDict

import redis.lock
from celery import shared_task
from django.db.models import QuerySet

import economic_overview.services.economic_data.indicators as economic_indicators
import economic_overview.services.economic_data.ingest as economic_ingest
import economic_overview.services.economic_data.monthly_update as economic_monthly
import economic_overview.services.industry_profitability as industry_profitability
import economic_overview.services.publication as publication
import economic_overview.services.trade_ranking as trade_ranking
from core.services.calendar import get_local_today
from core.services.locks import release_redis_lock, try_acquire_redis_lock
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
)
from economic_overview.services.economic_data.monthly_update import MonthlyUpdateReport
from economic_overview.services.industry_profitability import (
    IndustryProfitabilityIngestReport,
    IndustryProfitabilityIngestStatus,
)
from economic_overview.services.trade_ranking import (
    TradeRankingIngestReport,
    TradeRankingIngestStatus,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class _CeleryTaskResult(TypedDict, total=False):
    """Standard Celery task status payload returned to the broker UI."""

    status: Required[str]
    message: Required[str]
    date: str


@shared_task
def scheduled_economic_data_and_schedule_update() -> _CeleryTaskResult:
    """
    Celery task to ingest economic data and update schedules.
    This task will be scheduled to run daily.
    """
    today: date = get_local_today()
    lock_key: str = economic_indicators.get_lock_key_for_economic_data_ingestion()
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            "Skipping economic data ingestion for %s: already in progress.",
            today.isoformat(),
        )
        return _CeleryTaskResult(
            status="skipped",
            message="Economic data ingestion already in progress.",
            date=today.isoformat(),
        )

    try:
        # T+1 ingest: exclusive upper bound, so schedules dated today are skipped.
        economic_indicators_to_update: QuerySet[EconomicIndicatorInformationModel] = (
            economic_indicators.get_economic_indicators_to_update(
                due_before=today,
            )
        )
        if not economic_indicators_to_update.exists():
            logger.info(msg=f"No economic indicators to update found for {today}")
            return _CeleryTaskResult(
                status="success",
                message="No economic indicators to update found.",
                date=today.isoformat(),
            )

        logger.info(
            msg="Ingesting economic data: "
            f"{[indicator.full_name for indicator in economic_indicators_to_update]} "
            f"for {today}",
        )
        economic_ingest.ingest_latest_economic_data(
            indicators=economic_indicators_to_update
        )
        logger.info(msg="Updating publication schedules.")
        publication.update_publication_schedules(
            indicators=economic_indicators_to_update
        )
        return _CeleryTaskResult(
            status="success",
            message="Economic data ingested successfully.",
            date=today.isoformat(),
        )
    except Exception as e:
        logger.error(msg=f"Error in economic data ingestion task: {str(e)}")
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@shared_task
def scheduled_economic_data_update_logs_cleanup() -> _CeleryTaskResult:
    """
    Celery task to clean up economic data update logs.
    This task will be scheduled to run daily.
    """
    today: date = get_local_today()
    logs_date: date = (
        date(year=today.year - 1, month=12, day=1)
        if today.month == 1
        else date(year=today.year, month=today.month - 1, day=1)
    )
    try:
        logger.info(msg=f"Cleaning up economic data update logs for {logs_date}")
        economic_indicators.delete_economic_data_update_logs_before_date(
            logs_date=logs_date
        )
        return _CeleryTaskResult(
            status="success",
            message=f"Economic data update logs deleted successfully for {logs_date}",
            date=logs_date.isoformat(),
        )
    except Exception as e:
        logger.error(msg=f"Error in economic data update logs cleanup task: {str(e)}")
        raise


@shared_task
def scheduled_economic_monthly_publication_update() -> MonthlyUpdateReport:
    """Update indicators that have no official release calendar.

    Runs on calendar day 1. Returns how many indicators updated or failed.
    """
    lock_key: str = "economic_overview:monthly_publication_update"
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(msg="Skipping monthly publication update: already in progress.")
        return MonthlyUpdateReport(
            as_of=get_local_today().isoformat(),
            status="skipped",
            message="Monthly publication update already in progress.",
            checked=0,
            updated=[],
            failed=[],
            results=[],
        )

    try:
        return economic_monthly.run_monthly_publication_update()
    except Exception as exc:
        logger.error(msg=f"Error in monthly publication update: {exc}")
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@shared_task
def scheduled_industry_profitability_ingest() -> IndustryProfitabilityIngestReport:
    """Ingest industry profitability data for each configured country.

    Runs on calendar day 1. Returns a per-location success / unchanged / failed report.
    """
    lock_key: str = "economic_overview:industry_profitability_ingest"
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(
            msg="Skipping industry profitability ingest: already in progress."
        )
        return IndustryProfitabilityIngestReport(
            as_of=get_local_today().isoformat(),
            status=IndustryProfitabilityIngestStatus.SKIPPED.value,
            message="Industry profitability ingest already in progress.",
            results=[],
        )

    try:
        return industry_profitability.ingest_industry_profitability()
    except Exception as exc:
        logger.error(msg=f"Error in industry profitability ingest: {exc}")
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)


@shared_task
def scheduled_trade_ranking_ingest() -> TradeRankingIngestReport:
    """Ingest trade rankings for every trade type (US / FR / JP).

    Runs on calendar day 1. Returns a per-location success / unchanged / failed report.
    """
    lock_key: str = "economic_overview:trade_ranking_ingest"
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.warning(msg="Skipping trade ranking ingest: already in progress.")
        return TradeRankingIngestReport(
            as_of=get_local_today().isoformat(),
            status=TradeRankingIngestStatus.SKIPPED,
            message="Trade ranking ingest already in progress.",
            results=[],
        )

    try:
        return trade_ranking.ingest_trade_rankings()
    except Exception as exc:
        logger.error(msg=f"Error in trade ranking ingest: {exc}")
        raise
    finally:
        release_redis_lock(lock=lock, key=lock_key)
