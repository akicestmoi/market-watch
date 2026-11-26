"""Render the Bond Auction page for one region and target date."""

from datetime import date, datetime
from typing import NamedTuple, TypedDict

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from core.services.calendar import get_market_watch_as_of_date
from data_visualization.services.bond_auction import (
    BondAuctionPageData,
    get_bond_auction_page_data,
)
from market_overview.models.common import LocationChoices

_BOND_AUCTION_REGIONS = frozenset(
    {
        LocationChoices.US,
        LocationChoices.FR,
        LocationChoices.JP,
    }
)


class _BondAuctionPageContext(TypedDict):
    """Hold the template context for one Bond Auction page."""

    region: str
    reference_date: str
    default_reference_date: str
    page_data: BondAuctionPageData


class _BondAuctionPageSelection(NamedTuple):
    """Hold the region and target date chosen for the Bond Auction page."""

    location: LocationChoices
    reference_date: date
    default_reference_date: date


def _get_bond_auction_page_selection(
    request: HttpRequest,
) -> _BondAuctionPageSelection:
    """Parse the region and target date from the Bond Auction query string."""
    region_param = request.GET.get("region", LocationChoices.US.value)
    try:
        location = LocationChoices(region_param)
    except ValueError:
        location = LocationChoices.US
    if location not in _BOND_AUCTION_REGIONS:
        location = LocationChoices.US

    # Match other Market Watch pages: default target date is Paris T-1 business day.
    market_watch_as_of = get_market_watch_as_of_date()

    reference_date_raw = request.GET.get("reference_date")
    if reference_date_raw:
        reference_date = datetime.fromisoformat(reference_date_raw).date()
    else:
        reference_date = market_watch_as_of

    return _BondAuctionPageSelection(
        location=location,
        reference_date=reference_date,
        default_reference_date=market_watch_as_of,
    )


def bond_auction_view(request: HttpRequest) -> HttpResponse:
    """Render the Bond Auction page for one region and target date."""
    selection = _get_bond_auction_page_selection(request)
    page_context = _BondAuctionPageContext(
        region=selection.location.value,
        reference_date=selection.reference_date.isoformat(),
        default_reference_date=selection.default_reference_date.isoformat(),
        page_data=get_bond_auction_page_data(
            selection.location,
            selection.reference_date,
        ),
    )
    return render(
        request,
        "data_visualization/bond_auction.html",
        page_context,
    )
