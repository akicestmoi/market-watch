"""Magnitude stats, correlations, and a simple regression with Newey-West errors.

Lead-lag uses Corr(left at t, right at t+k). A positive lag means the left series
comes first. Newey-West uses the Bartlett kernel and no finite-sample correction.
The bandwidth is floor(4 × (N / 100) ^ (2/9)).
"""

from enum import StrEnum
from math import floor, sqrt
from typing import NamedTuple

import numpy as np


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


def calculate_median(*, values: list[float]) -> float | None:
    """Return the median of 'values', or None when the list is empty."""
    if not values:
        return None
    ordered: list[float] = sorted(values)
    count: int = len(ordered)
    middle: int = count // 2
    if count % 2 == 1:
        # The middle of a sorted odd-length list is the median.
        return ordered[middle]
    # An even-length sorted list has no single center, so average the two central values.
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def calculate_empirical_percentile(
    *, current_value: float, historical_values: list[float]
) -> float | None:
    """Return the percentile of 'current_value' against history, with ties counted as half.

    'current_value' is not part of 'historical_values'. Returns None when history is empty.
    """
    observation_count: int = len(historical_values)
    if observation_count == 0:
        return None
    below_count: int = sum(1 for value in historical_values if value < current_value)
    tie_count: int = sum(1 for value in historical_values if value == current_value)
    return 100.0 / observation_count * (below_count + 0.5 * tie_count)


def calculate_robust_z_score(
    *, current_value: float, historical_values: list[float]
) -> float | None:
    """Return a median/MAD z-score, or None when history is empty or the MAD is zero."""
    median: float | None = calculate_median(values=historical_values)
    if median is None:
        return None
    deviations: list[float] = [abs(value - median) for value in historical_values]
    mad: float | None = calculate_median(values=deviations)
    if mad is None or mad == 0:
        return None
    return 0.67449 * (current_value - median) / mad


def count_trailing_values_below(*, values: list[float], threshold: float) -> int:
    """Count values at the end of the series that are strictly below 'threshold'."""
    streak: int = 0
    for value in reversed(values):
        if value >= threshold:
            break
        streak += 1
    return streak


def calculate_cusum_shift(*, values: list[float], minimum_sample: int) -> float | None:
    """Return the largest absolute cumulative departure from the sample mean.

    Returns None when the series is shorter than 'minimum_sample'.
    """
    if minimum_sample <= 0 or len(values) < minimum_sample:
        return None
    mean: float = sum(values) / len(values)
    cumulative: float = 0.0
    largest_abs: float = 0.0
    for value in values:
        cumulative += value - mean
        largest_abs = max(largest_abs, abs(cumulative))
    return largest_abs


class LagCorrelation(NamedTuple):
    """Correlation at one lag on the shared estimation sample."""

    lag: int
    correlation: float | None
    sample_size: int


class SimpleRegression(NamedTuple):
    """One fitted line, its fit, and the slope's Newey-West standard error."""

    intercept: float
    slope: float
    r_squared: float
    adjusted_r_squared: float
    standard_error: float
    bandwidth: int
    residuals: list[float]


def calculate_pearson_correlation(
    *, left: list[float], right: list[float]
) -> float | None:
    """Return the Pearson correlation, or None when a series has no variation."""
    count: int = len(left)
    if count < 2 or len(right) != count:
        return None
    mean_left: float = sum(left) / count
    mean_right: float = sum(right) / count
    left_gaps: list[float] = [value - mean_left for value in left]
    right_gaps: list[float] = [value - mean_right for value in right]
    left_square: float = sum(gap * gap for gap in left_gaps)
    right_square: float = sum(gap * gap for gap in right_gaps)
    if left_square == 0 or right_square == 0:
        return None
    covariance: float = sum(
        left_gap * right_gap
        for left_gap, right_gap in zip(left_gaps, right_gaps, strict=True)
    )
    return covariance / sqrt(left_square * right_square)


def _list_average_ranks(*, values: list[float]) -> list[float]:
    """Return 1-based average ranks. Tied values share the average rank."""
    order: list[int] = sorted(range(len(values)), key=lambda index: values[index])
    ranks: list[float] = [0.0] * len(values)
    start: int = 0
    while start < len(order):
        end: int = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        average_rank: float = (start + 1 + end + 1) / 2.0
        for position in range(start, end + 1):
            ranks[order[position]] = average_rank
        start = end + 1
    return ranks


def calculate_spearman_correlation(
    *, left: list[float], right: list[float]
) -> float | None:
    """Return the Pearson correlation of average ranks."""
    if len(left) != len(right):
        return None
    return calculate_pearson_correlation(
        left=_list_average_ranks(values=left),
        right=_list_average_ranks(values=right),
    )


