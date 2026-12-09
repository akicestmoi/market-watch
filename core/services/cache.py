"""Shared Redis client, JSON cache helpers, and TTL defaults."""

import json
import logging
from enum import StrEnum
from functools import lru_cache
from typing import NamedTuple, TypedDict, TypeVar

import redis
from django.conf import settings
from pydantic import TypeAdapter, ValidationError

logger: logging.Logger = logging.getLogger(name=__name__)

# Used by @ttl_cache scrapers and short-lived Redis helpers.
CACHE_MAXSIZE: int = 128  # Maximum number of cached entries per function
CACHE_TTL_SECONDS: int = 10 * 60  # Time-to-live: 10 minutes (600 seconds)
# Redis payloads for visualization pages (recap, charts, sector analysis, …).
UI_CACHE_TTL_SECONDS: int = 24 * 60 * 60  # Time-to-live: 1 day (86400 seconds)

# TypeVars must stay unannotated — `name: TypeVar = TypeVar(...)` makes pyright
# treat the name as the TypeVar class instead of a type variable.
CachedPayloadT = TypeVar(name="CachedPayloadT")


class RedisCacheLogLabel(StrEnum):
    """Log prefix for Redis cache helpers — one label per cache domain."""

    MARKET_PRICE_DISPLAY = "Market price display cache"
    EARNINGS_WATCHLIST_COMPANIES = "Earnings watchlist companies cache"
    SECTOR_ANALYSIS_PAGE = "Sector analysis page cache"
    BOND_MARKET_PAGE = "Bond market page cache"
    ECONOMIC_EVENTS_PAGE = "Economic events page cache"
    ECONOMIC_DATA_DISPLAY = "Economic data display cache"
    CENTRAL_BANKS_RECAP_PAGE = "Central banks recap page cache"
    PROBABILITY_MATRIX = "Probability matrix cache"
    ARTICLE_ANALYSIS = "Article analysis cache"


class VersionedRedisCacheName(StrEnum):
    """Closed set of version-stamped Redis cache namespaces."""

    MARKET_PRICE_DISPLAY = "market_price_display"
    EARNINGS_WATCHLIST_COMPANIES = "earnings_watchlist_companies"
    SECTOR_ANALYSIS_PAGE = "sector_analysis_page"
    BOND_MARKET_PAGE = "bond_market_page"
    ECONOMIC_EVENTS_PAGE = "economic_events_page"
    ECONOMIC_DATA_DISPLAY = "economic_data_display"
    CENTRAL_BANKS_RECAP_PAGE = "central_banks_recap_page"
    PROBABILITY_MATRIX = "probability_matrix"


class VersionedRedisCacheNamespace(NamedTuple):
    """Key prefix and log label for one version-stamped Redis cache."""

    name: VersionedRedisCacheName
    key_prefix: str
    log_label: RedisCacheLogLabel

    @property
    def version_key(self) -> str:
        """Redis key that holds the integer version stamp for this namespace."""
        return f"{self.key_prefix}:version"


VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME: dict[
    VersionedRedisCacheName, VersionedRedisCacheNamespace
] = {
    VersionedRedisCacheName.MARKET_PRICE_DISPLAY: VersionedRedisCacheNamespace(
        name=VersionedRedisCacheName.MARKET_PRICE_DISPLAY,
        key_prefix="data_visualization:market_price_display",
        log_label=RedisCacheLogLabel.MARKET_PRICE_DISPLAY,
    ),
    VersionedRedisCacheName.EARNINGS_WATCHLIST_COMPANIES: (
        VersionedRedisCacheNamespace(
            name=VersionedRedisCacheName.EARNINGS_WATCHLIST_COMPANIES,
            key_prefix="market_overview:earnings_watchlist_companies",
            log_label=RedisCacheLogLabel.EARNINGS_WATCHLIST_COMPANIES,
        )
    ),
    VersionedRedisCacheName.SECTOR_ANALYSIS_PAGE: VersionedRedisCacheNamespace(
        name=VersionedRedisCacheName.SECTOR_ANALYSIS_PAGE,
        key_prefix="data_visualization:sector_analysis_page",
        log_label=RedisCacheLogLabel.SECTOR_ANALYSIS_PAGE,
    ),
    VersionedRedisCacheName.BOND_MARKET_PAGE: VersionedRedisCacheNamespace(
        name=VersionedRedisCacheName.BOND_MARKET_PAGE,
        key_prefix="data_visualization:bond_market_page",
        log_label=RedisCacheLogLabel.BOND_MARKET_PAGE,
    ),
    VersionedRedisCacheName.ECONOMIC_EVENTS_PAGE: VersionedRedisCacheNamespace(
        name=VersionedRedisCacheName.ECONOMIC_EVENTS_PAGE,
        key_prefix="data_visualization:economic_events_page",
        log_label=RedisCacheLogLabel.ECONOMIC_EVENTS_PAGE,
    ),
    VersionedRedisCacheName.ECONOMIC_DATA_DISPLAY: VersionedRedisCacheNamespace(
        name=VersionedRedisCacheName.ECONOMIC_DATA_DISPLAY,
        key_prefix="data_visualization:economic_data_display",
        log_label=RedisCacheLogLabel.ECONOMIC_DATA_DISPLAY,
    ),
    VersionedRedisCacheName.CENTRAL_BANKS_RECAP_PAGE: VersionedRedisCacheNamespace(
        name=VersionedRedisCacheName.CENTRAL_BANKS_RECAP_PAGE,
        key_prefix="data_visualization:central_banks_recap_page",
        log_label=RedisCacheLogLabel.CENTRAL_BANKS_RECAP_PAGE,
    ),
    VersionedRedisCacheName.PROBABILITY_MATRIX: VersionedRedisCacheNamespace(
        name=VersionedRedisCacheName.PROBABILITY_MATRIX,
        key_prefix="central_banks_overview:probability_matrix",
        log_label=RedisCacheLogLabel.PROBABILITY_MATRIX,
    ),
}

# Usage of tuple: fixed fleet order for bump-all (matches VersionedRedisCacheName).
VERSIONED_REDIS_CACHE_NAMESPACES: tuple[VersionedRedisCacheNamespace, ...] = tuple(
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[name] for name in VersionedRedisCacheName
)


class VersionedRedisCacheBumpResult(TypedDict):
    """One namespace after a version bump."""

    name: str
    version: str


@lru_cache(maxsize=2)
def get_redis_client(*, decode_responses: bool = False) -> redis.Redis:
    """Return a shared Redis client for 'CELERY_BROKER_URL'.

    One client is memoized per 'decode_responses' value. Use
    'decode_responses=True' for JSON/string caches; leave False for binary
    lock tokens ('core.services.locks').
    """
    # redis-py: from_url URL/kwargs are loosely typed in the published package.
    redis_client: redis.Redis = redis.from_url(  # pyright: ignore[reportUnknownMemberType]
        url=settings.CELERY_BROKER_URL,
        decode_responses=decode_responses,
    )
    if not redis_client:
        raise ValueError("Failed to create Redis client")
    return redis_client


def get_redis_cache_version(
    version_key: str,
    *,
    log_label: RedisCacheLogLabel,
) -> str:
    """Return the integer cache version stored at 'version_key', or '0'."""
    try:
        client: redis.Redis = get_redis_client(decode_responses=True)
        raw_version: object = client.get(name=version_key)
    except Exception as exc:
        logger.warning("%s get failed: %s", log_label.value, exc)
        return "0"
    if raw_version is None:
        return "0"
    if isinstance(raw_version, bytes):
        return raw_version.decode(encoding="utf-8")
    return str(raw_version)


def bump_redis_cache_version(
    version_key: str,
    *,
    log_label: RedisCacheLogLabel,
) -> str:
    """Increment the cache version at 'version_key' and return the new value."""
    try:
        client: redis.Redis = get_redis_client(decode_responses=True)
        new_version: object = client.incr(name=version_key)
    except Exception as exc:
        logger.warning("%s bump failed: %s", log_label.value, exc)
        return "0"
    return str(new_version)


