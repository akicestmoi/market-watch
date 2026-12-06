"""Generic dated time-series math used across apps.

Includes change formulas, directional streaks, trend fits, and builders that
walk dated points. No domain modes, GDP rules, or publication-frequency enums
live here.
"""

import math
from datetime import date
from enum import IntEnum, StrEnum
from typing import NamedTuple

from dateutil.relativedelta import relativedelta

from core.services.calculations.statistical_analysis import calculate_r_squared

# A change inside this band is neutral. Zero keeps a genuine zero from counting as a rise.
STREAK_TOLERANCE: float = 0.0


class ValueChangeType(StrEnum):
    """Which change metric 'calculate_value_change' should compute."""

    ABSOLUTE = "absolute"
    PERCENT = "percent"
    BPS = "bps"
    ANNUALIZED_PERCENT = "annualized_percent"


def calculate_value_change(
    current: float | None,
    previous: float | None,
    value_change_type: ValueChangeType,
    annualized_ratio: float | None = None,
) -> float | None:
    """Compute one change metric from 'previous' to 'current'.

    Period labels (DoD / WoW / MoM / QoQ / QoQy / YoY) are caller concerns: pick
    the comparison value and 'value_change_type'. Returns None when either
    input is None. Use 'ABSOLUTE' or 'BPS' when levels can be negative (for
    example confidence indicators).

    - 'ABSOLUTE' — 'current - previous'
    - 'PERCENT' — '(absolute / previous) * 100'. Returns None when either
      level is negative or 'previous' is 0.
    - 'BPS' — 'absolute * 100' (yields quoted in percent)
    - 'ANNUALIZED_PERCENT' — '((current / previous) ** annualized_ratio - 1) *
      100'. A decline (0 < current/previous < 1) stays negative after
      annualizing. Returns None when either level is negative or
      'previous' is 0. Raises 'ValueError' when 'annualized_ratio' is
      missing or not positive, or 'current/previous' is not strictly
      positive.

    To annualize an already-computed period percent change, pass
    'current=1 + percent / 100', 'previous=1', and
    'annualized_ratio=periods_per_year'. For a compound annual pace between two
    levels, pass 'annualized_ratio=1 / elapsed_years'.
    """
    if current is None or previous is None:
        return None
    absolute: float = current - previous
    match value_change_type:
        case ValueChangeType.ABSOLUTE:
            return absolute
        case ValueChangeType.BPS:
            return absolute * 100
        case ValueChangeType.PERCENT:
            if current < 0 or previous <= 0:
                return None
            return (absolute / previous) * 100
        case ValueChangeType.ANNUALIZED_PERCENT:
            if annualized_ratio is None or annualized_ratio <= 0:
                raise ValueError(
                    f"{ValueChangeType.ANNUALIZED_PERCENT.name} needs a "
                    "positive annualized_ratio "
                    f"(annualized_ratio={annualized_ratio!r})."
                )
            if current < 0 or previous <= 0:
                return None
            ratio: float = current / previous
            # Gross factor must be > 0 for real exponentiation; the annualized
            # result itself is negative whenever that factor is below 1.
            if ratio <= 0:
                return None
            return ((ratio**annualized_ratio) - 1) * 100


class DirectionalStreak(NamedTuple):
    """The run of one sign that ends on the last observation."""

    direction: int
    length: int


class DirectionalBreadth(NamedTuple):
    """Shares of positive, negative, and neutral values in one window."""

    positive_share: float
    negative_share: float
    neutral_share: float
    valid_count: int
    expected_count: int


def get_change_sign(*, value: float, tolerance: float = STREAK_TOLERANCE) -> int:
    """Return 1, -1, or 0 when 'value' is above, below, or inside the tolerance."""
    if value > tolerance:
        return 1
    if value < -tolerance:
        return -1
    return 0


def calculate_directional_streak(
    *, values: list[float | None], tolerance: float = STREAK_TOLERANCE
) -> DirectionalStreak | None:
    """Count the trailing run that shares the last observation's sign.

    A None stops the run. The last value must be present. A neutral last value
    returns direction 0 and the length of the trailing neutral run.
    """
    if not values or values[-1] is None:
        return None
    # The series is oldest-first, so the last value is the current observation.
    current_sign: int = get_change_sign(value=values[-1], tolerance=tolerance)
    length: int = 0
    for value in reversed(values):
        if (
            value is None
            or get_change_sign(value=value, tolerance=tolerance) != current_sign
        ):
            break
        length += 1
    return DirectionalStreak(direction=current_sign, length=length)


