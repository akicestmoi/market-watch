"""Scheduled-task JSON/Beat, event seed/barrier, and run persistence."""

import hashlib
import json
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import NamedTuple, NotRequired, Required, TypedDict, TypeVar
from zoneinfo import ZoneInfo

from celery import current_app
from celery.schedules import crontab
from django.conf import settings
from django.db.models import Q, QuerySet
from django.utils import timezone
from pydantic import TypeAdapter, ValidationError
from redis import Redis

from core.models import OperationOutcomeChoices
from core.services.calendar import (
    convert_to_display_timezone,
    get_local_today,
    get_market_watch_as_of_date,
)
from core.services.locks import get_redis_client
from management.models.celery_tasks import (
    ScheduledTaskEvent,
    ScheduledTaskRun,
    ScheduledTaskScheduleGroupChoices,
    ScheduledTaskTagChoices,
    ScheduledTaskTypeChoices,
)
from management.services.celery_tasks.config import (
    DAY_INGEST_EVENT_ID_BY_STEP_NAME,
    DEPENDENT_QUEUE_REDIS_KEY_TTL_SECONDS,
    SCHEDULED_TASKS_JSON,
    DayIngestStepName,
)

logger: logging.Logger = logging.getLogger(name=__name__)

_EVENT_ID_KWARG: str = "event_id"
# Usage of dict: Celery / delayed-job JSON payloads use string keys.
_STRING_KEY_PAYLOAD_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(
    type=dict[str, object]
)


class ScheduledTaskScheduleParts(TypedDict, total=False):
    """Crontab parts stored on a scheduled-task event / JSON slot."""

    hour: str
    minute: str
    day_of_week: str
    day_of_month: str


class ScheduledTaskJsonEntry(TypedDict):
    """One object from 'scheduled_tasks.json'."""

    id: int
    task_name: str
    schedule: ScheduledTaskScheduleParts | None
    as_of_lag: int | None
    depends_on: NotRequired[list[int]]
    display_name: str
    description: str
    tag: str
    task_type: str
    schedule_group: str


_SCHEDULED_TASKS_JSON_ADAPTER: TypeAdapter[list[ScheduledTaskJsonEntry]] = TypeAdapter[
    list[ScheduledTaskJsonEntry]
](type=list[ScheduledTaskJsonEntry])


def _load_scheduled_tasks_from_json() -> list[ScheduledTaskJsonEntry]:
    """Read and validate 'scheduled_tasks.json'."""
    raw_payload: object = json.loads(SCHEDULED_TASKS_JSON.read_text(encoding="utf-8"))
    try:
        return _SCHEDULED_TASKS_JSON_ADAPTER.validate_python(raw_payload)
    except ValidationError as exc:
        raise ValueError(f"Invalid scheduled_tasks.json: {exc}") from exc


def seed_scheduled_task_events_from_json() -> int:
    """Upsert every scheduled_tasks.json slot into 'ScheduledTaskEvent'."""
    scheduled_task_entries: list[ScheduledTaskJsonEntry] = (
        _load_scheduled_tasks_from_json()
    )
    upserted_count: int = 0
    for scheduled_task_entry in scheduled_task_entries:
        depends_on: list[int] = list(scheduled_task_entry.get("depends_on") or [])
        ScheduledTaskEvent.objects.update_or_create(
            id=scheduled_task_entry["id"],
            defaults={
                "task_name": scheduled_task_entry["task_name"],
                "schedule": scheduled_task_entry["schedule"],
                "as_of_lag": scheduled_task_entry["as_of_lag"],
                "depends_on": depends_on,
                "display_name": scheduled_task_entry["display_name"],
                "description": scheduled_task_entry["description"],
                "tag": ScheduledTaskTagChoices(scheduled_task_entry["tag"]),
                "task_type": ScheduledTaskTypeChoices(
                    scheduled_task_entry["task_type"]
                ),
                "schedule_group": ScheduledTaskScheduleGroupChoices(
                    scheduled_task_entry["schedule_group"]
                ),
            },
        )
        upserted_count += 1
    return upserted_count


def _get_celery_beat_schedule_fingerprint(
    *,
    beat_schedule: dict[str, dict[str, object]],
) -> str:
    """Hash the Beat task names and kwargs so a JSON reshuffle is detectable."""
    # Usage of dict: fingerprint payload keyed by Beat entry name.
    fingerprint_payload: dict[str, dict[str, object]] = {
        beat_key: {
            "task": beat_entry["task"],
            "kwargs": beat_entry["kwargs"],
        }
        for beat_key, beat_entry in beat_schedule.items()
    }
    return hashlib.sha256(
        data=json.dumps(obj=fingerprint_payload, sort_keys=True, default=str).encode(
            encoding="utf-8"
        )
    ).hexdigest()