def delete_redis_keys_with_prefix(
    key_prefix: str,
    *,
    keep_keys: frozenset[str] | None = None,
    log_label: RedisCacheLogLabel,
) -> int:
    """Delete Redis keys under 'key_prefix:*', keeping any keys in 'keep_keys'.

    Returns how many keys were deleted. Failures are logged and treated as zero
    deletes so callers can still bump versions.
    """
    keys_to_keep: frozenset[str] = keep_keys or frozenset()
    deleted_count: int = 0
    try:
        client: redis.Redis = get_redis_client(decode_responses=True)
        # redis-py: scan_iter yields Unknown in published types (no tighter stub).
        for redis_key_raw in client.scan_iter(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
            match=f"{key_prefix}:*",
            count=200,
        ):
            if isinstance(redis_key_raw, bytes):
                key_text: str = redis_key_raw.decode(encoding="utf-8")
            elif isinstance(redis_key_raw, str):
                key_text = redis_key_raw
            else:
                # redis-py: non-bytes/str SCAN keys are still Unknown in stubs.
                key_text = str(redis_key_raw)  # pyright: ignore[reportUnknownArgumentType]
            if key_text in keys_to_keep:
                continue
            deleted: object = client.delete(key_text)
            if isinstance(deleted, int):
                deleted_count += deleted
            else:
                deleted_count += int(str(deleted))
    except Exception as exc:
        logger.warning("%s delete-by-prefix failed: %s", log_label.value, exc)
        return 0
    return deleted_count


def bump_versioned_redis_cache(
    *,
    namespace: VersionedRedisCacheNamespace,
) -> str:
    """Bump one version-stamped cache and delete its payload keys.

    Returns the new version stamp (or '0' when Redis bump fails).
    """
    new_version: str = bump_redis_cache_version(
        version_key=namespace.version_key,
        log_label=namespace.log_label,
    )
    delete_redis_keys_with_prefix(
        key_prefix=namespace.key_prefix,
        keep_keys=frozenset({namespace.version_key}),
        log_label=namespace.log_label,
    )
    return new_version


def bump_all_versioned_redis_caches() -> list[VersionedRedisCacheBumpResult]:
    """Bump every registered version-stamped Redis cache and return the new stamps."""
    bump_results: list[VersionedRedisCacheBumpResult] = []
    for namespace in VERSIONED_REDIS_CACHE_NAMESPACES:
        bump_results.append(
            VersionedRedisCacheBumpResult(
                name=namespace.name.value,
                version=bump_versioned_redis_cache(namespace=namespace),
            )
        )
    return bump_results


def get_cached_json(
    key: str,
    adapter: TypeAdapter[CachedPayloadT],
    *,
    log_label: RedisCacheLogLabel,
) -> CachedPayloadT | None:
    """Fetch a Redis JSON string and validate it with 'adapter'.

    Returns 'None' on miss, Redis errors, or invalid payloads.
    """
    try:
        client: redis.Redis = get_redis_client(decode_responses=True)
        raw: object = client.get(name=key)
    except Exception as exc:
        logger.warning("%s get failed: %s", log_label.value, exc)
        return None
    if raw is None:
        return None
    raw_text: str = raw.decode(encoding="utf-8") if isinstance(raw, bytes) else str(raw)
    try:
        return adapter.validate_python(json.loads(raw_text))
    except (TypeError, json.JSONDecodeError, ValidationError) as exc:
        logger.warning("%s payload invalid: %s", log_label.value, exc)
        return None


def set_cached_json(
    key: str,
    payload: CachedPayloadT,
    ttl_seconds: int,
    *,
    log_label: RedisCacheLogLabel,
) -> CachedPayloadT:
    """Store 'payload' as JSON under 'key' with 'ttl_seconds' and return it."""
    try:
        client: redis.Redis = get_redis_client(decode_responses=True)
        client.setex(
            name=key,
            time=ttl_seconds,
            value=json.dumps(
                obj=payload,
                ensure_ascii=False,
                default=str,
            ),
        )
    except Exception as exc:
        logger.warning("%s set failed: %s", log_label.value, exc)
    return payload