def calculate_directional_breadth(
    *, values: list[float | None], tolerance: float = STREAK_TOLERANCE
) -> DirectionalBreadth | None:
    """Return the sign shares of the valid values. None entries stay out of the shares."""
    expected_count: int = len(values)
    valid_values: list[float] = [value for value in values if value is not None]
    valid_count: int = len(valid_values)
    if expected_count == 0 or valid_count == 0:
        return None
    positive_count: int = sum(
        1
        for value in valid_values
        if get_change_sign(value=value, tolerance=tolerance) == 1
    )
    negative_count: int = sum(
        1
        for value in valid_values
        if get_change_sign(value=value, tolerance=tolerance) == -1
    )
    neutral_count: int = valid_count - positive_count - negative_count
    return DirectionalBreadth(
        positive_share=100.0 * positive_count / valid_count,
        negative_share=100.0 * negative_count / valid_count,
        neutral_share=100.0 * neutral_count / valid_count,
        valid_count=valid_count,
        expected_count=expected_count,
    )


class LogLinearFit(NamedTuple):
    """Ordinary least squares of the log level on a time index that starts at zero."""

    intercept: float
    slope: float
    r_squared: float
    annualized_percent: float


class LinearFit(NamedTuple):
    """Ordinary least squares of a level on a time index that starts at zero."""

    intercept: float
    slope: float
    r_squared: float
    annual_change: float


def calculate_log_linear_fit(
    *, values_oldest_first: list[float], periods_per_year: int
) -> LogLinearFit | None:
    """Fit ln(level) on time for a strictly positive sample of at least three points."""
    if (
        len(values_oldest_first) < 3
        or any(value <= 0 for value in values_oldest_first)
        or periods_per_year <= 0
    ):
        return None
    count: int = len(values_oldest_first)
    mean_time: float = (count - 1) / 2.0
    logs: list[float] = [math.log(value) for value in values_oldest_first]
    mean_log: float = sum(logs) / count
    numerator: float = 0.0
    denominator: float = 0.0
    for index, log_value in enumerate(logs):
        time_gap: float = index - mean_time
        numerator += time_gap * (log_value - mean_log)
        denominator += time_gap * time_gap
    if denominator == 0:
        return None
    slope: float = numerator / denominator
    intercept: float = mean_log - slope * mean_time
    fitted: list[float] = [intercept + slope * index for index in range(count)]
    r_squared: float | None = calculate_r_squared(actual=logs, fitted=fitted)
    if r_squared is None:
        return None
    annualized_percent: float = 100.0 * (math.exp(periods_per_year * slope) - 1.0)
    return LogLinearFit(
        intercept=intercept,
        slope=slope,
        r_squared=r_squared,
        annualized_percent=annualized_percent,
    )


def calculate_extrapolated_log_level(*, fit: LogLinearFit, time_index: float) -> float:
    """Return the positive level the log-linear fit implies at 'time_index'."""
    return math.exp(fit.intercept + fit.slope * time_index)


def calculate_log_linear_annualized_percent(
    *, values_oldest_first: list[float], periods_per_year: int
) -> float | None:
    """Return annualized percent growth from a log-linear fit on 'values_oldest_first'.

    Needs at least three strictly positive observations and a positive 'periods_per_year'.
    """
    fit: LogLinearFit | None = calculate_log_linear_fit(
        values_oldest_first=values_oldest_first,
        periods_per_year=periods_per_year,
    )
    if fit is None:
        return None
    return fit.annualized_percent


def calculate_linear_fit(
    *, values_oldest_first: list[float], periods_per_year: int
) -> LinearFit | None:
    """Fit a level on time. Use this for a rate or a balance, not a trending index."""
    count: int = len(values_oldest_first)
    if count < 3 or periods_per_year <= 0:
        return None
    mean_time: float = (count - 1) / 2.0
    mean_value: float = sum(values_oldest_first) / count
    numerator: float = 0.0
    denominator: float = 0.0
    for index, value in enumerate(values_oldest_first):
        time_gap: float = index - mean_time
        numerator += time_gap * (value - mean_value)
        denominator += time_gap * time_gap
    if denominator == 0:
        return None
    slope: float = numerator / denominator
    intercept: float = mean_value - slope * mean_time
    fitted: list[float] = [intercept + slope * index for index in range(count)]
    r_squared: float | None = calculate_r_squared(
        actual=values_oldest_first, fitted=fitted
    )
    if r_squared is None:
        return None
    return LinearFit(
        intercept=intercept,
        slope=slope,
        r_squared=r_squared,
        annual_change=periods_per_year * slope,
    )


