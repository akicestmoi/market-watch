"""Position, trend, recovery, streak, and breadth statistics for one series."""

from datetime import date
from typing import NamedTuple

from core.services.calculations.statistical_analysis import (
    calculate_empirical_percentile,
    calculate_robust_z_score,
    calculate_z_score,
)
from core.services.calculations.time_series import (
    DirectionalBreadth,
    DirectionalStreak,
    ValueChangeType,
    calculate_directional_breadth,
    calculate_directional_streak,
    calculate_log_linear_annualized_percent,
    calculate_value_change,
)
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from llm_analysis.services.economic_analysis.context.statistics.growth_analytics import (
    calculate_recovery_share,
    get_periods_per_year,
    shift_months,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    BREADTH_WINDOWS_BY_FREQUENCY,
    BreadthWindows,
    StatisticDetail,
    StatisticResult,
    attach_statistic_detail,
    get_available_statistic,
    get_minimum_sample_size,
    get_unavailable_statistic,
)


class _PositionValue(NamedTuple):
    """A historical-position figure, or the reason it is missing."""

    value: float | None
    transform: str
    unavailable_reason: str


_TREND_YEARS: tuple[int, ...] = (3, 5)


_POSITION_TOOLS: tuple[tuple[str, bool], ...] = (
    ("S5", False),
    ("S6", False),
    ("S7", True),
)


def _get_position_value(
    *,
    tool: str,
    current: float,
    historical_values: list[float],
    robust: bool,
) -> _PositionValue:
    """Return the position figure, its transform name, and why it may be missing."""
    if robust:
        return _PositionValue(
            value=calculate_robust_z_score(
                current_value=current, historical_values=historical_values
            ),
            transform="robust z-score",
            unavailable_reason="Median absolute deviation is zero.",
        )
    if tool == "S6":
        return _PositionValue(
            value=calculate_empirical_percentile(
                current_value=current, historical_values=historical_values
            ),
            transform="empirical percentile",
            unavailable_reason="Historical position could not be computed.",
        )
    return _PositionValue(
        value=calculate_z_score(
            current_value=current, historical_values=historical_values
        ),
        transform="z-score",
        unavailable_reason="Historical standard deviation is zero.",
    )


def calculate_position_statistic(
    *,
    tool: str,
    current: float,
    historical_values: list[float],
    minimum_sample: int,
    unit: str,
    seasonal_treatment: str,
    cutoff: str,
    robust: bool,
) -> StatisticResult:
    """Return a z-score or percentile when the history is long enough."""
    sample_size: int = len(historical_values)
    if sample_size < minimum_sample:
        return get_unavailable_statistic(
            tool=tool,
            reason=(
                f"Only {sample_size} historical observations; "
                f"{minimum_sample} are required."
            ),
            transform="historical position",
            horizon="history excluding the current observation",
            unit=unit,
            seasonal_treatment=seasonal_treatment,
            cutoff=cutoff,
        )
    position: _PositionValue = _get_position_value(
        tool=tool,
        current=current,
        historical_values=historical_values,
        robust=robust,
    )
    if position.value is None:
        return get_unavailable_statistic(
            tool=tool,
            reason=position.unavailable_reason,
            transform=position.transform,
            horizon="history excluding the current observation",
            unit=unit,
            seasonal_treatment=seasonal_treatment,
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool=tool,
        value=position.value,
        transform=position.transform,
        horizon="history excluding the current observation",
        reference_period=f"{sample_size} observations before the current point",
        sample_size=sample_size,
        unit=unit,
        seasonal_treatment=seasonal_treatment,
        cutoff=cutoff,
    )


