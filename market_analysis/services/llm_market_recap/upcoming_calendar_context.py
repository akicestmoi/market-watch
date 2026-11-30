"""LLM market recap — upcoming calendar and session-positioning context."""

from datetime import date, timedelta
from typing import TypedDict

from core.services.calendar import convert_to_display_timezone
from data_visualization.services.economic_events.bond_auctions import (
    get_upcoming_bond_auction_events,
)
from data_visualization.services.economic_events.central_banks import (
    get_upcoming_central_bank_events,
)
from data_visualization.services.economic_events.common import (
    UpcomingEvent,
    UpcomingEventType,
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
from market_analysis.services.config import UPCOMING_EVENTS_LOOKAHEAD_DAYS
from market_overview.models.common import LocationChoices
from market_overview.services.config import HOLIDAY_COUNTRIES


class UpcomingEventContextEntry(TypedDict):
    """One forward calendar event for LLM prompts (ISO date, no datetime)."""

    date: str
    time_str: str
    name: str
    location: str
    event_type: str
    period: str
    is_holiday: bool


class HolidayClosureStretch(TypedDict):
    """A multi-day market closure driven by holidays (and adjacent weekends)."""

    location: str
    start_date: str
    end_date: str
    closed_calendar_days: int
    holiday_names: list[str]
    precedes_reporting_session: bool


class UpcomingCalendarContext(TypedDict):
    """Forward 7-day calendar plus weekend / holiday positioning notes."""

    as_of: str
    window_start: str
    window_end: str
    lookahead_days: int
    weekday: str
    is_friday: bool
    days_until_weekend: int
    events: list[UpcomingEventContextEntry]
    holiday_closure_stretches: list[HolidayClosureStretch]
    positioning_notes: list[str]


_WEEKDAY_NAMES: tuple[str, ...] = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)

# Holiday-name cues for well-known long-break seasons the skill should weigh.
_LONG_BREAK_HOLIDAY_NAME_CUES: tuple[str, ...] = (
    "thanksgiving",
    "christmas",
    "noël",
    "noel",
    "new year",
    "new year's",
    "nouvel an",
    "golden week",
    "みどりの日",
    "憲法記念日",
    "こどもの日",
    "昭和の日",
    "bastille",
    "assomption",
    "assumption",
    "labor day",
    "labour day",
    "memorial day",
)


def _merge_events_by_date(
    # Usage of dict: ISO date key → day events accumulated for the forward window.
    events_by_date: dict[str, list[UpcomingEvent]],
    # Usage of dict: ISO date key → events to merge into events_by_date.
    events_to_merge: dict[str, list[UpcomingEvent]],
) -> None:
    """Extend 'events_by_date' with events from 'events_to_merge'."""
    for date_key, day_events in events_to_merge.items():
        if date_key in events_by_date:
            events_by_date[date_key].extend(day_events)
        else:
            events_by_date[date_key] = day_events


def _list_upcoming_events_in_window(
    *,
    window_start: date,
    window_end: date,
) -> list[UpcomingEventContextEntry]:
    """Collect economic / CB / earnings / auction / holiday events in the window."""
    # Usage of dict: ISO date key → merged UpcomingEvent rows before LLM serialization.
    events_by_date: dict[str, list[UpcomingEvent]] = {}
    _merge_events_by_date(
        events_by_date=events_by_date,
        events_to_merge=get_upcoming_events_from_publication_schedules(
            start_date=window_start, end_date=window_end
        ),
    )
    _merge_events_by_date(
        events_by_date=events_by_date,
        events_to_merge=get_upcoming_central_bank_events(
            start_date=window_start, end_date=window_end
        ),
    )
    _merge_events_by_date(
        events_by_date=events_by_date,
        events_to_merge=get_upcoming_earnings_events(
            start_date=window_start, end_date=window_end
        ),
    )
    _merge_events_by_date(
        events_by_date=events_by_date,
        events_to_merge=get_upcoming_bond_auction_events(
            start_date=window_start, end_date=window_end
        ),
    )
    _merge_events_by_date(
        events_by_date=events_by_date,
        events_to_merge=get_upcoming_holidays_events(
            start_date=window_start, end_date=window_end
        ),
    )

    upcoming_events: list[UpcomingEventContextEntry] = []
    for date_key in sorted(events_by_date.keys()):
        for event in sort_day_events(events=events_by_date[date_key]):
            display_date: date = convert_to_display_timezone(
                value=event["publication_date"]
            ).date()
            upcoming_events.append(
                UpcomingEventContextEntry(
                    date=display_date.isoformat(),
                    time_str=event["time_str"],
                    name=event["name"],
                    location=event["location"],
                    event_type=str(event["event_type"]),
                    period=event["period"],
                    is_holiday=event["is_holiday"],
                )
            )
    return upcoming_events