class TimeSeriesPoint(NamedTuple):
    """One dated level in a time series."""

    period: date
    value: float


class YearToDateStep(IntEnum):
    """Calendar-month gap between successive year-to-date ladder periods."""

    MONTHLY = 1
    QUARTERLY = 3
    ANNUAL = 12


def scale_value_by_thousand_powers(value: float, *, power_difference: int) -> float:
    """Scale 'value' by 1000 raised to 'power_difference' (e.g. M→B is -1)."""
    return value * (1000.0**power_difference)


def convert_annualized_levels_to_period_amounts(
    points: list[TimeSeriesPoint],
    *,
    periods_per_year: int,
) -> list[TimeSeriesPoint]:
    """Turn annualized (e.g. SAAR) levels into one-period amounts."""
    if periods_per_year <= 0:
        return points
    return [
        TimeSeriesPoint(period=point.period, value=point.value / periods_per_year)
        for point in points
    ]


def build_percent_change_vs_lookback_period(
    points: list[TimeSeriesPoint],
    *,
    lookback_months: int,
    annualized_ratio: float | None = None,
) -> list[TimeSeriesPoint]:
    """Return percent change vs the calendar period 'lookback_months' earlier.

    When 'annualized_ratio' is set, use compounded annualized percent change.
    Points without a matching prior period are dropped. Invalid levels raise
    through 'calculate_value_change'.
    """
    if not points or lookback_months <= 0:
        return []
    ordered_points: list[TimeSeriesPoint] = sorted(
        points, key=lambda point: point.period
    )
    # Usage of dict: keys are observation periods; values are raw levels.
    value_by_period: dict[date, float] = {
        point.period: point.value for point in ordered_points
    }
    changed_points: list[TimeSeriesPoint] = []
    for current_point in ordered_points:
        prior_period: date = current_point.period + relativedelta(
            months=-lookback_months
        )
        prior_value: float | None = value_by_period.get(prior_period)
        if prior_value is None:
            continue
        value_change_type: ValueChangeType = (
            ValueChangeType.ANNUALIZED_PERCENT
            if annualized_ratio is not None
            else ValueChangeType.PERCENT
        )
        change: float | None = calculate_value_change(
            current=current_point.value,
            previous=prior_value,
            value_change_type=value_change_type,
            annualized_ratio=annualized_ratio,
        )
        if change is None:
            raise ValueError(
                "Lookback percent change could not be computed "
                f"(period={current_point.period!r}, "
                f"current={current_point.value!r}, previous={prior_value!r})."
            )
        changed_points.append(
            TimeSeriesPoint(period=current_point.period, value=change)
        )
    return changed_points


def sum_points_by_calendar_year(
    points: list[TimeSeriesPoint],
    *,
    required_observations: int | None = None,
) -> list[TimeSeriesPoint]:
    """Sum intra-year observations into one January-1 total per calendar year.

    When 'required_observations' is set, incomplete years are dropped.
    """
    # Usage of dict: calendar year → summed level across periods in that year.
    total_by_year: dict[int, float] = {}
    # Usage of dict: calendar year → number of intra-year observations summed.
    observation_count_by_year: dict[int, int] = {}
    for point in points:
        total_by_year[point.period.year] = (
            total_by_year.get(point.period.year, 0.0) + point.value
        )
        observation_count_by_year[point.period.year] = (
            observation_count_by_year.get(point.period.year, 0) + 1
        )
    return [
        TimeSeriesPoint(
            period=date(year=year, month=1, day=1),
            value=year_total,
        )
        for year, year_total in sorted(total_by_year.items())
        if required_observations is None
        or observation_count_by_year[year] >= required_observations
    ]


def average_points_by_calendar_year(
    points: list[TimeSeriesPoint],
    *,
    required_observations: int | None = None,
) -> list[TimeSeriesPoint]:
    """Average intra-year observations into one January-1 value per calendar year."""
    # Usage of dict: calendar year → number of intra-year observations.
    observation_count_by_year: dict[int, int] = {}
    for point in points:
        observation_count_by_year[point.period.year] = (
            observation_count_by_year.get(point.period.year, 0) + 1
        )
    return [
        TimeSeriesPoint(
            period=year_total_point.period,
            value=(
                year_total_point.value
                / observation_count_by_year[year_total_point.period.year]
            ),
        )
        for year_total_point in sum_points_by_calendar_year(
            points=points,
            required_observations=required_observations,
        )
    ]


