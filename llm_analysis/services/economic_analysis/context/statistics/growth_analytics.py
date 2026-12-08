"""Growth, acceleration, amount-change, and annual statistics for one series."""

from datetime import date
from typing import NamedTuple

from core.services.calculations.time_series import (
    ValueChangeType,
    calculate_value_change,
)
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    StatisticResult,
    get_available_statistic,
    get_unavailable_statistic,
)


def calculate_growth_statistic(
    *,
    tool: str,
    current: float,
    previous: float,
    horizon: str,
    unit: str,
    seasonal_treatment: str,
    cutoff: str,
    use_relative_growth: bool,
) -> StatisticResult:
    """Return a growth rate or an absolute change, or why it is unavailable."""
    if use_relative_growth:
        growth: float | None = calculate_value_change(
            current=current,
            previous=previous,
            value_change_type=ValueChangeType.PERCENT,
        )
        if growth is None:
            return get_unavailable_statistic(
                tool=tool,
                reason="Previous level is zero, negative, or missing, so percent growth is not used.",
                transform="relative growth",
                horizon=horizon,
                unit=unit,
                seasonal_treatment=seasonal_treatment,
                cutoff=cutoff,
            )
        return get_available_statistic(
            tool=tool,
            value=growth,
            transform="relative growth",
            horizon=horizon,
            reference_period=horizon,
            sample_size=2,
            unit=unit,
            seasonal_treatment=seasonal_treatment,
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool=tool,
        value=current - previous,
        transform="absolute change",
        horizon=horizon,
        reference_period=horizon,
        sample_size=2,
        unit=unit,
        seasonal_treatment=seasonal_treatment,
        cutoff=cutoff,
    )


def calculate_recovery_share(
    *, current: float, peak: float, trough: float
) -> float | None:
    """Return how much of a peak-to-trough drop the current level has regained, in percent.

    'peak', 'trough', and 'current' are levels on one series. Returns None when
    the peak-to-trough gap is zero.
    """
    contraction: float = peak - trough
    if contraction == 0:
        return None
    return 100.0 * (current - trough) / contraction


def sum_deannualized_values(*, values: list[float], periods_per_year: int) -> float:
    """Sum series levels after dividing each by 'periods_per_year'.

    Use this when each print is an annualized amount and the sum should be a
    period total (for example SAAR quarters into a year-to-date total).
    """
    if periods_per_year <= 0:
        raise ValueError(
            "Deannualized sum needs a positive periods_per_year "
            f"(periods_per_year={periods_per_year!r})."
        )
    return sum(value / periods_per_year for value in values)


def calculate_deflated_percent_change(
    *, nominal_percent: float, price_percent: float
) -> float:
    """Return the real percent change implied by a nominal and a price percent change.

    Both inputs are period percent changes on aligned series (for example nominal
    GDP growth and a price index). Built as a 'PERCENT' change of
    '1 + nominal_percent / 100' over '1 + price_percent / 100'.
    """
    deflated_percent: float | None = calculate_value_change(
        current=1.0 + nominal_percent / 100.0,
        previous=1.0 + price_percent / 100.0,
        value_change_type=ValueChangeType.PERCENT,
    )
    if deflated_percent is None:
        raise ValueError(
            "Deflated percent change could not be computed "
            f"(nominal_percent={nominal_percent!r}, "
            f"price_percent={price_percent!r})."
        )
    return deflated_percent


def calculate_mean_change_for_period_window(
    *, values_oldest_first: list[float], window_length: int
) -> float | None:
    """Return the percent change between consecutive period-window means.

    'values_oldest_first' is one series in chronological order. Returns None when
    the series is shorter than two windows. A zero prior-window mean raises
    through 'calculate_value_change'.
    """
    if window_length <= 0 or len(values_oldest_first) < window_length * 2:
        return None
    # The series is oldest-first, so the tail is the latest window.
    recent_window: list[float] = values_oldest_first[-window_length:]
    prior_window: list[float] = values_oldest_first[-2 * window_length : -window_length]
    return calculate_value_change(
        current=sum(recent_window) / window_length,
        previous=sum(prior_window) / window_length,
        value_change_type=ValueChangeType.PERCENT,
    )


def calculate_carry_over_percent(*, period_levels: list[float]) -> float | None:
    """Return percent growth of the last level versus the average of the levels.

    'period_levels' is one unfinished year (or similar window) oldest-first. This
    is the carry-over if the following year stayed at the last period. At least
    two periods are required.
    """
    if len(period_levels) < 2:
        return None
    average_level: float = sum(period_levels) / len(period_levels)
    # The last level is the final period being carried into the next year.
    return calculate_value_change(
        current=period_levels[-1],
        previous=average_level,
        value_change_type=ValueChangeType.PERCENT,
    )


