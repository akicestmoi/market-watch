"""Contribution, gap, implicit-price, and debt-dynamics statistics."""

from datetime import date
from typing import NamedTuple

from core.services.calculations.time_series import (
    scale_value_by_thousand_powers,
)
from economic_overview.models.common import IndicatorAmountMagnitudeChoices
from llm_analysis.services.economic_analysis.context.statistics.growth_analytics import (
    calculate_deflated_percent_change,
    get_step_months,
    shift_months,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    StatisticResult,
    get_available_statistic,
    get_unavailable_statistic,
)


class DebtRatioDecomposition(NamedTuple):
    """Split of a change in a debt-to-income ratio."""

    interest_growth_effect: float
    primary_balance_effect: float
    residual_stock_flow_adjustment: float


def calculate_debt_ratio_decomposition(
    *,
    debt_ratio: float,
    previous_debt_ratio: float,
    effective_interest_rate: float,
    nominal_growth: float,
    primary_balance_ratio: float,
) -> DebtRatioDecomposition | None:
    """Split a debt-ratio change into interest, primary balance, and a residual.

    Rates are decimals (0.02 is 2 percent). 'nominal_growth' is the growth of the
    denominator (income or GDP). Returns None when that growth is −100 percent,
    because the interest-growth term divides by 1 + growth.
    """
    denominator: float = 1.0 + nominal_growth
    if denominator == 0:
        return None
    interest_growth_effect: float = (
        (effective_interest_rate - nominal_growth) / denominator
    ) * previous_debt_ratio
    primary_balance_effect: float = -primary_balance_ratio
    observed_change: float = debt_ratio - previous_debt_ratio
    residual: float = observed_change - interest_growth_effect + primary_balance_ratio
    return DebtRatioDecomposition(
        interest_growth_effect=interest_growth_effect,
        primary_balance_effect=primary_balance_effect,
        residual_stock_flow_adjustment=residual,
    )


_CONTRIBUTION_REFERENCE: str = (
    "Descriptive Contr mode: child change over the absolute prior parent level "
    "after aligning K/M/B. It is not the child's own growth rate, and it is not "
    "an official additive national-accounts contribution to chain-linked real GDP."
)


def scale_to_parent_unit(*, value: float, from_unit: str, to_unit: str) -> float | None:
    """Return 'value' in the parent's magnitude, or None when units cannot align."""
    if from_unit == to_unit:
        return value
    magnitude_values: set[str] = {
        choice.value for choice in IndicatorAmountMagnitudeChoices
    }
    if from_unit not in magnitude_values or to_unit not in magnitude_values:
        return None
    magnitude_order: list[IndicatorAmountMagnitudeChoices] = (
        IndicatorAmountMagnitudeChoices.ordered()
    )
    from_magnitude: IndicatorAmountMagnitudeChoices = IndicatorAmountMagnitudeChoices(
        value=from_unit
    )
    to_magnitude: IndicatorAmountMagnitudeChoices = IndicatorAmountMagnitudeChoices(
        value=to_unit
    )
    return scale_value_by_thousand_powers(
        value=value,
        power_difference=magnitude_order.index(from_magnitude)
        - magnitude_order.index(to_magnitude),
    )


def _get_contribution_value(
    *,
    child_latest: float,
    child_prior: float,
    parent_prior: float,
    child_unit: str,
    parent_unit: str,
) -> float | None:
    """Return the contribution in percentage points of the prior parent level."""
    scaled_child_latest: float | None = scale_to_parent_unit(
        value=child_latest, from_unit=child_unit, to_unit=parent_unit
    )
    scaled_child_prior: float | None = scale_to_parent_unit(
        value=child_prior, from_unit=child_unit, to_unit=parent_unit
    )
    if scaled_child_latest is None or scaled_child_prior is None:
        return None
    if parent_prior == 0:
        return None
    return 100.0 * (scaled_child_latest - scaled_child_prior) / abs(parent_prior)


