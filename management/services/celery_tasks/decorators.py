"""Celery decorators that wrap 'shared_task' for scheduled and delayed jobs."""

from collections.abc import Callable
from datetime import date
from functools import wraps
from typing import NamedTuple, Required, TypedDict, TypeVar
from uuid import UUID, uuid4

from celery import shared_task
from celery.app.task import Task
from celery.result import AsyncResult
from pydantic import TypeAdapter, ValidationError

from core.models import OperationOutcomeChoices
from core.services.calendar import get_local_today, get_market_watch_as_of_date
from management.models.celery_tasks import (
    DelayedJob,
    ScheduledTaskEvent,
    ScheduledTaskRun,
    ScheduledTaskScheduleGroupChoices,
)
from management.services.celery_tasks.delayed_jobs import (
    attach_celery_task_id_to_delayed_job,
    create_pending_delayed_job,
    mark_delayed_job_failure,
    mark_delayed_job_started,
    mark_delayed_job_success,
)
from management.services.celery_tasks.scheduled_tasks import (
    finish_scheduled_task_run,
    get_as_of_date_from_task_result,
    start_scheduled_task_run,
)

_DELAYED_REQUEST_ID_KWARG: str = "_delayed_job_request_id"
_EVENT_ID_KWARG: str = "event_id"

_R = TypeVar("_R")


class _CeleryTaskStatusPayload(TypedDict):
    """Minimum Celery task return shape required for scheduled-run logging."""

    status: Required[str]


_CELERY_TASK_STATUS_ADAPTER: TypeAdapter[_CeleryTaskStatusPayload] = TypeAdapter[
    _CeleryTaskStatusPayload
](type=_CeleryTaskStatusPayload)
# Usage of dict: Celery / delayed-job JSON payloads use string keys.
_STRING_KEY_PAYLOAD_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter[
    dict[str, object]
](type=dict[str, object])


def _get_scheduled_task_as_of_fallback(
    *,
    event: ScheduledTaskEvent,
    kwargs: dict[str, object],
) -> date:
    """Pick the wave as-of for a scheduled task run before the body returns."""
    raw_reporting_date: object = kwargs.get("reporting_date")
    if isinstance(raw_reporting_date, str):
        try:
            return date.fromisoformat(raw_reporting_date)
        except ValueError:
            pass
    if (
        event.as_of_lag is None
        and event.schedule_group
        == ScheduledTaskScheduleGroupChoices.DAILY_INGESTION.value
    ):
        return get_market_watch_as_of_date()
    return get_local_today()


class _CeleryTaskDetailsAndOutcome(NamedTuple):
    """Validated Celery return details plus the mapped operation outcome."""

    # Usage of dict: free-form Celery task return payload kept for run details.
    details: dict[str, object]
    outcome: OperationOutcomeChoices


def _get_celery_task_details_and_outcome(
    *,
    result: object,
) -> _CeleryTaskDetailsAndOutcome:
    """Validate a Celery return payload and map its status to an outcome."""
    try:
        # validate_python's first argument is positional-only.
        status_payload: _CeleryTaskStatusPayload = (
            _CELERY_TASK_STATUS_ADAPTER.validate_python(result)
        )
        details: dict[str, object] = _STRING_KEY_PAYLOAD_ADAPTER.validate_python(result)
    except ValidationError as exc:
        raise ValueError(
            "Scheduled Celery tasks must return a mapping with a string 'status'."
        ) from exc
    return _CeleryTaskDetailsAndOutcome(
        details=details,
        outcome=OperationOutcomeChoices(status_payload["status"]),
    )


def _finish_scheduled_task_from_result(
    *,
    run: ScheduledTaskRun,
    event: ScheduledTaskEvent,
    result: _R,
    as_of_fallback: date,
) -> _R:
    """Persist a successful scheduled run from the task return payload."""
    details_and_outcome: _CeleryTaskDetailsAndOutcome = (
        _get_celery_task_details_and_outcome(result=result)
    )
    details: dict[str, object] = details_and_outcome.details
    outcome: OperationOutcomeChoices = details_and_outcome.outcome
    # Lagged ingest returns the as-of in the payload; other daily slots keep
    # Market Watch T-1 so the morning wave shares one as_of for the barrier.
    as_of_date: date
    if event.as_of_lag is not None:
        as_of_date = get_as_of_date_from_task_result(
            result=result,
            fallback=as_of_fallback,
        )
    else:
        as_of_date = as_of_fallback
    finish_scheduled_task_run(
        run=run,
        outcome=outcome,
        details=details,
        as_of_date=as_of_date,
    )
    return result


def _run_scheduled_task_with_logging(
    *,
    bound_task: Task[..., object],
    func: Callable[..., _R],
    args: tuple[object, ...],
    kwargs: dict[str, object],
) -> _R:
    """Run a scheduled task body and persist the ScheduledTaskRun outcome."""
    raw_event_id: object = kwargs.pop(_EVENT_ID_KWARG, None)
    if not isinstance(raw_event_id, int):
        # Beat / barrier always pass event_id; bare calls skip run logging.
        return func(*args, **kwargs)
    event: ScheduledTaskEvent = ScheduledTaskEvent.objects.get(id=raw_event_id)
    celery_task_id: str | None = getattr(bound_task.request, "id", None)
    as_of_fallback: date = _get_scheduled_task_as_of_fallback(
        event=event,
        kwargs=kwargs,
    )
    run: ScheduledTaskRun = start_scheduled_task_run(
        celery_task_id=celery_task_id,
        event=event,
        as_of_date=as_of_fallback,
    )
    try:
        result: _R = func(*args, **kwargs)
    except Exception as exc:
        finish_scheduled_task_run(
            run=run,
            outcome=OperationOutcomeChoices.ERROR,
            details={"message": str(exc), "error": str(exc)},
        )
        raise
    return _finish_scheduled_task_from_result(
        run=run,
        event=event,
        result=result,
        as_of_fallback=as_of_fallback,
    )


