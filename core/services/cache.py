"""Shared Redis client, JSON cache helpers, and TTL defaults."""

import json
import logging
from enum import StrEnum
from functools import lru_cache
from typing import TypeVar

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
    payload: object,
    ttl_seconds: int,
    *,
    log_label: RedisCacheLogLabel,
) -> None:
    """Store 'payload' as JSON under 'key' with 'ttl_seconds'."""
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
