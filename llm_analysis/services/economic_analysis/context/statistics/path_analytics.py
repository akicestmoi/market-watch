"""Cumulative path, volatility, and deviation statistics for one series."""

from datetime import date

from core.services.calculations.statistical_analysis import (
    SampleMoments,
    calculate_moments,
)
from core.services.calculations.time_series import (
    LogLinearFit,
    ValueChangeType,
    calculate_extrapolated_log_level,
    calculate_log_linear_fit,
    calculate_value_change,
)
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.eurostat import NON_SEASONALLY_ADJUSTED_TICKERS
from llm_analysis.services.economic_analysis.context.statistics.growth_analytics import (
    get_periods_per_year,
    get_step_months,
    shift_months,
)
from llm_analysis.services.economic_analysis.context.statistics.history_analytics import (
    POSITION_TRANSFORM_BY_TOOL,
    calculate_position_statistic,
    list_accelerations,
    list_dated_changes,
    list_observations_through_cutoff,
    list_persistence_statistics,
    rename_transform,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    CUMULATIVE_YEARS,
    TREND_DEVIATION_YEARS,
    VOLATILITY_WINDOWS_BY_FREQUENCY,
    StatisticDetail,
    StatisticResult,
    VolatilityWindows,
    attach_statistic_detail,
    get_available_statistic,
    get_minimum_sample_size,
    get_unavailable_statistic,
)


def _get_complete_window(
    *,
    ordered: list[tuple[date, float]],
    latest_period: date,
    step_months: int,
    window_length: int,
) -> list[float] | None:
    """Return one contiguous window ending the step before 'latest_period'."""
    # Usage of dict: keys are observation dates at or before the cutoff.
    by_period: dict[date, float] = dict(ordered)
    values: list[float] = []
    for step in range(window_length, 0, -1):
        value: float | None = by_period.get(
            shift_months(period=latest_period, months=-step * step_months)
        )
        if value is None:
            return None
        values.append(value)
    return values