def clear_stale_celery_beat_schedule_file(
    *,
    beat_schedule: dict[str, dict[str, object]],
) -> None:
    """Drop Beat's on-disk schedule when 'scheduled_tasks.json' slots changed.

    Celery's PersistentScheduler keeps old entry task/kwargs for unchanged
    'scheduled-task-event-*' names, so label/result mismatches appear after an
    id reshuffle until that file is cleared and Beat restarts.
    """
    schedule_path: Path = Path(settings.CELERY_BEAT_SCHEDULE_FILENAME)
    fingerprint_path: Path = Path(
        f"{settings.CELERY_BEAT_SCHEDULE_FILENAME}.fingerprint"
    )
    fingerprint: str = _get_celery_beat_schedule_fingerprint(
        beat_schedule=beat_schedule
    )
    previous_fingerprint: str | None = None
    if fingerprint_path.exists():
        previous_fingerprint = fingerprint_path.read_text(encoding="utf-8").strip()
    if previous_fingerprint == fingerprint:
        return
    for sidecar_suffix in ("", "-shm", "-wal"):
        Path(f"{schedule_path}{sidecar_suffix}").unlink(missing_ok=True)
    fingerprint_path.parent.mkdir(parents=True, exist_ok=True)
    fingerprint_path.write_text(data=fingerprint, encoding="utf-8")
    logger.warning(
        "Celery Beat schedule fingerprint changed; cleared %s. Restart Beat.",
        schedule_path,
    )


def build_celery_beat_schedule() -> dict[str, dict[str, object]]:
    """Build CELERY_BEAT_SCHEDULE from scheduled_tasks.json (cron slots only)."""
    scheduled_task_entries: list[ScheduledTaskJsonEntry] = (
        _load_scheduled_tasks_from_json()
    )
    # Usage of dict: Celery Beat entries use nested task/schedule/kwargs keys.
    beat_schedule: dict[str, dict[str, object]] = {}
    for scheduled_task_entry in scheduled_task_entries:
        schedule_parts: ScheduledTaskScheduleParts | None = scheduled_task_entry[
            "schedule"
        ]
        if schedule_parts is None:
            continue
        beat_key: str = f"scheduled-task-event-{scheduled_task_entry['id']}"
        # Usage of dict: kwargs passed into Celery Beat task calls.
        call_kwargs: dict[str, object] = {_EVENT_ID_KWARG: scheduled_task_entry["id"]}
        as_of_lag: int | None = scheduled_task_entry["as_of_lag"]
        if as_of_lag is not None:
            call_kwargs["as_of_lag"] = as_of_lag
        beat_schedule[beat_key] = {
            "task": scheduled_task_entry["task_name"],
            "schedule": crontab(**schedule_parts),
            "kwargs": call_kwargs,
        }
    return beat_schedule


def delete_scheduled_task_runs_older_than(*, cutoff: datetime) -> int:
    """Delete finished (or stale started) scheduled runs before 'cutoff'."""
    stale: QuerySet[ScheduledTaskRun] = ScheduledTaskRun.objects.filter(
        Q(finished_at__lt=cutoff)
        | Q(finished_at__isnull=True, started_at__lt=cutoff)
        | Q(finished_at__isnull=True, started_at__isnull=True, date_added__lt=cutoff)
    )
    deleted_count, _ = stale.delete()
    return deleted_count


class _UtcDayBounds(NamedTuple):
    """Inclusive start / exclusive end UTC instants for one Paris calendar day."""

    start: datetime
    end: datetime


class ScheduledTaskRunRecord(TypedDict):
    """One stored scheduled-task run returned by the management list API."""

    id: int
    event_id: int | None
    display_name: str | None
    celery_task_id: str | None
    as_of_date: str
    started_at: str | None
    finished_at: str | None
    outcome: str | None
    # Usage of dict: free-form task return / error payload for operators.
    details: dict[str, object] | None


def _get_utc_bounds_for_display_calendar_day(
    *,
    calendar_day: date,
) -> _UtcDayBounds:
    """Return UTC [start, end) covering 'calendar_day' in the display timezone."""
    display_timezone: ZoneInfo = ZoneInfo(key=settings.TIME_ZONE)
    start_local: datetime = datetime(
        year=calendar_day.year,
        month=calendar_day.month,
        day=calendar_day.day,
        tzinfo=display_timezone,
    )
    end_local: datetime = start_local + timedelta(days=1)
    return _UtcDayBounds(
        start=start_local.astimezone(tz=UTC),
        end=end_local.astimezone(tz=UTC),
    )