class GrowthStatistics(NamedTuple):
    """Growth rates, their acceleration, and the gaps that could not be filled."""

    statistics: list[StatisticResult]
    limitations: list[str]


def shift_months(*, period: date, months: int) -> date:
    """Return the first of the month 'months' away from 'period'."""
    month_index: int = period.year * 12 + (period.month - 1) + months
    return date(year=month_index // 12, month=month_index % 12 + 1, day=1)


def get_step_months(*, frequency: str) -> int:
    """Return how many months one publication step covers."""
    if frequency == EconomicPublicationFrequencyChoices.ANNUAL.value:
        return 12
    if frequency == EconomicPublicationFrequencyChoices.MONTHLY.value:
        return 1
    return 3


def get_periods_per_year(*, frequency: str) -> int:
    """Return how many observations of this frequency make one year."""
    if frequency == EconomicPublicationFrequencyChoices.MONTHLY.value:
        return 12
    if frequency == EconomicPublicationFrequencyChoices.ANNUAL.value:
        return 1
    return 4


def _get_growth_at_period(
    *,
    period: date,
    months: int,
    horizon: str,
    by_period: dict[date, float],
    use_relative_growth: bool,
    absolute_change_unit: str,
    seasonal: str,
    cutoff: str,
) -> StatisticResult | None:
    """Return growth ending on 'period', or None when either point is missing."""
    current: float | None = by_period.get(period)
    previous: float | None = by_period.get(shift_months(period=period, months=-months))
    if current is None or previous is None:
        return None
    return calculate_growth_statistic(
        tool="S1",
        current=current,
        previous=previous,
        horizon=horizon,
        unit="percent" if use_relative_growth else absolute_change_unit,
        seasonal_treatment=seasonal,
        cutoff=cutoff,
        use_relative_growth=use_relative_growth,
    )


def _get_annualized_quarter_growth(
    *, latest: StatisticResult, seasonal: str, cutoff: str
) -> StatisticResult | None:
    """Raise one quarterly percent change to an annual pace."""
    if (
        not latest["available"]
        or latest["value"] is None
        or latest["transform"] != "relative growth"
        or latest["horizon"] != "previous period"
    ):
        return None
    annualized: float | None = calculate_value_change(
        current=1.0 + latest["value"] / 100.0,
        previous=1.0,
        value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
        annualized_ratio=4.0,
    )
    if annualized is None:
        return None
    return get_available_statistic(
        tool="S1",
        value=annualized,
        transform="annualized previous-period growth",
        horizon="previous period, annualized",
        reference_period=(
            "Quarterly percent growth raised to an annual pace. Not a forecast, "
            "and not the year-earlier rate."
        ),
        sample_size=2,
        unit="percent",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def _get_acceleration_statistic(
    *,
    latest: StatisticResult,
    prior: StatisticResult | None,
    absolute_change_unit: str,
    horizon: str,
    seasonal: str,
    cutoff: str,
) -> StatisticResult | None:
    """Return the change between two growth rates of the same kind."""
    if (
        prior is None
        or not latest["available"]
        or not prior["available"]
        or latest["value"] is None
        or prior["value"] is None
        or latest["transform"] != prior["transform"]
    ):
        return None
    return get_available_statistic(
        tool="S3",
        value=latest["value"] - prior["value"],
        transform="growth acceleration",
        horizon=horizon,
        reference_period=f"{horizon} growth minus the prior {horizon} growth",
        sample_size=3,
        unit=(
            "percentage points"
            if latest["transform"] == "relative growth"
            else absolute_change_unit
        ),
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def _get_horizon_acceleration(
    *,
    frequency: str,
    latest_period: date,
    months: int,
    horizon: str,
    by_period: dict[date, float],
    use_relative_growth: bool,
    absolute_change_unit: str,
    latest: StatisticResult,
    seasonal: str,
    cutoff: str,
) -> StatisticResult | None:
    """Return acceleration against the previous step's growth of the same kind."""
    prior_period: date = shift_months(
        period=latest_period, months=-get_step_months(frequency=frequency)
    )
    return _get_acceleration_statistic(
        latest=latest,
        prior=_get_growth_at_period(
            period=prior_period,
            months=months,
            horizon=horizon,
            by_period=by_period,
            use_relative_growth=use_relative_growth,
            absolute_change_unit=absolute_change_unit,
            seasonal=seasonal,
            cutoff=cutoff,
        ),
        absolute_change_unit=absolute_change_unit,
        horizon=horizon,
        seasonal=seasonal,
        cutoff=cutoff,
    )


def _list_one_horizon_growth(
    *,
    frequency: str,
    latest_period: date,
    months: int,
    horizon: str,
    by_period: dict[date, float],
    use_relative_growth: bool,
    absolute_change_unit: str,
    seasonal: str,
    cutoff: str,
) -> GrowthStatistics:
    """Return growth, its annualized pace when that applies, and acceleration."""
    latest: StatisticResult | None = _get_growth_at_period(
        period=latest_period,
        months=months,
        horizon=horizon,
        by_period=by_period,
        use_relative_growth=use_relative_growth,
        absolute_change_unit=absolute_change_unit,
        seasonal=seasonal,
        cutoff=cutoff,
    )
    if latest is None:
        missing: str = f"No observation {horizon} for the comparison; the latest point was not reused."
        return GrowthStatistics(statistics=[], limitations=[missing])
    statistics: list[StatisticResult] = [latest]
    if (
        frequency == EconomicPublicationFrequencyChoices.QUARTERLY.value
        and horizon == "previous period"
    ):
        annualized: StatisticResult | None = _get_annualized_quarter_growth(
            latest=latest, seasonal=seasonal, cutoff=cutoff
        )
        if annualized is not None:
            statistics.append(annualized)
    acceleration: StatisticResult | None = _get_horizon_acceleration(
        frequency=frequency,
        latest_period=latest_period,
        months=months,
        horizon=horizon,
        by_period=by_period,
        use_relative_growth=use_relative_growth,
        absolute_change_unit=absolute_change_unit,
        latest=latest,
        seasonal=seasonal,
        cutoff=cutoff,
    )
    if acceleration is None:
        return GrowthStatistics(
            statistics=statistics,
            limitations=[
                f"Acceleration versus {horizon} is unavailable because one growth rate is missing."
            ],
        )
    statistics.append(acceleration)
    return GrowthStatistics(statistics=statistics, limitations=[])


def list_amount_changes(
    *,
    frequency: str,
    latest_period: date,
    by_period: dict[date, float],
    absolute_change_unit: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Return the currency change of a stock beside its percent growth."""
    step_months: int = get_step_months(frequency=frequency)
    statistics: list[StatisticResult] = []
    for months, horizon in ((step_months, "previous period"), (12, "year earlier")):
        amount_change: StatisticResult | None = _get_growth_at_period(
            period=latest_period,
            months=months,
            horizon=horizon,
            by_period=by_period,
            use_relative_growth=False,
            absolute_change_unit=absolute_change_unit,
            seasonal=seasonal,
            cutoff=cutoff,
        )
        if amount_change is not None:
            statistics.append(amount_change)
    return statistics


def list_growth_and_acceleration(
    *,
    frequency: str,
    latest_period: date,
    by_period: dict[date, float],
    use_relative_growth: bool,
    absolute_change_unit: str,
    seasonal: str,
    cutoff: str,
) -> GrowthStatistics:
    """Compare the latest point with the previous period and a year earlier."""
    step_months: int = get_step_months(frequency=frequency)
    statistics: list[StatisticResult] = []
    limitations: list[str] = []
    for months, horizon in ((step_months, "previous period"), (12, "year earlier")):
        step: GrowthStatistics = _list_one_horizon_growth(
            frequency=frequency,
            latest_period=latest_period,
            months=months,
            horizon=horizon,
            by_period=by_period,
            use_relative_growth=use_relative_growth,
            absolute_change_unit=absolute_change_unit,
            seasonal=seasonal,
            cutoff=cutoff,
        )
        statistics.extend(step.statistics)
        limitations.extend(step.limitations)
    return GrowthStatistics(statistics=statistics, limitations=limitations)


def _values_in_year(*, ordered: list[tuple[date, float]], year: int) -> list[float]:
    """Return observations whose calendar year is 'year', oldest first."""
    return [value for period, value in ordered if period.year == year]


def _get_annual_average_statistic(
    *,
    current_values: list[float],
    previous_values: list[float],
    expected_count: int,
    use_relative_growth: bool,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Compare the year's average level with the previous year's average."""
    if len(current_values) != expected_count or len(previous_values) != expected_count:
        return get_unavailable_statistic(
            tool="S1",
            reason=(
                f"Annual-average growth needs {expected_count} observations "
                "in the reporting year and in the year before."
            ),
            transform="annual average growth",
            horizon="calendar year",
            unit="percent" if use_relative_growth else "points",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    current_average: float = sum(current_values) / expected_count
    previous_average: float = sum(previous_values) / expected_count
    if use_relative_growth:
        growth: float | None = calculate_value_change(
            current=current_average,
            previous=previous_average,
            value_change_type=ValueChangeType.PERCENT,
        )
        if growth is None:
            return get_unavailable_statistic(
                tool="S1",
                reason="Previous year's average is zero, negative, or missing.",
                transform="annual average growth",
                horizon="calendar year",
                unit="percent",
                seasonal_treatment=seasonal,
                cutoff=cutoff,
            )
        value: float = growth
    else:
        value = current_average - previous_average
    return get_available_statistic(
        tool="S1",
        value=value,
        transform="annual average growth",
        horizon="calendar year",
        reference_period="average of the reporting year minus the year before",
        sample_size=expected_count * 2,
        unit="percent" if use_relative_growth else "points",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def _with_transform(*, statistic: StatisticResult, transform: str) -> StatisticResult:
    """Return a copy of 'statistic' with a different transform name."""
    return StatisticResult(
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


def _get_fourth_quarter_growth_statistic(
    *,
    ordered: list[tuple[date, float]],
    year: int,
    end_month: int,
    use_relative_growth: bool,
    seasonal: str,
    cutoff: str,
) -> StatisticResult | None:
    """Compare the last period of the year with the same period a year earlier."""
    # Usage of dict: keys are the observation dates present for this series.
    by_period: dict[date, float] = dict(ordered)
    current: float | None = by_period.get(date(year=year, month=end_month, day=1))
    previous: float | None = by_period.get(date(year=year - 1, month=end_month, day=1))
    if current is None or previous is None:
        return get_unavailable_statistic(
            tool="S1",
            reason="Q4-to-Q4 growth needs the last period of both years.",
            transform="Q4 to Q4 growth" if use_relative_growth else "Q4 to Q4 change",
            horizon="fourth quarter",
            unit="percent" if use_relative_growth else "points",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    growth: StatisticResult = calculate_growth_statistic(
        tool="S1",
        current=current,
        previous=previous,
        horizon="fourth quarter",
        unit="percent" if use_relative_growth else "points",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
        use_relative_growth=use_relative_growth,
    )
    return _with_transform(
        statistic=growth,
        transform="Q4 to Q4 growth" if use_relative_growth else "Q4 to Q4 change",
    )


def _get_carry_over_statistic(
    *,
    period_levels: list[float],
    expected_count: int,
    frequency: str,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Return carry-over from the periods inside the reporting year."""
    if frequency == EconomicPublicationFrequencyChoices.ANNUAL.value:
        return get_unavailable_statistic(
            tool="S20",
            reason="Carry-over needs the periods inside the year, and this series is annual.",
            transform="carry-over",
            horizon="following year",
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    if len(period_levels) != expected_count:
        return get_unavailable_statistic(
            tool="S20",
            reason=(
                f"Carry-over needs {expected_count} observations in the reporting year."
            ),
            transform="carry-over",
            horizon="following year",
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    carry_over: float | None = calculate_carry_over_percent(period_levels=period_levels)
    if carry_over is None:
        return get_unavailable_statistic(
            tool="S20",
            reason="Carry-over needs at least two strictly positive levels.",
            transform="carry-over",
            horizon="following year",
            unit="percent",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool="S20",
        value=carry_over,
        transform="carry-over",
        horizon="following year",
        reference_period="last level of the year versus the year's average level",
        sample_size=len(period_levels),
        unit="percent",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def list_annual_statistics(
    *,
    ordered: list[tuple[date, float]],
    frequency: str,
    reporting_year: int,
    use_relative_growth: bool,
    include_carry_over: bool,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Add annual-average growth, Q4-to-Q4 growth, and carry-over for an annual context."""
    expected_count: int = get_periods_per_year(frequency=frequency)
    statistics: list[StatisticResult] = [
        _get_annual_average_statistic(
            current_values=_values_in_year(ordered=ordered, year=reporting_year),
            previous_values=_values_in_year(ordered=ordered, year=reporting_year - 1),
            expected_count=expected_count,
            use_relative_growth=use_relative_growth,
            seasonal=seasonal,
            cutoff=cutoff,
        )
    ]
    end_month: int | None = (
        None
        if frequency == EconomicPublicationFrequencyChoices.ANNUAL.value
        else 12
        if frequency == EconomicPublicationFrequencyChoices.MONTHLY.value
        else 10
    )
    if end_month is not None:
        fourth_quarter: StatisticResult | None = _get_fourth_quarter_growth_statistic(
            ordered=ordered,
            year=reporting_year,
            end_month=end_month,
            use_relative_growth=use_relative_growth,
            seasonal=seasonal,
            cutoff=cutoff,
        )
        if fourth_quarter is not None:
            statistics.append(fourth_quarter)
    if include_carry_over:
        statistics.append(
            _get_carry_over_statistic(
                period_levels=_values_in_year(ordered=ordered, year=reporting_year),
                expected_count=expected_count,
                frequency=frequency,
                seasonal=seasonal,
                cutoff=cutoff,
            )
        )
    return statistics
