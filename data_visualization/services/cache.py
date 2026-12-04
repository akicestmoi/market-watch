"""Cache computed economic, sector-analysis, and bond-market display payloads."""

import hashlib
from datetime import date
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
from market_overview.models.common import LocationChoices

_ECONOMIC_NAMESPACE: VersionedRedisCacheNamespace = (
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[VersionedRedisCacheName.ECONOMIC_DISPLAY]
)
_SECTOR_ANALYSIS_NAMESPACE: VersionedRedisCacheNamespace = (
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
        VersionedRedisCacheName.SECTOR_ANALYSIS_PAGE
    ]
)
_BOND_MARKET_NAMESPACE: VersionedRedisCacheNamespace = (
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[VersionedRedisCacheName.BOND_MARKET_PAGE]
)
_TTL_SECONDS: int = UI_CACHE_TTL_SECONDS

# TypeVars must stay unannotated — `name: TypeVar = TypeVar(...)` makes pyright
# treat the name as the TypeVar class instead of a type variable.
T = TypeVar(name="T")


class EconomicDisplayCacheType(StrEnum):
    """Redis namespace for economic display payload caches."""

    CHARTS = "charts"
    RECAP = "recap"


def _get_cache_version_for_economic_display() -> str:
    """Return the Redis version stamp for economic display payloads.

    Ingest paths bump this stamp (and drop old payload keys) so pages miss
    stale entries without scanning economic tables on every read.
    """
    return get_redis_cache_version(
        version_key=_ECONOMIC_NAMESPACE.version_key,
        log_label=_ECONOMIC_NAMESPACE.log_label,
    )


def bump_economic_display_cache() -> None:
    """Bump the economic display version and delete cached payload keys."""
    bump_versioned_redis_cache(namespace=_ECONOMIC_NAMESPACE)


def _format_economic_display_cache_key(
    cache_type: EconomicDisplayCacheType,
    fingerprint: str,
) -> str:
    """Build a Redis key for one computed economic display payload."""
    fingerprint_digest: str = hashlib.sha256(
        data=fingerprint.encode(encoding="utf-8")
    ).hexdigest()[:32]
    version: str = _get_cache_version_for_economic_display()
    return (
        f"{_ECONOMIC_NAMESPACE.key_prefix}:{cache_type.value}:"
        f"{version}:{fingerprint_digest}"
    )


def get_cached_economic_display(
    cache_type: EconomicDisplayCacheType,
    fingerprint: str,
    adapter: TypeAdapter[T],
) -> T | None:
    """Fetch and validate a cached economic display payload."""
    return get_cached_json(
        key=_format_economic_display_cache_key(
            cache_type=cache_type,
            fingerprint=fingerprint,
        ),
        adapter=adapter,
        log_label=_ECONOMIC_NAMESPACE.log_label,
    )


def set_cached_economic_display(
    cache_type: EconomicDisplayCacheType,
    fingerprint: str,
    payload: T,
) -> T:
    """Store a computed economic display payload in Redis and return it."""
    return set_cached_json(
        key=_format_economic_display_cache_key(
            cache_type=cache_type,
            fingerprint=fingerprint,
        ),
        payload=payload,
        ttl_seconds=_TTL_SECONDS,
        log_label=_ECONOMIC_NAMESPACE.log_label,
    )


def _get_cache_version_for_sector_analysis_page() -> str:
    """Return the Redis version stamp for sector-analysis page payloads.

    Sector-move and earnings ingest bump this stamp so pages miss stale
    entries without aggregating move / watchlist tables on every read.
    """
    return get_redis_cache_version(
        version_key=_SECTOR_ANALYSIS_NAMESPACE.version_key,
        log_label=_SECTOR_ANALYSIS_NAMESPACE.log_label,
    )


def bump_sector_analysis_page_cache() -> None:
    """Bump the sector-analysis page version and delete cached payload keys."""
    bump_versioned_redis_cache(namespace=_SECTOR_ANALYSIS_NAMESPACE)