def build_ratio_percent_time_series(
    numerator_points: list[TimeSeriesPoint],
    denominator_points: list[TimeSeriesPoint],
) -> list[TimeSeriesPoint]:
    """Return numerator / denominator × 100 on shared observation periods."""
    # Usage of dict: period → denominator level.
    denominator_by_period: dict[date, float] = {
        point.period: point.value for point in denominator_points
    }
    ratio_points: list[TimeSeriesPoint] = []
    for point in numerator_points:
        denominator_value: float | None = denominator_by_period.get(point.period)
        if denominator_value is None or denominator_value == 0:
            continue
        ratio_points.append(
            TimeSeriesPoint(
                period=point.period,
                value=(point.value / denominator_value) * 100.0,
            )
        )
    return ratio_points


class _YtdRunningTotal(NamedTuple):
    """Next expected month and the running total for one calendar year."""

    next_month: int
    total: float


def build_year_to_date_cumulative_time_series(
    points: list[TimeSeriesPoint],
    *,
    step: YearToDateStep,
) -> list[TimeSeriesPoint]:
    """Return running calendar year-to-date sums, keeping each point's period date.

    'step' is the ladder gap (monthly / quarterly / annual). The stack stays
    contiguous from period 1 of each year; a gap stops that year.
    """
    ordered_points: list[TimeSeriesPoint] = sorted(
        points, key=lambda point: point.period
    )
    step_months: int = int(step)
    # Usage of dict: calendar year → next expected month and running total.
    running_total_by_year: dict[int, _YtdRunningTotal] = {}
    cumulative_points: list[TimeSeriesPoint] = []
    for point in ordered_points:
        year: int = point.period.year
        month: int = point.period.month
        running_total: _YtdRunningTotal = running_total_by_year.get(
            year, _YtdRunningTotal(next_month=1, total=0.0)
        )
        if running_total.next_month < 0 or month != running_total.next_month:
            running_total_by_year[year] = _YtdRunningTotal(
                next_month=-1, total=running_total.total
            )
            continue
        updated_total: float = running_total.total + point.value
        next_expected_month: int = month + step_months
        running_total_by_year[year] = _YtdRunningTotal(
            next_month=next_expected_month if next_expected_month <= 12 else -1,
            total=updated_total,
        )
        cumulative_points.append(
            TimeSeriesPoint(period=point.period, value=updated_total)
        )
    return cumulative_points


def collapse_to_latest_point_per_calendar_year(
    points: list[TimeSeriesPoint],
) -> list[TimeSeriesPoint]:
    """Return the latest point of each calendar year, dated 1 January of that year."""
    # Usage of dict: calendar year → latest point seen for that year.
    latest_by_year: dict[int, TimeSeriesPoint] = {}
    for point in sorted(points, key=lambda point: point.period):
        latest_by_year[point.period.year] = point
    return [
        TimeSeriesPoint(
            period=date(year=year, month=1, day=1),
            value=year_point.value,
        )
        for year, year_point in sorted(latest_by_year.items())
    ]


def build_same_period_year_over_year_percent_time_series(
    points: list[TimeSeriesPoint],
) -> list[TimeSeriesPoint]:
    """Return percent change vs the matching calendar month / day one year earlier.

    Points without a matching prior period are dropped. Invalid levels raise
    through 'calculate_value_change'.
    """
    # Usage of dict: observation period → level.
    value_by_period: dict[date, float] = {point.period: point.value for point in points}
    yoy_points: list[TimeSeriesPoint] = []
    for point in sorted(points, key=lambda point: point.period):
        prior_period: date = point.period + relativedelta(years=-1)
        prior_value: float | None = value_by_period.get(prior_period)
        if prior_value is None:
            continue
        change: float | None = calculate_value_change(
            current=point.value,
            previous=prior_value,
            value_change_type=ValueChangeType.PERCENT,
        )
        if change is None:
            raise ValueError(
                "Same-period year-over-year percent could not be computed "
                f"(period={point.period!r}, current={point.value!r}, "
                f"previous={prior_value!r})."
            )
        yoy_points.append(TimeSeriesPoint(period=point.period, value=change))
    return yoy_points
