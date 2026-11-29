"""Holiday cards for the market-recap same-day events strip."""

from datetime import date

import market_overview.services.holidays as holidays
from data_visualization.services.market_recap.common import (
    DayEvent,
    DayEventChangeClass,
)
from market_overview.models.common import LocationChoices
from market_overview.services.config import HOLIDAY_COUNTRIES


def get_day_holiday_events(event_date: date) -> list[DayEvent]:
    """Return holiday events that fall on 'event_date'."""
    day_events: list[DayEvent] = []
    for location in HOLIDAY_COUNTRIES:
        for holiday in holidays.get_holidays(
            location=location,
            year=event_date.year,
            months=[event_date.month],
        ):
            if holiday.date != event_date:
                continue
            day_events.append(
                DayEvent(
                    name=holiday.name,
                    location=str(LocationChoices(value=holiday.location).label),
                    mode="",
                    value="",
                    previous="",
                    change="",
                    change_class=DayEventChangeClass.NONE,
                    is_holiday=True,
                )
            )
    return day_events
