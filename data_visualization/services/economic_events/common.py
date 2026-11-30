"""Shared upcoming-event types and helpers for the Economic Events page."""

from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from typing import NotRequired, TypedDict

from core.services.calendar import convert_to_display_timezone
from data_visualization.services.config import (
    ECONOMIC_EVENTS_CACHED_WEEKS,
    ECONOMIC_EVENTS_LOCATIONS,
)

# Codes / label ranks for the Economic Events country allowlist (US → FR → JP → EU).
ECONOMIC_EVENTS_LOCATION_CODES: frozenset[str] = frozenset(
    location.value for location in ECONOMIC_EVENTS_LOCATIONS
)
_ECONOMIC_EVENTS_LOCATION_ORDER_BY_LABEL: dict[str, int] = {
    str(location.label): index
    for index, location in enumerate(ECONOMIC_EVENTS_LOCATIONS)
}
_UNKNOWN_LOCATION_ORDER: int = len(_ECONOMIC_EVENTS_LOCATION_ORDER_BY_LABEL)


class UpcomingEventType(StrEnum):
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


def get_lookback_start_in_utc(start_date: date) -> datetime:
    """UTC lower bound one calendar day before 'start_date' (display-TZ buffer)."""
    return datetime.combine(
        date=start_date - timedelta(days=1),
        time=datetime.min.time(),
    ).replace(tzinfo=UTC)


def get_window_end_for_upcoming_events(start_date: date) -> date:
    """Return the inclusive Friday of the last cached week from 'start_date'.

    'start_date' must be the Monday of the first week in the cached window.
    """
    last_week_start: date = start_date + timedelta(
        weeks=ECONOMIC_EVENTS_CACHED_WEEKS - 1
    )
    return last_week_start + timedelta(days=4)


def append_upcoming_event(
    # Usage of dict: keys are ISO date strings; values are lists of UpcomingEvent.
    events_by_date: dict[str, list[UpcomingEvent]],
    event: UpcomingEvent,
) -> None:
    """Append 'event' under its display calendar date key."""
    # Usage of dict: keys are runtime YYYY-MM-DD display dates; values are events.
    date_key: str = convert_to_display_timezone(
        value=event["publication_date"]
    ).strftime(format="%Y-%m-%d")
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
