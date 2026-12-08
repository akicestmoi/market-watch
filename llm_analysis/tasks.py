"""Celery entry points that queue or run market and economic analysis."""

import logging
from datetime import UTC, date, datetime
from typing import Required, TypedDict
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta
from django.conf import settings

from core.models import LocationChoices, OperationOutcomeChoices
from core.services.calendar import get_local_today
from llm_analysis.models import EconomicRecapHorizonChoices
from llm_analysis.services.economic_analysis.context.economic_indicator.coverage_period import (
    EconomicRecapPeriod,
    get_annual_economic_recap_period,
    get_quarterly_economic_recap_period,
)
from llm_analysis.services.economic_analysis.economic_recap import (
    delete_economic_recap_pillar_drafts_older_than,
)
from llm_analysis.services.economic_analysis.pipeline_orchestration import (
    generate_economic_recap_with_lock,
)
from llm_analysis.services.market_analysis.pipeline_orchestration import (
    MarketAnalysisResult,
    run_daily_analysis_pipeline_with_lock,
)
from llm_analysis.services.market_analysis.weekly_recap import (
    WeeklyRecapAttemptResult,
    try_generate_weekly_recap_for_reporting_date,
)
from management.services.celery_tasks.decorators import scheduled_task

logger: logging.Logger = logging.getLogger(name=__name__)


@scheduled_task()
def scheduled_daily_market_analysis_pipeline(
    reporting_date: str, force: bool = False
) -> MarketAnalysisResult:
    """Collect news into memory, analyze, and save daily market recap.

    Articles are not stored. Skips when inputs match the saved fingerprint (unless force).
    Queued by the scheduled-task dependency barrier after morning or afternoon ingest slots finish.
    """
    logger.info(
        "Celery market analysis task received for %s (force=%s)",
        reporting_date,
        force,
    )
    try:
        result: MarketAnalysisResult = run_daily_analysis_pipeline_with_lock(
            reporting_date=date.fromisoformat(reporting_date),
            force=force,
        )
        logger.info(
            "Celery market analysis task finished for %s: %s",
            reporting_date,
            result.get("status"),
        )
        return result
    except Exception as exc:
        logger.error("Market analysis pipeline failed for %s: %s", reporting_date, exc)
        raise


@scheduled_task()
def scheduled_weekly_market_recap(reporting_date: str) -> WeeklyRecapAttemptResult:
    """Write the Mon–Fri weekly after a daily market analysis finishes.

    Skips when the session is not Friday or required daily recaps are still missing.
    Queued by the dependency barrier after each market-analysis slot.
    """
    as_of: date = date.fromisoformat(reporting_date)
    result: WeeklyRecapAttemptResult = try_generate_weekly_recap_for_reporting_date(
        reporting_date=as_of
    )
    logger.info(
        "Celery weekly market recap finished for %s: %s",
        reporting_date,
        result["status"],
    )
    return result


class EconomicRecapTaskResult(TypedDict):
    """Outcome of one quarterly or annual economic-recap run."""

    status: Required[str]
    message: Required[str]
    date: str
    period: str
    failed_locations: list[str]


def _run_economic_recap_for_locations(
    *, as_of: date, period: EconomicRecapPeriod | None
) -> EconomicRecapTaskResult:
    """Write the recap for the United States, France, and Japan, or skip."""
    if period is None:
        return EconomicRecapTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message="Not a quarter-start morning, so no economic recap was written.",
            date=as_of.isoformat(),
            period="",
            failed_locations=[],
        )
    failed_locations: list[str] = []
    location: LocationChoices
    for location in LocationChoices.main_coverage():
        try:
            generate_economic_recap_with_lock(
                location=location.value,
                horizon=period.horizon.value,
                year=period.year,
                quarter=period.quarter,
            )
        except Exception:
            logger.exception(
                "Economic recap failed for %s %s %s Q%s",
                location.value,
                period.horizon.value,
                period.year,
                period.quarter,
            )
            failed_locations.append(location.value)
    period_label: str = (
        f"{period.year}"
        if period.horizon == EconomicRecapHorizonChoices.ANNUAL
        else f"{period.year} Q{period.quarter}"
    )
    if len(failed_locations) == len(LocationChoices.main_coverage()):
        status: str = OperationOutcomeChoices.ERROR.value
        message: str = f"Economic recap failed for every country ({period_label})."
    elif failed_locations:
        status = OperationOutcomeChoices.PARTIAL.value
        message = (
            f"Economic recap written for {period_label} except {failed_locations}."
        )
    else:
        status = OperationOutcomeChoices.SUCCESS.value
        message = f"Economic recap written for {period_label}."
    return EconomicRecapTaskResult(
        status=status,
        message=message,
        date=as_of.isoformat(),
        period=period_label,
        failed_locations=failed_locations,
    )


@scheduled_task()
def scheduled_quarterly_economic_recap(reporting_date: str) -> EconomicRecapTaskResult:
    """Write the quarter-minus-two recap on 1 Jan, 1 Apr, 1 Jul, and 1 Oct.

    Other mornings, including other firsts of the month, return skipped.
    """
    as_of: date = date.fromisoformat(reporting_date)
    return _run_economic_recap_for_locations(
        as_of=as_of,
        period=get_quarterly_economic_recap_period(as_of=as_of),
    )


@scheduled_task()
def scheduled_annual_economic_recap(reporting_date: str) -> EconomicRecapTaskResult:
    """Write Y−2 on 1 January and Y−1 on 1 April, 1 July, and 1 October.

    Other mornings return skipped. Y−1 is rewritten on each of those three dates.
    """
    as_of: date = date.fromisoformat(reporting_date)
    return _run_economic_recap_for_locations(
        as_of=as_of,
        period=get_annual_economic_recap_period(as_of=as_of),
    )


class EconomicRecapPillarDraftCleanupResult(TypedDict):
    """Outcome of the monthly economic-recap draft retention cleanup."""

    status: Required[str]
    message: Required[str]
    date: str
    drafts_deleted: int


@scheduled_task()
def scheduled_economic_recap_pillar_drafts_cleanup() -> (
    EconomicRecapPillarDraftCleanupResult
):
    """Delete economic-recap drafts older than one year.

    Runs on calendar day 1 at 08:30. Keeps about one year of resume drafts.
    """
    today: date = get_local_today()
    cutoff_date: date = today - relativedelta(years=1)
    display_timezone: ZoneInfo = ZoneInfo(key=settings.TIME_ZONE)
    cutoff: datetime = datetime(
        year=cutoff_date.year,
        month=cutoff_date.month,
        day=cutoff_date.day,
        tzinfo=display_timezone,
    ).astimezone(tz=UTC)
    deleted_count: int = delete_economic_recap_pillar_drafts_older_than(cutoff=cutoff)
    return EconomicRecapPillarDraftCleanupResult(
        status=OperationOutcomeChoices.SUCCESS.value,
        message=(
            f"Deleted {deleted_count} economic-recap drafts older than "
            f"{cutoff_date.isoformat()}."
        ),
        date=today.isoformat(),
        drafts_deleted=deleted_count,
    )
