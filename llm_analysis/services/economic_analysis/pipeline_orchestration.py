"""Orchestrate economic-recap generation: build the context, write, save under lock."""

import logging

import redis.lock

from core.services.locks import release_redis_lock, try_acquire_redis_lock
from llm_analysis.llm.config import is_llm_configured
from llm_analysis.models import EconomicRecapModel
from llm_analysis.services.economic_analysis.context.economic_indicator.economic_recap_context import (
    EconomicRecapContext,
    build_economic_recap_context,
)
from llm_analysis.services.economic_analysis.economic_recap import (
    write_economic_recap,
)

logger: logging.Logger = logging.getLogger(name=__name__)

_LOCK_TIMEOUT_SECONDS: int = 900


def get_economic_recap_lock_key(
    *, location: str, horizon: str, year: int, quarter: int | None
) -> str:
    """Return the Redis lock key shared by the schedule and a manual generate."""
    quarter_label: str = "year" if quarter is None else str(quarter)
    return f"llm_analysis:economic_recap:{location}:{horizon}:{year}:{quarter_label}"


def generate_economic_recap(
    *,
    location: str,
    horizon: str,
    year: int,
    quarter: int | None,
) -> EconomicRecapModel:
    """Write one country's recap and save it only when every number check passes."""
    if not is_llm_configured():
        raise RuntimeError("OPENAI_API_KEY is not configured.")
    recap_context: EconomicRecapContext = build_economic_recap_context(
        location=location, year=year, quarter=quarter, horizon=horizon
    )
    return write_economic_recap(
        location=location,
        horizon=horizon,
        year=year,
        quarter=quarter,
        recap_context=recap_context,
    )


def generate_economic_recap_with_lock(
    *,
    location: str,
    horizon: str,
    year: int,
    quarter: int | None,
) -> EconomicRecapModel:
    """Generate one recap, refusing to overlap the schedule and a manual run."""
    lock_key: str = get_economic_recap_lock_key(
        location=location, horizon=horizon, year=year, quarter=quarter
    )
    lock: redis.lock.Lock | None = try_acquire_redis_lock(
        key=lock_key, timeout=_LOCK_TIMEOUT_SECONDS
    )
    if lock is None:
        raise RuntimeError(f"Economic recap lock is already held for {lock_key}.")
    try:
        return generate_economic_recap(
            location=location, horizon=horizon, year=year, quarter=quarter
        )
    finally:
        release_redis_lock(lock=lock, key=lock_key)
