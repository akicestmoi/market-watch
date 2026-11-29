"""Assemble same-day market-recap event cards by location."""

from datetime import date

from data_visualization.services.market_recap.bond_auctions import (
    get_day_bond_auction_events,
)
from data_visualization.services.market_recap.central_banks import (
    get_day_central_bank_events,
)
from data_visualization.services.market_recap.common import (
    DayEvent,
    DayEventsLocationGroup,
)
from data_visualization.services.market_recap.earnings import get_day_earnings_events
from data_visualization.services.market_recap.holidays import get_day_holiday_events
from data_visualization.services.market_recap.publications import (
    get_day_publication_events,
)
from market_overview.models.common import LocationChoices


def get_day_events_grouped_by_location(
    event_date: date,
) -> list[DayEventsLocationGroup]:
    """Build same-day economic releases for the market recap card by location.

    Holidays are listed first within each location. Returns an empty list when
    there are no major events that day (UI shows "No major event").
    """
    # Usage of dict: keys are runtime location display labels; values are cards.
    events_by_location: dict[str, list[DayEvent]] = {}
    for day_event in (
        get_day_holiday_events(event_date=event_date)
        + get_day_publication_events(event_date=event_date)
        + get_day_central_bank_events(event_date=event_date)
        + get_day_earnings_events(event_date=event_date)
        + get_day_bond_auction_events(event_date=event_date)
    ):
        events_by_location.setdefault(day_event["location"], []).append(day_event)

    result: list[DayEventsLocationGroup] = []
    for location in LocationChoices.ordered():
        location_label: str = str(location.label)
        location_events: list[DayEvent] | None = events_by_location.pop(
            location_label, None
        )
        if not location_events:
            continue
        location_events.sort(
            key=lambda event: (not event["is_holiday"], event["name"].lower())
        )
        result.append(
            DayEventsLocationGroup(location=location_label, events=location_events)
        )
    for location_label in sorted(events_by_location.keys()):
        location_events = events_by_location[location_label]
        location_events.sort(
            key=lambda event: (not event["is_holiday"], event["name"].lower())
        )
        result.append(
            DayEventsLocationGroup(location=location_label, events=location_events)
        )
    return result
