"""Correlations, lead-lag, and regressions for registered series pairs."""

from datetime import date
from typing import NamedTuple

from core.services.calculations.statistical_analysis import (
    LagCorrelation,
    SimpleRegression,
    calculate_pearson_correlation,
    calculate_simple_regression,
    calculate_spearman_correlation,
    calculate_z_score,
    list_cross_correlations,
)
from llm_analysis.services.economic_analysis.context.statistics.growth_analytics import (
    get_step_months,
)
from llm_analysis.services.economic_analysis.context.statistics.history_analytics import (
    list_dated_changes,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    ASSOCIATION_WINDOWS_BY_FREQUENCY,
    LEAD_LAG_SPAN_BY_FREQUENCY,
    AssociationWindows,
    StatisticDetail,
    StatisticResult,
    attach_statistic_detail,
    get_available_statistic,
    get_unavailable_statistic,
)

SECTOR_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Tankan manufacturing DI",
        (
            "Tankan Large Manufacturing DI",
            "Tankan Medium Manufacturing DI",
            "Tankan Small Manufacturing DI",
        ),
    ),
    (
        "Tankan nonmanufacturing DI",
        (
            "Tankan Large Nonmanufacturing DI",
            "Tankan Medium Nonmanufacturing DI",
            "Tankan Small Nonmanufacturing DI",
        ),
    ),
)


class ComparedSeries(NamedTuple):
    """One indicator series and the points a relationship may use."""

    series_label: str
    frequency: str
    use_relative_growth: bool
    observations: list[tuple[date, float]]


class _Relationship(NamedTuple):
    """One economically justified pair. The explanatory series is the first."""

    explanatory: str
    dependent: str
    lead_lag: bool
    regression: bool


class RelationshipFigure(NamedTuple):
    """A cross-series statistic ready to place in the recap context."""

    left_label: str
    right_label: str
    statistic: StatisticResult


_RELATIONSHIPS: tuple[_Relationship, ...] = (
    _Relationship("Real GDP", "Employment Level", False, True),
    _Relationship("Real GDP", "Unemployment Rate", False, True),
    _Relationship("S&P Composite PMI", "Real GDP", True, False),
    _Relationship("Exports", "Industrial Production", False, False),
    _Relationship(
        "Real Disposable Household Income", "Household Consumption", False, True
    ),
    _Relationship(
        "Employment Level", "Nominal Disposable Household Income", False, True
    ),
    _Relationship("Consumer Price Index", "Michigan Consumer Sentiment", False, False),
    _Relationship("Consumer Price Index", "Consumer Confidence", False, False),
    _Relationship("Unemployment Rate", "Michigan Consumer Sentiment", False, False),
    _Relationship("Unemployment Rate", "Consumer Confidence", False, False),
    _Relationship(
        "Nominal Disposable Household Income", "Nominal Household Debt", False, False
    ),
    _Relationship("Home Prices", "Household Consumption", False, False),
    _Relationship("New Business Orders", "Industrial Production", True, True),
    _Relationship("S&P Manufacturing PMI", "Industrial Production", True, True),
    _Relationship("Capacity Utilisation", "Business Investment", True, True),
    _Relationship("Net Operating Surplus", "Business Investment", True, True),
    _Relationship("Industrial Production", "Employment Level", True, True),
    _Relationship("Producer Price Index", "Consumer Price Index", True, True),
    _Relationship("Nominal GDP", "Government Revenue", True, True),
    _Relationship("Unemployment Rate", "Government Budget Balance", False, True),
    _Relationship("Government Debt", "Government Interest Expenditure", False, True),
    _Relationship("Government Expenditure", "Real GDP", False, True),
)


def find_compared_series(
    *, series: list[ComparedSeries], label: str
) -> ComparedSeries | None:
    """Return the series with this label, if the country's indicators stored it."""
    for item in series:
        if item.series_label == label:
            return item
    return None