def _holiday_dates_and_names_by_location(
    *,
    window_start: date,
    window_end: date,
) -> dict[str, dict[date, str]]:
    """Map location code → {holiday date → holiday name} inside the window."""
    # Usage of dict: location code → {holiday date → holiday name} in the scan window.
    holidays_by_location: dict[str, dict[date, str]] = {}
    holiday_events_by_date: dict[str, list[UpcomingEvent]] = (
        get_upcoming_holidays_events(start_date=window_start, end_date=window_end)
    )
    location_code_by_label: dict[str, str] = {
        str(location.label): location.value for location in LocationChoices
    }
    for day_events in holiday_events_by_date.values():
        for event in day_events:
            location_code: str | None = location_code_by_label.get(event["location"])
            if location_code is None:
                continue
            holiday_date: date = convert_to_display_timezone(
                value=event["publication_date"]
            ).date()
            holidays_by_location.setdefault(location_code, {})[holiday_date] = event[
                "name"
            ]
    return holidays_by_location


def _is_market_closed_day(day: date, holiday_dates: set[date]) -> bool:
    """Return whether 'day' is a weekend or listed holiday for one location."""
    return day.weekday() >= 5 or day in holiday_dates


def _holiday_name_suggests_long_break(holiday_name: str) -> bool:
    """Return whether a holiday name matches a known long-break season cue."""
    lowered: str = holiday_name.casefold()
    return any(cue in lowered for cue in _LONG_BREAK_HOLIDAY_NAME_CUES)


def _list_upcoming_holiday_market_closures(
    *,
    as_of: date,
    holidays_by_location: dict[str, dict[date, str]],
    closure_window_end: date,
) -> list[HolidayClosureStretch]:
    """List upcoming closed stretches that include at least one holiday.

    Bare weekends without a holiday are omitted.
    """
    stretches: list[HolidayClosureStretch] = []
    for location in HOLIDAY_COUNTRIES:
        holidays: dict[date, str] = holidays_by_location.get(location.value, {})
        if not holidays:
            continue
        holiday_dates: set[date] = set(holidays)
        cursor: date = as_of + timedelta(days=1)
        while cursor <= closure_window_end:
            if not _is_market_closed_day(day=cursor, holiday_dates=holiday_dates):
                cursor += timedelta(days=1)
                continue
            stretch_start: date = cursor
            holiday_names: list[str] = []
            while cursor <= closure_window_end and _is_market_closed_day(
                day=cursor, holiday_dates=holiday_dates
            ):
                if cursor in holidays:
                    holiday_names.append(holidays[cursor])
                cursor += timedelta(days=1)
            stretch_end: date = cursor - timedelta(days=1)
            if not holiday_names:
                continue
            closed_calendar_days: int = (stretch_end - stretch_start).days + 1
            # Bare Sat–Sun is normal; keep stretches that include a holiday and
            # either run longer than a weekend or hit a known long-break name.
            is_long_break: bool = closed_calendar_days >= 3 or any(
                _holiday_name_suggests_long_break(holiday_name=name)
                for name in holiday_names
            )
            if not is_long_break:
                continue
            precedes_reporting_session: bool = stretch_start == as_of + timedelta(
                days=1
            )
            stretches.append(
                HolidayClosureStretch(
                    location=str(location.label),
                    start_date=stretch_start.isoformat(),
                    end_date=stretch_end.isoformat(),
                    closed_calendar_days=closed_calendar_days,
                    holiday_names=holiday_names,
                    precedes_reporting_session=precedes_reporting_session,
                )
            )
    return stretches


