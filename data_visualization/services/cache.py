"""Cache computed economic and sector-analysis display payloads in Redis."""

import hashlib
from datetime import date
from enum import Enum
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

_ECONOMIC_KEY_PREFIX = "data_visualization:economic_display"
_ECONOMIC_VERSION_KEY = f"{_ECONOMIC_KEY_PREFIX}:version"
_SECTOR_ANALYSIS_KEY_PREFIX = "data_visualization:sector_analysis_page"
_SECTOR_ANALYSIS_VERSION_KEY = f"{_SECTOR_ANALYSIS_KEY_PREFIX}:version"
_TTL_SECONDS = UI_CACHE_TTL_SECONDS
_ECONOMIC_LOG_LABEL = RedisCacheLogLabel.ECONOMIC_DISPLAY
_SECTOR_ANALYSIS_LOG_LABEL = RedisCacheLogLabel.SECTOR_ANALYSIS_PAGE

T = TypeVar("T")


class EconomicDisplayCacheType(str, Enum):
    """Redis namespace for economic display payload caches."""

    CHARTS = "charts"
    RECAP = "recap"


def get_cache_version_for_economic_display() -> str:
    """Return the Redis version stamp for economic display payloads.

    Ingest paths bump this stamp (and drop old payload keys) so pages miss
    stale entries without scanning economic tables on every read.
    """
    return get_redis_cache_version(_ECONOMIC_VERSION_KEY, log_label=_ECONOMIC_LOG_LABEL)


def bump_economic_display_cache() -> None:
    """Bump the economic display version and delete cached payload keys."""
    bump_redis_cache_version(_ECONOMIC_VERSION_KEY, log_label=_ECONOMIC_LOG_LABEL)
    delete_redis_keys_with_prefix(
        _ECONOMIC_KEY_PREFIX,
        keep_keys=frozenset({_ECONOMIC_VERSION_KEY}),
        log_label=_ECONOMIC_LOG_LABEL,
    )


def _format_economic_display_cache_key(
    cache_type: EconomicDisplayCacheType, fingerprint: str
) -> str:
    """Build a Redis key for one computed economic display payload."""
    fingerprint_digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:32]
    version = get_cache_version_for_economic_display()
    return f"{_ECONOMIC_KEY_PREFIX}:{cache_type.value}:{version}:{fingerprint_digest}"


def get_cached_economic_display(
    cache_type: EconomicDisplayCacheType,
    fingerprint: str,
    adapter: TypeAdapter[T],
) -> T | None:
    """Fetch and validate a cached economic display payload."""
    return get_cached_json(
        _format_economic_display_cache_key(cache_type, fingerprint),
        adapter,
        log_label=_ECONOMIC_LOG_LABEL,
    )


def set_cached_economic_display(
    cache_type: EconomicDisplayCacheType,
    fingerprint: str,
    payload: T,
) -> None:
    """Store a computed economic display payload in Redis."""
    set_cached_json(
        _format_economic_display_cache_key(cache_type, fingerprint),
        payload,
        _TTL_SECONDS,
        log_label=_ECONOMIC_LOG_LABEL,
    )


def get_cache_version_for_sector_analysis_page() -> str:
    """Return the Redis version stamp for sector-analysis page payloads.

    Sector-move and earnings ingest bump this stamp so pages miss stale
    entries without aggregating move / watchlist tables on every read.
    """
    return get_redis_cache_version(
        _SECTOR_ANALYSIS_VERSION_KEY, log_label=_SECTOR_ANALYSIS_LOG_LABEL
    )


def bump_sector_analysis_page_cache() -> None:
    """Bump the sector-analysis page version and delete cached payload keys."""
    bump_redis_cache_version(
        _SECTOR_ANALYSIS_VERSION_KEY, log_label=_SECTOR_ANALYSIS_LOG_LABEL
    )
    delete_redis_keys_with_prefix(
        _SECTOR_ANALYSIS_KEY_PREFIX,
        keep_keys=frozenset({_SECTOR_ANALYSIS_VERSION_KEY}),
        log_label=_SECTOR_ANALYSIS_LOG_LABEL,
    )


def _format_sector_analysis_page_cache_key(
    location: LocationChoices, as_of: date
) -> str:
    """Build a Redis key for one sector-analysis page payload."""
    fingerprint = f"{location.value}|{as_of.isoformat()}"
    fingerprint_digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:32]
    version = get_cache_version_for_sector_analysis_page()
    return f"{_SECTOR_ANALYSIS_KEY_PREFIX}:{version}:{fingerprint_digest}"


def get_cached_sector_analysis_page(
    location: LocationChoices,
    as_of: date,
    adapter: TypeAdapter[T],
) -> T | None:
    """Fetch and validate a cached sector-analysis page payload."""
    return get_cached_json(
        _format_sector_analysis_page_cache_key(location, as_of),
        adapter,
        log_label=_SECTOR_ANALYSIS_LOG_LABEL,
    )


def set_cached_sector_analysis_page(
    location: LocationChoices,
    as_of: date,
    payload: T,
) -> None:
    """Store a computed sector-analysis page payload in Redis."""
    set_cached_json(
        _format_sector_analysis_page_cache_key(location, as_of),
        payload,
        _TTL_SECONDS,
        log_label=_SECTOR_ANALYSIS_LOG_LABEL,
    )
