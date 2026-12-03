"""Build Management Tasks panel groups from scheduled-task events and runs."""

from datetime import UTC, date, datetime, timedelta
from typing import NamedTuple, NotRequired, Required, TypedDict
from zoneinfo import ZoneInfo

from django.conf import settings
from pydantic import TypeAdapter, ValidationError

from management.models.celery_tasks import (
    ScheduledTaskEvent,
    ScheduledTaskRun,
    ScheduledTaskScheduleGroupChoices,
)
from management.services.celery_tasks.scheduled_tasks import (
    ScheduledTaskScheduleParts,
)

# Celery crontab day_of_week: Sunday = 0 … Saturday = 6.
_WEEKDAY_LABEL_BY_CELERY_DAY: dict[int, str] = {
    0: "Sunday",
    1: "Monday",
    2: "Tuesday",
    3: "Wednesday",
    4: "Thursday",
    5: "Friday",
    6: "Saturday",
}

_SCHEDULE_PARTS_ADAPTER: TypeAdapter[ScheduledTaskScheduleParts] = TypeAdapter[
    ScheduledTaskScheduleParts
](type=ScheduledTaskScheduleParts)


class ScheduledTaskScheduleLabel(NamedTuple):
    """Cadence line plus clock for the Tasks panel Schedule Time column."""

    cadence: str | None
    clock_time: str | None


def _format_schedule_clock_time(
    *,
    schedule: ScheduledTaskScheduleParts,
) -> str | None:
    """Return 'HH:MM' when hour and minute are numeric crontab parts."""
    hour_text: str | None = schedule.get("hour")
    minute_text: str | None = schedule.get("minute")
    if hour_text is None or minute_text is None:
        return None
    if not hour_text.isdigit() or not minute_text.isdigit():
        return None
    return f"{int(hour_text):02d}:{int(minute_text):02d}"


def _format_day_of_month_ordinal(*, day: int) -> str:
    """Return an English ordinal for a calendar day number (e.g. 1 → '1st')."""
    if 11 <= (day % 100) <= 13:
        return f"{day}th"
    suffix_by_ones: dict[int, str] = {1: "st", 2: "nd", 3: "rd"}
    return f"{day}{suffix_by_ones.get(day % 10, 'th')}"


def get_scheduled_task_schedule_label(
    *,
    schedule: ScheduledTaskScheduleParts | None,
) -> ScheduledTaskScheduleLabel:
    """Return cadence + 'HH:MM' for a scheduled-task schedule, or empty when unbound."""
    if schedule is None:
        return ScheduledTaskScheduleLabel(cadence=None, clock_time=None)
    clock_time: str | None = _format_schedule_clock_time(schedule=schedule)
    day_of_week_text: str | None = schedule.get("day_of_week")
    if day_of_week_text is not None:
        weekday_label: str | None = _WEEKDAY_LABEL_BY_CELERY_DAY.get(
            int(day_of_week_text)
        )
        if weekday_label is None:
            raise ValueError(
                f"Unsupported Celery day_of_week {day_of_week_text!r} "
                "(expected 0–6, Sunday=0)."
            )
        return ScheduledTaskScheduleLabel(
            cadence=f"Every {weekday_label}",
            clock_time=clock_time,
        )
    day_of_month_text: str | None = schedule.get("day_of_month")
    if day_of_month_text is not None:
        day_of_month: int = int(day_of_month_text)
        return ScheduledTaskScheduleLabel(
            cadence=(
                f"Every Month ({_format_day_of_month_ordinal(day=day_of_month)} day)"
            ),
            clock_time=clock_time,
        )
    return ScheduledTaskScheduleLabel(cadence="Everyday", clock_time=clock_time)


def does_scheduled_task_schedule_match_run_date(
    *,
    schedule: ScheduledTaskScheduleParts | None,
    run_date: date,
) -> bool:
    """True when a cron slot would fire on 'run_date' (Paris calendar day)."""
    if schedule is None:
        return False
    day_of_week_text: str | None = schedule.get("day_of_week")
    if day_of_week_text is not None:
        # Celery Sunday=0 … Saturday=6; Python weekday Monday=0 … Sunday=6.
        run_celery_day_of_week: int = (run_date.weekday() + 1) % 7
        return run_celery_day_of_week == int(day_of_week_text)
    day_of_month_text: str | None = schedule.get("day_of_month")
    if day_of_month_text is not None:
        return run_date.day == int(day_of_month_text)
    return True


class ScheduledTaskCallKwargs(TypedDict):
    """Celery kwargs Beat / the barrier pass (or would pass) for one slot."""

    event_id: Required[int]
    as_of_lag: NotRequired[int]
    reporting_date: NotRequired[str]


