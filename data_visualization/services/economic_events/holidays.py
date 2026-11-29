"""Holiday rows for the Economic Events calendar."""

from datetime import UTC, date, datetime

from dateutil.relativedelta import relativedelta

import market_overview.services.holidays as holidays
from data_visualization.services.economic_events.common import (
    UpcomingEvent,
    UpcomingEventType,
)
from market_overview.models.common import LocationChoices
from market_overview.services.config import HOLIDAY_COUNTRIES


def _list_holiday_months(start_date: date, end_date: date) -> list[tuple[int, int]]:
    """Return distinct (year, month) pairs spanning 'start_date' through 'end_date'."""
    holiday_months: list[tuple[int, int]] = []
    cursor: date = date(year=start_date.year, month=start_date.month, day=1)
    end_month_start: date = date(year=end_date.year, month=end_date.month, day=1)
    while cursor <= end_month_start:
        holiday_months.append((cursor.year, cursor.month))
        cursor += relativedelta(months=1)
    return holiday_months


def get_upcoming_holidays_events(
    start_date: date,
    end_date: date,
    # Usage of dict: keys are ISO date strings; values are lists of UpcomingEvent.
) -> dict[str, list[UpcomingEvent]]:
    """Return holiday events from 'start_date' through 'end_date'."""
    # Usage of dict: keys are runtime YYYY-MM-DD holiday dates; values are events.
    events_by_date: dict[str, list[UpcomingEvent]] = {}
    holiday_months: list[tuple[int, int]] = _list_holiday_months(
        start_date=start_date, end_date=end_date
    )

    for location in HOLIDAY_COUNTRIES:
        # Usage of dict: year → months requested for that year.
        months_by_year: dict[int, list[int]] = {}
        for year, month in holiday_months:
            months_by_year.setdefault(year, []).append(month)
        for year, months in months_by_year.items():
            for holiday in holidays.get_holidays(
                location=location,
                year=year,
                months=months,
            ):
                if holiday.date < start_date or holiday.date > end_date:
                    continue

                holiday_datetime: datetime = datetime.combine(
                    date=holiday.date,
                    time=datetime.min.time(),
                ).replace(tzinfo=UTC)

                event: UpcomingEvent = UpcomingEvent(
                    name=holiday.name,
                    location=str(LocationChoices(value=holiday.location).label),
                    publication_date=holiday_datetime,
                    time_str="Holiday",
                    is_holiday=True,
                    event_type=UpcomingEventType.HOLIDAY,
                    period="",
                )

                date_key: str = holiday.date.strftime(format="%Y-%m-%d")
                if date_key not in events_by_date:
                    events_by_date[date_key] = []
                events_by_date[date_key].append(event)

    return events_by_date
