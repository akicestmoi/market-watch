"""Redis cache for computed central-bank probability matrices."""

import hashlib
from datetime import date, datetime

from pydantic import TypeAdapter

from central_banks_overview.models import CentralBankChoices, StirFuturesModel
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
)
from core.services.cache import (
    CACHE_TTL_SECONDS,
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME,
    VersionedRedisCacheName,
    VersionedRedisCacheNamespace,
    bump_versioned_redis_cache,
    get_cached_json,
    get_redis_cache_version,
    set_cached_json,
)

_NAMESPACE: VersionedRedisCacheNamespace = VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
    VersionedRedisCacheName.PROBABILITY_MATRIX
]
_TTL_SECONDS: int = CACHE_TTL_SECONDS
_PROBABILITY_MATRIX_ADAPTER: TypeAdapter[CentralBankProbabilityMatrix] = TypeAdapter[
    CentralBankProbabilityMatrix
](type=CentralBankProbabilityMatrix)


def _get_cache_version_for_probability_matrix() -> str:
    """Return the Redis version stamp for probability-matrix payloads.

    STIR / key-rate / meeting ingest bumps this stamp so matrices miss stale
    entries without recomputing fingerprints on every read.
    """
    return get_redis_cache_version(
        version_key=_NAMESPACE.version_key,
        log_label=_NAMESPACE.log_label,
    )


def bump_probability_matrix_cache() -> None:
    """Bump the probability-matrix version and delete cached payload keys."""
    bump_versioned_redis_cache(namespace=_NAMESPACE)


def build_probability_matrix_cache_fingerprint(
    central_bank: CentralBankChoices,
    target_date: date,
    meeting_dates: list[datetime],
    initial_base_rate: float,
    future_prices: list[StirFuturesModel],
) -> str:
    """Build a fingerprint from the inputs that determine a probability matrix."""
    meeting_tokens: list[str] = [
        meeting_date.date().isoformat() for meeting_date in meeting_dates
    ]
    future_price_tokens: list[str] = [
        (
            f"{future_price.short_name}:"
            f"{future_price.maturity or ''}:"
            f"{future_price.date.isoformat()}:"
            f"{future_price.price}"
        )
        for future_price in sorted(
            future_prices,
            key=lambda future_price: (
                future_price.short_name,
                future_price.maturity or "",
                future_price.date.isoformat(),
            ),
        )
    ]
    return (
        f"{central_bank.value}|{target_date.isoformat()}|"
        f"{','.join(meeting_tokens)}|{initial_base_rate}|"
        f"{','.join(future_price_tokens)}"
    )


def _format_probability_matrix_cache_key(fingerprint: str) -> str:
    """Build a Redis key for one computed probability matrix."""
    # Shorten the SHA-256 hex to 32 chars for a compact Redis key segment.
    fingerprint_digest: str = hashlib.sha256(
        data=fingerprint.encode(encoding="utf-8")
    ).hexdigest()[:32]
    version: str = _get_cache_version_for_probability_matrix()
    return f"{_NAMESPACE.key_prefix}:{version}:{fingerprint_digest}"


def get_cached_probability_matrix(
    fingerprint: str,
) -> CentralBankProbabilityMatrix | None:
    """Fetch and validate a cached probability matrix."""
    return get_cached_json(
        key=_format_probability_matrix_cache_key(fingerprint=fingerprint),
        adapter=_PROBABILITY_MATRIX_ADAPTER,
        log_label=_NAMESPACE.log_label,
    )


def set_cached_probability_matrix(
    fingerprint: str,
    payload: CentralBankProbabilityMatrix,
) -> None:
    """Store a computed probability matrix in Redis."""
    set_cached_json(
        key=_format_probability_matrix_cache_key(fingerprint=fingerprint),
        payload=payload,
        ttl_seconds=_TTL_SECONDS,
        log_label=_NAMESPACE.log_label,
    )