def _format_optional_datetime(*, value: datetime | None) -> str | None:
    """Return an ISO timestamp, or None when the clock is missing."""
    if value is None:
        return None
    return value.isoformat()


def _get_scheduled_task_run_record(*, run: ScheduledTaskRun) -> ScheduledTaskRunRecord:
    """Map one ScheduledTaskRun ORM instance to the list API record."""
    event: ScheduledTaskEvent | None = run.event
    return ScheduledTaskRunRecord(
        id=run.pk,
        event_id=event.id if event is not None else None,
        display_name=event.display_name if event is not None else None,
        celery_task_id=run.celery_task_id,
        as_of_date=run.as_of_date.isoformat(),
        started_at=_format_optional_datetime(value=run.started_at),
        finished_at=_format_optional_datetime(value=run.finished_at),
        outcome=run.outcome,
        details=run.details,
    )


def list_scheduled_task_runs_for_run_date(
    *,
    run_date: date,
    event_id: int | None = None,
) -> list[ScheduledTaskRunRecord]:
    """Return stored scheduled-task runs started on 'run_date' (Paris day).

    When 'event_id' is set, only runs for that scheduled-task slot are returned.
    Newest finished first.
    """
    day_bounds: _UtcDayBounds = _get_utc_bounds_for_display_calendar_day(
        calendar_day=run_date,
    )
    runs_query: QuerySet[ScheduledTaskRun] = ScheduledTaskRun.objects.filter(
        started_at__gte=day_bounds.start,
        started_at__lt=day_bounds.end,
    ).select_related("event")
    if event_id is not None:
        runs_query = runs_query.filter(event_id=event_id)
    return [
        _get_scheduled_task_run_record(run=run)
        for run in runs_query.order_by("-finished_at", "-id")
    ]


def get_retention_cutoff_for_month_minus_two(*, as_of: date | None = None) -> datetime:
    """Start of the month two calendar months before 'as_of' (Paris), as UTC.

    Scheduled task runs finished before this instant are month−2 or older and
    can be deleted. Keeping everything from the prior calendar month onward
    leaves ~one month.
    """
    today: date = as_of if as_of is not None else get_local_today()
    year: int = today.year
    month: int = today.month - 2
    if month <= 0:
        month += 12
        year -= 1
    display_timezone: ZoneInfo = ZoneInfo(key=settings.TIME_ZONE)
    local_midnight: datetime = datetime(
        year=year,
        month=month,
        day=1,
        tzinfo=display_timezone,
    )
    return local_midnight.astimezone(tz=UTC)


_R = TypeVar(name="_R")


class _CeleryTaskStatusPayload(TypedDict):
    """Minimum Celery task return shape required for scheduled-run logging."""

    status: Required[str]


_CELERY_TASK_STATUS_ADAPTER: TypeAdapter[_CeleryTaskStatusPayload] = TypeAdapter[
    _CeleryTaskStatusPayload
](type=_CeleryTaskStatusPayload)


class _CeleryTaskDetailsAndOutcome(NamedTuple):
    """Validated Celery return details plus the mapped operation outcome."""

    # Usage of dict: free-form Celery task return payload kept for run details.
    details: dict[str, object]
    outcome: OperationOutcomeChoices


def _get_string_key_payload(*, value: object) -> dict[str, object]:
    """Validate a mapping into a string-key JSON payload dict."""
    # Usage of dict: Celery / delayed-job JSON payloads use string keys.
    # validate_python's first argument is positional-only.
    return _STRING_KEY_PAYLOAD_ADAPTER.validate_python(value)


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
        details: dict[str, object] = _get_string_key_payload(value=result)
    except ValidationError as exc:
        raise ValueError(
            "Scheduled Celery tasks must return a mapping with a string 'status'."
        ) from exc
    return _CeleryTaskDetailsAndOutcome(
        details=details,
        outcome=OperationOutcomeChoices(status_payload["status"]),
    )


def _are_all_dependencies_finished_on_run_date(
    *,
    dependency_ids: list[int],
    run_date: date,
) -> bool:
    """Return whether every dependency has a finished run on 'run_date'."""
    day_bounds: _UtcDayBounds = _get_utc_bounds_for_display_calendar_day(
        calendar_day=run_date,
    )
    # Every dependency must have a finished run on this Paris run day.
    for dependency_id in dependency_ids:
        dependency_finished_on_run_date: bool = ScheduledTaskRun.objects.filter(
            event_id=dependency_id,
            started_at__gte=day_bounds.start,
            started_at__lt=day_bounds.end,
            outcome__isnull=False,
        ).exists()
        if not dependency_finished_on_run_date:
            return False
    return True


