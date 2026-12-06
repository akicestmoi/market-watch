"""Celery decorators that wrap 'shared_task' for scheduled and delayed jobs."""

from collections.abc import Callable
from functools import wraps
from typing import TypeVar
from uuid import UUID

from celery import shared_task
from celery.app.task import Task
from celery.result import AsyncResult

from management.services.celery_tasks.delayed_jobs import (
    EnqueuedDelayedJob,
    enqueue_delayed_task,
    run_delayed_task_with_logging,
)
from management.services.celery_tasks.scheduled_tasks import (
    run_scheduled_task_with_logging,
)

_R = TypeVar(name="_R")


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
            celery_task_id: str | None = getattr(self.request, "id", None)
            return run_scheduled_task_with_logging(
                celery_task_id=celery_task_id,
                func=func,
                args=args,
                kwargs=kwargs,
            )

        return _register_bound_shared_task(bound_runner=bound_runner, name=name)

    return decorator


def _attach_delayed_apply_async(
    *,
    celery_task: Task[..., _R],
    func: Callable[..., object],
) -> None:
    """Replace apply_async and delay so each enqueue creates a PENDING DelayedJob.

    Celery shared_task returns a Proxy whose method lookup is unstable across
    Django reloads, so the bodies call 'enqueue_delayed_task' (send_task) and
    only wrap the result for callers that still read 'delayed_job_request_id'.
    """
    task_name: str = celery_task.name or f"{func.__module__}.{func.__name__}"

    def apply_async_with_pending(
        args: tuple[object, ...] | None = None,
        kwargs: dict[str, object] | None = None,
    ) -> AsyncResult[object]:
        """Create a PENDING DelayedJob, then enqueue with its request_id."""
        call_kwargs: dict[str, object] = dict(kwargs) if kwargs is not None else {}
        enqueued: EnqueuedDelayedJob = enqueue_delayed_task(
            task_name=task_name,
            kwargs=call_kwargs,
            args=list(args) if args is not None else None,
        )
        async_result: AsyncResult[object] = AsyncResult(id=enqueued.task_id)
        # celery AsyncResult has no delayed_job_request_id field; no stub for it.
        async_result.delayed_job_request_id = (  # pyright: ignore[reportAttributeAccessIssue]
            UUID(hex=enqueued.request_id)
        )
        return async_result

    def delay_with_pending(*args: object, **kwargs: object) -> AsyncResult[object]:
        """Enqueue from keyword or positional arguments through the pending job."""
        return apply_async_with_pending(args=args, kwargs=kwargs)

    # celery Task.apply_async / delay are not typed for reassignment; no usable stub.
    celery_task.apply_async = (  # pyright: ignore[reportAttributeAccessIssue]
        apply_async_with_pending
    )
    celery_task.delay = (  # pyright: ignore[reportAttributeAccessIssue]
        delay_with_pending
    )


def delayed_task(func: Callable[..., _R]) -> Task[..., _R]:
    """Wrap 'shared_task' and persist operator jobs as delayed jobs."""

    @wraps(wrapped=func)
    def bound_runner(
        self: Task[..., object],
        *args: object,
        **kwargs: object,
    ) -> _R:
        return run_delayed_task_with_logging(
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
