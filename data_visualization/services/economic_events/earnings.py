"""Earnings announcement rows for the Economic Events calendar."""

from datetime import date, datetime, timezone

import market_overview.services.earnings as earnings
from core.services.calendar import convert_to_display_timezone
from data_visualization.services.economic_events.common import (
    UpcomingEvent,
    UpcomingEventType,
    append_upcoming_event,
    get_lookback_start_in_utc,
)
from market_overview.models.earnings import EarningsWatchlistModel


def _format_month_year_label(reporting_period_end: date) -> str:
    """Format a fiscal period end as month.year (for example '10.26')."""
    return f"{reporting_period_end.month}.{reporting_period_end.year % 100:02d}"


def _format_earnings_period_label(
    upcoming_reporting_period_end: date | None,
    last_reporting_period_end: date | None,
) -> str:
    """Format the covered earnings window as end month.year - start month.year.

    Upcoming is the end of the window; last reported is the start. When the last
    reported period is missing, the start is shown as '...'. Example:
    '12.26 - 10.26' or '10.26 - ...'.
    """
    if upcoming_reporting_period_end is None:
        return ""
    end_label = _format_month_year_label(upcoming_reporting_period_end)
    if last_reporting_period_end is None:
        return f"{end_label} - ..."
    start_label = _format_month_year_label(last_reporting_period_end)
    return f"{end_label} - {start_label}"


def _append_upcoming_event_for_earnings_watchlist(
    events_by_date: dict[str, list[UpcomingEvent]],
    earnings_watchlist: EarningsWatchlistModel,
    announcement_datetime: datetime,
    *,
    start_date: date,
    end_date: date,
) -> None:
    """Append one earnings announcement when its display day is in the window."""
    display_dt = convert_to_display_timezone(announcement_datetime)
    display_day = display_dt.date()
    if display_day < start_date or display_day > end_date:
        return
    location = earnings.get_location_for_earnings_watchlist(earnings_watchlist)
    append_upcoming_event(
        events_by_date,
        UpcomingEvent(
            name=f"{earnings_watchlist.company} earnings",
            location=str(location.label),
            publication_date=announcement_datetime,
            time_str=display_dt.strftime("%H:%M"),
            is_holiday=False,
            event_type=UpcomingEventType.EARNINGS,
            period=_format_earnings_period_label(
                earnings_watchlist.upcoming_reporting_period_end,
                earnings_watchlist.current_reporting_period_end,
            ),
        ),
    )


def get_upcoming_earnings_events(
    start_date: date,
    end_date: date,
) -> dict[str, list[UpcomingEvent]]:
    """Return watchlist earnings announcements from 'start_date' through 'end_date'."""
    # Usage of dict: keys are runtime YYYY-MM-DD display dates; values are events.
    events_by_date: dict[str, list[UpcomingEvent]] = {}
    lookback_utc = get_lookback_start_in_utc(start_date)
    window_end_utc = datetime.combine(end_date, datetime.max.time()).replace(
        tzinfo=timezone.utc
    )
    for (
        earnings_watchlist
    ) in earnings.list_earnings_watchlist_models_for_announcement_window(
        lookback_utc,
        window_end_utc,
    ):
        if earnings_watchlist.upcoming_announcement_datetime is not None:
            _append_upcoming_event_for_earnings_watchlist(
                events_by_date,
                earnings_watchlist,
                earnings_watchlist.upcoming_announcement_datetime,
                start_date=start_date,
                end_date=end_date,
            )
    return events_by_date
