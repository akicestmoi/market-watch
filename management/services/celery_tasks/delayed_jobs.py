"""Create and update operator delayed jobs for HTTP polling."""

import uuid
from datetime import datetime
from typing import TypedDict

from django.db.models import Q, QuerySet
from django.utils import timezone
from rest_framework.exceptions import NotFound

from management.models.celery_tasks import DelayedJob, DelayedJobStatusChoices


class DelayedJobStatusPayload(TypedDict, total=False):
    """JSON body for GET delayed-job status polling."""

    request_id: str
    status: str
    task_name: str
    result: dict[str, object] | None
    error_message: str | None


def create_pending_delayed_job(
    *,
    task_name: str,
    request_payload: dict[str, object] | None,
    request_id: uuid.UUID | None = None,
) -> DelayedJob:
    """Insert a PENDING delayed job before the Celery worker starts."""
    return DelayedJob.objects.create(
        request_id=request_id if request_id is not None else uuid.uuid4(),
        task_name=task_name,
        status=DelayedJobStatusChoices.PENDING,
        request_payload=request_payload,
    )


def attach_celery_task_id_to_delayed_job(
    *,
    delayed_job: DelayedJob,
    celery_task_id: str,
) -> DelayedJob:
    """Store the Celery id on a pending delayed job after enqueue."""
    delayed_job.celery_task_id = celery_task_id
    delayed_job.save(update_fields=["celery_task_id", "last_modified"])
    return delayed_job


def mark_delayed_job_started(*, request_id: uuid.UUID) -> DelayedJob | None:
    """Set started_at when the worker begins; return None if the job is missing."""
    try:
        delayed_job: DelayedJob = DelayedJob.objects.get(request_id=request_id)
    except NotFound:
        return None
    delayed_job.started_at = timezone.now()
    delayed_job.save(update_fields=["started_at", "last_modified"])
    return delayed_job


def mark_delayed_job_success(
    *,
    request_id: uuid.UUID,
    result_payload: dict[str, object] | None,
) -> DelayedJob | None:
    """Mark a delayed job SUCCESS with its result payload."""
    try:
        delayed_job: DelayedJob = DelayedJob.objects.get(request_id=request_id)
    except NotFound:
        return None
    now: datetime = timezone.now()
    delayed_job.status = DelayedJobStatusChoices.SUCCESS
    delayed_job.result_payload = result_payload
    delayed_job.error_message = None
    delayed_job.finished_at = now
    if delayed_job.started_at is None:
        delayed_job.started_at = now
    delayed_job.save(
        update_fields=[
            "status",
            "result_payload",
            "error_message",
            "finished_at",
            "started_at",
            "last_modified",
        ]
    )
    return delayed_job


def mark_delayed_job_failure(
    *,
    request_id: uuid.UUID,
    error_message: str,
) -> DelayedJob | None:
    """Mark a delayed job FAILURE with an error message."""
    try:
        delayed_job: DelayedJob = DelayedJob.objects.get(request_id=request_id)
    except NotFound:
        return None
    now: datetime = timezone.now()
    delayed_job.status = DelayedJobStatusChoices.FAILED
    delayed_job.error_message = error_message
    delayed_job.finished_at = now
    if delayed_job.started_at is None:
        delayed_job.started_at = now
    delayed_job.save(
        update_fields=[
            "status",
            "error_message",
            "finished_at",
            "started_at",
            "last_modified",
        ]
    )
    return delayed_job


def get_delayed_job_by_request_id(*, request_id: uuid.UUID) -> DelayedJob:
    """Return the delayed job for 'request_id' or raise NotFound."""
    return DelayedJob.objects.get(request_id=request_id)


def get_delayed_job_status_payload(
    *, delayed_job: DelayedJob
) -> DelayedJobStatusPayload:
    """Build the poll response body for a delayed job."""
    return DelayedJobStatusPayload(
        request_id=str(delayed_job.request_id),
        status=delayed_job.status,
        task_name=delayed_job.task_name,
        result=delayed_job.result_payload,
        error_message=delayed_job.error_message,
    )


def delete_delayed_jobs_older_than(*, cutoff: datetime) -> int:
    """Delete delayed jobs finished (or created) before 'cutoff'."""
    stale: QuerySet[DelayedJob] = DelayedJob.objects.filter(
        Q(finished_at__lt=cutoff) | Q(finished_at__isnull=True, date_added__lt=cutoff)
    )
    deleted_count, _ = stale.delete()
    return deleted_count
