"""Shared statistic result types, units, and window helpers."""

from typing import NamedTuple, NotRequired, TypedDict

from economic_overview.models.common import IndicatorBaseUnitChoices
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)

_MINIMUM_SAMPLE_BY_FREQUENCY: dict[EconomicPublicationFrequencyChoices, int] = {
    EconomicPublicationFrequencyChoices.MONTHLY: 36,
    EconomicPublicationFrequencyChoices.QUARTERLY: 16,
    EconomicPublicationFrequencyChoices.ANNUAL: 10,
}


class StatisticDetail(TypedDict, total=False):
    """Extra fields the skill reads instead of recomputing the statistic."""

    direction: str
    positive_share: float
    negative_share: float
    neutral_share: float
    expected_count: int
    estimation_start: str
    estimation_end: str
    trend_growth: float
    trend_level: float
    actual_level: float
    r_squared: float
    adjusted_r_squared: float
    intercept: float
    standard_error: float
    bandwidth: int
    residual: float
    lag: int
    contemporaneous_correlation: float
    band: str


class StatisticResult(TypedDict):
    """One computed figure, or an explicit reason it could not be computed."""

    tool: str
    available: bool
    value: float | None
    reason: str
    transform: str
    horizon: str
    reference_period: str
    sample_size: int | None
    unit: str
    seasonal_treatment: str
    cutoff: str
    detail: NotRequired[StatisticDetail]


def get_minimum_sample_size(*, frequency: EconomicPublicationFrequencyChoices) -> int:
    """Return the smallest history that may support a historical-position read."""
    return _MINIMUM_SAMPLE_BY_FREQUENCY[frequency]


def get_unavailable_statistic(
    *,
    tool: str,
    reason: str,
    transform: str,
    horizon: str,
    unit: str,
    seasonal_treatment: str,
    cutoff: str,
) -> StatisticResult:
    """Return a statistic that was not computed, with the reason kept."""
    return StatisticResult(
        tool=tool,
        available=False,
        value=None,
        reason=reason,
        transform=transform,
        horizon=horizon,
        reference_period="",
        sample_size=None,
        unit=unit,
        seasonal_treatment=seasonal_treatment,
        cutoff=cutoff,
    )


def get_available_statistic(
    *,
    tool: str,
    value: float,
    transform: str,
    horizon: str,
    reference_period: str,
    sample_size: int,
    unit: str,
    seasonal_treatment: str,
    cutoff: str,
) -> StatisticResult:
    """Return a rounded statistic together with the fields needed to reproduce it."""
    return StatisticResult(
        tool=tool,
        available=True,
        value=round(number=value, ndigits=4),
        reason="",
        transform=transform,
        horizon=horizon,
        reference_period=reference_period,
        sample_size=sample_size,
        unit=unit,
        seasonal_treatment=seasonal_treatment,
        cutoff=cutoff,
    )


def attach_statistic_detail(
    *, statistic: StatisticResult, detail: StatisticDetail
) -> StatisticResult:
    """Return 'statistic' with the extra fields the skill needs."""
    detailed: StatisticResult = StatisticResult(
        tool=statistic["tool"],
        available=statistic["available"],
        value=statistic["value"],
        reason=statistic["reason"],
        transform=statistic["transform"],
        horizon=statistic["horizon"],
        reference_period=statistic["reference_period"],
        sample_size=statistic["sample_size"],
        unit=statistic["unit"],
        seasonal_treatment=statistic["seasonal_treatment"],
        cutoff=statistic["cutoff"],
    )
    detailed["detail"] = detail
    return detailed


_MAGNITUDE_NAME_BY_UNIT: dict[str, str] = {
    IndicatorBaseUnitChoices.K.value: "thousands",
    IndicatorBaseUnitChoices.M.value: "millions",
    IndicatorBaseUnitChoices.B.value: "billions",
}


def get_level_unit(*, base_unit: str, base_currency: str) -> str:
    """Return the unit a stored level should be quoted in."""
    if base_unit == IndicatorBaseUnitChoices.PERCENT.value:
        return "percent"
    if base_unit == IndicatorBaseUnitChoices.INDEX.value:
        return "index"
    magnitude_name: str | None = _MAGNITUDE_NAME_BY_UNIT.get(base_unit)
    if magnitude_name is None:
        return "level"
    if base_currency:
        return f"{base_currency} {magnitude_name}"
    return magnitude_name


def get_absolute_change_unit(*, family: str, base_unit: str, base_currency: str) -> str:
    """Return the unit of a difference, matching the family and the stored scale."""
    if family == "survey":
        return "index points"
    if family == "rate" or base_unit == IndicatorBaseUnitChoices.PERCENT.value:
        return "percentage points"
    return get_level_unit(base_unit=base_unit, base_currency=base_currency)


_MONTHLY: str = EconomicPublicationFrequencyChoices.MONTHLY.value


_QUARTERLY: str = EconomicPublicationFrequencyChoices.QUARTERLY.value


_ANNUAL: str = EconomicPublicationFrequencyChoices.ANNUAL.value


class BreadthWindows(NamedTuple):
    """Short and long windows for the share of positive and negative changes."""

    short: int
    long: int


class VolatilityWindows(NamedTuple):
    """A recent volatility window and a longer window that should exclude it."""

    recent: int
    historical: int


class AssociationWindows(NamedTuple):
    """The shortest aligned sample, a rolling window, and a longer window."""

    minimum: int
    rolling: int
    historical: int


BREADTH_WINDOWS_BY_FREQUENCY: dict[str, BreadthWindows] = {
    _MONTHLY: BreadthWindows(short=6, long=12),
    _QUARTERLY: BreadthWindows(short=4, long=8),
    _ANNUAL: BreadthWindows(short=5, long=10),
}


VOLATILITY_WINDOWS_BY_FREQUENCY: dict[str, VolatilityWindows] = {
    _MONTHLY: VolatilityWindows(recent=12, historical=60),
    _QUARTERLY: VolatilityWindows(recent=8, historical=20),
    _ANNUAL: VolatilityWindows(recent=5, historical=10),
}


ASSOCIATION_WINDOWS_BY_FREQUENCY: dict[str, AssociationWindows] = {
    _MONTHLY: AssociationWindows(minimum=36, rolling=36, historical=60),
    _QUARTERLY: AssociationWindows(minimum=20, rolling=20, historical=40),
    _ANNUAL: AssociationWindows(minimum=15, rolling=15, historical=20),
}


LEAD_LAG_SPAN_BY_FREQUENCY: dict[str, int] = {_MONTHLY: 6, _QUARTERLY: 4}


CUMULATIVE_YEARS: tuple[int, ...] = (3, 5, 10)


TREND_DEVIATION_YEARS: tuple[int, ...] = (3, 5, 10)
