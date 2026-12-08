"""Build writer-facing context for one economic indicator series."""

from datetime import date
from typing import NamedTuple, TypedDict

from core.services.calculations.time_series import (
    ValueChangeType,
    calculate_value_change,
)
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.common import ANNUALIZED_ABS_LEVEL_TICKERS
from economic_overview.services.config.eurostat import NON_SEASONALLY_ADJUSTED_TICKERS
from llm_analysis.models import EconomicRecapHorizonChoices
from llm_analysis.services.economic_analysis.context.economic_indicator.llm_indicator_guideline import (
    LEVEL_FAMILIES,
    POSITION_FAMILIES,
    StatisticalFamily,
    get_price_basis,
    get_seasonal_adjustment,
    get_statistical_family,
    get_survey_threshold,
    uses_relative_growth,
)
from llm_analysis.services.economic_analysis.context.statistics.growth_analytics import (
    GrowthStatistics,
    calculate_mean_change_for_period_window,
    get_step_months,
    list_amount_changes,
    list_annual_statistics,
    list_growth_and_acceleration,
    shift_months,
    sum_deannualized_values,
)
from llm_analysis.services.economic_analysis.context.statistics.history_analytics import (
    get_recovery_statistic,
    list_position_statistics,
    list_trend_statistics,
)
from llm_analysis.services.economic_analysis.context.statistics.path_analytics import (
    list_depth_statistics,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    StatisticResult,
    get_absolute_change_unit,
    get_available_statistic,
    get_level_unit,
    get_unavailable_statistic,
)


class ObservationLevel(TypedDict):
    """One stored level and the period it refers to."""

    value: float
    period: str


class SeriesContext(TypedDict):
    """Metadata and statistics for one indicator series."""

    category: str
    series_label: str
    full_name: str
    technical_name: str
    ticker: str
    frequency: str
    source: str
    description: str
    measure_type: str
    base_unit: str
    base_currency: str
    default_mode: str
    parent_series_label: str
    expansion_relation: str
    statistical_family: str
    level_unit: str
    price_basis: str
    seasonal_adjustment: str
    survey_threshold: float | None
    latest_level: ObservationLevel | None
    previous_level: ObservationLevel | None
    limitations: list[str]
    statistics: list[StatisticResult]


def _get_series_context(
    *,
    category: str,
    series_label: str,
    full_name: str,
    technical_name: str,
    ticker: str,
    frequency: str,
    source: str,
    description: str,
    measure_type: str,
    base_unit: str,
    base_currency: str,
    default_mode: str,
    parent_series_label: str,
    expansion_relation: str,
    family: StatisticalFamily,
    limitations: list[str],
    statistics: list[StatisticResult],
    seasonal_adjustment: str,
    latest_level: ObservationLevel | None,
    previous_level: ObservationLevel | None,
) -> SeriesContext:
    """Pack one series' metadata, limitations, and statistics."""
    return SeriesContext(
        category=category,
        series_label=series_label,
        full_name=full_name,
        technical_name=technical_name,
        ticker=ticker,
        frequency=frequency,
        source=source,
        description=description,
        measure_type=measure_type,
        base_unit=base_unit,
        base_currency=base_currency,
        default_mode=default_mode,
        parent_series_label=parent_series_label,
        expansion_relation=expansion_relation,
        statistical_family=family.value,
        level_unit=get_level_unit(base_unit=base_unit, base_currency=base_currency),
        price_basis=get_price_basis(series_label=series_label),
        seasonal_adjustment=seasonal_adjustment,
        survey_threshold=get_survey_threshold(series_label=series_label),
        latest_level=latest_level,
        previous_level=previous_level,
        limitations=limitations,
        statistics=statistics,
    )


