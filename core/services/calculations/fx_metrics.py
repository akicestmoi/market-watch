"""FX peer-basket return analytics math (log return, mean / RMS / dispersion).

Callers supply levels or already-computed returns; app services map the result
into domain payloads.
"""

from math import log, sqrt
from typing import TypedDict


class FxCurrencyMetrics(TypedDict):
    """Mean / RMS / dispersion / coherence for an FX peer-return basket."""

    peer_count: int
    signed_strength: float | None
    rms_log: float | None
    dispersion: float | None
    directional_coherence: float | None


def calculate_log_return_pct(
    *,
    current_level: float,
    previous_level: float,
) -> float:
    """Return 100 * ln(current / previous) for positive levels."""
    return 100.0 * log(current_level / previous_level)


def get_empty_fx_currency_metrics(*, peer_count: int) -> FxCurrencyMetrics:
    """Return a null metrics payload when the peer basket is incomplete."""
    return FxCurrencyMetrics(
        peer_count=peer_count,
        signed_strength=None,
        rms_log=None,
        dispersion=None,
        directional_coherence=None,
    )


def calculate_fx_currency_metrics(
    *,
    returns: list[float],
) -> FxCurrencyMetrics:
    """Compute signed strength / RMS / dispersion / coherence for peer returns."""
    peer_count: int = len(returns)
    if peer_count == 0:
        return get_empty_fx_currency_metrics(peer_count=0)

    signed_strength: float = sum(returns) / peer_count
    rms_log: float = sqrt(sum(value**2 for value in returns) / peer_count)
    dispersion: float = sqrt(
        sum((value - signed_strength) ** 2 for value in returns) / peer_count
    )
    directional_coherence: float | None = (
        None if rms_log == 0.0 else signed_strength / rms_log
    )
    return FxCurrencyMetrics(
        peer_count=peer_count,
        signed_strength=signed_strength,
        rms_log=rms_log,
        dispersion=dispersion,
        directional_coherence=directional_coherence,
    )