def _list_aligned_pairs(
    *, explanatory: ComparedSeries, dependent: ComparedSeries, cutoff: str
) -> list[tuple[date, float, float]]:
    """Keep dates where both year-earlier changes exist. Do not fill the gaps."""
    step_months: int = get_step_months(frequency=explanatory.frequency)
    explanatory_changes: list[tuple[date, float | None]] = list_dated_changes(
        ordered=explanatory.observations,
        horizon_months=12,
        step_months=step_months,
        use_relative_growth=explanatory.use_relative_growth,
        cutoff=cutoff,
    )
    dependent_changes: list[tuple[date, float | None]] = list_dated_changes(
        ordered=dependent.observations,
        horizon_months=12,
        step_months=step_months,
        use_relative_growth=dependent.use_relative_growth,
        cutoff=cutoff,
    )
    # Usage of dict: keys are the dependent series' change dates.
    dependent_by_period: dict[date, float | None] = dict(dependent_changes)
    aligned: list[tuple[date, float, float]] = []
    for period, explanatory_change in explanatory_changes:
        dependent_change: float | None = dependent_by_period.get(period)
        if explanatory_change is None or dependent_change is None:
            continue
        aligned.append((period, explanatory_change, dependent_change))
    return aligned


def _correlation_band(*, correlation: float) -> str:
    """Describe the absolute correlation. This is not a significance test."""
    absolute: float = abs(correlation)
    if absolute < 0.2:
        return "negligible linear association"
    if absolute < 0.4:
        return "weak"
    if absolute < 0.6:
        return "moderate"
    if absolute < 0.8:
        return "strong"
    return "very strong"


def _slope_unit(*, explanatory: ComparedSeries, dependent: ComparedSeries) -> str:
    """Name the slope from the two change units."""
    explanatory_unit: str = (
        "percentage point" if explanatory.use_relative_growth else "point"
    )
    dependent_unit: str = (
        "percentage point" if dependent.use_relative_growth else "point"
    )
    return f"{dependent_unit}s per {explanatory_unit}"