def list_cross_correlations(
    *, left: list[float], right: list[float], max_lag: int
) -> list[LagCorrelation] | None:
    """Correlate the left series with the right series shifted by each lag.

    The index set is the same for every lag, so a larger correlation is not an
    accident of a different sample. Returns None when that shared sample is too short.
    """
    count: int = len(left)
    if max_lag < 0 or len(right) != count or count - 2 * max_lag < 3:
        return None
    correlations: list[LagCorrelation] = []
    # The first max_lag and last max_lag points cannot be paired at every lag.
    start: int = max_lag
    stop: int = count - max_lag
    for lag in range(-max_lag, max_lag + 1):
        lagged_left: list[float] = left[start:stop]
        lagged_right: list[float] = right[start + lag : stop + lag]
        correlations.append(
            LagCorrelation(
                lag=lag,
                correlation=calculate_pearson_correlation(
                    left=lagged_left, right=lagged_right
                ),
                sample_size=stop - start,
            )
        )
    return correlations


def _get_hac_slope_error(
    *, explanatory: list[float], residuals: list[float]
) -> tuple[float, int] | None:
    """Return the Newey-West standard error of the slope and the bandwidth used."""
    # Usage of tuple: fixed (standard_error, bandwidth) pair for one private caller.
    count: int = len(explanatory)
    bandwidth: int = floor(4.0 * (count / 100.0) ** (2.0 / 9.0))
    design: np.ndarray = np.column_stack(
        (np.ones(shape=count), np.asarray(a=explanatory, dtype=float))
    )
    scaled_rows: np.ndarray = design * np.asarray(a=residuals, dtype=float)[:, None]
    try:
        inverse_cross: np.ndarray = np.linalg.inv(design.T @ design)
    except np.linalg.LinAlgError:
        return None
    meat: np.ndarray = scaled_rows.T @ scaled_rows
    for lag in range(1, bandwidth + 1):
        weight: float = 1.0 - lag / (bandwidth + 1.0)
        gamma: np.ndarray = scaled_rows[lag:].T @ scaled_rows[:-lag]
        meat = meat + weight * (gamma + gamma.T)
    covariance: np.ndarray = inverse_cross @ meat @ inverse_cross
    slope_variance: float = float(covariance[1, 1])
    if slope_variance < 0:
        return None
    return sqrt(slope_variance), bandwidth


def calculate_r_squared(*, actual: list[float], fitted: list[float]) -> float | None:
    """Return the share of variation the fitted values account for.

    Returns 1 when the actual series is flat and the fit matches it exactly.
    Returns None when the actual series is flat but the fit does not match.
    """
    count: int = len(actual)
    mean_actual: float = sum(actual) / count
    total_sum_squares: float = sum((value - mean_actual) ** 2 for value in actual)
    residual_sum_squares: float = sum(
        (value - fitted_value) ** 2
        for value, fitted_value in zip(actual, fitted, strict=True)
    )
    if total_sum_squares == 0:
        return 1.0 if residual_sum_squares == 0 else None
    return 1.0 - residual_sum_squares / total_sum_squares


def calculate_simple_regression(
    *, explanatory: list[float], dependent: list[float]
) -> SimpleRegression | None:
    """Fit dependent = intercept + slope × explanatory, with a Newey-West slope error."""
    count: int = len(explanatory)
    if count < 3 or len(dependent) != count:
        return None
    mean_explanatory: float = sum(explanatory) / count
    mean_dependent: float = sum(dependent) / count
    explanatory_square: float = sum(
        (value - mean_explanatory) ** 2 for value in explanatory
    )
    if explanatory_square == 0:
        return None
    slope: float = (
        sum(
            (explanatory_value - mean_explanatory) * (dependent_value - mean_dependent)
            for explanatory_value, dependent_value in zip(
                explanatory, dependent, strict=True
            )
        )
        / explanatory_square
    )
    intercept: float = mean_dependent - slope * mean_explanatory
    residuals: list[float] = [
        dependent_value - (intercept + slope * explanatory_value)
        for explanatory_value, dependent_value in zip(
            explanatory, dependent, strict=True
        )
    ]
    fitted: list[float] = [
        intercept + slope * explanatory_value for explanatory_value in explanatory
    ]
    r_squared: float | None = calculate_r_squared(actual=dependent, fitted=fitted)
    if r_squared is None:
        return None
    adjusted_r_squared: float = 1.0 - (1.0 - r_squared) * (count - 1) / (count - 2)
    hac: tuple[float, int] | None = _get_hac_slope_error(
        explanatory=explanatory, residuals=residuals
    )
    if hac is None:
        return None
    standard_error, bandwidth = hac
    return SimpleRegression(
        intercept=intercept,
        slope=slope,
        r_squared=r_squared,
        adjusted_r_squared=adjusted_r_squared,
        standard_error=standard_error,
        bandwidth=bandwidth,
        residuals=residuals,
    )