def _get_as_of_date_from_highest_lag_dependency_run(
    *,
    dependency_ids: list[int],
    run_date: date,
) -> date:
    """Return as-of from the finished highest-lag dependency run on 'run_date'."""
    dependency_events: list[ScheduledTaskEvent] = list(
        ScheduledTaskEvent.objects.filter(id__in=dependency_ids)
    )
    if not dependency_events:
        raise ValueError(
            f"No scheduled-task events found for dependency_ids={dependency_ids!r}."
        )
    # Null lag ranks as 0 so lagged ingest wins when mixed with same-day deps.
    highest_lag_dependency: ScheduledTaskEvent = max(
        dependency_events,
        key=lambda event: event.as_of_lag if event.as_of_lag is not None else 0,
    )
    day_bounds: _UtcDayBounds = _get_utc_bounds_for_display_calendar_day(
        calendar_day=run_date,
    )
    latest_run_of_highest_lag_dependency: ScheduledTaskRun | None = (
        ScheduledTaskRun.objects.filter(
            event_id=highest_lag_dependency.id,
            started_at__gte=day_bounds.start,
            started_at__lt=day_bounds.end,
            outcome__isnull=False,
        )
        .order_by("-finished_at", "-id")
        .first()
    )
    if latest_run_of_highest_lag_dependency is None:
        raise ValueError(
            "No finished run for dependency event_id="
            f"{highest_lag_dependency.id} on run_date={run_date.isoformat()}."
        )
    return latest_run_of_highest_lag_dependency.as_of_date


def _queue_one_dependent_task_if_all_dependencies_finished(
    *,
    event_with_dependencies: ScheduledTaskEvent,
    run_date: date,
) -> None:
    """Queue 'dependent' once every depends_on id finished on 'run_date'."""
    dependency_ids: list[int] = [
        int(raw_id) for raw_id in list(event_with_dependencies.depends_on or [])
    ]
    if not dependency_ids:
        return
    if not _are_all_dependencies_finished_on_run_date(
        dependency_ids=dependency_ids,
        run_date=run_date,
    ):
        return
    redis_key: str = (
        f"scheduled-task-dependent-queued:"
        f"{event_with_dependencies.id}:{run_date.isoformat()}"
    )
    redis_client: Redis = get_redis_client(decode_responses=True)
    # redis-py: SET NX returns True/None; stubs type the return as ResponseT.
    was_set: object = redis_client.set(
        name=redis_key,
        value="1",
        nx=True,
        ex=DEPENDENT_QUEUE_REDIS_KEY_TTL_SECONDS,
    )
    if was_set is not True:
        return
    as_of_date: date = _get_as_of_date_from_highest_lag_dependency_run(
        dependency_ids=dependency_ids,
        run_date=run_date,
    )
    current_app.send_task(
        name=event_with_dependencies.task_name,
        kwargs={
            _EVENT_ID_KWARG: event_with_dependencies.id,
            # Market analysis takes 'reporting_date'; pass the wave as-of (incl. T-2).
            "reporting_date": as_of_date.isoformat(),
        },
    )
    logger.info(
        "Queued dependent scheduled task event_id=%s run_date=%s reporting_date=%s",
        event_with_dependencies.id,
        run_date.isoformat(),
        as_of_date.isoformat(),
    )


def _queue_all_dependent_tasks(
    *,
    run_date: date,
    finished_event_id: int,
) -> None:
    """Queue dependents of 'finished_event_id' once their depends_on set is finished."""
    events_with_dependencies: list[ScheduledTaskEvent] = [
        event
        for event in ScheduledTaskEvent.objects.all()
        if finished_event_id in list(event.depends_on or [])
    ]
    for event_with_dependencies in events_with_dependencies:
        _queue_one_dependent_task_if_all_dependencies_finished(
            event_with_dependencies=event_with_dependencies,
            run_date=run_date,
        )


def _get_run_date_from_started_at(*, started_at: datetime | None) -> date:
    """Return the Paris calendar day for a scheduled-task start clock."""
    if started_at is None:
        return get_local_today()
    return convert_to_display_timezone(value=started_at).date()


