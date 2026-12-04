"""Generic magnitude stats: sample moments, z-score, and abs-move percentile."""

from enum import StrEnum
from math import sqrt
from typing import NamedTuple


class SampleMoments(NamedTuple):
    """Sample mean and sample standard deviation for a finite window."""

    mean: float
    std: float


def calculate_moments(*, values: list[float]) -> SampleMoments | None:
    """Return sample mean and sample stdev (N-1), or None when N < 2."""
    observation_count: int = len(values)
    if observation_count < 2:
        return None
    mean: float = sum(values) / observation_count
    squared_deviation_sum: float = sum((value - mean) ** 2 for value in values)
    std: float = sqrt(squared_deviation_sum / (observation_count - 1))
    return SampleMoments(mean=mean, std=std)


def calculate_z_score(
    *,
    current_value: float,
    historical_values: list[float],
) -> float | None:
    """Return the signed z-score of 'current_value' versus the sample.

    Returns None when the sample standard deviation is 0.
    """
    moments: SampleMoments | None = calculate_moments(values=historical_values)
    if moments is None or moments.std == 0.0:
        return None
    return (current_value - moments.mean) / moments.std


def calculate_absolute_percentile(
    *,
    current_value: float,
    historical_values: list[float],
) -> float | None:
    """Return the empirical percentile of abs(current) versus abs(history).

    Ties count as at most the current absolute value.
    """
    observation_count: int = len(historical_values)
    if observation_count == 0:
        return None
    absolute_current: float = abs(current_value)
    not_exceeding_count: int = sum(
        1
        for historical_value in historical_values
        if abs(historical_value) <= absolute_current
    )
    return 100.0 * not_exceeding_count / observation_count


class MagnitudeBand(StrEnum):
    """Shared magnitude band labels for z-score and abs-percentile reads."""

    ORDINARY = "ordinary"
    MODERATE = "moderate"
    NOTABLE = "notable"
    UNUSUAL = "unusual"
    EXCEPTIONAL = "exceptional"


def get_z_score_band(*, absolute_z_score: float) -> MagnitudeBand:
    """Map abs(z) onto a magnitude band."""
    if absolute_z_score < 1.0:
        return MagnitudeBand.ORDINARY
    if absolute_z_score < 1.5:
        return MagnitudeBand.MODERATE
    if absolute_z_score < 2.0:
        return MagnitudeBand.NOTABLE
    if absolute_z_score < 3.0:
        return MagnitudeBand.UNUSUAL
    return MagnitudeBand.EXCEPTIONAL


def get_absolute_percentile_band(
    *,
    absolute_percentile: float,
) -> MagnitudeBand:
    """Map abs-move percentile onto a magnitude band."""
    if absolute_percentile < 75.0:
        return MagnitudeBand.ORDINARY
    if absolute_percentile < 90.0:
        return MagnitudeBand.MODERATE
    if absolute_percentile < 95.0:
        return MagnitudeBand.NOTABLE
    if absolute_percentile < 99.0:
        return MagnitudeBand.UNUSUAL
    return MagnitudeBand.EXCEPTIONAL
