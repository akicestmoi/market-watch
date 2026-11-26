"""Shared upcoming-event types and helpers for the Economic Events page."""

from datetime import date, datetime, timedelta, timezone
from enum import Enum
from typing import NotRequired, TypedDict

from core.services.calendar import convert_to_display_timezone
from data_visualization.services.config import (
    ECONOMIC_EVENTS_LOCATIONS,
    MAX_UPCOMING_EVENT_WEEKS,
)

# Codes / label ranks for the Economic Events country allowlist (US → FR → JP → EU).
ECONOMIC_EVENTS_LOCATION_CODES: frozenset[str] = frozenset(
    location.value for location in ECONOMIC_EVENTS_LOCATIONS
)
_ECONOMIC_EVENTS_LOCATION_ORDER_BY_LABEL: dict[str, int] = {
    str(location.label): index
    for index, location in enumerate(ECONOMIC_EVENTS_LOCATIONS)
}
_UNKNOWN_LOCATION_ORDER = len(_ECONOMIC_EVENTS_LOCATION_ORDER_BY_LABEL)


class UpcomingEventType(str, Enum):
    """Which filter group an Economic Events row belongs to."""

    ECONOMIC = "economic"
    EARNINGS = "earnings"
    AUCTION = "auction"
    HOLIDAY = "holiday"


class UpcomingEvent(TypedDict):
    """Single upcoming calendar event for the Economic Events page."""

    name: str
    location: str  # Display label (Choices.label), not the stored code
    publication_date: datetime
    time_str: str
    is_holiday: bool
    event_type: UpcomingEventType
    # Covered observation period label; empty when unknown or not applicable.
    period: str


class UpcomingEventGroup(TypedDict):
    """Upcoming events for a single calendar day."""

    date: str
    date_display: str
    events: list[UpcomingEvent]
    is_today: NotRequired[bool]  # Europe/Paris calendar day; set on week day slots


def format_day_label(day: date) -> str:
    """Full weekday label, e.g. 'Monday 26 October 2026'."""
    return f"{day.strftime('%A')} {day.day} {day.strftime('%B %Y')}"


def get_lookback_start_in_utc(start_date: date) -> datetime:
    """UTC lower bound one calendar day before 'start_date' (display-TZ buffer)."""
    return datetime.combine(
        start_date - timedelta(days=1), datetime.min.time()
    ).replace(tzinfo=timezone.utc)


def get_window_end_for_upcoming_events(start_date: date) -> date:
    """Inclusive Friday of the last week shown from 'start_date' (a Monday)."""
    last_week_start = start_date + timedelta(weeks=MAX_UPCOMING_EVENT_WEEKS - 1)
    return last_week_start + timedelta(days=4)


def append_upcoming_event(
    events_by_date: dict[str, list[UpcomingEvent]],
    event: UpcomingEvent,
) -> None:
    """Append 'event' under its display calendar date key."""
    # Usage of dict: keys are runtime YYYY-MM-DD display dates; values are events.
    date_key = convert_to_display_timezone(event["publication_date"]).strftime(
        "%Y-%m-%d"
    )
    if date_key not in events_by_date:
        events_by_date[date_key] = []
    events_by_date[date_key].append(event)


def sort_day_events(events: list[UpcomingEvent]) -> list[UpcomingEvent]:
    """Sort one day's events: holidays first, then clock time, then country."""
    return sorted(
        events,
        key=lambda event: (
            not event["is_holiday"],
            "" if event["is_holiday"] else event["time_str"],
            _ECONOMIC_EVENTS_LOCATION_ORDER_BY_LABEL.get(
                event["location"], _UNKNOWN_LOCATION_ORDER
            ),
            event["name"],
        ),
    )


def get_week_start_date(day: date) -> date:
    """Return Monday of the ISO week containing day."""
    return day - timedelta(days=day.weekday())


def get_focus_week_start(today: date) -> date:
    """Monday of the first week shown in the pager.

    Mon–Fri: current ISO week. Sat–Sun (after Friday): next Monday's week.
    """
    if today.weekday() >= 5:  # Saturday or Sunday
        return today + timedelta(days=(7 - today.weekday()))
    return get_week_start_date(today)
