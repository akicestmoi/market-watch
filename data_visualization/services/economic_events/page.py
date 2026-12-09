"""Assemble the Economic Events recap into focus and upcoming week groups."""

from datetime import date, timedelta
from typing import TypedDict

from pydantic import TypeAdapter

from core.services.calendar import get_local_today
from data_visualization.services.cache import (
    VisualizationPageCacheName,
    get_cached_visualization_page,
    set_cached_visualization_page,
)
from data_visualization.services.config import (
    ECONOMIC_EVENTS_FORWARD_WEEKS,
    ECONOMIC_EVENTS_PAST_WEEKS,
)
from data_visualization.services.economic_events.bond_auctions import (
    get_upcoming_bond_auction_events,
)
from data_visualization.services.economic_events.central_banks import (
    get_upcoming_central_bank_events,
)
from data_visualization.services.economic_events.common import (
    UpcomingEvent,
    UpcomingEventGroup,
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


class UpcomingWeekGroup(TypedDict):
    """Upcoming events for one ISO week (Mon–Fri day slots).

    The UI pages these two-by-two; only one pair is visible at a time.
    """

    week_start: str
    week_label: str
    is_current_week: bool
    days: list[UpcomingEventGroup]


_UPCOMING_WEEK_GROUPS_ADAPTER: TypeAdapter[list[UpcomingWeekGroup]] = TypeAdapter[
    list[UpcomingWeekGroup]
](type=list[UpcomingWeekGroup])


def _merge_events_by_date(
    # Usage of dict: keys are ISO date strings; values are lists of UpcomingEvent.
    events_by_date: dict[str, list[UpcomingEvent]],
    # Usage of dict: keys are ISO date strings; values are merged UpcomingEvent lists.
    events_to_merge: dict[str, list[UpcomingEvent]],
) -> None:
    """Merge day-keyed event maps by extending lists when dates already exist."""
    # Usage of dict: keys are runtime YYYY-MM-DD display dates; values are events.
    for date_key, day_events in events_to_merge.items():
        if date_key in events_by_date:
            events_by_date[date_key].extend(day_events)
        else:
            events_by_date[date_key] = day_events


def _format_day_label(day: date) -> str:
    """Return the full weekday label, e.g. 'Monday 26 October 2026'."""
    return f"{day.strftime(format='%A')} {day.day} {day.strftime(format='%B %Y')}"


def _get_week_start_date(day: date) -> date:
    """Return the Monday of the ISO week that contains 'day'."""
    return day - timedelta(days=day.weekday())


def _get_focus_week_start(today: date) -> date:
    """Return the Monday of the calendar focus week for the events pager.

    Mon–Fri uses the current ISO week. Sat–Sun (after Friday) uses next Monday.
    """
    if today.weekday() >= 5:  # Saturday or Sunday
        return today + timedelta(days=(7 - today.weekday()))
    return _get_week_start_date(day=today)


def _get_cached_window_week_start(focus_week_start: date) -> date:
    """Return the Monday of the first cached week (two weeks before focus)."""
    return focus_week_start - timedelta(weeks=ECONOMIC_EVENTS_PAST_WEEKS)


def _get_cached_window_last_week_start(focus_week_start: date) -> date:
    """Return the Monday of the last cached week (focus plus seven more weeks)."""
    return focus_week_start + timedelta(weeks=ECONOMIC_EVENTS_FORWARD_WEEKS - 1)


def _get_upcoming_events(
    *, start_date: date, end_date: date
) -> list[UpcomingEventGroup]:
    """Build day-level events for the inclusive cached window."""
    # Usage of dict: keys are runtime YYYY-MM-DD display dates; values are events.
    events_by_date: dict[str, list[UpcomingEvent]] = {}

    _merge_events_by_date(
        events_by_date=events_by_date,
        events_to_merge=get_upcoming_events_from_publication_schedules(
            start_date=start_date, end_date=end_date
        ),
    )
    _merge_events_by_date(
        events_by_date=events_by_date,
        events_to_merge=get_upcoming_central_bank_events(
            start_date=start_date, end_date=end_date
        ),
    )
    _merge_events_by_date(
        events_by_date=events_by_date,
        events_to_merge=get_upcoming_earnings_events(
            start_date=start_date, end_date=end_date
        ),
    )
    _merge_events_by_date(
        events_by_date=events_by_date,
        events_to_merge=get_upcoming_bond_auction_events(
            start_date=start_date, end_date=end_date
        ),
    )
    _merge_events_by_date(
        events_by_date=events_by_date,
        events_to_merge=get_upcoming_holidays_events(
            start_date=start_date, end_date=end_date
        ),
    )
    upcoming_events: list[UpcomingEventGroup] = []
    for date_key in sorted(events_by_date.keys()):
        day: date = date.fromisoformat(date_key)
        upcoming_events.append(
            UpcomingEventGroup(
                date=date_key,
                date_display=_format_day_label(day=day),
                events=sort_day_events(events=events_by_date[date_key]),
            )
        )

    return upcoming_events


def _format_week_label(week_start: date) -> str:
    """Return the Mon–Fri date range label without a 'Week of' prefix."""
    week_friday: date = week_start + timedelta(days=4)
    return (
        f"{week_start.strftime(format='%d %b %Y')} – "
        f"{week_friday.strftime(format='%d %b %Y')}"
    )


def _list_week_day_slots(
    week_start: date,
    # Usage of dict: keys are ISO date strings; values are UpcomingEventGroup payloads.
    days_by_date: dict[str, UpcomingEventGroup],
    today: date,
) -> list[UpcomingEventGroup]:
    """Return Mon–Fri day slots for a week, including empty days."""
    # Usage of dict: keys are runtime YYYY-MM-DD display dates with events.
    week_day_slots: list[UpcomingEventGroup] = []
    for day_offset in range(5):
        day: date = week_start + timedelta(days=day_offset)
        day_key: str = day.isoformat()
        existing: UpcomingEventGroup | None = days_by_date.get(day_key)
        week_day_slots.append(
            UpcomingEventGroup(
                date=day_key,
                date_display=_format_day_label(day=day),
                events=existing["events"] if existing is not None else [],
                is_today=day == today,
            )
        )
    return week_day_slots


def _list_cached_event_week_groups(
    *,
    window_week_start: date,
    last_week_start: date,
    # Usage of dict: keys are ISO date strings; values are UpcomingEventGroup payloads.
    days_by_date: dict[str, UpcomingEventGroup],
    today: date,
    focus_week_start: date,
) -> list[UpcomingWeekGroup]:
    """Build every Mon–Fri week slot in the cached window (no sparse truncation)."""
    upcoming_week_groups: list[UpcomingWeekGroup] = []
    week_start: date = window_week_start
    while week_start <= last_week_start:
        upcoming_week_groups.append(
            UpcomingWeekGroup(
                week_start=week_start.isoformat(),
                week_label=_format_week_label(week_start=week_start),
                is_current_week=week_start == focus_week_start,
                days=_list_week_day_slots(
                    week_start=week_start, days_by_date=days_by_date, today=today
                ),
            )
        )
        week_start += timedelta(days=7)
    return upcoming_week_groups


def _build_upcoming_week_groups(
    *,
    today: date,
    upcoming_events: list[UpcomingEventGroup],
) -> list[UpcomingWeekGroup]:
    """Group day-level events into the fixed cached week window for one calendar day."""
    focus_week_start: date = _get_focus_week_start(today=today)
    window_week_start: date = _get_cached_window_week_start(
        focus_week_start=focus_week_start
    )
    last_week_start: date = _get_cached_window_last_week_start(
        focus_week_start=focus_week_start
    )
    # Usage of dict: keys are runtime YYYY-MM-DD display dates with events.
    days_by_date: dict[str, UpcomingEventGroup] = {
        day_group["date"]: day_group for day_group in upcoming_events
    }
    return _list_cached_event_week_groups(
        window_week_start=window_week_start,
        last_week_start=last_week_start,
        days_by_date=days_by_date,
        today=today,
        focus_week_start=focus_week_start,
    )


def get_economic_events_page_payload(
    upcoming_events: list[UpcomingEventGroup] | None = None,
    today: date | None = None,
) -> list[UpcomingWeekGroup]:
    """Group day-level events into a fixed cached week window for 2-week paging.

    Caches the two ISO weeks before the calendar focus week and the next eight
    weeks starting at the focus week (ten weeks total). The UI pages them two
    at a time with arrows. Every week includes Mon–Fri day slots.

    When 'upcoming_events' is omitted (the HTML page path), the week grid is
    Redis-cached by Paris calendar day. Injected event lists skip Redis.
    """
    if today is None:
        today = get_local_today()
    if upcoming_events is not None:
        return _build_upcoming_week_groups(
            today=today,
            upcoming_events=upcoming_events,
        )

    fingerprint: str = today.isoformat()
    cached_week_groups: list[UpcomingWeekGroup] | None = get_cached_visualization_page(
        cache_name=VisualizationPageCacheName.ECONOMIC_EVENTS_PAGE,
        fingerprint=fingerprint,
        adapter=_UPCOMING_WEEK_GROUPS_ADAPTER,
    )
    if cached_week_groups is not None:
        return cached_week_groups

    focus_week_start: date = _get_focus_week_start(today=today)
    window_week_start: date = _get_cached_window_week_start(
        focus_week_start=focus_week_start
    )
    window_end_date: date = get_window_end_for_upcoming_events(
        start_date=window_week_start
    )
    fetched_upcoming_events: list[UpcomingEventGroup] = _get_upcoming_events(
        start_date=window_week_start,
        end_date=window_end_date,
    )
    week_groups: list[UpcomingWeekGroup] = _build_upcoming_week_groups(
        today=today,
        upcoming_events=fetched_upcoming_events,
    )
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.ECONOMIC_EVENTS_PAGE,
        fingerprint=fingerprint,
        payload=week_groups,
    )
    return week_groups
