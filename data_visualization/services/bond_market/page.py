"""Bond Market page payloads (auction and ownership tabs)."""

from datetime import date

from pydantic import TypeAdapter

from core.models import LocationChoices
from data_visualization.services.bond_market.auction import (
    BondAuctionPageData,
    build_bond_auction_page_data,
)
from data_visualization.services.bond_market.holders import (
    BondOwnershipPageData,
    build_bond_ownership_page_data,
)
from data_visualization.services.cache import (
    BondMarketPageCacheType,
    VisualizationPageCacheName,
    get_cached_visualization_page,
    set_cached_visualization_page,
)

_OWNERSHIP_PAGE_FINGERPRINT: str = "ownership"

_AUCTION_PAGE_ADAPTER: TypeAdapter[BondAuctionPageData] = TypeAdapter[
    BondAuctionPageData
](type=BondAuctionPageData)
_OWNERSHIP_PAGE_ADAPTER: TypeAdapter[BondOwnershipPageData] = TypeAdapter[
    BondOwnershipPageData
](type=BondOwnershipPageData)


def _format_bond_auction_page_fingerprint(
    *,
    location: LocationChoices,
    reference_date: date,
) -> str:
    """Build the Redis fingerprint for one auction page payload."""
    return f"{location.value}|{reference_date.isoformat()}"


def get_bond_auction_page_payload(
    location: LocationChoices,
    reference_date: date,
) -> BondAuctionPageData:
    """Return auction page data for one region and date, Redis-cached when possible."""
    fingerprint: str = _format_bond_auction_page_fingerprint(
        location=location,
        reference_date=reference_date,
    )
    cached_page: BondAuctionPageData | None = get_cached_visualization_page(
        cache_name=VisualizationPageCacheName.BOND_MARKET_PAGE,
        fingerprint=fingerprint,
        adapter=_AUCTION_PAGE_ADAPTER,
        cache_type=BondMarketPageCacheType.AUCTION,
    )
    if cached_page is not None:
        return cached_page
    page_data: BondAuctionPageData = build_bond_auction_page_data(
        location=location,
        reference_date=reference_date,
    )
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.BOND_MARKET_PAGE,
        fingerprint=fingerprint,
        payload=page_data,
        cache_type=BondMarketPageCacheType.AUCTION,
    )
    return page_data


def get_bond_ownership_page_payload() -> BondOwnershipPageData:
    """Return holder pies plus shared-metric charts, Redis-cached when possible."""
    cached_page: BondOwnershipPageData | None = get_cached_visualization_page(
        cache_name=VisualizationPageCacheName.BOND_MARKET_PAGE,
        fingerprint=_OWNERSHIP_PAGE_FINGERPRINT,
        adapter=_OWNERSHIP_PAGE_ADAPTER,
        cache_type=BondMarketPageCacheType.OWNERSHIP,
    )
    if cached_page is not None:
        return cached_page
    page_data: BondOwnershipPageData = build_bond_ownership_page_data()
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.BOND_MARKET_PAGE,
        fingerprint=_OWNERSHIP_PAGE_FINGERPRINT,
        payload=page_data,
        cache_type=BondMarketPageCacheType.OWNERSHIP,
    )
    return page_data