def _get_contribution_at_horizon(
    *,
    latest_period: date,
    months: int,
    horizon: str,
    child_by_period: dict[date, float],
    parent_by_period: dict[date, float],
    child_unit: str,
    parent_unit: str,
    seasonal: str,
    cutoff: str,
) -> StatisticResult:
    """Return one Contr reading for the lookback ending at the latest child period."""
    prior_period: date = shift_months(period=latest_period, months=-months)
    child_latest: float | None = child_by_period.get(latest_period)
    child_prior: float | None = child_by_period.get(prior_period)
    parent_prior: float | None = parent_by_period.get(prior_period)
    if child_latest is None or child_prior is None or parent_prior is None:
        return get_unavailable_statistic(
            tool="contribution",
            reason=(
                f"Child or parent level is missing for the {horizon} contribution."
            ),
            transform="contribution to parent",
            horizon=horizon,
            unit="percentage points",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    value: float | None = _get_contribution_value(
        child_latest=child_latest,
        child_prior=child_prior,
        parent_prior=parent_prior,
        child_unit=child_unit,
        parent_unit=parent_unit,
    )
    if value is None:
        return get_unavailable_statistic(
            tool="contribution",
            reason="Parent prior level is zero, or the child and parent units cannot align.",
            transform="contribution to parent",
            horizon=horizon,
            unit="percentage points",
            seasonal_treatment=seasonal,
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool="contribution",
        value=value,
        transform="contribution to parent",
        horizon=horizon,
        reference_period=_CONTRIBUTION_REFERENCE,
        sample_size=2,
        unit="percentage points",
        seasonal_treatment=seasonal,
        cutoff=cutoff,
    )


def list_contribution_statistics(
    *,
    frequency: str,
    child_observations: list[tuple[date, float]],
    parent_observations: list[tuple[date, float]],
    child_unit: str,
    parent_unit: str,
    seasonal: str,
    cutoff: str,
) -> list[StatisticResult]:
    """Return Contr previous-period and year-earlier readings for one component."""
    if not child_observations:
        return []
    ordered_child: list[tuple[date, float]] = sorted(
        child_observations, key=lambda item: item[0]
    )
    # The series is oldest-first, so the last point is the latest child period.
    latest_period: date = ordered_child[-1][0]
    # Usage of dict: keys are observation dates for the child and parent series.
    child_by_period: dict[date, float] = dict(ordered_child)
    parent_by_period: dict[date, float] = dict(parent_observations)
    step_months: int = get_step_months(frequency=frequency)
    return [
        _get_contribution_at_horizon(
            latest_period=latest_period,
            months=step_months,
            horizon="previous period",
            child_by_period=child_by_period,
            parent_by_period=parent_by_period,
            child_unit=child_unit,
            parent_unit=parent_unit,
            seasonal=seasonal,
            cutoff=cutoff,
        ),
        _get_contribution_at_horizon(
            latest_period=latest_period,
            months=12,
            horizon="year earlier",
            child_by_period=child_by_period,
            parent_by_period=parent_by_period,
            child_unit=child_unit,
            parent_unit=parent_unit,
            seasonal=seasonal,
            cutoff=cutoff,
        ),
    ]


def get_gap_statistic(
    *,
    left_change: float | None,
    right_change: float | None,
    transform: str,
    unit: str,
    missing_reason: str,
    cutoff: str,
) -> StatisticResult:
    """Return the left change minus the right change, or why the pair cannot be formed."""
    if left_change is None or right_change is None:
        return get_unavailable_statistic(
            tool="S13",
            reason=missing_reason,
            transform=transform,
            horizon="year earlier",
            unit=unit,
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool="S13",
        value=left_change - right_change,
        transform=transform,
        horizon="year earlier",
        reference_period="year-earlier change, left minus right",
        sample_size=2,
        unit=unit,
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )


def get_implicit_price_statistic(
    *,
    nominal_growth: float | None,
    real_growth: float | None,
    cutoff: str,
) -> StatisticResult:
    """Return the GDP price growth implied by nominal and real GDP growth."""
    if nominal_growth is None or real_growth is None:
        return get_unavailable_statistic(
            tool="S19",
            reason="Nominal or real GDP growth is unavailable, so the implicit price is not computed.",
            transform="implicit GDP price growth",
            horizon="year earlier",
            unit="percent",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    nominal_factor: float = 1.0 + nominal_growth / 100.0
    real_factor: float = 1.0 + real_growth / 100.0
    if nominal_factor < 0 or real_factor <= 0:
        return get_unavailable_statistic(
            tool="S19",
            reason="Nominal or real GDP growth of −100 percent or below makes the implicit price undefined.",
            transform="implicit GDP price growth",
            horizon="year earlier",
            unit="percent",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool="S19",
        value=calculate_deflated_percent_change(
            nominal_percent=nominal_growth,
            price_percent=real_growth,
        ),
        transform="implicit GDP price growth",
        horizon="year earlier",
        reference_period="100 × ((1 + nominal GDP growth) / (1 + real GDP growth) − 1)",
        sample_size=2,
        unit="percent",
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )


def _get_debt_effect_statistic(
    *,
    value: float,
    transform: str,
    cutoff: str,
) -> StatisticResult:
    """Return one piece of the debt-ratio split, in debt-ratio points."""
    return get_available_statistic(
        tool="S22",
        value=value,
        transform=transform,
        horizon="year earlier",
        reference_period=(
            "Observed accounting split. Debt ratios and the primary balance are "
            "percent of GDP. Effective interest is interest expenditure over the "
            "previous debt stock (annualized when the interest print is a period "
            "flow), not a market yield. Nominal growth is a decimal. The residual "
            "is the stock-flow adjustment."
        ),
        sample_size=2,
        unit="debt-ratio points",
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )


def _get_unavailable_debt_split(
    *, missing_inputs: list[str], cutoff: str, reason: str
) -> list[StatisticResult]:
    """Return one unavailable debt split, naming the inputs that were absent."""
    detail: str = reason
    if missing_inputs:
        detail = (
            "Public debt split is not computed. Missing: "
            + ", ".join(missing_inputs)
            + "."
        )
    return [
        get_unavailable_statistic(
            tool="S22",
            reason=detail,
            transform="debt-ratio split",
            horizon="year earlier",
            unit="debt-ratio points",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    ]


def _list_debt_effect_statistics(
    *, decomposition: DebtRatioDecomposition, cutoff: str
) -> list[StatisticResult]:
    """Return the interest, primary-balance, and residual pieces of one split."""
    return [
        _get_debt_effect_statistic(
            value=decomposition.interest_growth_effect,
            transform="interest-growth effect",
            cutoff=cutoff,
        ),
        _get_debt_effect_statistic(
            value=decomposition.primary_balance_effect,
            transform="primary-balance effect",
            cutoff=cutoff,
        ),
        _get_debt_effect_statistic(
            value=decomposition.residual_stock_flow_adjustment,
            transform="residual stock-flow adjustment",
            cutoff=cutoff,
        ),
    ]


def list_debt_dynamics_statistics(
    *,
    debt_ratio: float | None,
    previous_debt_ratio: float | None,
    effective_interest_percent: float | None,
    nominal_growth_percent: float | None,
    primary_balance_percent: float | None,
    missing_inputs: list[str],
    cutoff: str,
) -> list[StatisticResult]:
    """Split the debt-ratio change when every input is stored. Never fill a gap with zero."""
    if (
        missing_inputs
        or debt_ratio is None
        or previous_debt_ratio is None
        or effective_interest_percent is None
        or nominal_growth_percent is None
        or primary_balance_percent is None
    ):
        return _get_unavailable_debt_split(
            missing_inputs=missing_inputs,
            cutoff=cutoff,
            reason="Public debt split is not computed because an input is missing.",
        )
    decomposition: DebtRatioDecomposition | None = calculate_debt_ratio_decomposition(
        debt_ratio=debt_ratio,
        previous_debt_ratio=previous_debt_ratio,
        effective_interest_rate=effective_interest_percent / 100.0,
        nominal_growth=nominal_growth_percent / 100.0,
        primary_balance_ratio=primary_balance_percent,
    )
    if decomposition is None:
        return _get_unavailable_debt_split(
            missing_inputs=[],
            cutoff=cutoff,
            reason="Nominal GDP growth of −100 percent makes the interest term undefined.",
        )
    return _list_debt_effect_statistics(decomposition=decomposition, cutoff=cutoff)