class ScheduledTaskRunRow(TypedDict):
    """One scheduled-task slot on the Management Tasks table."""

    event_id: int
    task_name: str
    display_name: str
    description: str
    tag: str
    task_type: str
    depends_on: list[int]
    schedule_cadence: str | None
    scheduled_for: str | None
    started_at: str | None
    ran_at: str | None
    run_time_seconds: float | None
    outcome: str | None
    call_kwargs: ScheduledTaskCallKwargs
    # Usage of dict: free-form task return / error payload kept for operators.
    result: dict[str, object] | None


class ScheduledTaskRunGroup(TypedDict):
    """Grouped runs for one schedule bucket."""

    schedule_group: str
    schedule_group_label: str
    is_expected_run_day: bool
    rows: list[ScheduledTaskRunRow]


class _UtcDayBounds(NamedTuple):
    """Inclusive start / exclusive end UTC instants for one Paris calendar day."""

    start: datetime
    end: datetime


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


def _list_finished_scheduled_task_runs_for_run_date(
    *,
    run_date: date,
) -> list[ScheduledTaskRun]:
    """Return finished scheduled-task runs on 'run_date', newest first."""
    day_bounds: _UtcDayBounds = _get_utc_bounds_for_display_calendar_day(
        calendar_day=run_date,
    )
    return list(
        ScheduledTaskRun.objects.filter(
            started_at__gte=day_bounds.start,
            started_at__lt=day_bounds.end,
        )
        .select_related("event")
        .order_by("-finished_at", "-id")
    )


def _get_schedule_parts_from_event(
    *,
    event: ScheduledTaskEvent,
) -> ScheduledTaskScheduleParts | None:
    """Validate and return crontab parts stored on the event, or None when unbound."""
    if event.schedule is None:
        return None
    try:
        # validate_python's first argument is positional-only.
        return _SCHEDULE_PARTS_ADAPTER.validate_python(event.schedule)
    except ValidationError as exc:
        raise ValueError(
            f"ScheduledTaskEvent id={event.id} has an invalid schedule payload."
        ) from exc


def _get_schedule_cadence_for_event(
    *,
    event: ScheduledTaskEvent,
    schedule_label: ScheduledTaskScheduleLabel,
    depends_on: list[int],
) -> str | None:
    """Return cron cadence, or Everyday for daily depend-triggered slots."""
    if schedule_label.cadence is not None:
        return schedule_label.cadence
    if (
        depends_on
        and event.schedule_group
        == ScheduledTaskScheduleGroupChoices.DAILY_INGESTION.value
    ):
        return "Everyday"
    return None


def _get_call_kwargs_for_scheduled_task_event(
    *,
    event: ScheduledTaskEvent,
    run: ScheduledTaskRun | None,
) -> ScheduledTaskCallKwargs:
    """Return the Celery kwargs used (or defined) for this scheduled-task slot."""
    call_kwargs: ScheduledTaskCallKwargs = ScheduledTaskCallKwargs(event_id=event.id)
    if event.as_of_lag is not None:
        call_kwargs["as_of_lag"] = event.as_of_lag
    if list(event.depends_on or []) and run is not None:
        call_kwargs["reporting_date"] = run.as_of_date.isoformat()
    return call_kwargs


def _format_optional_datetime(*, value: datetime | None) -> str | None:
    """Return an ISO timestamp, or None when the clock is missing."""
    if value is None:
        return None
    return value.isoformat()


def _get_run_time_seconds(*, run: ScheduledTaskRun) -> float | None:
    """Return finished_at − started_at in seconds, or None if either clock is missing."""
    if run.started_at is None or run.finished_at is None:
        return None
    return (run.finished_at - run.started_at).total_seconds()


