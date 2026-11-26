"""Shared Redis client, JSON cache helpers, and TTL defaults."""

import json
import logging
from enum import Enum
from functools import lru_cache
from typing import TypeVar

import redis
from django.conf import settings
from pydantic import TypeAdapter, ValidationError

logger = logging.getLogger(__name__)

# Used by @ttl_cache scrapers and short-lived Redis helpers.
CACHE_MAXSIZE = 128  # Maximum number of cached entries per function
CACHE_TTL_SECONDS = 10 * 60  # Time-to-live: 10 minutes (600 seconds)
# Redis payloads for visualization pages (recap, charts, sector analysis, …).
UI_CACHE_TTL_SECONDS = 24 * 60 * 60  # Time-to-live: 1 day (86400 seconds)

CachedPayloadT = TypeVar("CachedPayloadT")


class RedisCacheLogLabel(str, Enum):
    """Log prefix for Redis cache helpers — one label per cache domain."""

    ECONOMIC_DISPLAY = "Economic display cache"
    SECTOR_ANALYSIS_PAGE = "Sector analysis page cache"
    EARNINGS_WATCHLIST_COMPANIES = "Earnings watchlist companies cache"
    PROBABILITY_MATRIX = "Probability matrix cache"
    ARTICLE_ANALYSIS = "Article analysis cache"


@lru_cache(maxsize=2)
def get_redis_client(*, decode_responses: bool = False) -> redis.Redis:
    """Return a shared Redis client for 'CELERY_BROKER_URL'.

    One client is memoized per 'decode_responses' value. Use
    'decode_responses=True' for JSON/string caches; leave False for binary
    lock tokens ('core.services.locks').
    """
    redis_client = redis.from_url(
        settings.CELERY_BROKER_URL,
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
        client = get_redis_client(decode_responses=True)
        raw_version = client.get(version_key)
    except Exception as exc:
        logger.warning("%s get failed: %s", log_label.value, exc)
        return "0"
    if raw_version is None:
        return "0"
    assert isinstance(
        raw_version, str
    ), f"Expected str from Redis GET, got {type(raw_version).__name__}"
    return raw_version


def bump_redis_cache_version(
    version_key: str,
    *,
    log_label: RedisCacheLogLabel,
) -> str:
    """Increment the cache version at 'version_key' and return the new value."""
    try:
        client = get_redis_client(decode_responses=True)
        new_version = client.incr(version_key)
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
    keys_to_keep = keep_keys or frozenset()
    deleted_count = 0
    try:
        client = get_redis_client(decode_responses=True)
        for redis_key in client.scan_iter(match=f"{key_prefix}:*", count=200):
            assert isinstance(
                redis_key, str
            ), f"Expected str from Redis SCAN, got {type(redis_key).__name__}"
            if redis_key in keys_to_keep:
                continue
            deleted = client.delete(redis_key)
            assert isinstance(
                deleted, int
            ), f"Expected int from Redis DELETE, got {type(deleted).__name__}"
            deleted_count += deleted
    except Exception as exc:
        logger.warning("%s delete-by-prefix failed: %s", log_label.value, exc)
        return 0
    return deleted_count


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
        client = get_redis_client(decode_responses=True)
        raw = client.get(key)
    except Exception as exc:
        logger.warning("%s get failed: %s", log_label.value, exc)
        return None
    if raw is None:
        return None
    assert isinstance(
        raw, str
    ), f"Expected str from Redis GET, got {type(raw).__name__}"
    try:
        return adapter.validate_python(json.loads(raw))
    except (TypeError, json.JSONDecodeError, ValidationError) as exc:
        logger.warning("%s payload invalid: %s", log_label.value, exc)
        return None


def set_cached_json(
    key: str,
    payload: CachedPayloadT,
    ttl_seconds: int,
    *,
    log_label: RedisCacheLogLabel,
) -> None:
    """Store 'payload' as JSON under 'key' with 'ttl_seconds'."""
    try:
        client = get_redis_client(decode_responses=True)
        client.setex(
            key,
            ttl_seconds,
            json.dumps(payload, ensure_ascii=False, default=str),
        )
    except Exception as exc:
        logger.warning("%s set failed: %s", log_label.value, exc)
