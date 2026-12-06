"""Create and update operator delayed jobs for HTTP polling."""

import uuid
from collections.abc import Callable
from datetime import datetime
from typing import NamedTuple, TypeVar

from celery import Task, current_app
from celery.result import AsyncResult
from django.db.models import Q, QuerySet
from django.utils import timezone
from pydantic import TypeAdapter, ValidationError
from rest_framework.exceptions import NotFound

from management.models.celery_tasks import DelayedJob, DelayedJobStatusChoices

DELAYED_JOB_REQUEST_ID_KWARG: str = "_delayed_job_request_id"

_R = TypeVar("_R")
# Usage of dict: Celery / delayed-job JSON payloads use string keys.
_STRING_KEY_PAYLOAD_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter[
    dict[str, object]
](type=dict[str, object])


class EnqueuedDelayedJob(NamedTuple):
    """Ids returned after a delayed task is written and sent to Celery."""

    request_id: str
    task_id: str


def get_delayed_job_by_request_id(*, request_id: uuid.UUID) -> DelayedJob:
    """Return the delayed job for 'request_id' or raise NotFound."""
    return DelayedJob.objects.get(request_id=request_id)


def delete_delayed_jobs_older_than(*, cutoff: datetime) -> int:
    """Delete delayed jobs finished (or created) before 'cutoff'."""
    stale: QuerySet[DelayedJob] = DelayedJob.objects.filter(
        Q(finished_at__lt=cutoff) | Q(finished_at__isnull=True, date_added__lt=cutoff)
    )
    deleted_count, _ = stale.delete()
    return deleted_count


def _delayed_job_kwargs_match(
    *, stored_payload: object, expected_kwargs: dict[str, object]
) -> bool:
    """Whether a delayed-job payload carries the same task kwargs."""
    try:
        # validate_python's first argument is positional-only.
        payload: dict[str, object] = _STRING_KEY_PAYLOAD_ADAPTER.validate_python(
            stored_payload
        )
        stored_kwargs: dict[str, object] = _STRING_KEY_PAYLOAD_ADAPTER.validate_python(
            payload.get("kwargs")
        )
    except ValidationError:
        return False
    # Usage of dict: JSON kwargs from the delayed-job payload, minus the request id.
    filtered_kwargs: dict[str, object] = {
        key: value
        for key, value in stored_kwargs.items()
        if key != DELAYED_JOB_REQUEST_ID_KWARG
    }
    return filtered_kwargs == expected_kwargs


def get_pending_delayed_job_for_task(
    *, task_name: str, kwargs: dict[str, object]
) -> DelayedJob | None:
    """Return the newest pending job for this task and kwargs, if one exists."""
    pending_jobs: QuerySet[DelayedJob] = DelayedJob.objects.filter(
        task_name=task_name,
        status=DelayedJobStatusChoices.PENDING,
    ).order_by("-date_added")
    for delayed_job in pending_jobs:
        if _delayed_job_kwargs_match(
            stored_payload=delayed_job.request_payload,
            expected_kwargs=kwargs,
        ):
            return delayed_job
    return None


def _attach_celery_task_id_to_delayed_job(
    *,
    delayed_job: DelayedJob,
    celery_task_id: str,
) -> DelayedJob:
    """Store the Celery id on a pending delayed job after enqueue."""
    delayed_job.celery_task_id = celery_task_id
    delayed_job.save(update_fields=["celery_task_id", "last_modified"])
    return delayed_job


def enqueue_delayed_task(
    *,
    task_name: str,
    kwargs: dict[str, object],
    args: list[object] | None = None,
) -> EnqueuedDelayedJob:
    """Create a pending DelayedJob and enqueue the Celery task by name.

    Calls Celery's class-level 'Task.apply_async' so instance monkeypatches on
    'delay' / 'apply_async' cannot recurse or disappear across Django reloads.
    """
    request_id: uuid.UUID = uuid.uuid4()
    # Usage of dict: snapshot of enqueue args for the delayed job.
    request_payload: dict[str, object] = {
        "args": args,
        "kwargs": {key: value for key, value in kwargs.items()},
    }
    delayed_job: DelayedJob = DelayedJob.objects.create(
        request_id=request_id,
        task_name=task_name,
        status=DelayedJobStatusChoices.PENDING,
        request_payload=request_payload,
    )
    celery_task: object = current_app.tasks[task_name]
    # Usage of dict: Celery kwargs plus the delayed-job request id for the worker.
    call_kwargs: dict[str, object] = {
        **kwargs,
        DELAYED_JOB_REQUEST_ID_KWARG: str(request_id),
    }
    celery_args: tuple[object, ...] | None = tuple(args) if args is not None else None
    # Class-level apply_async bypasses any instance monkeypatch on the task.
    # celery-types: Task.apply_async is typed with Unknown result / Any kwargs;
    # no tighter stub was found.
    async_result: AsyncResult[object] = Task.apply_async(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
        celery_task,
        args=celery_args,
        kwargs=call_kwargs,
    )
    task_id: str = async_result.id
    if not task_id:
        raise TypeError("Celery apply_async did not return a task id.")
    _attach_celery_task_id_to_delayed_job(
        delayed_job=delayed_job,
        celery_task_id=task_id,
    )
    return EnqueuedDelayedJob(request_id=str(request_id), task_id=task_id)


def _get_delayed_job_request_id_from_kwargs(
    *,
    kwargs: dict[str, object],
) -> uuid.UUID | None:
    """Pop and parse the delayed-job request id injected at enqueue."""
    raw_request_id: object = kwargs.pop(DELAYED_JOB_REQUEST_ID_KWARG, None)
    if isinstance(raw_request_id, str):
        return uuid.UUID(hex=raw_request_id)
    if isinstance(raw_request_id, uuid.UUID):
        return raw_request_id
    return None


def _mark_delayed_job_started(*, request_id: uuid.UUID) -> DelayedJob | None:
    """Set started_at when the worker begins; return None if the job is missing."""
    try:
        delayed_job: DelayedJob = DelayedJob.objects.get(request_id=request_id)
    except NotFound:
        return None
    delayed_job.started_at = timezone.now()
    delayed_job.save(update_fields=["started_at", "last_modified"])
    return delayed_job


def _mark_delayed_job_success(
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


def _mark_delayed_job_failure(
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


def _get_delayed_job_result_payload(*, result: object) -> dict[str, object]:
    """Normalize a delayed-task return value into a JSON object payload."""
    if isinstance(result, dict):
        # validate_python's first argument is positional-only.
        return _STRING_KEY_PAYLOAD_ADAPTER.validate_python(result)
    return {"result": result}


def run_delayed_task_with_logging(
    *,
    func: Callable[..., _R],
    args: tuple[object, ...],
    kwargs: dict[str, object],
) -> _R:
    """Run a delayed task body and persist the DelayedJob outcome."""
    request_id: uuid.UUID | None = _get_delayed_job_request_id_from_kwargs(
        kwargs=kwargs
    )
    if request_id is not None:
        _mark_delayed_job_started(request_id=request_id)
    try:
        result: _R = func(*args, **kwargs)
    except Exception as exc:
        if request_id is not None:
            _mark_delayed_job_failure(
                request_id=request_id,
                error_message=str(exc),
            )
        raise
    if request_id is not None:
        _mark_delayed_job_success(
            request_id=request_id,
            result_payload=_get_delayed_job_result_payload(result=result),
        )
    return result