def _get_correlation_statistic(
    *,
    left: list[float],
    right: list[float],
    transform: str,
    periods: list[date],
    seasonal: str,
    cutoff: str,
    spearman: bool,
) -> StatisticResult:
    """Return one Pearson or Spearman correlation for an aligned sample."""
    correlation: float | None = (
        calculate_spearman_correlation(left=left, right=right)
        if spearman
        else calculate_pearson_correlation(left=left, right=right)
    )
    if correlation is None:
        return get_unavailable_statistic(
            tool="S14",
            reason="One series does not vary, so the correlation is undefined.",
            transform=transform,
            horizon="year earlier",
            unit="correlation",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    # The aligned list is oldest-first, so the ends are the estimation dates.
    statistic: StatisticResult = get_available_statistic(
        tool="S14",
        value=correlation,
        transform=transform,
        horizon="year earlier",
        reference_period=(
            f"{_correlation_band(correlation=correlation)}. "
            f"{periods[0].isoformat()} to {periods[-1].isoformat()}. "
            "Year-earlier changes overlap, so the points are not independent. Not causal."
        ),
        sample_size=len(left),
        unit="correlation",
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )
    return attach_statistic_detail(
        statistic=statistic,
        detail=StatisticDetail(
            estimation_start=periods[0].isoformat(),
            estimation_end=periods[-1].isoformat(),
            band=_correlation_band(correlation=correlation),
        ),
    )


def _list_correlation_statistics(
    *,
    aligned: list[tuple[date, float, float]],
    windows: AssociationWindows,
    cutoff: str,
) -> list[StatisticResult]:
    """Add the longer correlation, a trailing window when it differs, and Spearman."""
    if len(aligned) < windows.minimum:
        return [
            get_unavailable_statistic(
                tool="S14",
                reason=(
                    f"Only {len(aligned)} aligned year-earlier changes; "
                    f"{windows.minimum} are required."
                ),
                transform="historical correlation",
                horizon="year earlier",
                unit="correlation",
                seasonal_treatment="not applicable",
                cutoff=cutoff,
            )
        ]
    statistics: list[StatisticResult] = [
        _get_correlation_statistic(
            left=[explanatory for _, explanatory, _ in aligned],
            right=[dependent for _, _, dependent in aligned],
            transform="historical correlation",
            periods=[period for period, _, _ in aligned],
            seasonal="not applicable",
            cutoff=cutoff,
            spearman=False,
        ),
        _get_correlation_statistic(
            left=[explanatory for _, explanatory, _ in aligned],
            right=[dependent for _, _, dependent in aligned],
            transform="spearman correlation",
            periods=[period for period, _, _ in aligned],
            seasonal="not applicable",
            cutoff=cutoff,
            spearman=True,
        ),
    ]
    if len(aligned) <= windows.rolling:
        return statistics
    # The aligned list is oldest-first, so the tail is the recent window.
    recent: list[tuple[date, float, float]] = aligned[-windows.rolling :]
    statistics.append(
        _get_correlation_statistic(
            left=[explanatory for _, explanatory, _ in recent],
            right=[dependent for _, _, dependent in recent],
            transform="rolling correlation",
            periods=[period for period, _, _ in recent],
            seasonal="not applicable",
            cutoff=cutoff,
            spearman=False,
        )
    )
    return statistics


def _choose_lag(*, correlations: list[LagCorrelation]) -> LagCorrelation | None:
    """Pick the largest absolute correlation, then the lag closest to zero."""
    chosen: LagCorrelation | None = None
    for item in correlations:
        if item.correlation is None:
            continue
        if chosen is None or chosen.correlation is None:
            chosen = item
            continue
        item_strength: float = abs(item.correlation)
        chosen_strength: float = abs(chosen.correlation)
        closer_tie: bool = item_strength == chosen_strength and (
            abs(item.lag) < abs(chosen.lag)
            or (abs(item.lag) == abs(chosen.lag) and item.lag > chosen.lag)
        )
        if item_strength > chosen_strength or closer_tie:
            chosen = item
    return chosen


def _unavailable_lead(*, reason: str, cutoff: str) -> StatisticResult:
    """Return an unavailable lead-lag statistic."""
    return get_unavailable_statistic(
        tool="S15",
        reason=reason,
        transform="lead-lag correlation",
        horizon="year earlier",
        unit="correlation",
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )


class _LeadLagEstimate(NamedTuple):
    """The lead-lag statistic and the lag it selected."""

    statistic: StatisticResult
    lag: int | None


def _get_available_lead_lag(
    *,
    chosen: LagCorrelation,
    correlation: float,
    periods: list[date],
    sample_name: str,
    contemporaneous: float | None,
    cutoff: str,
) -> _LeadLagEstimate:
    """Package the chosen lag with the window it was measured on."""
    statistic: StatisticResult = get_available_statistic(
        tool="S15",
        value=correlation,
        transform="lead-lag correlation",
        horizon="year earlier",
        reference_period=(
            f"{sample_name} of year-earlier changes. Lag {chosen.lag} means the "
            "explanatory series comes first when the lag is positive "
            "(Corr(X_t, Y_{t+k})). Selected by largest absolute correlation across "
            "candidate lags; overlapping year-earlier changes are not independent. "
            "Not a causal delay, a publication lead, or a forecast."
        ),
        sample_size=chosen.sample_size,
        unit="correlation",
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )
    # Year-earlier changes are oldest-first, so the ends are the fit window.
    detail: StatisticDetail = StatisticDetail(
        lag=chosen.lag,
        estimation_start=periods[0].isoformat(),
        estimation_end=periods[-1].isoformat(),
        band=_correlation_band(correlation=correlation),
    )
    if contemporaneous is not None:
        detail["contemporaneous_correlation"] = round(number=contemporaneous, ndigits=4)
    return _LeadLagEstimate(
        statistic=attach_statistic_detail(statistic=statistic, detail=detail),
        lag=chosen.lag,
    )


def _get_lead_lag_statistic(
    *,
    explanatory: list[float],
    dependent: list[float],
    periods: list[date],
    max_lag: int,
    cutoff: str,
    sample_name: str,
) -> _LeadLagEstimate:
    """Return the strongest lag in one window and the lag itself."""
    correlations: list[LagCorrelation] | None = list_cross_correlations(
        left=explanatory, right=dependent, max_lag=max_lag
    )
    if correlations is None:
        return _LeadLagEstimate(
            statistic=_unavailable_lead(
                reason=f"The {sample_name} sample is too short for lags of {max_lag} periods.",
                cutoff=cutoff,
            ),
            lag=None,
        )
    chosen: LagCorrelation | None = _choose_lag(correlations=correlations)
    contemporaneous: float | None = next(
        (item.correlation for item in correlations if item.lag == 0), None
    )
    if chosen is None or chosen.correlation is None:
        return _LeadLagEstimate(
            statistic=_unavailable_lead(
                reason="A series does not vary, so the lead-lag correlation is undefined.",
                cutoff=cutoff,
            ),
            lag=None,
        )
    return _get_available_lead_lag(
        chosen=chosen,
        correlation=chosen.correlation,
        periods=periods,
        sample_name=sample_name,
        contemporaneous=contemporaneous,
        cutoff=cutoff,
    )


def _list_lead_lag_statistics(
    *,
    aligned: list[tuple[date, float, float]],
    frequency: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Estimate the lead only for monthly and quarterly series, on one shared sample."""
    max_lag: int | None = LEAD_LAG_SPAN_BY_FREQUENCY.get(frequency)
    if max_lag is None:
        return [
            get_unavailable_statistic(
                tool="S15",
                reason="Annual series are not given a lead-lag estimate.",
                transform="lead-lag correlation",
                horizon="year earlier",
                unit="correlation",
                seasonal_treatment="not applicable",
                cutoff=cutoff,
            )
        ]
    explanatory: list[float] = [value for _, value, _ in aligned]
    dependent: list[float] = [value for _, _, value in aligned]
    periods: list[date] = [period for period, _, _ in aligned]
    full, full_lag = _get_lead_lag_statistic(
        explanatory=explanatory,
        dependent=dependent,
        periods=periods,
        max_lag=max_lag,
        cutoff=cutoff,
        sample_name="full aligned sample",
    )
    if full_lag is None or len(aligned) < 2 * (2 * max_lag + 3):
        return [full]
    midpoint: int = len(aligned) // 2
    _, earlier_lag = _get_lead_lag_statistic(
        explanatory=explanatory[:midpoint],
        dependent=dependent[:midpoint],
        periods=periods[:midpoint],
        max_lag=max_lag,
        cutoff=cutoff,
        sample_name="earlier window",
    )
    _, recent_lag = _get_lead_lag_statistic(
        explanatory=explanatory[midpoint:],
        dependent=dependent[midpoint:],
        periods=periods[midpoint:],
        max_lag=max_lag,
        cutoff=cutoff,
        sample_name="recent window",
    )
    stable: str = (
        "The same lag leads in the earlier and recent windows."
        if earlier_lag == full_lag and recent_lag == full_lag
        else "The leading lag is not the same in the earlier and recent windows."
    )
    full["reference_period"] = f"{full['reference_period']} {stable}"
    return [full]


class _RegressionFit(NamedTuple):
    """The slope statistic and the line it came from."""

    statistic: StatisticResult
    fitted: SimpleRegression | None


def _fit_regression(
    *,
    explanatory: list[float],
    dependent: list[float],
    periods: list[date],
    unit: str,
    cutoff: str,
) -> _RegressionFit:
    """Fit one contemporaneous line and describe the Newey-West slope error."""
    fitted: SimpleRegression | None = calculate_simple_regression(
        explanatory=explanatory, dependent=dependent
    )
    if fitted is None:
        return _RegressionFit(
            statistic=get_unavailable_statistic(
                tool="S16",
                reason="The regression is undefined because a series does not vary.",
                transform="sensitivity coefficient",
                horizon="year earlier",
                unit=unit,
                seasonal_treatment="not applicable",
                cutoff=cutoff,
            ),
            fitted=None,
        )
    # Aligned changes are oldest-first, so the ends are the fit window.
    statistic: StatisticResult = get_available_statistic(
        tool="S16",
        value=fitted.slope,
        transform="sensitivity coefficient",
        horizon="year earlier",
        reference_period=(
            f"{periods[0].isoformat()} to {periods[-1].isoformat()}. "
            f"Newey-West Bartlett bandwidth {fitted.bandwidth}, no finite-sample correction. "
            "Not a causal multiplier or an elasticity unless the changes are percent changes."
        ),
        sample_size=len(explanatory),
        unit=unit,
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )
    return _RegressionFit(
        statistic=attach_statistic_detail(
            statistic=statistic,
            detail=StatisticDetail(
                intercept=round(number=fitted.intercept, ndigits=4),
                standard_error=round(number=fitted.standard_error, ndigits=4),
                r_squared=round(number=fitted.r_squared, ndigits=4),
                adjusted_r_squared=round(number=fitted.adjusted_r_squared, ndigits=4),
                bandwidth=fitted.bandwidth,
                estimation_start=periods[0].isoformat(),
                estimation_end=periods[-1].isoformat(),
            ),
        ),
        fitted=fitted,
    )


def _residual_statistic(
    *, residual: float, sample_size: int, unit: str, cutoff: str
) -> StatisticResult:
    """Return the held-out residual in the dependent series' units."""
    statistic: StatisticResult = get_available_statistic(
        tool="S17",
        value=residual,
        transform="relationship residual",
        horizon="year earlier",
        reference_period=(
            "Latest dependent change minus the value implied by a fit that excludes it. "
            "Not a financing method or a fiscal impulse."
        ),
        sample_size=sample_size,
        unit=unit,
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )
    return attach_statistic_detail(
        statistic=statistic,
        detail=StatisticDetail(residual=round(number=residual, ndigits=4)),
    )


def _residual_position(
    *, residual: float, historical_residuals: list[float], cutoff: str
) -> StatisticResult:
    """Place the held-out residual against the estimation residuals."""
    z_score: float | None = calculate_z_score(
        current_value=residual, historical_values=historical_residuals
    )
    if z_score is None:
        return get_unavailable_statistic(
            tool="S17",
            reason="Historical residuals do not vary, so the residual has no z-score.",
            transform="residual z-score",
            horizon="year earlier",
            unit="standard deviations",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool="S17",
        value=z_score,
        transform="residual z-score",
        horizon="year earlier",
        reference_period=(
            "In-sample residuals of the estimation window, which excludes the report period."
        ),
        sample_size=len(historical_residuals),
        unit="standard deviations",
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )


def _list_residual_statistics(
    *,
    aligned: list[tuple[date, float, float]],
    minimum: int,
    unit: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Fit on earlier changes and place the latest residual against that history."""
    if len(aligned) < minimum + 1:
        return [
            get_unavailable_statistic(
                tool="S17",
                reason=(
                    f"A held-out residual needs {minimum + 1} aligned changes; "
                    f"{len(aligned)} are available."
                ),
                transform="relationship residual",
                horizon="year earlier",
                unit=unit,
                seasonal_treatment="not applicable",
                cutoff=cutoff,
            )
        ]
    # The last aligned change is the report period. The fit uses only earlier changes.
    history: list[tuple[date, float, float]] = aligned[:-1]
    fitted: SimpleRegression | None = calculate_simple_regression(
        explanatory=[value for _, value, _ in history],
        dependent=[value for _, _, value in history],
    )
    if fitted is None:
        return [
            get_unavailable_statistic(
                tool="S17",
                reason="The historical relationship could not be fit.",
                transform="relationship residual",
                horizon="year earlier",
                unit=unit,
                seasonal_treatment="not applicable",
                cutoff=cutoff,
            )
        ]
    # The aligned list is oldest-first, so the last triple is the report period.
    _, latest_explanatory, latest_dependent = aligned[-1]
    residual: float = latest_dependent - (
        fitted.intercept + fitted.slope * latest_explanatory
    )
    return [
        _residual_statistic(
            residual=residual, sample_size=len(history), unit=unit, cutoff=cutoff
        ),
        _residual_position(
            residual=residual,
            historical_residuals=fitted.residuals,
            cutoff=cutoff,
        ),
    ]


def _list_fit_statistics(
    *,
    aligned: list[tuple[date, float, float]],
    explanatory: ComparedSeries,
    dependent: ComparedSeries,
    minimum: int,
    cutoff: str,
) -> list[StatisticResult]:
    """Fit the descriptive line when the sample is long enough, and always try the residual."""
    unit: str = _slope_unit(explanatory=explanatory, dependent=dependent)
    statistics: list[StatisticResult] = []
    if len(aligned) >= minimum:
        # The descriptive fit uses every aligned change. S17 holds the last one out.
        fitted_pair: _RegressionFit = _fit_regression(
            explanatory=[value for _, value, _ in aligned],
            dependent=[value for _, _, value in aligned],
            periods=[period for period, _, _ in aligned],
            unit=unit,
            cutoff=cutoff,
        )
        # The residual refits without the latest change. This entry is the slope.
        statistics.append(fitted_pair.statistic)
    statistics.extend(
        _list_residual_statistics(
            aligned=aligned, minimum=minimum, unit=unit, cutoff=cutoff
        )
    )
    return statistics


def _list_pair_statistics(
    *,
    pair: _Relationship,
    explanatory: ComparedSeries,
    dependent: ComparedSeries,
    cutoff: str,
) -> list[RelationshipFigure]:
    """Correlate one pair and, where the registry asks, fit a line."""
    if explanatory.frequency != dependent.frequency:
        statistic: StatisticResult = get_unavailable_statistic(
            tool="S14",
            reason="The two series are not the same frequency, so they are not compared.",
            transform="historical correlation",
            horizon="year earlier",
            unit="correlation",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
        return [
            RelationshipFigure(
                left_label=pair.explanatory,
                right_label=pair.dependent,
                statistic=statistic,
            )
        ]
    windows: AssociationWindows | None = ASSOCIATION_WINDOWS_BY_FREQUENCY.get(
        explanatory.frequency
    )
    if windows is None:
        return []
    aligned: list[tuple[date, float, float]] = _list_aligned_pairs(
        explanatory=explanatory, dependent=dependent, cutoff=cutoff
    )
    statistics: list[StatisticResult] = _list_correlation_statistics(
        aligned=aligned, windows=windows, cutoff=cutoff
    )
    if pair.lead_lag:
        statistics.extend(
            _list_lead_lag_statistics(
                aligned=aligned, frequency=explanatory.frequency, cutoff=cutoff
            )
        )
    if pair.regression:
        statistics.extend(
            _list_fit_statistics(
                aligned=aligned,
                explanatory=explanatory,
                dependent=dependent,
                minimum=windows.minimum,
                cutoff=cutoff,
            )
        )
    return [
        RelationshipFigure(
            left_label=pair.explanatory,
            right_label=pair.dependent,
            statistic=statistic,
        )
        for statistic in statistics
    ]


def list_registered_relationships(
    *, series: list[ComparedSeries], cutoff: str
) -> list[RelationshipFigure]:
    """Attach each registered pair that is actually loaded for this country."""
    figures: list[RelationshipFigure] = []
    for pair in _RELATIONSHIPS:
        explanatory: ComparedSeries | None = find_compared_series(
            series=series, label=pair.explanatory
        )
        dependent: ComparedSeries | None = find_compared_series(
            series=series, label=pair.dependent
        )
        if explanatory is None or dependent is None:
            continue
        figures.extend(
            _list_pair_statistics(
                pair=pair,
                explanatory=explanatory,
                dependent=dependent,
                cutoff=cutoff,
            )
        )
    return figures
