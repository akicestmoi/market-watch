"""Bond-auction rows for the Economic Events calendar."""

from datetime import UTC, date, datetime

from bond_market_overview.models.bond_auctions import BondAuctionModel
from bond_market_overview.services.bond_auctions import (
    list_bond_auction_models_for_date_window,
)
from data_visualization.services.economic_events.common import (
    UpcomingEvent,
    UpcomingEventType,
    append_upcoming_event,
)
from market_overview.models.common import LocationChoices


def _format_bond_auction_event_name(auction: BondAuctionModel) -> str:
    """Build a same-day-disambiguated label for one bond auction event."""
    location_label: str = str(LocationChoices(value=auction.location).label)
    tenor_label: str = auction.announced_tenor_label or auction.tenor_bucket
    return (
        f"{location_label} {tenor_label} auction ({auction.maturity_date.isoformat()})"
    )


def get_upcoming_bond_auction_events(
    start_date: date,
    end_date: date,
    # Usage of dict: keys are ISO date strings; values are lists of UpcomingEvent.
) -> dict[str, list[UpcomingEvent]]:
    """Return one Economic Events row per bond auction in the date window."""
    # Usage of dict: keys are runtime YYYY-MM-DD auction dates; values are events.
    events_by_date: dict[str, list[UpcomingEvent]] = {}
    for auction in list_bond_auction_models_for_date_window(
        start_date=start_date,
        end_date=end_date,
    ):
        auction_datetime: datetime = datetime.combine(
            date=auction.auction_date,
            time=datetime.min.time(),
        ).replace(tzinfo=UTC)
        append_upcoming_event(
            events_by_date=events_by_date,
            event=UpcomingEvent(
                name=_format_bond_auction_event_name(auction=auction),
                location=str(LocationChoices(value=auction.location).label),
                publication_date=auction_datetime,
                time_str="Auction",
                is_holiday=False,
                event_type=UpcomingEventType.AUCTION,
                period=auction.tenor_bucket,
            ),
        )
    return events_by_date
