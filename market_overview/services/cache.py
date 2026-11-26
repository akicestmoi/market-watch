"""Redis cache for earnings watchlist GET payloads."""

import hashlib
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

_KEY_PREFIX = "market_overview:earnings_watchlist_companies"
_VERSION_KEY = f"{_KEY_PREFIX}:version"
_TTL_SECONDS = UI_CACHE_TTL_SECONDS
_LOG_LABEL = RedisCacheLogLabel.EARNINGS_WATCHLIST_COMPANIES

T = TypeVar("T")


def get_cache_version_for_earnings_watchlist() -> str:
    """Return the Redis version stamp for earnings-watchlist company payloads."""
    return get_redis_cache_version(_VERSION_KEY, log_label=_LOG_LABEL)


def bump_earnings_watchlist_companies_cache() -> None:
    """Bump the earnings-watchlist version and delete cached payload keys."""
    bump_redis_cache_version(_VERSION_KEY, log_label=_LOG_LABEL)
    delete_redis_keys_with_prefix(
        _KEY_PREFIX,
        keep_keys=frozenset({_VERSION_KEY}),
        log_label=_LOG_LABEL,
    )


def _format_earnings_watchlist_companies_cache_key(location: LocationChoices) -> str:
    """Build a Redis key for one region's earnings watchlist companies payload."""
    fingerprint_digest = hashlib.sha256(location.value.encode("utf-8")).hexdigest()[:32]
    version = get_cache_version_for_earnings_watchlist()
    return f"{_KEY_PREFIX}:{version}:{fingerprint_digest}"


def get_cached_earnings_watchlist_companies(
    location: LocationChoices,
    adapter: TypeAdapter[T],
) -> T | None:
    """Fetch and validate cached earnings watchlist companies for one region."""
    return get_cached_json(
        _format_earnings_watchlist_companies_cache_key(location),
        adapter,
        log_label=_LOG_LABEL,
    )


def set_cached_earnings_watchlist_companies(
    location: LocationChoices,
    payload: T,
) -> None:
    """Store earnings watchlist companies for one region in Redis."""
    set_cached_json(
        _format_earnings_watchlist_companies_cache_key(location),
        payload,
        _TTL_SECONDS,
        log_label=_LOG_LABEL,
    )
