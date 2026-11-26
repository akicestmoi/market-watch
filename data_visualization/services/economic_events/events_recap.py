"""Assemble the Economic Events recap into focus and upcoming week groups."""

from datetime import date, timedelta
from typing import TypedDict

from core.services.calendar import get_local_today
from data_visualization.services.config import MAX_UPCOMING_EVENT_WEEKS
from data_visualization.services.economic_events.bond_auctions import (
    get_upcoming_bond_auction_events,
)
from data_visualization.services.economic_events.central_banks import (
    get_upcoming_central_bank_events,
)
from data_visualization.services.economic_events.common import (
    UpcomingEvent,
    UpcomingEventGroup,
    format_day_label,
    get_focus_week_start,
    get_week_start_date,
    get_window_end_for_upcoming_events,
    sort_day_events,
)
from data_visualization.services.economic_events.earnings import (
    get_upcoming_earnings_events,
)
from data_visualization.services.economic_events.holidays import (
    get_upcoming_holidays_events,
)
from data_visualization.services.economic_events.publications import (
    get_upcoming_events_from_publication_schedules,
)


def _merge_events_by_date(
    events_by_date: dict[str, list[UpcomingEvent]],
    events_to_merge: dict[str, list[UpcomingEvent]],
) -> dict[str, list[UpcomingEvent]]:
    """Merge day-keyed event maps by extending lists when dates already exist."""
    # Usage of dict: keys are runtime YYYY-MM-DD display dates; values are events.
    for date_key, day_events in events_to_merge.items():
        if date_key in events_by_date:
            events_by_date[date_key].extend(day_events)
        else:
            events_by_date[date_key] = day_events
    return events_by_date


def _get_upcoming_events() -> list[UpcomingEventGroup]:
    """Build day-level events from the focus-week Monday through later dates.

    Past Mon–Fri slots in the current week keep already-released schedules
    ('previous_publication_date' / still-current past days), not only today+.
    The window stops after eight ISO weeks (inclusive Friday).
    """
    # Usage of dict: keys are runtime YYYY-MM-DD display dates; values are events.
    events_by_date: dict[str, list[UpcomingEvent]] = {}
    today = get_local_today()
    start_date = get_focus_week_start(today)
    end_date = get_window_end_for_upcoming_events(start_date)

    _merge_events_by_date(
        events_by_date,
        get_upcoming_events_from_publication_schedules(start_date, end_date),
    )
    _merge_events_by_date(
        events_by_date, get_upcoming_central_bank_events(start_date, end_date)
    )
    _merge_events_by_date(
        events_by_date, get_upcoming_earnings_events(start_date, end_date)
    )
    _merge_events_by_date(
        events_by_date, get_upcoming_bond_auction_events(start_date, end_date)
    )
    _merge_events_by_date(
        events_by_date, get_upcoming_holidays_events(start_date, end_date)
    )
    upcoming_events: list[UpcomingEventGroup] = []
    for date_key in sorted(events_by_date.keys()):
        day = date.fromisoformat(date_key)
        upcoming_events.append(
            UpcomingEventGroup(
                date=date_key,
                date_display=format_day_label(day),
                events=sort_day_events(events_by_date[date_key]),
            )
        )

    return upcoming_events


class UpcomingWeekGroup(TypedDict):
    """Upcoming events for one ISO week (Mon–Fri day slots).

    The UI pages these two-by-two; only one pair is visible at a time.
    """

    week_start: str
    week_label: str
    is_current_week: bool
    days: list[UpcomingEventGroup]


def _format_week_label(week_start: date) -> str:
    """Mon–Fri date range label without a 'Week of' prefix."""
    week_friday = week_start + timedelta(days=4)
    return f"{week_start.strftime('%d %b %Y')}" f" – {week_friday.strftime('%d %b %Y')}"


def _list_week_day_slots(
    week_start: date,
    days_by_date: dict[str, UpcomingEventGroup],
    today: date,
) -> list[UpcomingEventGroup]:
    """Always return Mon–Fri day slots for a week (empty days included)."""
    # Usage of dict: keys are runtime YYYY-MM-DD display dates with events.
    days: list[UpcomingEventGroup] = []
    for day_offset in range(5):
        day = week_start + timedelta(days=day_offset)
        day_key = day.isoformat()
        existing = days_by_date.get(day_key)
        days.append(
            UpcomingEventGroup(
                date=day_key,
                date_display=format_day_label(day),
                events=existing["events"] if existing is not None else [],
                is_today=day == today,
            )
        )
    return days


def group_upcoming_events_by_week(
    upcoming_events: list[UpcomingEventGroup] | None = None,
    today: date | None = None,
) -> list[UpcomingWeekGroup]:
    """Group day-level upcoming events into weeks for two-by-two paging.

    Starts at the focus week and continues through the last week that has
    events (at least focus + next), capped at eight weeks. Pads to an even
    week count so each page shows exactly two weeks when under the cap.
    Every week includes Mon–Fri day slots.
    """
    if upcoming_events is None:
        upcoming_events = _get_upcoming_events()
    if today is None:
        today = get_local_today()

    focus_week_start = get_focus_week_start(today)
    max_week_start = focus_week_start + timedelta(weeks=MAX_UPCOMING_EVENT_WEEKS - 1)
    last_week_start = focus_week_start + timedelta(days=7)
    days_by_date = {day_group["date"]: day_group for day_group in upcoming_events}
    for day_group in upcoming_events:
        day = date.fromisoformat(day_group["date"])
        week_start = get_week_start_date(day)
        if focus_week_start <= week_start <= max_week_start:
            last_week_start = max(last_week_start, week_start)
    last_week_start = min(last_week_start, max_week_start)

    result: list[UpcomingWeekGroup] = []
    week_start = focus_week_start
    while week_start <= last_week_start:
        result.append(
            UpcomingWeekGroup(
                week_start=week_start.isoformat(),
                week_label=_format_week_label(week_start),
                is_current_week=week_start == focus_week_start,
                days=_list_week_day_slots(week_start, days_by_date, today),
            )
        )
        week_start += timedelta(days=7)

    if len(result) % 2 == 1 and week_start <= max_week_start:
        pad_week_start = week_start
        result.append(
            UpcomingWeekGroup(
                week_start=pad_week_start.isoformat(),
                week_label=_format_week_label(pad_week_start),
                is_current_week=False,
                days=_list_week_day_slots(pad_week_start, days_by_date, today),
            )
        )

    return result
