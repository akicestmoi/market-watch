"""Beat tasks owned by the management app (run-log retention)."""

from datetime import date, datetime
from typing import Required, TypedDict

from core.models import OperationOutcomeChoices
from core.services.calendar import get_local_today
from management.services.celery_tasks.decorators import scheduled_task
from management.services.celery_tasks.delayed_jobs import delete_delayed_jobs_older_than
from management.services.celery_tasks.scheduled_tasks import (
    delete_scheduled_task_runs_older_than,
    get_retention_cutoff_for_month_minus_two,
)


class _RetentionCleanupResult(TypedDict):
    """Payload returned by the monthly task-run retention cleanup."""

    status: Required[str]
    message: Required[str]
    date: str
    scheduled_task_runs_deleted: int
    delayed_jobs_deleted: int


@scheduled_task()
def scheduled_task_run_history_cleanup() -> _RetentionCleanupResult:
    """Delete scheduled task runs and delayed jobs from month −2 and older.

    Runs on calendar day 1 at 08:30. Keeps roughly one month of Management
    Tasks / delayed-job history.
    """
    today: date = get_local_today()
    cutoff: datetime = get_retention_cutoff_for_month_minus_two(as_of=today)
    scheduled_deleted: int = delete_scheduled_task_runs_older_than(cutoff=cutoff)
    delayed_deleted: int = delete_delayed_jobs_older_than(cutoff=cutoff)
    return _RetentionCleanupResult(
        status=OperationOutcomeChoices.SUCCESS.value,
        message=(
            "Deleted "
            f"{scheduled_deleted} scheduled task runs and "
            f"{delayed_deleted} delayed jobs older than {cutoff.date().isoformat()}."
        ),
        date=today.isoformat(),
        scheduled_task_runs_deleted=scheduled_deleted,
        delayed_jobs_deleted=delayed_deleted,
    )
