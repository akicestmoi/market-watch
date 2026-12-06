"""Celery-backed delayed work for LLM recap generation."""

from datetime import date
from typing import TypedDict

from llm_analysis.models import EconomicRecapModel, WeeklyRecapModel
from llm_analysis.services.economic_analysis.pipeline_orchestration import (
    generate_economic_recap_with_lock,
)
from llm_analysis.services.market_analysis.pipeline_orchestration import (
    MarketAnalysisResult,
    run_daily_analysis_pipeline_with_lock,
)
from llm_analysis.services.market_analysis.weekly_recap import generate_weekly_recap
from management.models.celery_tasks import DelayedJob
from management.services.celery_tasks.decorators import delayed_task
from management.services.celery_tasks.delayed_jobs import (
    EnqueuedDelayedJob,
    enqueue_delayed_task,
    get_pending_delayed_job_for_task,
)


class QueuedAnalysisResponse(TypedDict):
    """JSON body returned when an analysis job is queued."""

    message: str
    request_id: str
    task_id: str
    already_running: bool


class DailyRecapTaskResult(TypedDict):
    """Status payload returned by the daily recap delayed job."""

    status: str
    reporting_date: str
    recap_id: int


class WeeklyRecapTaskResult(TypedDict):
    """Status payload returned by the weekly recap delayed job."""

    status: str
    week_friday: str
    recap_id: int


class EconomicRecapTaskResult(TypedDict):
    """Status payload returned by the economic recap delayed job."""

    status: str
    location: str
    horizon: str
    year: int
    quarter: int | None
    recap_id: int


def get_queued_analysis_response(
    *,
    task_name: str,
    task_kwargs: dict[str, object],
    queued_message: str,
    already_running_message: str,
) -> QueuedAnalysisResponse:
    """Return an existing pending job, or enqueue a new one via send_task."""
    pending_job: DelayedJob | None = get_pending_delayed_job_for_task(
        task_name=task_name,
        kwargs=task_kwargs,
    )
    if pending_job is not None:
        task_id: str = pending_job.celery_task_id or ""
        if not task_id:
            raise TypeError("Pending analysis did not attach a Celery task id.")
        return QueuedAnalysisResponse(
            message=already_running_message,
            request_id=str(pending_job.request_id),
            task_id=task_id,
            already_running=True,
        )
    enqueued: EnqueuedDelayedJob = enqueue_delayed_task(
        task_name=task_name,
        kwargs=task_kwargs,
    )
    return QueuedAnalysisResponse(
        message=queued_message,
        request_id=enqueued.request_id,
        task_id=enqueued.task_id,
        already_running=False,
    )


@delayed_task
def generate_daily_recap_task(
    reporting_date: str,
    force: bool,
) -> DailyRecapTaskResult:
    """Run the daily market-analysis pipeline without blocking the HTTP worker."""
    parsed_reporting_date: date = date.fromisoformat(reporting_date)
    result: MarketAnalysisResult = run_daily_analysis_pipeline_with_lock(
        reporting_date=parsed_reporting_date,
        force=force,
    )
    recap_id: int | None = result.get("recap_id")
    if result.get("status") == "skipped" or recap_id is None:
        raise ValueError(
            result.get("message")
            or result.get("reason")
            or "Daily recap was not created."
        )
    return DailyRecapTaskResult(
        status="success",
        reporting_date=parsed_reporting_date.isoformat(),
        recap_id=recap_id,
    )


@delayed_task
def generate_weekly_recap_task(week_friday: str) -> WeeklyRecapTaskResult:
    """Generate one weekly market recap without blocking the HTTP worker."""
    parsed_week_friday: date = date.fromisoformat(week_friday)
    recap: WeeklyRecapModel = generate_weekly_recap(week_friday=parsed_week_friday)
    return WeeklyRecapTaskResult(
        status="success",
        week_friday=parsed_week_friday.isoformat(),
        recap_id=recap.pk,
    )


@delayed_task
def generate_economic_recap_task(
    location: str,
    horizon: str,
    year: int,
    quarter: int | None,
) -> EconomicRecapTaskResult:
    """Write one economic recap without blocking the HTTP worker."""
    recap: EconomicRecapModel = generate_economic_recap_with_lock(
        location=location,
        horizon=horizon,
        year=year,
        quarter=quarter,
    )
    return EconomicRecapTaskResult(
        status="success",
        location=location,
        horizon=horizon,
        year=year,
        quarter=quarter,
        recap_id=recap.pk,
    )
