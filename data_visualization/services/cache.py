"""Cache computed economic and sector-analysis display payloads in Redis."""

import hashlib
from datetime import date
from enum import StrEnum
from typing import TypeVar

from pydantic import TypeAdapter

from core.services.cache import (
    UI_CACHE_TTL_SECONDS,
    RedisCacheLogLabel,
    bump_redis_cache_version,
    delete_redis_keys_with_prefix,
    get_cached_json,
    get_redis_cache_version,
    set_cached_json,
)
from market_overview.models.common import LocationChoices

_ECONOMIC_KEY_PREFIX: str = "data_visualization:economic_display"
_ECONOMIC_VERSION_KEY: str = f"{_ECONOMIC_KEY_PREFIX}:version"
_SECTOR_ANALYSIS_KEY_PREFIX: str = "data_visualization:sector_analysis_page"
_SECTOR_ANALYSIS_VERSION_KEY: str = f"{_SECTOR_ANALYSIS_KEY_PREFIX}:version"
_TTL_SECONDS: int = UI_CACHE_TTL_SECONDS
_ECONOMIC_LOG_LABEL: RedisCacheLogLabel = RedisCacheLogLabel.ECONOMIC_DISPLAY
_SECTOR_ANALYSIS_LOG_LABEL: RedisCacheLogLabel = RedisCacheLogLabel.SECTOR_ANALYSIS_PAGE

# TypeVars must stay unannotated — `name: TypeVar = TypeVar(...)` makes pyright
# treat the name as the TypeVar class instead of a type variable.
T = TypeVar(name="T")


class EconomicDisplayCacheType(StrEnum):
    """Redis namespace for economic display payload caches."""

    CHARTS = "charts"
    RECAP = "recap"


def get_cache_version_for_economic_display() -> str:
    """Return the Redis version stamp for economic display payloads.

    Ingest paths bump this stamp (and drop old payload keys) so pages miss
    stale entries without scanning economic tables on every read.
    """
    return get_redis_cache_version(
        version_key=_ECONOMIC_VERSION_KEY,
        log_label=_ECONOMIC_LOG_LABEL,
    )


def bump_economic_display_cache() -> None:
    """Bump the economic display version and delete cached payload keys."""
    bump_redis_cache_version(
        version_key=_ECONOMIC_VERSION_KEY,
        log_label=_ECONOMIC_LOG_LABEL,
    )
    delete_redis_keys_with_prefix(
        key_prefix=_ECONOMIC_KEY_PREFIX,
        keep_keys=frozenset({_ECONOMIC_VERSION_KEY}),
        log_label=_ECONOMIC_LOG_LABEL,
    )


def _format_economic_display_cache_key(
    cache_type: EconomicDisplayCacheType,
    fingerprint: str,
) -> str:
    """Build a Redis key for one computed economic display payload."""
    fingerprint_digest: str = hashlib.sha256(
        data=fingerprint.encode(encoding="utf-8")
    ).hexdigest()[:32]
    version: str = get_cache_version_for_economic_display()
    return f"{_ECONOMIC_KEY_PREFIX}:{cache_type.value}:{version}:{fingerprint_digest}"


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
        log_label=_ECONOMIC_LOG_LABEL,
    )


def set_cached_economic_display(
    cache_type: EconomicDisplayCacheType,
    fingerprint: str,
    payload: object,
) -> None:
    """Store a computed economic display payload in Redis."""
    set_cached_json(
        key=_format_economic_display_cache_key(
            cache_type=cache_type,
            fingerprint=fingerprint,
        ),
        payload=payload,
        ttl_seconds=_TTL_SECONDS,
        log_label=_ECONOMIC_LOG_LABEL,
    )


def get_cache_version_for_sector_analysis_page() -> str:
    """Return the Redis version stamp for sector-analysis page payloads.

    Sector-move and earnings ingest bump this stamp so pages miss stale
    entries without aggregating move / watchlist tables on every read.
    """
    return get_redis_cache_version(
        version_key=_SECTOR_ANALYSIS_VERSION_KEY,
        log_label=_SECTOR_ANALYSIS_LOG_LABEL,
    )


def bump_sector_analysis_page_cache() -> None:
    """Bump the sector-analysis page version and delete cached payload keys."""
    bump_redis_cache_version(
        version_key=_SECTOR_ANALYSIS_VERSION_KEY,
        log_label=_SECTOR_ANALYSIS_LOG_LABEL,
    )
    delete_redis_keys_with_prefix(
        key_prefix=_SECTOR_ANALYSIS_KEY_PREFIX,
        keep_keys=frozenset({_SECTOR_ANALYSIS_VERSION_KEY}),
        log_label=_SECTOR_ANALYSIS_LOG_LABEL,
    )


def _format_sector_analysis_page_cache_key(
    location: LocationChoices,
    as_of: date,
) -> str:
    """Build a Redis key for one sector-analysis page payload."""
    fingerprint: str = f"{location.value}|{as_of.isoformat()}"
    fingerprint_digest: str = hashlib.sha256(
        data=fingerprint.encode(encoding="utf-8")
    ).hexdigest()[:32]
    version: str = get_cache_version_for_sector_analysis_page()
    return f"{_SECTOR_ANALYSIS_KEY_PREFIX}:{version}:{fingerprint_digest}"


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
        log_label=_SECTOR_ANALYSIS_LOG_LABEL,
    )


def set_cached_sector_analysis_page(
    location: LocationChoices,
    as_of: date,
    payload: object,
) -> None:
    """Store a computed sector-analysis page payload in Redis."""
    set_cached_json(
        key=_format_sector_analysis_page_cache_key(
            location=location,
            as_of=as_of,
        ),
        payload=payload,
        ttl_seconds=_TTL_SECONDS,
        log_label=_SECTOR_ANALYSIS_LOG_LABEL,
    )
