"""Render the Bond Market page for auctions or sovereign-debt ownership."""

from datetime import date, datetime
from enum import StrEnum
from typing import NamedTuple, TypedDict

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from core.services.calendar import get_market_watch_as_of_date
from data_visualization.services.bond_markets.bond_auction import (
    BondAuctionPageData,
    get_bond_auction_page_data,
)
from data_visualization.services.bond_markets.bond_ownership_page import (
    BondOwnershipPageData,
    get_bond_ownership_page_data,
)
from data_visualization.services.config import BOND_AUCTION_PAGE_REGIONS
from market_overview.models.common import LocationChoices


class _BondMarketPageMode(StrEnum):
    """Auction results or sovereign-debt ownership on the Bond Market page."""

    AUCTION = "auction"
    OWNERSHIP = "ownership"


class _BondMarketPageContext(TypedDict):
    """Hold the template context for the Bond Market page."""

    mode: str
    region: str
    reference_date: str
    default_reference_date: str
    page_data: BondAuctionPageData | None
    ownership_page_data: BondOwnershipPageData | None


class _BondMarketPageSelection(NamedTuple):
    """Hold the mode, region, and target date chosen for the Bond Market page."""

    mode: _BondMarketPageMode
    location: LocationChoices
    reference_date: date
    default_reference_date: date


def _get_bond_market_page_mode(request: HttpRequest) -> _BondMarketPageMode:
    """Read the Auction or Ownership toggle, defaulting to Auction."""
    mode_param: str = request.GET.get("mode", _BondMarketPageMode.AUCTION.value)
    try:
        return _BondMarketPageMode(value=mode_param)
    except ValueError:
        return _BondMarketPageMode.AUCTION


def _get_bond_market_location(request: HttpRequest) -> LocationChoices:
    """Read the auction region, defaulting to the United States."""
    region_param: str | None = request.GET.get("region", LocationChoices.US.value)
    try:
        location: LocationChoices = LocationChoices(value=region_param)
    except ValueError:
        return LocationChoices.US
    if location not in BOND_AUCTION_PAGE_REGIONS:
        return LocationChoices.US
    return location


def _get_bond_market_reference_date(
    *,
    request: HttpRequest,
    market_watch_as_of: date,
) -> date:
    """Read the auction target date, defaulting to the Paris previous business day."""
    reference_date_raw: str | None = request.GET.get("reference_date")
    if not reference_date_raw:
        return market_watch_as_of
    return datetime.fromisoformat(reference_date_raw).date()


def _get_bond_market_page_selection(
    request: HttpRequest,
) -> _BondMarketPageSelection:
    """Parse mode, region, and target date from the Bond Market query string."""
    market_watch_as_of: date = get_market_watch_as_of_date()
    return _BondMarketPageSelection(
        mode=_get_bond_market_page_mode(request=request),
        location=_get_bond_market_location(request=request),
        reference_date=_get_bond_market_reference_date(
            request=request,
            market_watch_as_of=market_watch_as_of,
        ),
        default_reference_date=market_watch_as_of,
    )


def _get_bond_market_page_context(
    selection: _BondMarketPageSelection,
) -> _BondMarketPageContext:
    """Load auction or ownership data for the chosen mode."""
    page_data: BondAuctionPageData | None = None
    ownership_page_data: BondOwnershipPageData | None = None
    if selection.mode is _BondMarketPageMode.OWNERSHIP:
        ownership_page_data = get_bond_ownership_page_data()
    else:
        page_data = get_bond_auction_page_data(
            location=selection.location,
            reference_date=selection.reference_date,
        )
    return _BondMarketPageContext(
        mode=selection.mode.value,
        region=selection.location.value,
        reference_date=selection.reference_date.isoformat(),
        default_reference_date=selection.default_reference_date.isoformat(),
        page_data=page_data,
        ownership_page_data=ownership_page_data,
    )


def bond_market_view(request: HttpRequest) -> HttpResponse:
    """Render the Bond Market page in Auction or Ownership mode."""
    selection: _BondMarketPageSelection = _get_bond_market_page_selection(
        request=request
    )
    return render(
        request=request,
        template_name="data_visualization/bond_auction.html",
        context=_get_bond_market_page_context(selection=selection),
    )