def _get_trend_statistic(
    *,
    values_oldest_first: list[float],
    window_length: int,
    horizon: str,
    periods_per_year: int,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Fit one log-linear window, or say why that window cannot be used."""
    if len(values_oldest_first) < window_length:
        return get_unavailable_statistic(
            tool="S4",
            reason=(
                f"Only {len(values_oldest_first)} observations; "
                f"{window_length} are required for the {horizon} trend."
            ),
            transform="log-linear annualized growth",
            horizon=horizon,
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    # The series is oldest-first, so the tail is the most recent window.
    window: list[float] = values_oldest_first[-window_length:]
    trend: float | None = calculate_log_linear_annualized_percent(
        values_oldest_first=window, periods_per_year=periods_per_year
    )
    if trend is None:
        return get_unavailable_statistic(
            tool="S4",
            reason="The trend needs at least three strictly positive levels.",
            transform="log-linear annualized growth",
            horizon=horizon,
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool="S4",
        value=trend,
        transform="log-linear annualized growth",
        horizon=horizon,
        reference_period=f"latest {window_length} observations",
        sample_size=window_length,
        unit="percent",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def list_trend_statistics(
    *,
    values_oldest_first: list[float],
    frequency: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Fit three-year, five-year, and full-sample trends on a positive level."""
    periods_per_year: int = get_periods_per_year(frequency=frequency)
    statistics: list[StatisticResult] = [
        _get_trend_statistic(
            values_oldest_first=values_oldest_first,
            window_length=years * periods_per_year,
            horizon=f"{years} years",
            periods_per_year=periods_per_year,
            seasonal=seasonal,
            cutoff=cutoff,
        )
        for years in _TREND_YEARS
    ]
    full_length: int = len(values_oldest_first)
    five_year_length: int = 5 * periods_per_year
    if full_length <= five_year_length:
        return statistics
    statistics.append(
        _get_trend_statistic(
            values_oldest_first=values_oldest_first,
            window_length=full_length,
            horizon="full sample",
            periods_per_year=periods_per_year,
            seasonal=seasonal,
            cutoff=cutoff,
        )
    )
    return statistics


def get_recovery_statistic(
    *,
    ordered: list[tuple[date, float]],
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Return how much of the drop from the last earlier peak has been regained."""
    if len(ordered) < 3:
        return get_unavailable_statistic(
            tool="S9",
            reason="Recovery needs at least three observations.",
            transform="recovery share",
            horizon="since the last earlier peak",
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    # The series is oldest-first, so the last point is the latest level.
    latest_value: float = ordered[-1][1]
    earlier: list[tuple[date, float]] = ordered[:-1]
    peak_value: float = max(value for _, value in earlier)
    if latest_value >= peak_value:
        return get_unavailable_statistic(
            tool="S9",
            reason="Latest level is not below an earlier peak.",
            transform="recovery share",
            horizon="since the last earlier peak",
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    peak_index: int = max(
        index for index, (_, value) in enumerate(earlier) if value == peak_value
    )
    after_peak: list[float] = [value for _, value in ordered[peak_index + 1 :]]
    trough_value: float = min(after_peak)
    share: float | None = calculate_recovery_share(
        current=latest_value, peak=peak_value, trough=trough_value
    )
    if share is None:
        return get_unavailable_statistic(
            tool="S9",
            reason="The peak and the trough are the same, so recovery is undefined.",
            transform="recovery share",
            horizon="since the last earlier peak",
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool="S9",
        value=share,
        transform="recovery share",
        horizon="since the last earlier peak",
        reference_period="latest level between the last earlier peak and the later trough",
        sample_size=len(ordered),
        unit="percent",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def list_position_statistics(
    *,
    current: float,
    historical_values: list[float],
    frequency: str,
    unit: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Place a rate, balance, or survey against its own history three ways."""
    if not historical_values:
        return []
    minimum_sample: int = get_minimum_sample_size(
        frequency=EconomicPublicationFrequencyChoices(value=frequency)
    )
    return [
        calculate_position_statistic(
            tool=tool,
            current=current,
            historical_values=historical_values,
            minimum_sample=minimum_sample,
            unit=unit,
            seasonal_treatment=seasonal,
            cutoff=cutoff,
            robust=robust,
        )
        for tool, robust in _POSITION_TOOLS
    ]


def list_observations_through_cutoff(
    *, ordered: list[tuple[date, float]], cutoff: str
) -> list[tuple[date, float]]:
    """Drop observations that refer to a period after the report cutoff."""
    cutoff_date: date = date.fromisoformat(cutoff)
    return [
        (period, value)
        for period, value in sorted(ordered, key=lambda item: item[0])
        if period <= cutoff_date
    ]


def _get_change_value(
    *, current: float | None, previous: float | None, use_relative_growth: bool
) -> float | None:
    """Return percent growth or an absolute change, or None when a point is missing."""
    if current is None or previous is None:
        return None
    if not use_relative_growth:
        return current - previous
    return calculate_value_change(
        current=current,
        previous=previous,
        value_change_type=ValueChangeType.PERCENT,
    )


def list_dated_changes(
    *,
    ordered: list[tuple[date, float]],
    horizon_months: int,
    step_months: int,
    use_relative_growth: bool,
    cutoff: str,
) -> list[tuple[date, float | None]]:
    """Return oldest-first changes on the publication grid through the cutoff.

    A period with no stored level, or no base one horizon earlier, is None.
    Percent growth is also None when the earlier level is not strictly positive.
    """
    covered: list[tuple[date, float]] = list_observations_through_cutoff(
        ordered=ordered, cutoff=cutoff
    )
    if not covered or step_months <= 0:
        return []
    # Usage of dict: keys are the observation dates present at or before the cutoff.
    by_period: dict[date, float] = dict(covered)
    # The covered list is oldest-first, so the last date is the latest stored period.
    latest_period: date = covered[-1][0]
    earliest_period: date = covered[0][0]
    periods_newest_first: list[date] = []
    period: date = latest_period
    while period >= earliest_period:
        periods_newest_first.append(period)
        period = shift_months(period=period, months=-step_months)
    dated_changes: list[tuple[date, float | None]] = []
    for period in reversed(periods_newest_first):
        dated_changes.append(
            (
                period,
                _get_change_value(
                    current=by_period.get(period),
                    previous=by_period.get(
                        shift_months(period=period, months=-horizon_months)
                    ),
                    use_relative_growth=use_relative_growth,
                ),
            )
        )
    return dated_changes


_DIRECTION_BY_SIGN: dict[int, str] = {1: "positive", -1: "negative", 0: "neutral"}


POSITION_TRANSFORM_BY_TOOL: dict[str, str] = {
    "S5": "z-score",
    "S6": "percentile",
    "S7": "robust z-score",
}


def rename_transform(*, statistic: StatisticResult, transform: str) -> StatisticResult:
    """Return a copy of 'statistic' with a different transform name."""
    renamed: StatisticResult = StatisticResult(
        tool=statistic["tool"],
        available=statistic["available"],
        value=statistic["value"],
        reason=statistic["reason"],
        transform=transform,
        horizon=statistic["horizon"],
        reference_period=statistic["reference_period"],
        sample_size=statistic["sample_size"],
        unit=statistic["unit"],
        seasonal_treatment=statistic["seasonal_treatment"],
        cutoff=statistic["cutoff"],
    )
    if "detail" in statistic:
        renamed["detail"] = statistic["detail"]
    return renamed


def _get_streak_statistic(
    *,
    dated: list[tuple[date, float | None]],
    transform: str,
    horizon: str,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Return the trailing sign run, with a negative length when the run is negative."""
    streak: DirectionalStreak | None = calculate_directional_streak(
        values=[value for _, value in dated]
    )
    if streak is None:
        return get_unavailable_statistic(
            tool="S8",
            reason="The latest change is missing, so the streak stops.",
            transform=transform,
            horizon=horizon,
            unit="periods",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    # The dated list is oldest-first, so the trailing run starts length-1 points from the end.
    start_period: date = dated[-streak.length][0]
    end_period: date = dated[-1][0]
    direction: str = _DIRECTION_BY_SIGN[streak.direction]
    signed_length: float = (
        0.0 if streak.direction == 0 else float(streak.direction * streak.length)
    )
    return get_available_statistic(
        tool="S8",
        value=signed_length,
        transform=transform,
        horizon=horizon,
        reference_period=(
            f"{direction}, {start_period.isoformat()} to {end_period.isoformat()}. "
            "A missing change would have broken the run."
        ),
        sample_size=streak.length,
        unit="periods",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def _list_breadth_values(
    *, dated: list[tuple[date, float | None]], window: int, step_months: int
) -> list[float | None]:
    """Return the window ending on the latest change, with missing periods left empty."""
    # The dated list is oldest-first, so the last date is the end of the window.
    latest_period: date = dated[-1][0]
    # Usage of dict: keys are the change dates already aligned to this series.
    by_period: dict[date, float | None] = dict(dated)
    return [
        by_period.get(
            shift_months(
                period=latest_period, months=-(window - 1 - index) * step_months
            )
        )
        for index in range(window)
    ]


def _get_breadth_statistic(
    *,
    dated: list[tuple[date, float | None]],
    window: int,
    step_months: int,
    horizon: str,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Return the positive share in one window, with the other shares in detail."""
    if not dated:
        return get_unavailable_statistic(
            tool="S8",
            reason="There is no change to measure breadth on.",
            transform="directional breadth",
            horizon=horizon,
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    breadth: DirectionalBreadth | None = calculate_directional_breadth(
        values=_list_breadth_values(dated=dated, window=window, step_months=step_months)
    )
    if breadth is None:
        return get_unavailable_statistic(
            tool="S8",
            reason=f"The {window}-period window has no valid changes.",
            transform="directional breadth",
            horizon=horizon,
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    statistic: StatisticResult = get_available_statistic(
        tool="S8",
        value=breadth.positive_share,
        transform="directional breadth",
        horizon=horizon,
        reference_period=(
            f"positive {breadth.positive_share:.4f}, negative {breadth.negative_share:.4f}, "
            f"neutral {breadth.neutral_share:.4f}; "
            f"{breadth.valid_count} valid of {breadth.expected_count}. "
            "This is breadth through time, not across sectors."
        ),
        sample_size=breadth.valid_count,
        unit="percent",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )
    return attach_statistic_detail(
        statistic=statistic,
        detail=StatisticDetail(
            positive_share=round(number=breadth.positive_share, ndigits=4),
            negative_share=round(number=breadth.negative_share, ndigits=4),
            neutral_share=round(number=breadth.neutral_share, ndigits=4),
            expected_count=breadth.expected_count,
        ),
    )


def list_accelerations(
    *, dated: list[tuple[date, float | None]]
) -> list[tuple[date, float | None]]:
    """Return the change in the change. The first point has no earlier change."""
    if not dated:
        return []
    accelerations: list[tuple[date, float | None]] = [(dated[0][0], None)]
    for index in range(1, len(dated)):
        current: float | None = dated[index][1]
        previous: float | None = dated[index - 1][1]
        change: float | None = (
            None if current is None or previous is None else current - previous
        )
        accelerations.append((dated[index][0], change))
    return accelerations


def list_persistence_statistics(
    *,
    dated: list[tuple[date, float | None]],
    step_months: int,
    frequency: str,
    horizon: str,
    change_name: str,
    include_breadth: bool,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Add the change streak, the acceleration streak, and optional breadth."""
    statistics: list[StatisticResult] = [
        _get_streak_statistic(
            dated=dated,
            transform=f"{change_name} streak",
            horizon=horizon,
            seasonal=seasonal,
            cutoff=cutoff,
        ),
        _get_streak_statistic(
            dated=list_accelerations(dated=dated),
            transform=f"{change_name} acceleration streak",
            horizon=horizon,
            seasonal=seasonal,
            cutoff=cutoff,
        ),
    ]
    if not include_breadth:
        return statistics
    windows: BreadthWindows | None = BREADTH_WINDOWS_BY_FREQUENCY.get(frequency)
    if windows is None:
        return statistics
    statistics.extend(
        _get_breadth_statistic(
            dated=dated,
            window=window,
            step_months=step_months,
            horizon=f"{window} {horizon} changes",
            seasonal=seasonal,
            cutoff=cutoff,
        )
        for window in (windows.short, windows.long)
    )
    return statistics
