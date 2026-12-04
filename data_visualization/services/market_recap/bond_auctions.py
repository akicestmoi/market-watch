"""Bond-auction cards for the market-recap same-day events strip."""

from datetime import date

from bond_market_overview.models.bond_auctions import (
    BondAuctionModel,
    BondAuctionStatusChoices,
    BondAuctionTenorBucketChoices,
)
from bond_market_overview.services.bond_auctions import (
    BondAuctionRecord,
    get_previous_completed_bond_auction_for_tenor,
    list_bond_auction_models_for_date_window,
)
from data_visualization.services.market_recap.common import (
    DayEvent,
    DayEventFormattedChange,
    format_day_event_change,
)
from market_overview.models.common import LocationChoices


def _format_bond_auction_bid_to_cover(bid_to_cover: float | None) -> str:
    """Format bid-to-cover for the market-recap day-event card."""
    if bid_to_cover is None:
        return ""
    return f"{bid_to_cover:.2f}"


def _get_day_event_for_bond_auction(auction: BondAuctionModel) -> DayEvent:
    """Return a market-recap day event for one bond auction on its auction date."""
    location: LocationChoices = LocationChoices(value=auction.location)
    tenor_label: str = str(
        BondAuctionTenorBucketChoices(value=auction.tenor_bucket).label
    )
    current_bid_to_cover: float | None = None
    previous_bid_to_cover: float | None = None
    if auction.status == BondAuctionStatusChoices.COMPLETED.value:
        current_bid_to_cover = auction.bid_to_cover
        prior_auction: BondAuctionRecord | None = (
            get_previous_completed_bond_auction_for_tenor(
                location=location,
                tenor_bucket=auction.tenor_bucket,
                before=auction.auction_date,
            )
        )
        if prior_auction is not None:
            previous_bid_to_cover = prior_auction["bid_to_cover"]
    bid_to_cover_change: float | None = None
    if current_bid_to_cover is not None and previous_bid_to_cover is not None:
        bid_to_cover_change = current_bid_to_cover - previous_bid_to_cover
    formatted_change: DayEventFormattedChange = format_day_event_change(
        change=bid_to_cover_change
    )
    return DayEvent(
        name=f"{tenor_label} auction",
        location=str(location.label),
        mode="BTC",
        value=_format_bond_auction_bid_to_cover(bid_to_cover=current_bid_to_cover),
        previous=_format_bond_auction_bid_to_cover(bid_to_cover=previous_bid_to_cover),
        change=formatted_change.change,
        change_class=formatted_change.change_class,
        is_holiday=False,
    )


def get_day_bond_auction_events(event_date: date) -> list[DayEvent]:
    """Return bond auctions whose auction day falls on 'event_date'."""
    return [
        _get_day_event_for_bond_auction(auction=auction)
        for auction in list_bond_auction_models_for_date_window(
            start_date=event_date,
            end_date=event_date,
        )
    ]
