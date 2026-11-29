"""Redis cache for computed central-bank probability matrices."""

import hashlib
from datetime import date, datetime
from typing import LiteralString

from pydantic import TypeAdapter

from central_banks_overview.models import CentralBankChoices, StirFuturesModel
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
)
from core.services.cache import (
    CACHE_TTL_SECONDS,
    RedisCacheLogLabel,
    bump_redis_cache_version,
    delete_redis_keys_with_prefix,
    get_cached_json,
    get_redis_cache_version,
    set_cached_json,
)

_KEY_PREFIX: LiteralString = "central_banks_overview:probability_matrix"
_VERSION_KEY: LiteralString = f"{_KEY_PREFIX}:version"
_TTL_SECONDS: int = CACHE_TTL_SECONDS
_LOG_LABEL: RedisCacheLogLabel = RedisCacheLogLabel.PROBABILITY_MATRIX
_PROBABILITY_MATRIX_ADAPTER: TypeAdapter[CentralBankProbabilityMatrix] = TypeAdapter[
    CentralBankProbabilityMatrix
](type=CentralBankProbabilityMatrix)


def get_cache_version_for_probability_matrix() -> str:
    """Return the Redis version stamp for probability-matrix payloads.

    STIR / key-rate / meeting ingest bumps this stamp so matrices miss stale
    entries without recomputing fingerprints on every read.
    """
    return get_redis_cache_version(version_key=_VERSION_KEY, log_label=_LOG_LABEL)


def bump_probability_matrix_cache() -> None:
    """Bump the probability-matrix version and delete cached payload keys."""
    bump_redis_cache_version(version_key=_VERSION_KEY, log_label=_LOG_LABEL)
    delete_redis_keys_with_prefix(
        key_prefix=_KEY_PREFIX,
        keep_keys=frozenset({_VERSION_KEY}),
        log_label=_LOG_LABEL,
    )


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
    version: str = get_cache_version_for_probability_matrix()
    return f"{_KEY_PREFIX}:{version}:{fingerprint_digest}"


def get_cached_probability_matrix(
    fingerprint: str,
) -> CentralBankProbabilityMatrix | None:
    """Fetch and validate a cached probability matrix."""
    return get_cached_json(
        key=_format_probability_matrix_cache_key(fingerprint=fingerprint),
        adapter=_PROBABILITY_MATRIX_ADAPTER,
        log_label=_LOG_LABEL,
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
        log_label=_LOG_LABEL,
    )
