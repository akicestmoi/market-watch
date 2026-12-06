"""Between-series figures for the economic recap context."""

from datetime import date
from typing import NamedTuple, TypedDict

from llm_analysis.services.economic_analysis.context.economic_indicator.indicator_series_context import (
    SeriesContext,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.llm_indicator_guideline import (
    StatisticalFamily,
    uses_relative_growth,
)
from llm_analysis.services.economic_analysis.context.statistics.contribution_analytics import (
    get_gap_statistic,
    get_implicit_price_statistic,
    list_debt_dynamics_statistics,
    scale_to_parent_unit,
)
from llm_analysis.services.economic_analysis.context.statistics.growth_analytics import (
    get_periods_per_year,
    shift_months,
)
from llm_analysis.services.economic_analysis.context.statistics.relationship_analytics import (
    ComparedSeries,
    RelationshipFigure,
    list_relationship_figures,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    StatisticResult,
)

_GROWTH_GAP_PAIRS: tuple[tuple[str, str], ...] = (
    ("Household Consumption", "Real Disposable Household Income"),
    ("Nominal Household Debt", "Nominal Disposable Household Income"),
    ("Corporate Debt", "Nominal GDP"),
    ("Government Debt", "Nominal GDP"),
    ("Government Expenditure", "Government Revenue"),
    ("Nominal GDP", "Real GDP"),
    ("Exports", "Imports"),
    ("Consumer Price Index", "Core CPI (excl. Food & Energy)"),
    ("Producer Price Index", "Consumer Price Index"),
)


_CHANGE_GAP_PAIRS: tuple[tuple[str, str], ...] = (
    ("S&P Manufacturing PMI", "S&P Services PMI"),
)


_DEBT_RATIO_LABELS: tuple[str, ...] = (
    "Government Debt (% GDP)",
    "Government Debt Ratio",
)


class CrossSeriesContext(TypedDict):
    """A growth gap between two series, or why it could not be formed."""

    left_label: str
    right_label: str
    statistic: StatisticResult


def _get_change(*, series: SeriesContext | None, transform: str) -> float | None:
    """Return an available year-earlier change of one transform, if the series has it."""
    if series is None:
        return None
    for statistic in series["statistics"]:
        if (
            statistic["available"]
            and statistic["transform"] == transform
            and statistic["horizon"] == "year earlier"
            and statistic["value"] is not None
        ):
            return statistic["value"]
    return None


def _get_incompatible_price_basis_reason(
    *, left: SeriesContext | None, right: SeriesContext | None
) -> str | None:
    """Return a reason when a growth gap mixes nominal and real price bases."""
    if left is None or right is None:
        return None
    left_basis: str = left["price_basis"]
    right_basis: str = right["price_basis"]
    if left_basis and right_basis and left_basis != right_basis:
        return (
            "The pair mixes nominal and real price bases, so the growth gap "
            "is not computed."
        )
    return None


def _list_change_gaps(
    *,
    by_label: dict[str, SeriesContext],
    pairs: tuple[tuple[str, str], ...],
    source_transform: str,
    gap_transform: str,
    unit: str,
    missing_change_reason: str,
    cutoff: str,
) -> list[CrossSeriesContext]:
    """Compare each named pair on one year-earlier change."""
    gaps: list[CrossSeriesContext] = []
    for left_label, right_label in pairs:
        left: SeriesContext | None = by_label.get(left_label)
        right: SeriesContext | None = by_label.get(right_label)
        price_basis_reason: str | None = _get_incompatible_price_basis_reason(
            left=left, right=right
        )
        if left is None or right is None:
            reason: str = (
                "One or both series are missing from the country's indicators."
            )
        elif price_basis_reason is not None:
            reason = price_basis_reason
        else:
            reason = missing_change_reason
        left_change: float | None = (
            None
            if price_basis_reason is not None
            else _get_change(series=left, transform=source_transform)
        )
        right_change: float | None = (
            None
            if price_basis_reason is not None
            else _get_change(series=right, transform=source_transform)
        )
        gaps.append(
            CrossSeriesContext(
                left_label=left_label,
                right_label=right_label,
                statistic=get_gap_statistic(
                    left_change=left_change,
                    right_change=right_change,
                    transform=gap_transform,
                    unit=unit,
                    missing_reason=reason,
                    cutoff=cutoff,
                ),
            )
        )
    return gaps


def _find_series(
    *, by_label: dict[str, SeriesContext], labels: tuple[str, ...]
) -> SeriesContext | None:
    """Return the first indicator series whose label is in 'labels'."""
    for label in labels:
        found: SeriesContext | None = by_label.get(label)
        if found is not None:
            return found
    return None


def _latest_value(*, observations: list[tuple[date, float]]) -> float | None:
    """Return the newest stored level, or None when the series is empty."""
    if not observations:
        return None
    ordered: list[tuple[date, float]] = sorted(observations, key=lambda item: item[0])
    # The series is oldest-first, so the last point is the latest stored value.
    return ordered[-1][1]


class _LatestAndYearEarlier(NamedTuple):
    """The newest stored level and the level one year earlier."""

    latest: float
    year_earlier: float


def _latest_and_year_earlier(
    *, observations: list[tuple[date, float]]
) -> _LatestAndYearEarlier | None:
    """Return the latest level and the level one year earlier."""
    if not observations:
        return None
    ordered: list[tuple[date, float]] = sorted(observations, key=lambda item: item[0])
    # The series is oldest-first, so the last point is the latest stored value.
    latest_period, latest_value = ordered[-1]
    # Usage of dict: keys are the observation dates present for this series.
    by_period: dict[date, float] = dict(ordered)
    previous: float | None = by_period.get(
        shift_months(period=latest_period, months=-12)
    )
    if previous is None:
        return None
    return _LatestAndYearEarlier(latest=latest_value, year_earlier=previous)


class _DebtInputs(NamedTuple):
    """Stored inputs for the public-debt split, with the names of any gaps."""

    debt_ratio: float | None
    previous_debt_ratio: float | None
    effective_interest_percent: float | None
    nominal_growth_percent: float | None
    primary_balance_percent: float | None
    missing_inputs: list[str]
    left_label: str


def _description_marks_annualized_flow(*, description: str) -> bool:
    """Return whether the series description says the print is already annualized."""
    lowered: str = description.lower()
    if "not annualized" in lowered or "not an annualized" in lowered:
        return False
    return "annual rate" in lowered or "annualized" in lowered


def _description_marks_year_to_date_flow(*, description: str) -> bool:
    """Return whether the series description says the print is a year-to-date sum."""
    lowered: str = description.lower()
    return "year-to-date" in lowered or "year to date" in lowered


def _get_observation_at(
    *, observations: list[tuple[date, float]], period: date
) -> float | None:
    """Return the level stored on 'period', or None when that date is missing."""
    # Usage of dict: keys are observation dates for one series.
    by_period: dict[date, float] = dict(observations)
    return by_period.get(period)


def _list_missing_debt_inputs(
    *,
    debt_levels: _LatestAndYearEarlier | None,
    interest_percent: float | None,
    interest_unavailable_reason: str | None,
    nominal: SeriesContext | None,
    nominal_growth: float | None,
    primary: SeriesContext | None,
    primary_percent: float | None,
) -> list[str]:
    """Name each debt-split input that is still missing or incompatible."""
    missing_inputs: list[str] = []
    if debt_levels is None:
        missing_inputs.append("government debt ratio")
    if interest_percent is None:
        missing_inputs.append(
            interest_unavailable_reason or "effective interest rate on outstanding debt"
        )
    if nominal is None or nominal_growth is None:
        missing_inputs.append("nominal GDP growth")
    if primary is None or primary_percent is None:
        missing_inputs.append("primary balance")
    return missing_inputs


def _get_annualized_flow_level(*, series: SeriesContext, level: float) -> float | None:
    """Return an annual flow level when the print is already annualized or annualizable."""
    if _description_marks_year_to_date_flow(description=series["description"]):
        return None
    if _description_marks_annualized_flow(description=series["description"]):
        return level
    return level * float(get_periods_per_year(frequency=series["frequency"]))


def _get_derived_debt_ratio_levels(
    *,
    debt: SeriesContext,
    nominal: SeriesContext,
    debt_observations: list[tuple[date, float]],
    nominal_observations: list[tuple[date, float]],
) -> _LatestAndYearEarlier | None:
    """Return latest and year-earlier debt/GDP ratios from stock and nominal GDP."""
    if not debt_observations or not nominal_observations:
        return None
    ordered_debt: list[tuple[date, float]] = sorted(
        debt_observations, key=lambda item: item[0]
    )
    # The series is oldest-first, so the last point is the latest debt stock.
    latest_period, latest_debt = ordered_debt[-1]
    previous_period: date = shift_months(period=latest_period, months=-12)
    previous_debt: float | None = _get_observation_at(
        observations=debt_observations, period=previous_period
    )
    latest_gdp: float | None = _get_observation_at(
        observations=nominal_observations, period=latest_period
    )
    previous_gdp: float | None = _get_observation_at(
        observations=nominal_observations, period=previous_period
    )
    if previous_debt is None or latest_gdp is None or previous_gdp is None:
        return None
    annualized_latest_gdp: float | None = _get_annualized_flow_level(
        series=nominal, level=latest_gdp
    )
    annualized_previous_gdp: float | None = _get_annualized_flow_level(
        series=nominal, level=previous_gdp
    )
    if (
        annualized_latest_gdp is None
        or annualized_previous_gdp is None
        or annualized_latest_gdp == 0
        or annualized_previous_gdp == 0
    ):
        return None
    scaled_latest_debt: float | None = scale_to_parent_unit(
        value=latest_debt,
        from_unit=debt["base_unit"],
        to_unit=nominal["base_unit"],
    )
    scaled_previous_debt: float | None = scale_to_parent_unit(
        value=previous_debt,
        from_unit=debt["base_unit"],
        to_unit=nominal["base_unit"],
    )
    if scaled_latest_debt is None or scaled_previous_debt is None:
        return None
    return _LatestAndYearEarlier(
        latest=100.0 * scaled_latest_debt / annualized_latest_gdp,
        year_earlier=100.0 * scaled_previous_debt / annualized_previous_gdp,
    )


class _DebtRatioLevels(NamedTuple):
    """Debt-ratio levels and the label used on the left of the debt split."""

    levels: _LatestAndYearEarlier | None
    left_label: str


def _get_debt_ratio_levels(
    *,
    by_label: dict[str, SeriesContext],
    observations_by_label: dict[str, list[tuple[date, float]]],
) -> _DebtRatioLevels:
    """Return debt-ratio levels and the label used for the left side of S22."""
    stored_ratio: SeriesContext | None = _find_series(
        by_label=by_label, labels=_DEBT_RATIO_LABELS
    )
    if stored_ratio is not None:
        levels: _LatestAndYearEarlier | None = _latest_and_year_earlier(
            observations=observations_by_label.get(stored_ratio["series_label"], [])
        )
        return _DebtRatioLevels(levels=levels, left_label=stored_ratio["series_label"])
    debt_stock: SeriesContext | None = by_label.get("Government Debt")
    nominal: SeriesContext | None = by_label.get("Nominal GDP")
    if debt_stock is None or nominal is None:
        return _DebtRatioLevels(levels=None, left_label="Government Debt Ratio")
    derived: _LatestAndYearEarlier | None = _get_derived_debt_ratio_levels(
        debt=debt_stock,
        nominal=nominal,
        debt_observations=observations_by_label.get("Government Debt", []),
        nominal_observations=observations_by_label.get("Nominal GDP", []),
    )
    return _DebtRatioLevels(levels=derived, left_label="Government Debt / Nominal GDP")


class _EffectiveInterest(NamedTuple):
    """Interest expenditure over previous debt, or why that rate is missing."""

    percent: float | None
    unavailable_reason: str | None


def _get_effective_interest_from_observations(
    *,
    interest: SeriesContext,
    debt: SeriesContext,
    debt_observations: list[tuple[date, float]],
    interest_observations: list[tuple[date, float]],
) -> _EffectiveInterest:
    """Divide annualized interest by the debt stock one year earlier."""
    if not debt_observations or not interest_observations:
        return _EffectiveInterest(
            percent=None,
            unavailable_reason="interest expenditure over previous debt stock",
        )
    ordered_debt: list[tuple[date, float]] = sorted(
        debt_observations, key=lambda item: item[0]
    )
    # The series is oldest-first, so the last point is the latest debt stock.
    latest_period: date = ordered_debt[-1][0]
    previous_period: date = shift_months(period=latest_period, months=-12)
    previous_debt: float | None = _get_observation_at(
        observations=debt_observations, period=previous_period
    )
    interest_level: float | None = _get_observation_at(
        observations=interest_observations, period=latest_period
    )
    if previous_debt is None or interest_level is None or previous_debt == 0:
        return _EffectiveInterest(
            percent=None,
            unavailable_reason="interest expenditure over previous debt stock",
        )
    if interest["frequency"] != debt["frequency"]:
        return _EffectiveInterest(
            percent=None,
            unavailable_reason="compatible interest and debt frequencies for the effective rate",
        )
    scaled_interest: float | None = scale_to_parent_unit(
        value=interest_level,
        from_unit=interest["base_unit"],
        to_unit=debt["base_unit"],
    )
    if scaled_interest is None:
        return _EffectiveInterest(
            percent=None,
            unavailable_reason="interest expenditure over previous debt stock",
        )
    annualized_interest: float | None = _get_annualized_flow_level(
        series=interest, level=scaled_interest
    )
    if annualized_interest is None:
        return _EffectiveInterest(
            percent=None,
            unavailable_reason=(
                "compatible annual interest expenditure "
                "(year-to-date interest prints are not used for the effective rate)"
            ),
        )
    return _EffectiveInterest(
        percent=100.0 * annualized_interest / previous_debt,
        unavailable_reason=None,
    )


def _get_effective_interest_percent(
    *,
    by_label: dict[str, SeriesContext],
    observations_by_label: dict[str, list[tuple[date, float]]],
) -> _EffectiveInterest:
    """Return interest expenditure over previous debt, or why it is unavailable."""
    interest: SeriesContext | None = by_label.get("Government Interest Expenditure")
    debt: SeriesContext | None = by_label.get("Government Debt")
    if interest is None or debt is None:
        return _EffectiveInterest(
            percent=None,
            unavailable_reason="interest expenditure over previous debt stock",
        )
    if _description_marks_year_to_date_flow(description=interest["description"]):
        return _EffectiveInterest(
            percent=None,
            unavailable_reason=(
                "compatible annual interest expenditure "
                "(year-to-date interest prints are not used for the effective rate)"
            ),
        )
    return _get_effective_interest_from_observations(
        interest=interest,
        debt=debt,
        debt_observations=observations_by_label.get("Government Debt", []),
        interest_observations=observations_by_label.get(
            "Government Interest Expenditure", []
        ),
    )


def _get_debt_inputs(
    *,
    by_label: dict[str, SeriesContext],
    observations_by_label: dict[str, list[tuple[date, float]]],
) -> _DebtInputs:
    """Collect the debt split inputs. A missing series is named, not replaced with zero."""
    debt_ratio_levels: _DebtRatioLevels = _get_debt_ratio_levels(
        by_label=by_label, observations_by_label=observations_by_label
    )
    primary: SeriesContext | None = by_label.get("Government Primary Balance (IMF)")
    nominal: SeriesContext | None = by_label.get("Nominal GDP")
    interest: _EffectiveInterest = _get_effective_interest_percent(
        by_label=by_label, observations_by_label=observations_by_label
    )
    primary_percent: float | None = (
        None
        if primary is None
        else _latest_value(
            observations=observations_by_label.get(primary["series_label"], [])
        )
    )
    nominal_growth: float | None = _get_change(
        series=nominal, transform="relative growth"
    )
    debt_levels: _LatestAndYearEarlier | None = debt_ratio_levels.levels
    return _DebtInputs(
        debt_ratio=None if debt_levels is None else debt_levels.latest,
        previous_debt_ratio=None if debt_levels is None else debt_levels.year_earlier,
        effective_interest_percent=interest.percent,
        nominal_growth_percent=nominal_growth,
        primary_balance_percent=primary_percent,
        missing_inputs=_list_missing_debt_inputs(
            debt_levels=debt_levels,
            interest_percent=interest.percent,
            interest_unavailable_reason=interest.unavailable_reason,
            nominal=nominal,
            nominal_growth=nominal_growth,
            primary=primary,
            primary_percent=primary_percent,
        ),
        left_label=debt_ratio_levels.left_label,
    )


def _list_accounting_context(
    *,
    by_label: dict[str, SeriesContext],
    observations_by_label: dict[str, list[tuple[date, float]]],
    cutoff: str,
) -> list[CrossSeriesContext]:
    """Attach the implicit GDP price and the public-debt split."""
    cross_series: list[CrossSeriesContext] = [
        CrossSeriesContext(
            left_label="Nominal GDP",
            right_label="Real GDP",
            statistic=get_implicit_price_statistic(
                nominal_growth=_get_change(
                    series=by_label.get("Nominal GDP"), transform="relative growth"
                ),
                real_growth=_get_change(
                    series=by_label.get("Real GDP"), transform="relative growth"
                ),
                cutoff=cutoff,
            ),
        )
    ]
    debt_inputs: _DebtInputs = _get_debt_inputs(
        by_label=by_label,
        observations_by_label=observations_by_label,
    )
    cross_series.extend(
        CrossSeriesContext(
            left_label=debt_inputs.left_label,
            right_label="Government Primary Balance (IMF)",
            statistic=statistic,
        )
        for statistic in list_debt_dynamics_statistics(
            debt_ratio=debt_inputs.debt_ratio,
            previous_debt_ratio=debt_inputs.previous_debt_ratio,
            effective_interest_percent=debt_inputs.effective_interest_percent,
            nominal_growth_percent=debt_inputs.nominal_growth_percent,
            primary_balance_percent=debt_inputs.primary_balance_percent,
            missing_inputs=debt_inputs.missing_inputs,
            cutoff=cutoff,
        )
    )
    return cross_series


def _list_relationship_pack(
    *,
    series: list[SeriesContext],
    observations_by_label: dict[str, list[tuple[date, float]]],
    cutoff: str,
) -> list[CrossSeriesContext]:
    """Turn relationship results into the context's cross-series records."""
    compared: list[ComparedSeries] = []
    for item in series:
        observations: list[tuple[date, float]] | None = observations_by_label.get(
            item["series_label"]
        )
        if not observations:
            continue
        family: StatisticalFamily = StatisticalFamily(value=item["statistical_family"])
        compared.append(
            ComparedSeries(
                series_label=item["series_label"],
                frequency=item["frequency"],
                use_relative_growth=uses_relative_growth(family=family),
                observations=observations,
            )
        )
    relationships: list[RelationshipFigure] = list_relationship_figures(
        series=compared,
        growth_gap_pairs=_GROWTH_GAP_PAIRS,
        cutoff=cutoff,
    )
    return [
        CrossSeriesContext(
            left_label=item.left_label,
            right_label=item.right_label,
            statistic=item.statistic,
        )
        for item in relationships
    ]


def build_cross_series_context(
    *,
    series: list[SeriesContext],
    observations_by_label: dict[str, list[tuple[date, float]]],
    cutoff: str,
) -> list[CrossSeriesContext]:
    """Compare named pairs and attach the implicit GDP price and the debt split."""
    # Usage of dict: keys are series labels present in this country's context.
    by_label: dict[str, SeriesContext] = {item["series_label"]: item for item in series}
    gaps: list[CrossSeriesContext] = _list_change_gaps(
        by_label=by_label,
        pairs=_GROWTH_GAP_PAIRS,
        source_transform="relative growth",
        gap_transform="growth gap",
        unit="percentage points",
        missing_change_reason="Relative growth is unavailable for one side of the pair.",
        cutoff=cutoff,
    )
    gaps.extend(
        _list_change_gaps(
            by_label=by_label,
            pairs=_CHANGE_GAP_PAIRS,
            source_transform="absolute change",
            gap_transform="change gap",
            unit="points",
            missing_change_reason="The point change is unavailable for one side of the pair.",
            cutoff=cutoff,
        )
    )
    gaps.extend(
        _list_accounting_context(
            by_label=by_label,
            observations_by_label=observations_by_label,
            cutoff=cutoff,
        )
    )
    gaps.extend(
        _list_relationship_pack(
            series=series,
            observations_by_label=observations_by_label,
            cutoff=cutoff,
        )
    )
    return gaps