def _get_scheduled_task_run_row(
    *,
    event: ScheduledTaskEvent,
    run: ScheduledTaskRun | None,
) -> ScheduledTaskRunRow:
    """Build one Tasks-panel entry from a scheduled-task event and optional run."""
    schedule_parts: ScheduledTaskScheduleParts | None = _get_schedule_parts_from_event(
        event=event
    )
    schedule_label: ScheduledTaskScheduleLabel = get_scheduled_task_schedule_label(
        schedule=schedule_parts
    )
    depends_on: list[int] = [int(raw_id) for raw_id in list(event.depends_on or [])]
    schedule_cadence: str | None = _get_schedule_cadence_for_event(
        event=event,
        schedule_label=schedule_label,
        depends_on=depends_on,
    )
    call_kwargs: ScheduledTaskCallKwargs = _get_call_kwargs_for_scheduled_task_event(
        event=event,
        run=run,
    )
    if run is None:
        return ScheduledTaskRunRow(
            event_id=event.id,
            task_name=event.task_name,
            display_name=event.display_name,
            description=event.description,
            tag=event.tag,
            task_type=event.task_type,
            depends_on=depends_on,
            schedule_cadence=schedule_cadence,
            scheduled_for=schedule_label.clock_time,
            started_at=None,
            ran_at=None,
            run_time_seconds=None,
            outcome=None,
            call_kwargs=call_kwargs,
            result=None,
        )
    return ScheduledTaskRunRow(
        event_id=event.id,
        task_name=event.task_name,
        display_name=event.display_name,
        description=event.description,
        tag=event.tag,
        task_type=event.task_type,
        depends_on=depends_on,
        schedule_cadence=schedule_cadence,
        scheduled_for=schedule_label.clock_time,
        started_at=_format_optional_datetime(value=run.started_at),
        ran_at=_format_optional_datetime(value=run.finished_at),
        run_time_seconds=_get_run_time_seconds(run=run),
        outcome=run.outcome,
        call_kwargs=call_kwargs,
        result=run.details,
    )


def _is_expected_run_day_for_schedule_group(
    *,
    schedule_group: ScheduledTaskScheduleGroupChoices,
    events: list[ScheduledTaskEvent],
    run_date: date,
) -> bool:
    """True when this group is expected to fire on 'run_date'."""
    if schedule_group == ScheduledTaskScheduleGroupChoices.DAILY_INGESTION:
        return True
    cron_schedules: list[ScheduledTaskScheduleParts] = []
    for event in events:
        schedule_parts: ScheduledTaskScheduleParts | None = (
            _get_schedule_parts_from_event(event=event)
        )
        if schedule_parts is not None:
            cron_schedules.append(schedule_parts)
    if not cron_schedules:
        return True
    return any(
        does_scheduled_task_schedule_match_run_date(
            schedule=schedule_parts,
            run_date=run_date,
        )
        for schedule_parts in cron_schedules
    )


def _get_scheduled_task_run_group(
    *,
    group: ScheduledTaskScheduleGroupChoices,
    group_events: list[ScheduledTaskEvent],
    # Usage of dict: latest finished run keyed by scheduled-task event id.
    latest_run_by_event_id: dict[int, ScheduledTaskRun],
    run_date: date,
) -> ScheduledTaskRunGroup:
    """Build one Tasks-panel group for a schedule bucket."""
    rows: list[ScheduledTaskRunRow] = [
        _get_scheduled_task_run_row(
            event=event,
            run=latest_run_by_event_id.get(event.id),
        )
        for event in group_events
    ]
    return ScheduledTaskRunGroup(
        schedule_group=group.value,
        schedule_group_label=str(group.label),
        is_expected_run_day=_is_expected_run_day_for_schedule_group(
            schedule_group=group,
            events=group_events,
            run_date=run_date,
        ),
        rows=rows,
    )


def list_scheduled_task_run_groups_for_run_date(
    *,
    run_date: date,
) -> list[ScheduledTaskRunGroup]:
    """Build Tasks-panel groups from scheduled-task events; status from that run day."""
    events: list[ScheduledTaskEvent] = list(
        ScheduledTaskEvent.objects.order_by("schedule_group", "id")
    )
    # Usage of dict: latest finished run keyed by scheduled-task event id.
    latest_run_by_event_id: dict[int, ScheduledTaskRun] = {}
    for run in _list_finished_scheduled_task_runs_for_run_date(run_date=run_date):
        run_event: ScheduledTaskEvent | None = run.event
        if run_event is None:
            continue
        if run_event.pk not in latest_run_by_event_id:
            latest_run_by_event_id[run_event.pk] = run
    groups_order: list[ScheduledTaskScheduleGroupChoices] = [
        ScheduledTaskScheduleGroupChoices.DAILY_INGESTION,
        ScheduledTaskScheduleGroupChoices.WEEKLY_UPDATE,
        ScheduledTaskScheduleGroupChoices.MONTHLY_CLEANUP_AND_UPDATE,
    ]
    # Usage of dict: scheduled-task events keyed by schedule_group value.
    events_by_group: dict[str, list[ScheduledTaskEvent]] = {
        group.value: [] for group in groups_order
    }
    for event in events:
        events_by_group.setdefault(event.schedule_group, []).append(event)
    return [
        _get_scheduled_task_run_group(
            group=group,
            group_events=events_by_group.get(group.value, []),
            latest_run_by_event_id=latest_run_by_event_id,
            run_date=run_date,
        )
        for group in groups_order
    ]
