"""Cache computed visualization page display payloads in Redis.

Helpers follow navbar order: market price → sector → bond → economic events →
economic data → central banks.
"""

import hashlib
from enum import StrEnum
from typing import TypeVar

from pydantic import TypeAdapter

from core.services.cache import (
    UI_CACHE_TTL_SECONDS,
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME,
    VersionedRedisCacheName,
    VersionedRedisCacheNamespace,
    bump_versioned_redis_cache,
    get_cached_json,
    get_redis_cache_version,
    set_cached_json,
)

# TypeVars must stay unannotated — `name: TypeVar = TypeVar(...)` makes pyright
# treat the name as the TypeVar class instead of a type variable.
T = TypeVar(name="T")

_TTL_SECONDS: int = UI_CACHE_TTL_SECONDS


class VisualizationPageCacheName(StrEnum):
    """Closed set of data_visualization Redis page caches (navbar order)."""

    MARKET_PRICE_DISPLAY = "market_price_display"
    SECTOR_ANALYSIS_PAGE = "sector_analysis_page"
    BOND_MARKET_PAGE = "bond_market_page"
    ECONOMIC_EVENTS_PAGE = "economic_events_page"
    ECONOMIC_DATA_DISPLAY = "economic_data_display"
    CENTRAL_BANKS_RECAP_PAGE = "central_banks_recap_page"


class MarketPriceDisplayCacheType(StrEnum):
    """Redis kinds for market recap and market charts page payloads."""

    RECAP = "recap"
    CHARTS = "charts"


class BondMarketPageCacheType(StrEnum):
    """Redis kinds for Bond Market page payload caches."""

    AUCTION = "auction"
    OWNERSHIP = "ownership"


class EconomicDataDisplayCacheType(StrEnum):
    """Redis kinds for economic recap and economic charts payloads."""

    RECAP = "recap"
    CHARTS = "charts"
    CHARTS_PAGE = "charts_page"


type VisualizationPageCacheType = (
    MarketPriceDisplayCacheType | BondMarketPageCacheType | EconomicDataDisplayCacheType
)

VISUALIZATION_PAGE_CACHE_NAMESPACE_BY_NAME: dict[
    VisualizationPageCacheName, VersionedRedisCacheNamespace
] = {
    VisualizationPageCacheName.MARKET_PRICE_DISPLAY: (
        VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.MARKET_PRICE_DISPLAY
        ]
    ),
    VisualizationPageCacheName.SECTOR_ANALYSIS_PAGE: (
        VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.SECTOR_ANALYSIS_PAGE
        ]
    ),
    VisualizationPageCacheName.BOND_MARKET_PAGE: (
        VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.BOND_MARKET_PAGE
        ]
    ),
    VisualizationPageCacheName.ECONOMIC_EVENTS_PAGE: (
        VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.ECONOMIC_EVENTS_PAGE
        ]
    ),
    VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY: (
        VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.ECONOMIC_DATA_DISPLAY
        ]
    ),
    VisualizationPageCacheName.CENTRAL_BANKS_RECAP_PAGE: (
        VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.CENTRAL_BANKS_RECAP_PAGE
        ]
    ),
}


def _format_visualization_page_cache_key(
    cache_name: VisualizationPageCacheName,
    fingerprint: str,
    cache_type: VisualizationPageCacheType | None = None,
) -> str:
    """Build a Redis key for one visualization page payload."""
    namespace: VersionedRedisCacheNamespace = (
        VISUALIZATION_PAGE_CACHE_NAMESPACE_BY_NAME[cache_name]
    )
    fingerprint_digest: str = hashlib.sha256(
        data=fingerprint.encode(encoding="utf-8")
    ).hexdigest()[:32]
    version: str = get_redis_cache_version(
        version_key=namespace.version_key,
        log_label=namespace.log_label,
    )
    if cache_type is None:
        return f"{namespace.key_prefix}:{version}:{fingerprint_digest}"
    return f"{namespace.key_prefix}:{cache_type.value}:{version}:{fingerprint_digest}"


def bump_visualization_page_cache(cache_name: VisualizationPageCacheName) -> None:
    """Bump one visualization page version and delete its cached payload keys."""
    bump_versioned_redis_cache(
        namespace=VISUALIZATION_PAGE_CACHE_NAMESPACE_BY_NAME[cache_name]
    )


def get_cached_visualization_page(
    cache_name: VisualizationPageCacheName,
    fingerprint: str,
    adapter: TypeAdapter[T],
    cache_type: VisualizationPageCacheType | None = None,
) -> T | None:
    """Fetch and validate a cached visualization page payload."""
    namespace: VersionedRedisCacheNamespace = (
        VISUALIZATION_PAGE_CACHE_NAMESPACE_BY_NAME[cache_name]
    )
    return get_cached_json(
        key=_format_visualization_page_cache_key(
            cache_name=cache_name,
            fingerprint=fingerprint,
            cache_type=cache_type,
        ),
        adapter=adapter,
        log_label=namespace.log_label,
    )


def set_cached_visualization_page(
    cache_name: VisualizationPageCacheName,
    fingerprint: str,
    payload: T,
    cache_type: VisualizationPageCacheType | None = None,
) -> T:
    """Store a computed visualization page payload in Redis and return it."""
    namespace: VersionedRedisCacheNamespace = (
        VISUALIZATION_PAGE_CACHE_NAMESPACE_BY_NAME[cache_name]
    )
    return set_cached_json(
        key=_format_visualization_page_cache_key(
            cache_name=cache_name,
            fingerprint=fingerprint,
            cache_type=cache_type,
        ),
        payload=payload,
        ttl_seconds=_TTL_SECONDS,
        log_label=namespace.log_label,
    )