def record_day_ingest_scheduled_task_runs_and_queue_dependents(
    *,
    as_of_date: date,
    step_name: DayIngestStepName,
    outcome: OperationOutcomeChoices,
    # Usage of dict: free-form day-ingest step detail / error payload.
    details: dict[str, object] | None,
) -> None:
    """Write a finished scheduled-task run for a day-ingest step, then try dependents."""
    event_id: int | None = DAY_INGEST_EVENT_ID_BY_STEP_NAME.get(step_name)
    if event_id is None:
        return
    try:
        event: ScheduledTaskEvent = ScheduledTaskEvent.objects.get(id=event_id)
    except ScheduledTaskEvent.DoesNotExist:
        logger.warning(
            "Skipping day-ingest scheduled-task run: event id=%s is not seeded.",
            event_id,
        )
        return
    now: datetime = timezone.now()
    ScheduledTaskRun.objects.create(
        event=event,
        celery_task_id=None,
        as_of_date=as_of_date,
        started_at=now,
        finished_at=now,
        outcome=outcome,
        details=details,
    )
    _queue_all_dependent_tasks(
        run_date=_get_run_date_from_started_at(started_at=now),
        finished_event_id=event_id,
    )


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


def _start_scheduled_task_run(
    *,
    celery_task_id: str | None,
    event: ScheduledTaskEvent,
    as_of_date: date,
) -> ScheduledTaskRun:
    """Create an in-progress scheduled task run for a scheduled-task event."""
    now: datetime = timezone.now()
    return ScheduledTaskRun.objects.create(
        event=event,
        celery_task_id=celery_task_id,
        as_of_date=as_of_date,
        started_at=now,
    )


def _finish_scheduled_task_run(
    *,
    run: ScheduledTaskRun,
    outcome: OperationOutcomeChoices,
    details: dict[str, object] | None,
    as_of_date: date | None = None,
) -> ScheduledTaskRun:
    """Mark a scheduled run finished with outcome and details; queue dependents."""
    run.outcome = outcome
    run.details = details
    run.finished_at = timezone.now()
    if as_of_date is not None:
        run.as_of_date = as_of_date
    run.save(
        update_fields=[
            "outcome",
            "details",
            "finished_at",
            "as_of_date",
            "last_modified",
        ]
    )
    finished_event: ScheduledTaskEvent | None = run.event
    if finished_event is not None:
        _queue_all_dependent_tasks(
            run_date=_get_run_date_from_started_at(started_at=run.started_at),
            finished_event_id=finished_event.pk,
        )
    return run


def get_as_of_date_from_task_result(
    *,
    result: object,
    fallback: date,
) -> date:
    """Prefer a 'date' field on the task return; otherwise use 'fallback'."""
    try:
        payload: dict[str, object] = _get_string_key_payload(value=result)
    except ValidationError:
        return fallback
    for key in ("date", "as_of", "reporting_date"):
        raw_date: object = payload.get(key)
        if isinstance(raw_date, str):
            try:
                return date.fromisoformat(raw_date)
            except ValueError:
                continue
    return fallback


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
    # Lagged ingest stores the payload as-of (task arg). The dependent gate
    # keys on Paris run_date from started_at, not this as_of.
    as_of_date: date
    if event.as_of_lag is not None:
        as_of_date = get_as_of_date_from_task_result(
            result=result,
            fallback=as_of_fallback,
        )
    else:
        as_of_date = as_of_fallback
    _finish_scheduled_task_run(
        run=run,
        outcome=outcome,
        details=details,
        as_of_date=as_of_date,
    )
    return result


def run_scheduled_task_with_logging(
    *,
    celery_task_id: str | None,
    func: Callable[..., _R],
    args: tuple[object, ...],
    kwargs: dict[str, object],
) -> _R:
    """Run a scheduled task body and save the ScheduledTaskRun outcome to the database."""
    raw_event_id: object = kwargs.pop(_EVENT_ID_KWARG, None)
    if not isinstance(raw_event_id, int):
        # Beat / barrier always pass event_id; bare calls skip run logging.
        return func(*args, **kwargs)
    event: ScheduledTaskEvent = ScheduledTaskEvent.objects.get(id=raw_event_id)
    as_of_fallback: date = _get_scheduled_task_as_of_fallback(
        event=event,
        kwargs=kwargs,
    )
    run: ScheduledTaskRun = _start_scheduled_task_run(
        celery_task_id=celery_task_id,
        event=event,
        as_of_date=as_of_fallback,
    )
    try:
        # This call is the scheduled task body.
        result: _R = func(*args, **kwargs)
    except Exception as exc:
        _finish_scheduled_task_run(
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