def _format_sector_analysis_page_cache_key(
    location: LocationChoices,
    as_of: date,
) -> str:
    """Build a Redis key for one sector-analysis page payload."""
    fingerprint: str = f"{location.value}|{as_of.isoformat()}"
    fingerprint_digest: str = hashlib.sha256(
        data=fingerprint.encode(encoding="utf-8")
    ).hexdigest()[:32]
    version: str = _get_cache_version_for_sector_analysis_page()
    return f"{_SECTOR_ANALYSIS_NAMESPACE.key_prefix}:{version}:{fingerprint_digest}"


def get_cached_sector_analysis_page(
    location: LocationChoices,
    as_of: date,
    adapter: TypeAdapter[T],
) -> T | None:
    """Fetch and validate a cached sector-analysis page payload."""
    return get_cached_json(
        key=_format_sector_analysis_page_cache_key(
            location=location,
            as_of=as_of,
        ),
        adapter=adapter,
        log_label=_SECTOR_ANALYSIS_NAMESPACE.log_label,
    )


def set_cached_sector_analysis_page(
    location: LocationChoices,
    as_of: date,
    payload: T,
) -> T:
    """Store a computed sector-analysis page payload in Redis and return it."""
    return set_cached_json(
        key=_format_sector_analysis_page_cache_key(
            location=location,
            as_of=as_of,
        ),
        payload=payload,
        ttl_seconds=_TTL_SECONDS,
        log_label=_SECTOR_ANALYSIS_NAMESPACE.log_label,
    )


class BondMarketPageCacheType(StrEnum):
    """Redis namespace for Bond Market page payload caches."""

    AUCTION = "auction"
    OWNERSHIP = "ownership"


def _get_cache_version_for_bond_market_page() -> str:
    """Return the Redis version stamp for Bond Market page payloads.

    Bond auction and holder ingest bump this stamp so pages miss stale
    entries without recomputing pies and charts on every read.
    """
    return get_redis_cache_version(
        version_key=_BOND_MARKET_NAMESPACE.version_key,
        log_label=_BOND_MARKET_NAMESPACE.log_label,
    )


def bump_bond_market_page_cache() -> None:
    """Bump the Bond Market page version and delete cached payload keys."""
    bump_versioned_redis_cache(namespace=_BOND_MARKET_NAMESPACE)


def _format_bond_market_page_cache_key(
    cache_type: BondMarketPageCacheType,
    fingerprint: str,
) -> str:
    """Build a Redis key for one Bond Market page payload."""
    fingerprint_digest: str = hashlib.sha256(
        data=fingerprint.encode(encoding="utf-8")
    ).hexdigest()[:32]
    version: str = _get_cache_version_for_bond_market_page()
    return (
        f"{_BOND_MARKET_NAMESPACE.key_prefix}:{cache_type.value}:"
        f"{version}:{fingerprint_digest}"
    )


def get_cached_bond_market_page(
    cache_type: BondMarketPageCacheType,
    fingerprint: str,
    adapter: TypeAdapter[T],
) -> T | None:
    """Fetch and validate a cached Bond Market page payload."""
    return get_cached_json(
        key=_format_bond_market_page_cache_key(
            cache_type=cache_type,
            fingerprint=fingerprint,
        ),
        adapter=adapter,
        log_label=_BOND_MARKET_NAMESPACE.log_label,
    )


def set_cached_bond_market_page(
    cache_type: BondMarketPageCacheType,
    fingerprint: str,
    payload: T,
) -> T:
    """Store a computed Bond Market page payload in Redis and return it."""
    return set_cached_json(
        key=_format_bond_market_page_cache_key(
            cache_type=cache_type,
            fingerprint=fingerprint,
        ),
        payload=payload,
        ttl_seconds=_TTL_SECONDS,
        log_label=_BOND_MARKET_NAMESPACE.log_label,
    )