def _get_momentum_statistic(
    *,
    ticker: str,
    ordered: list[tuple[date, float]],
    seasonal: str,
    cutoff: str,
) -> StatisticResult | None:
    """Return three-month momentum, or an explicit skip when the series is not adjusted."""
    # Market prices (equity indexes) are not seasonally adjusted but still use momentum.
    if ticker in NON_SEASONALLY_ADJUSTED_TICKERS:
        return get_unavailable_statistic(
            tool="S2",
            reason="Series is not seasonally adjusted, so short-term momentum is not used.",
            transform="three-month momentum",
            horizon="three months",
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    momentum: float | None = calculate_mean_change_for_period_window(
        values_oldest_first=[value for _, value in ordered],
        window_length=3,
    )
    if momentum is None:
        return None
    return get_available_statistic(
        tool="S2",
        value=momentum,
        transform="three-month momentum",
        horizon="three months",
        reference_period="latest six monthly observations",
        sample_size=6,
        unit="percent",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def _get_annualized_flow_statistic(
    *,
    frequency: str,
    ordered: list[tuple[date, float]],
    seasonal: str,
    cutoff: str,
) -> StatisticResult | None:
    """Sum the latest annualized prints after turning them into period flows."""
    divisor: int = (
        12 if frequency == EconomicPublicationFrequencyChoices.MONTHLY.value else 4
    )
    # The last three points are the reporting window for a quarterly sum of monthly prints.
    window: list[float] = [value for _, value in ordered[-3:]]
    flow_sum: float = sum_deannualized_values(values=window, periods_per_year=divisor)
    return get_available_statistic(
        tool="flow_sum",
        value=flow_sum,
        transform="sum of period flows",
        horizon="latest observations",
        reference_period=f"divided by {divisor} because the print is annualized",
        sample_size=len(window),
        unit="period flow",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def _list_momentum_and_flow_statistics(
    *,
    family: StatisticalFamily,
    frequency: str,
    ticker: str,
    ordered: list[tuple[date, float]],
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Add short-term momentum only for seasonally adjusted levels, and flow sums."""
    statistics: list[StatisticResult] = []
    wants_momentum: bool = (
        frequency == EconomicPublicationFrequencyChoices.MONTHLY.value
        and family in {StatisticalFamily.POSITIVE_LEVEL, StatisticalFamily.FLOW}
    )
    if wants_momentum:
        momentum: StatisticResult | None = _get_momentum_statistic(
            ticker=ticker, ordered=ordered, seasonal=seasonal, cutoff=cutoff
        )
        if momentum is not None:
            statistics.append(momentum)
            statistics.extend(
                _list_annualized_momentum(
                    momentum=momentum, seasonal=seasonal, cutoff=cutoff
                )
            )
    if family == StatisticalFamily.FLOW and ticker in ANNUALIZED_ABS_LEVEL_TICKERS:
        flow_sum: StatisticResult | None = _get_annualized_flow_statistic(
            frequency=frequency, ordered=ordered, seasonal=seasonal, cutoff=cutoff
        )
        if flow_sum is not None:
            statistics.append(flow_sum)
    return statistics


def _list_level_path_statistics(
    *,
    family: StatisticalFamily,
    frequency: str,
    ordered: list[tuple[date, float]],
    values_oldest_first: list[float],
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Add trends and a recovery share for positive levels and flows."""
    if family not in LEVEL_FAMILIES:
        return []
    statistics: list[StatisticResult] = list_trend_statistics(
        values_oldest_first=values_oldest_first,
        frequency=frequency,
        seasonal=seasonal,
        cutoff=cutoff,
    )
    statistics.append(
        get_recovery_statistic(ordered=ordered, seasonal=seasonal, cutoff=cutoff)
    )
    return statistics


class _ObservationStatistics(NamedTuple):
    """Limitations and statistics computed from one series' stored points."""

    limitations: list[str]
    statistics: list[StatisticResult]
    latest_level: ObservationLevel | None
    previous_level: ObservationLevel | None


def _list_annualized_momentum(
    *, momentum: StatisticResult, seasonal: str, cutoff: str
) -> list[StatisticResult]:
    """Raise three-month momentum to an annual pace when that momentum exists."""
    if not momentum["available"] or momentum["value"] is None:
        return []
    annualized: float | None = calculate_value_change(
        current=1.0 + momentum["value"] / 100.0,
        previous=1.0,
        value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
        annualized_ratio=4.0,
    )
    if annualized is None:
        return []
    return [
        get_available_statistic(
            tool="S2",
            value=annualized,
            transform="annualized three-month momentum",
            horizon="three months, annualized",
            reference_period=(
                "Three-month average momentum raised to an annual pace. "
                "Not the year-earlier rate, and not a forecast."
            ),
            sample_size=6,
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    ]


class _LevelPair(NamedTuple):
    """The latest stored level and the previous step, when that step exists."""

    latest: ObservationLevel
    previous: ObservationLevel | None


def _get_level_pair(
    *,
    ordered: list[tuple[date, float]],
    frequency: str,
) -> _LevelPair:
    """Return the latest stored level and the previous step, when that step exists."""
    # The series is oldest-first, so the last point is the latest stored value.
    latest_period, latest_value = ordered[-1]
    latest_level: ObservationLevel = ObservationLevel(
        value=latest_value, period=latest_period.isoformat()
    )
    # Usage of dict: keys are the observation dates present for this series.
    by_period: dict[date, float] = dict(ordered)
    previous_period: date = shift_months(
        period=latest_period, months=-get_step_months(frequency=frequency)
    )
    previous_value: float | None = by_period.get(previous_period)
    if previous_value is None:
        return _LevelPair(latest=latest_level, previous=None)
    return _LevelPair(
        latest=latest_level,
        previous=ObservationLevel(
            value=previous_value, period=previous_period.isoformat()
        ),
    )


def _list_remaining_statistics(
    *,
    family: StatisticalFamily,
    frequency: str,
    ticker: str,
    ordered: list[tuple[date, float]],
    latest_period: date,
    latest_value: float,
    by_period: dict[date, float],
    base_unit: str,
    base_currency: str,
    use_relative_growth: bool,
    absolute_change_unit: str,
    seasonal: str,
    cutoff: str,
    horizon: str,
) -> list[StatisticResult]:
    """Add stock amounts, path statistics, and historical depth, in that order."""
    statistics: list[StatisticResult] = []
    if family == StatisticalFamily.STOCK:
        statistics.extend(
            list_amount_changes(
                frequency=frequency,
                latest_period=latest_period,
                by_period=by_period,
                absolute_change_unit=absolute_change_unit,
                seasonal=seasonal,
                cutoff=cutoff,
            )
        )
    statistics.extend(
        _list_extra_statistics(
            family=family,
            frequency=frequency,
            ticker=ticker,
            ordered=ordered,
            latest_value=latest_value,
            base_unit=base_unit,
            base_currency=base_currency,
            seasonal=seasonal,
            cutoff=cutoff,
            horizon=horizon,
            use_relative_growth=use_relative_growth,
        )
    )
    statistics.extend(
        list_depth_statistics(
            ordered=ordered,
            frequency=frequency,
            ticker=ticker,
            include_trend_deviation=family in LEVEL_FAMILIES,
            use_relative_growth=use_relative_growth,
            absolute_change_unit=absolute_change_unit,
            seasonal=seasonal,
            cutoff=cutoff,
        )
    )
    return statistics


def _collect_observation_statistics(
    *,
    frequency: str,
    ticker: str,
    base_unit: str,
    base_currency: str,
    family: StatisticalFamily,
    observations: list[tuple[date, float]],
    cutoff: str,
    horizon: str,
) -> _ObservationStatistics:
    """Compare the latest point with earlier periods and with its own history."""
    ordered: list[tuple[date, float]] = sorted(observations, key=lambda item: item[0])
    # The series is oldest-first, so the last point is the latest stored value.
    latest_period, latest_value = ordered[-1]
    # Usage of dict: keys are the observation dates present for this series.
    by_period: dict[date, float] = dict(ordered)
    seasonal: str = get_seasonal_adjustment(ticker=ticker)
    use_relative_growth: bool = uses_relative_growth(family=family)
    absolute_change_unit: str = get_absolute_change_unit(
        family=family.value, base_unit=base_unit, base_currency=base_currency
    )
    growth: GrowthStatistics = list_growth_and_acceleration(
        frequency=frequency,
        latest_period=latest_period,
        by_period=by_period,
        use_relative_growth=use_relative_growth,
        absolute_change_unit=absolute_change_unit,
        seasonal=seasonal,
        cutoff=cutoff,
    )
    statistics: list[StatisticResult] = list(growth.statistics)
    statistics.extend(
        _list_remaining_statistics(
            family=family,
            frequency=frequency,
            ticker=ticker,
            ordered=ordered,
            latest_period=latest_period,
            latest_value=latest_value,
            by_period=by_period,
            base_unit=base_unit,
            base_currency=base_currency,
            use_relative_growth=use_relative_growth,
            absolute_change_unit=absolute_change_unit,
            seasonal=seasonal,
            cutoff=cutoff,
            horizon=horizon,
        )
    )
    latest_level, previous_level = _get_level_pair(ordered=ordered, frequency=frequency)
    return _ObservationStatistics(
        limitations=growth.limitations,
        statistics=statistics,
        latest_level=latest_level,
        previous_level=previous_level,
    )


def _list_extra_statistics(
    *,
    family: StatisticalFamily,
    frequency: str,
    ticker: str,
    ordered: list[tuple[date, float]],
    latest_value: float,
    base_unit: str,
    base_currency: str,
    seasonal: str,
    cutoff: str,
    horizon: str,
    use_relative_growth: bool,
) -> list[StatisticResult]:
    """Add momentum, trends, position, and annual figures that apply to this family."""
    statistics: list[StatisticResult] = _list_momentum_and_flow_statistics(
        family=family,
        frequency=frequency,
        ticker=ticker,
        ordered=ordered,
        seasonal=seasonal,
        cutoff=cutoff,
    )
    statistics.extend(
        _list_level_path_statistics(
            family=family,
            frequency=frequency,
            ordered=ordered,
            values_oldest_first=[value for _, value in ordered],
            seasonal=seasonal,
            cutoff=cutoff,
        )
    )
    if family in POSITION_FAMILIES:
        statistics.extend(
            list_position_statistics(
                current=latest_value,
                historical_values=[value for _, value in ordered[:-1]],
                frequency=frequency,
                unit=get_level_unit(base_unit=base_unit, base_currency=base_currency),
                seasonal=seasonal,
                cutoff=cutoff,
            )
        )
    if horizon == EconomicRecapHorizonChoices.ANNUAL.value:
        statistics.extend(
            list_annual_statistics(
                ordered=ordered,
                frequency=frequency,
                reporting_year=date.fromisoformat(cutoff).year,
                use_relative_growth=use_relative_growth,
                include_carry_over=family in LEVEL_FAMILIES,
                seasonal=seasonal,
                cutoff=cutoff,
            )
        )
    return statistics


def _load_observation_statistics(
    *,
    series_label: str,
    frequency: str,
    ticker: str,
    base_unit: str,
    base_currency: str,
    family: StatisticalFamily,
    observations: list[tuple[date, float]],
    cutoff: str,
    horizon: str,
) -> _ObservationStatistics:
    """Compute statistics, or record that the series has no stored points."""
    if not observations:
        return _ObservationStatistics(
            limitations=[
                f"No stored observations for {series_label} at or before {cutoff}."
            ],
            statistics=[],
            latest_level=None,
            previous_level=None,
        )
    return _collect_observation_statistics(
        frequency=frequency,
        ticker=ticker,
        base_unit=base_unit,
        base_currency=base_currency,
        family=family,
        observations=observations,
        cutoff=cutoff,
        horizon=horizon,
    )


def build_series_statistics(
    *,
    category: str,
    series_label: str,
    full_name: str,
    technical_name: str,
    frequency: str,
    source: str,
    description: str,
    measure_type: str,
    base_unit: str,
    base_currency: str,
    default_mode: str,
    parent_series_label: str,
    expansion_relation: str,
    ticker: str,
    observations: list[tuple[date, float]],
    cutoff: str,
    horizon: str = "quarterly",
) -> SeriesContext:
    """Turn stored points into statistics. A missing point stays a limitation."""
    family: StatisticalFamily = get_statistical_family(
        series_label=series_label, measure_type=measure_type, base_unit=base_unit
    )
    collected: _ObservationStatistics = _load_observation_statistics(
        series_label=series_label,
        frequency=frequency,
        ticker=ticker,
        base_unit=base_unit,
        base_currency=base_currency,
        family=family,
        observations=observations,
        cutoff=cutoff,
        horizon=horizon,
    )
    return _get_series_context(
        category=category,
        series_label=series_label,
        full_name=full_name,
        technical_name=technical_name,
        ticker=ticker,
        frequency=frequency,
        source=source,
        description=description,
        measure_type=measure_type,
        base_unit=base_unit,
        base_currency=base_currency,
        default_mode=default_mode,
        parent_series_label=parent_series_label,
        expansion_relation=expansion_relation,
        family=family,
        limitations=collected.limitations,
        statistics=collected.statistics,
        seasonal_adjustment=get_seasonal_adjustment(ticker=ticker),
        latest_level=collected.latest_level,
        previous_level=collected.previous_level,
    )