def _register_bound_shared_task(
    *,
    bound_runner: Callable[..., _R],
    name: str | None,
) -> Task[..., _R]:
    """Register a bind=True shared_task, keeping Celery from following '__wrapped__'."""
    # Celery follows '__wrapped__' and would call the bare task with event_id.
    delattr(bound_runner, "__wrapped__")
    # celery-types: shared_task(bind=True) expects a different bound signature;
    # no stub matches our bound_runner shape.
    if name is not None:
        return shared_task(bind=True, name=name)(
            bound_runner  # pyright: ignore[reportArgumentType]
        )
    return shared_task(bind=True)(
        bound_runner  # pyright: ignore[reportArgumentType]
    )


def scheduled_task(
    *,
    name: str | None = None,
) -> Callable[[Callable[..., _R]], Task[..., _R]]:
    """Wrap 'shared_task' and persist each run to 'ScheduledTaskRun' via event_id."""

    def decorator(func: Callable[..., _R]) -> Task[..., _R]:
        @wraps(wrapped=func)
        def bound_runner(
            self: Task[..., object],
            *args: object,
            **kwargs: object,
        ) -> _R:
            return _run_scheduled_task_with_logging(
                bound_task=self,
                func=func,
                args=args,
                kwargs=kwargs,
            )

        return _register_bound_shared_task(bound_runner=bound_runner, name=name)

    return decorator


def _get_delayed_job_request_id_from_kwargs(
    *,
    kwargs: dict[str, object],
) -> UUID | None:
    """Pop and parse the delayed-job request id injected by apply_async."""
    raw_request_id: object = kwargs.pop(_DELAYED_REQUEST_ID_KWARG, None)
    if isinstance(raw_request_id, str):
        return UUID(hex=raw_request_id)
    if isinstance(raw_request_id, UUID):
        return raw_request_id
    return None


def _get_delayed_job_result_payload(*, result: object) -> dict[str, object]:
    """Normalize a delayed-task return value into a JSON object payload."""
    if isinstance(result, dict):
        # validate_python's first argument is positional-only.
        return _STRING_KEY_PAYLOAD_ADAPTER.validate_python(result)
    return {"result": result}


def _run_delayed_task_with_logging(
    *,
    func: Callable[..., _R],
    args: tuple[object, ...],
    kwargs: dict[str, object],
) -> _R:
    """Run a delayed task body and persist the DelayedJob outcome."""
    request_id: UUID | None = _get_delayed_job_request_id_from_kwargs(kwargs=kwargs)
    if request_id is not None:
        mark_delayed_job_started(request_id=request_id)
    try:
        result: _R = func(*args, **kwargs)
    except Exception as exc:
        if request_id is not None:
            mark_delayed_job_failure(
                request_id=request_id,
                error_message=str(exc),
            )
        raise
    if request_id is not None:
        mark_delayed_job_success(
            request_id=request_id,
            result_payload=_get_delayed_job_result_payload(result=result),
        )
    return result


def _attach_delayed_apply_async(
    *,
    celery_task: Task[..., _R],
    func: Callable[..., object],
) -> None:
    """Replace apply_async so each enqueue creates a PENDING DelayedJob first."""
    original_apply_async = celery_task.apply_async

    def apply_async_with_pending(
        args: tuple[object, ...] | None = None,
        kwargs: dict[str, object] | None = None,
    ) -> AsyncResult[object]:
        """Create a PENDING DelayedJob, then enqueue with its request_id."""
        call_kwargs: dict[str, object] = dict(kwargs) if kwargs is not None else {}
        request_id: UUID = uuid4()
        # Usage of dict: snapshot of enqueue args for the delayed job.
        request_payload: dict[str, object] = {
            "args": list(args) if args is not None else None,
            "kwargs": {key: value for key, value in call_kwargs.items()},
        }
        delayed_job: DelayedJob = create_pending_delayed_job(
            task_name=celery_task.name or f"{func.__module__}.{func.__name__}",
            request_payload=request_payload,
            request_id=request_id,
        )
        call_kwargs[_DELAYED_REQUEST_ID_KWARG] = str(request_id)
        async_result: AsyncResult[object] = original_apply_async(
            args=args,
            kwargs=call_kwargs,
        )
        attach_celery_task_id_to_delayed_job(
            delayed_job=delayed_job,
            celery_task_id=async_result.id,
        )
        # celery AsyncResult has no delayed_job_request_id field; no stub for it.
        async_result.delayed_job_request_id = (  # pyright: ignore[reportAttributeAccessIssue]
            request_id
        )
        return async_result

    # celery Task.apply_async is not typed for reassignment; no usable stub.
    celery_task.apply_async = (  # pyright: ignore[reportAttributeAccessIssue]
        apply_async_with_pending
    )


def delayed_task(func: Callable[..., _R]) -> Task[..., _R]:
    """Wrap 'shared_task' and persist operator jobs as delayed jobs."""

    @wraps(wrapped=func)
    def bound_runner(
        self: Task[..., object],
        *args: object,
        **kwargs: object,
    ) -> _R:
        return _run_delayed_task_with_logging(
            func=func,
            args=args,
            kwargs=kwargs,
        )

    celery_task: Task[..., _R] = _register_bound_shared_task(
        bound_runner=bound_runner,
        name=None,
    )
    _attach_delayed_apply_async(celery_task=celery_task, func=func)
    return celery_task
