"""Central-bank meeting rows for the Economic Events calendar."""

from datetime import date, datetime

from central_banks_overview.models import CentralBankChoices, CentralBankMeetingModel
from core.services.calendar import convert_to_display_timezone
from data_visualization.services.economic_events.common import (
    ECONOMIC_EVENTS_LOCATION_CODES,
    UpcomingEvent,
    UpcomingEventType,
    append_upcoming_event,
    get_lookback_start_in_utc,
)
from economic_overview.models.common import EconomicDataLocationChoices
from market_overview.models.common import LocationChoices


def get_upcoming_central_bank_events(
    start_date: date,
    end_date: date,
    # Usage of dict: keys are ISO date strings; values are lists of UpcomingEvent.
) -> dict[str, list[UpcomingEvent]]:
    """Return central-bank rate decisions from 'start_date' through 'end_date'."""
    # Usage of dict: keys are runtime YYYY-MM-DD display dates; values are events.
    events_by_date: dict[str, list[UpcomingEvent]] = {}
    # Same UTC day-before buffer as publication schedules (Paris vs UTC).
    lookback_utc: datetime = get_lookback_start_in_utc(start_date=start_date)
    for meeting in CentralBankMeetingModel.objects.filter(
        date__gte=lookback_utc
    ).order_by("date"):
        display_dt: datetime = convert_to_display_timezone(value=meeting.date)
        display_day: date = display_dt.date()
        if display_day < start_date or display_day > end_date:
            continue
        central_bank: CentralBankChoices = CentralBankChoices(
            value=meeting.central_bank
        )
        meeting_location: LocationChoices = central_bank.get_location()
        if meeting_location.value not in ECONOMIC_EVENTS_LOCATION_CODES:
            continue
        append_upcoming_event(
            events_by_date=events_by_date,
            event=UpcomingEvent(
                name=f"{central_bank.label} Rates Decision",
                location=str(
                    EconomicDataLocationChoices(value=meeting_location.value).label
                ),
                publication_date=meeting.date,
                time_str=display_dt.strftime(format="%H:%M"),
                is_holiday=False,
                event_type=UpcomingEventType.ECONOMIC,
                period="",
            ),
        )

    return events_by_date