def _trend_deviation_result(
    *,
    deviation: float,
    fit: LogLinearFit,
    trend_level: float,
    latest_value: float,
    latest_period: date,
    step_months: int,
    window_length: int,
    horizon: str,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Package a fitted deviation with the trend level and the fit quality."""
    estimation_start: date = shift_months(
        period=latest_period, months=-window_length * step_months
    )
    estimation_end: date = shift_months(period=latest_period, months=-step_months)
    statistic: StatisticResult = get_available_statistic(
        tool="S10",
        value=deviation,
        transform="deviation from log-linear trend",
        horizon=horizon,
        reference_period=(
            f"Trend fit from {estimation_start.isoformat()} to {estimation_end.isoformat()}, "
            "then extended one step. Not an output gap or a forecast."
        ),
        sample_size=window_length,
        unit="percent",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )
    return attach_statistic_detail(
        statistic=statistic,
        detail=StatisticDetail(
            estimation_start=estimation_start.isoformat(),
            estimation_end=estimation_end.isoformat(),
            trend_growth=round(number=fit.annualized_percent, ndigits=4),
            trend_level=round(number=trend_level, ndigits=4),
            actual_level=round(number=latest_value, ndigits=4),
            r_squared=round(number=fit.r_squared, ndigits=4),
        ),
    )


def _attach_trend_deviation(
    *,
    window: list[float],
    latest_period: date,
    latest_value: float,
    window_length: int,
    step_months: int,
    periods_per_year: int,
    horizon: str,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Turn a complete positive window into the deviation from its extrapolated trend."""
    fit: LogLinearFit | None = calculate_log_linear_fit(
        values_oldest_first=window, periods_per_year=periods_per_year
    )
    if fit is None:
        return get_unavailable_statistic(
            tool="S10",
            reason="The log-linear trend could not be fit.",
            transform="deviation from log-linear trend",
            horizon=horizon,
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    # Time index window_length is one step after the last estimation index.
    trend_level: float = calculate_extrapolated_log_level(
        fit=fit, time_index=float(window_length)
    )
    deviation: float | None = calculate_value_change(
        current=latest_value,
        previous=trend_level,
        value_change_type=ValueChangeType.PERCENT,
    )
    if deviation is None:
        return get_unavailable_statistic(
            tool="S10",
            reason="The extrapolated trend level is not positive.",
            transform="deviation from log-linear trend",
            horizon=horizon,
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    return _trend_deviation_result(
        deviation=deviation,
        fit=fit,
        trend_level=trend_level,
        latest_value=latest_value,
        latest_period=latest_period,
        step_months=step_months,
        window_length=window_length,
        horizon=horizon,
        seasonal=seasonal,
        cutoff=cutoff,
    )


def _get_trend_deviation_statistic(
    *,
    ordered: list[tuple[date, float]],
    years: int,
    step_months: int,
    periods_per_year: int,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Fit the trend before the latest level, then measure that level against it."""
    window_length: int = years * periods_per_year
    horizon: str = f"{years} years"
    if len(ordered) < window_length + 1:
        return get_unavailable_statistic(
            tool="S10",
            reason=(
                f"Only {max(len(ordered) - 1, 0)} observations before the latest; "
                f"{window_length} are required for the {horizon} trend."
            ),
            transform="deviation from log-linear trend",
            horizon=horizon,
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    # The series is oldest-first, so the last point is the level being judged.
    latest_period, latest_value = ordered[-1]
    window: list[float] | None = _get_complete_window(
        ordered=ordered,
        latest_period=latest_period,
        step_months=step_months,
        window_length=window_length,
    )
    if window is None or any(value <= 0 for value in window) or latest_value <= 0:
        return get_unavailable_statistic(
            tool="S10",
            reason="The trend window is incomplete or contains a level that is not positive.",
            transform="deviation from log-linear trend",
            horizon=horizon,
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    return _attach_trend_deviation(
        window=window,
        latest_period=latest_period,
        latest_value=latest_value,
        window_length=window_length,
        step_months=step_months,
        periods_per_year=periods_per_year,
        horizon=horizon,
        seasonal=seasonal,
        cutoff=cutoff,
    )


def list_trend_deviation_statistics(
    *,
    ordered: list[tuple[date, float]],
    frequency: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Measure the latest positive level against three-year, five-year, and ten-year trends."""
    step_months: int = get_step_months(frequency=frequency)
    periods_per_year: int = get_periods_per_year(frequency=frequency)
    return [
        _get_trend_deviation_statistic(
            ordered=ordered,
            years=years,
            step_months=step_months,
            periods_per_year=periods_per_year,
            seasonal=seasonal,
            cutoff=cutoff,
        )
        for years in TREND_DEVIATION_YEARS
    ]


def _cumulative_value(
    *,
    current: float,
    previous: float | None,
    years: int,
    use_relative_growth: bool,
    compound: bool,
) -> float | None:
    """Return the cumulative figure, or None when an endpoint is missing or not positive."""
    if previous is None:
        return None
    if compound:
        return calculate_value_change(
            current=current,
            previous=previous,
            value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
            annualized_ratio=1.0 / float(years),
        )
    if use_relative_growth:
        return calculate_value_change(
            current=current,
            previous=previous,
            value_change_type=ValueChangeType.PERCENT,
        )
    return current - previous


def _get_cumulative_statistic(
    *,
    current: float,
    previous: float | None,
    years: int,
    use_relative_growth: bool,
    absolute_change_unit: str,
    compound: bool,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Return cumulative growth, a CAGR, or an absolute change over 'years'."""
    transform: str = (
        "compound annual growth"
        if compound
        else "cumulative growth"
        if use_relative_growth
        else "cumulative change"
    )
    unit: str = "percent" if use_relative_growth or compound else absolute_change_unit
    horizon: str = f"{years} years"
    growth: float | None = _cumulative_value(
        current=current,
        previous=previous,
        years=years,
        use_relative_growth=use_relative_growth,
        compound=compound,
    )
    if previous is None or growth is None:
        reason: str = (
            f"No level {years} years earlier, so the cumulative change is not computed."
            if previous is None
            else "A level is not strictly positive, so percent growth is not used."
        )
        return get_unavailable_statistic(
            tool="S11",
            reason=reason,
            transform=transform,
            horizon=horizon,
            unit=unit,
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool="S11",
        value=growth,
        transform=transform,
        horizon=horizon,
        reference_period=f"latest level versus the level {years} years earlier",
        sample_size=2,
        unit=unit,
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def list_cumulative_statistics(
    *,
    ordered: list[tuple[date, float]],
    use_relative_growth: bool,
    absolute_change_unit: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Add three-year, five-year, and ten-year cumulative changes. CAGR is for positive levels."""
    if not ordered:
        return []
    # The series is oldest-first, so the last point is the latest level.
    latest_period, latest_value = ordered[-1]
    # Usage of dict: keys are observation dates at or before the cutoff.
    by_period: dict[date, float] = dict(ordered)
    statistics: list[StatisticResult] = []
    for years in CUMULATIVE_YEARS:
        previous: float | None = by_period.get(
            shift_months(period=latest_period, months=-years * 12)
        )
        statistics.append(
            _get_cumulative_statistic(
                current=latest_value,
                previous=previous,
                years=years,
                use_relative_growth=use_relative_growth,
                absolute_change_unit=absolute_change_unit,
                compound=False,
                seasonal=seasonal,
                cutoff=cutoff,
            )
        )
        if use_relative_growth:
            statistics.append(
                _get_cumulative_statistic(
                    current=latest_value,
                    previous=previous,
                    years=years,
                    use_relative_growth=True,
                    absolute_change_unit=absolute_change_unit,
                    compound=True,
                    seasonal=seasonal,
                    cutoff=cutoff,
                )
            )
    return statistics


def _get_complete_changes(
    *, dated: list[tuple[date, float | None]], start: int, stop: int
) -> list[float] | None:
    """Return the slice when every change in it is present."""
    if start < 0 or stop > len(dated) or start >= stop:
        return None
    window: list[tuple[date, float | None]] = dated[start:stop]
    if any(value is None for _, value in window):
        return None
    return [value for _, value in window if value is not None]


def _get_volatility_band(*, ratio: float) -> str:
    """Map a recent-to-historical volatility ratio onto a descriptive band."""
    if ratio < 0.5:
        return "considerably less volatile"
    if ratio < 0.8:
        return "relatively stable"
    if ratio < 1.2:
        return "broadly comparable"
    if ratio < 1.5:
        return "elevated volatility"
    if ratio < 2.0:
        return "high volatility"
    return "exceptionally high relative volatility"


def _get_volatility_ratio(
    *,
    dated: list[tuple[date, float | None]],
    recent_std: float,
    recent_length: int,
    historical_length: int,
    horizon: str,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Compare recent volatility with the window that ends where the recent window starts."""
    historical: list[float] | None = _get_complete_changes(
        dated=dated,
        start=len(dated) - recent_length - historical_length,
        stop=len(dated) - recent_length,
    )
    if historical is None:
        return get_unavailable_statistic(
            tool="S12",
            reason=(
                f"The volatility ratio needs {historical_length} earlier consecutive changes."
            ),
            transform="volatility ratio",
            horizon=horizon,
            unit="ratio",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    historical_moments: SampleMoments | None = calculate_moments(values=historical)
    if historical_moments is None or historical_moments.std == 0:
        return get_unavailable_statistic(
            tool="S12",
            reason="Historical volatility is zero, so the ratio is undefined.",
            transform="volatility ratio",
            horizon=horizon,
            unit="ratio",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    ratio: float = recent_std / historical_moments.std
    statistic: StatisticResult = get_available_statistic(
        tool="S12",
        value=ratio,
        transform="volatility ratio",
        horizon=horizon,
        reference_period=(
            f"{_get_volatility_band(ratio=ratio)}. "
            "The historical window excludes the recent window. Not annualized."
        ),
        sample_size=len(historical),
        unit="ratio",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )
    return attach_statistic_detail(
        statistic=statistic,
        detail=StatisticDetail(band=_get_volatility_band(ratio=ratio)),
    )


def _list_volatility_statistics(
    *,
    dated: list[tuple[date, float | None]],
    frequency: str,
    horizon: str,
    volatility_unit: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Add recent volatility and its ratio to an earlier window that excludes it."""
    windows: VolatilityWindows | None = VOLATILITY_WINDOWS_BY_FREQUENCY.get(frequency)
    if windows is None:
        return []
    recent: list[float] | None = _get_complete_changes(
        dated=dated, start=len(dated) - windows.recent, stop=len(dated)
    )
    if recent is None:
        return [
            get_unavailable_statistic(
                tool="S12",
                reason=(
                    f"Recent volatility needs {windows.recent} consecutive {horizon} changes."
                ),
                transform="recent volatility",
                horizon=horizon,
                unit=volatility_unit,
                seasonal_treatment=seasonal,
                cutoff=cutoff,
            )
        ]
    moments: SampleMoments | None = calculate_moments(values=recent)
    if moments is None:
        return []
    statistics: list[StatisticResult] = [
        get_available_statistic(
            tool="S12",
            value=moments.std,
            transform="recent volatility",
            horizon=horizon,
            reference_period=(
                f"sample standard deviation of the last {windows.recent} {horizon} changes"
            ),
            sample_size=len(recent),
            unit=volatility_unit,
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    ]
    statistics.append(
        _get_volatility_ratio(
            dated=dated,
            recent_std=moments.std,
            recent_length=windows.recent,
            historical_length=windows.historical,
            horizon=horizon,
            seasonal=seasonal,
            cutoff=cutoff,
        )
    )
    return statistics


def _list_change_position_statistics(
    *,
    dated: list[tuple[date, float | None]],
    frequency: str,
    transform_prefix: str,
    unit: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Place the latest change against earlier changes of the same kind."""
    latest_change: float | None = None if not dated else dated[-1][1]
    if latest_change is None:
        return [
            get_unavailable_statistic(
                tool=tool,
                reason="The latest change is missing, so it has no historical position.",
                transform=f"historical position of {transform_prefix}",
                horizon="history excluding the current change",
                unit=unit,
                seasonal_treatment=seasonal,
                cutoff=cutoff,
            )
            for tool in ("S5", "S6", "S7")
        ]
    return _list_scored_positions(
        current=latest_change,
        historical_values=[value for _, value in dated[:-1] if value is not None],
        frequency=frequency,
        transform_prefix=transform_prefix,
        unit=unit,
        seasonal=seasonal,
        cutoff=cutoff,
    )


def _position_transform(*, statistic: StatisticResult, transform_prefix: str) -> str:
    """Name a position statistic after the change it places."""
    if statistic["transform"] == "historical position":
        return f"historical position of {transform_prefix}"
    label: str = POSITION_TRANSFORM_BY_TOOL.get(
        statistic["tool"], statistic["transform"]
    )
    return f"{label} of {transform_prefix}"


def _list_scored_positions(
    *,
    current: float,
    historical_values: list[float],
    frequency: str,
    transform_prefix: str,
    unit: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Score one change against earlier changes with the existing position tools."""
    minimum_sample: int = get_minimum_sample_size(
        frequency=EconomicPublicationFrequencyChoices(value=frequency)
    )
    statistics: list[StatisticResult] = []
    for tool in ("S5", "S6", "S7"):
        position: StatisticResult = calculate_position_statistic(
            tool=tool,
            current=current,
            historical_values=historical_values,
            minimum_sample=minimum_sample,
            unit=unit,
            seasonal_treatment=seasonal,
            cutoff=cutoff,
            robust=tool == "S7",
        )
        statistics.append(
            rename_transform(
                statistic=position,
                transform=_position_transform(
                    statistic=position, transform_prefix=transform_prefix
                ),
            )
        )
    return statistics


def _list_sequential_persistence(
    *,
    ordered: list[tuple[date, float]],
    frequency: str,
    step_months: int,
    ticker: str,
    use_relative_growth: bool,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Add a previous-period streak when that comparison is not the year-earlier one."""
    if step_months == 12:
        return []
    if ticker in NON_SEASONALLY_ADJUSTED_TICKERS:
        return [
            get_unavailable_statistic(
                tool="S8",
                reason=(
                    "Series is not seasonally adjusted, so the streak uses the "
                    "year-earlier change only."
                ),
                transform="previous-period change streak",
                horizon="previous period",
                unit="periods",
                seasonal_treatment=seasonal,
                cutoff=cutoff,
            )
        ]
    return list_persistence_statistics(
        dated=list_dated_changes(
            ordered=ordered,
            horizon_months=step_months,
            step_months=step_months,
            use_relative_growth=use_relative_growth,
            cutoff=cutoff,
        ),
        step_months=step_months,
        frequency=frequency,
        horizon="previous period",
        change_name="previous-period change",
        include_breadth=False,
        seasonal=seasonal,
        cutoff=cutoff,
    )


def _list_path_statistics(
    *,
    covered: list[tuple[date, float]],
    year_changes: list[tuple[date, float | None]],
    frequency: str,
    step_months: int,
    ticker: str,
    include_trend_deviation: bool,
    use_relative_growth: bool,
    absolute_change_unit: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Add streaks, trend gaps, and cumulative changes for one series."""
    statistics: list[StatisticResult] = list_persistence_statistics(
        dated=year_changes,
        step_months=step_months,
        frequency=frequency,
        horizon="year earlier",
        change_name="year-earlier change",
        include_breadth=True,
        seasonal=seasonal,
        cutoff=cutoff,
    )
    statistics.extend(
        _list_sequential_persistence(
            ordered=covered,
            frequency=frequency,
            step_months=step_months,
            ticker=ticker,
            use_relative_growth=use_relative_growth,
            seasonal=seasonal,
            cutoff=cutoff,
        )
    )
    if include_trend_deviation:
        statistics.extend(
            list_trend_deviation_statistics(
                ordered=covered,
                frequency=frequency,
                seasonal=seasonal,
                cutoff=cutoff,
            )
        )
    statistics.extend(
        list_cumulative_statistics(
            ordered=covered,
            use_relative_growth=use_relative_growth,
            absolute_change_unit=absolute_change_unit,
            seasonal=seasonal,
            cutoff=cutoff,
        )
    )
    return statistics


def _list_scale_statistics(
    *,
    dated: list[tuple[date, float | None]],
    frequency: str,
    change_unit: str,
    use_relative_growth: bool,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Add volatility and the historical position of the change and its acceleration."""
    statistics: list[StatisticResult] = _list_volatility_statistics(
        dated=dated,
        frequency=frequency,
        horizon="year earlier",
        volatility_unit="percentage points" if use_relative_growth else change_unit,
        seasonal=seasonal,
        cutoff=cutoff,
    )
    statistics.extend(
        _list_change_position_statistics(
            dated=dated,
            frequency=frequency,
            transform_prefix="year-earlier change",
            unit=change_unit,
            seasonal=seasonal,
            cutoff=cutoff,
        )
    )
    statistics.extend(
        _list_change_position_statistics(
            dated=list_accelerations(dated=dated),
            frequency=frequency,
            transform_prefix="year-earlier acceleration",
            unit="percentage points" if use_relative_growth else change_unit,
            seasonal=seasonal,
            cutoff=cutoff,
        )
    )
    return statistics


def list_depth_statistics(
    *,
    ordered: list[tuple[date, float]],
    frequency: str,
    ticker: str,
    include_trend_deviation: bool,
    use_relative_growth: bool,
    absolute_change_unit: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Add persistence, cumulative change, volatility, trend gaps, and growth position."""
    covered: list[tuple[date, float]] = list_observations_through_cutoff(
        ordered=ordered, cutoff=cutoff
    )
    if not covered:
        return []
    step_months: int = get_step_months(frequency=frequency)
    change_unit: str = "percent" if use_relative_growth else absolute_change_unit
    year_changes: list[tuple[date, float | None]] = list_dated_changes(
        ordered=covered,
        horizon_months=12,
        step_months=step_months,
        use_relative_growth=use_relative_growth,
        cutoff=cutoff,
    )
    statistics: list[StatisticResult] = _list_path_statistics(
        covered=covered,
        year_changes=year_changes,
        frequency=frequency,
        step_months=step_months,
        ticker=ticker,
        include_trend_deviation=include_trend_deviation,
        use_relative_growth=use_relative_growth,
        absolute_change_unit=absolute_change_unit,
        seasonal=seasonal,
        cutoff=cutoff,
    )
    statistics.extend(
        _list_scale_statistics(
            dated=year_changes,
            frequency=frequency,
            change_unit=change_unit,
            use_relative_growth=use_relative_growth,
            seasonal=seasonal,
            cutoff=cutoff,
        )
    )
    return statistics
