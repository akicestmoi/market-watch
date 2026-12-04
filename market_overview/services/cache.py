"""Redis cache for earnings watchlist GET payloads."""

import hashlib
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

_NAMESPACE: VersionedRedisCacheNamespace = VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
    VersionedRedisCacheName.EARNINGS_WATCHLIST_COMPANIES
]
_TTL_SECONDS: int = UI_CACHE_TTL_SECONDS

# TypeVars must stay unannotated — `name: TypeVar = TypeVar(...)` makes pyright
# treat the name as the TypeVar class instead of a type variable.
T = TypeVar(name="T")


def _get_cache_version_for_earnings_watchlist() -> str:
    """Return the Redis version stamp for earnings-watchlist company payloads."""
    return get_redis_cache_version(
        version_key=_NAMESPACE.version_key,
        log_label=_NAMESPACE.log_label,
    )


def bump_earnings_watchlist_companies_cache() -> None:
    """Bump the earnings-watchlist version and delete cached payload keys."""
    bump_versioned_redis_cache(namespace=_NAMESPACE)


def _format_earnings_watchlist_companies_cache_key(location: LocationChoices) -> str:
    """Build a Redis key for one region's earnings watchlist companies payload."""
    fingerprint_digest: str = hashlib.sha256(
        data=location.value.encode(encoding="utf-8")
    ).hexdigest()[:32]
    version: str = _get_cache_version_for_earnings_watchlist()
    return f"{_NAMESPACE.key_prefix}:{version}:{fingerprint_digest}"


def get_cached_earnings_watchlist_companies(
    location: LocationChoices,
    adapter: TypeAdapter[T],
) -> T | None:
    """Fetch and validate cached earnings watchlist companies for one region."""
    return get_cached_json(
        key=_format_earnings_watchlist_companies_cache_key(location=location),
        adapter=adapter,
        log_label=_NAMESPACE.log_label,
    )


def set_cached_earnings_watchlist_companies(
    location: LocationChoices,
    payload: T,
) -> T:
    """Store earnings watchlist companies for one region in Redis and return them."""
    return set_cached_json(
        key=_format_earnings_watchlist_companies_cache_key(location=location),
        payload=payload,
        ttl_seconds=_TTL_SECONDS,
        log_label=_NAMESPACE.log_label,
    )