def _build_positioning_notes(
    *,
    as_of: date,
    events: list[UpcomingEventContextEntry],
    holiday_closure_stretches: list[HolidayClosureStretch],
) -> list[str]:
    """Build short probabilistic calendar / positioning hints for the LLM."""
    notes: list[str] = []
    weekday: int = as_of.weekday()
    if weekday == 4:
        notes.append(
            "Reporting session is Friday; weekend positioning can dampen risk "
            "appetite into the close."
        )
    elif weekday == 3:
        notes.append(
            "Reporting session is Thursday; markets may start adjusting "
            "positions ahead of the weekend."
        )

    for stretch in holiday_closure_stretches:
        holiday_label: str = ", ".join(stretch["holiday_names"])
        timing: str = (
            "immediately ahead of the next session"
            if stretch["precedes_reporting_session"]
            else f"from {stretch['start_date']} through {stretch['end_date']}"
        )
        notes.append(
            f"{stretch['location']} markets close for {holiday_label} "
            f"({stretch['closed_calendar_days']} calendar days, {timing}); "
            "sessions before the break can see position adjustment / "
            "de-risking."
        )

    high_impact_names: list[str] = []
    for event in events:
        if event["event_type"] != UpcomingEventType.ECONOMIC.value:
            continue
        lowered_name: str = event["name"].casefold()
        if "rates decision" in lowered_name or "fomc" in lowered_name:
            high_impact_names.append(f"{event['date']} {event['name']}")
    if high_impact_names:
        notes.append(
            "Major policy decisions ahead ("
            + "; ".join(high_impact_names[:5])
            + "); markets often quiet or adjust positioning in the sessions before."
        )
    return notes


def build_upcoming_calendar_context(as_of: date) -> UpcomingCalendarContext:
    """Forward calendar (as_of+1 … as_of+N) with weekend / holiday positioning notes.

    Same-day releases already sit in economic / auction / earnings context; this
    block is for anticipation over the next 'UPCOMING_EVENTS_LOOKAHEAD_DAYS'.
    """
    window_start: date = as_of + timedelta(days=1)
    window_end: date = as_of + timedelta(days=UPCOMING_EVENTS_LOOKAHEAD_DAYS)
    # Look a bit past the event window so Fri+weekend+Mon holiday closures resolve.
    closure_window_end: date = as_of + timedelta(
        days=UPCOMING_EVENTS_LOOKAHEAD_DAYS + 3
    )
    events: list[UpcomingEventContextEntry] = _list_upcoming_events_in_window(
        window_start=window_start, window_end=window_end
    )
    # Usage of dict: location code → {holiday date → holiday name} for closures.
    holidays_by_location: dict[str, dict[date, str]] = (
        _holiday_dates_and_names_by_location(
            window_start=window_start, window_end=closure_window_end
        )
    )
    holiday_closure_stretches: list[HolidayClosureStretch] = (
        _list_upcoming_holiday_market_closures(
            as_of=as_of,
            holidays_by_location=holidays_by_location,
            closure_window_end=closure_window_end,
        )
    )
    weekday: int = as_of.weekday()
    days_until_weekend: int = max(0, 4 - weekday) if weekday <= 4 else 0
    return UpcomingCalendarContext(
        as_of=as_of.isoformat(),
        window_start=window_start.isoformat(),
        window_end=window_end.isoformat(),
        lookahead_days=UPCOMING_EVENTS_LOOKAHEAD_DAYS,
        weekday=_WEEKDAY_NAMES[weekday],
        is_friday=weekday == 4,
        days_until_weekend=days_until_weekend,
        events=events,
        holiday_closure_stretches=holiday_closure_stretches,
        positioning_notes=_build_positioning_notes(
            as_of=as_of,
            events=events,
            holiday_closure_stretches=holiday_closure_stretches,
        ),
    )
