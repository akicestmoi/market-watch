"""Transform economic time series for display modes."""

from datetime import date
from typing import NamedTuple

from dateutil.relativedelta import relativedelta

from core.services.calculations.time_series import (
    ValueChangeType,
    calculate_value_change,
)
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
)


def get_lookback_months_for_mode_change(
    frequency: EconomicPublicationFrequencyChoices | str,
    mode: IndicatorDisplayModeChoices | str,
) -> int:
    """Return calendar months to subtract for MoM / QoQ / QoQy / YoY lookback.

    Raw / vsGDP need no lookback (0). Gaps must not be bridged by counting
    available observations — callers look up this exact prior period.
    """
    mode_value: str = (
        mode.value if isinstance(mode, IndicatorDisplayModeChoices) else str(mode)
    )
    if mode_value in {
        IndicatorDisplayModeChoices.RAW,
        IndicatorDisplayModeChoices.VS_GDP,
        IndicatorDisplayModeChoices.YTD_RAW,
        IndicatorDisplayModeChoices.YTD_YOY,
        IndicatorDisplayModeChoices.YTD_VS_GDP,
        IndicatorDisplayModeChoices.REL_QOQ,
        IndicatorDisplayModeChoices.REL_YOY,
        IndicatorDisplayModeChoices.CONTR_QOQ,
        IndicatorDisplayModeChoices.CONTR_YOY,
        IndicatorDisplayModeChoices.YTD_REL_QOQ,
        IndicatorDisplayModeChoices.YTD_REL_YOY,
        IndicatorDisplayModeChoices.YTD_CONTR_QOQ,
        IndicatorDisplayModeChoices.YTD_CONTR_YOY,
    }:
        # Rel / Contr / YTD share math runs in the recap or charts UI only.
        return 0
    if mode_value == IndicatorDisplayModeChoices.MONTH.value:
        return 1
    frequency_value: str = (
        frequency.value
        if isinstance(frequency, EconomicPublicationFrequencyChoices)
        else str(frequency)
    )
    if mode_value in {
        IndicatorDisplayModeChoices.QUARTER,
        IndicatorDisplayModeChoices.ANNUALIZED_QUARTER,
    }:
        if frequency_value == EconomicPublicationFrequencyChoices.MONTHLY.value:
            return 3
        if frequency_value == EconomicPublicationFrequencyChoices.QUARTERLY.value:
            return 3
        # Annual series: treat QoQ / QoQy like YoY.
        return 12
    # Annual (YoY): same calendar month / quarter / year one year earlier.
    return 12


def get_lookback_period_for_mode_change(
    period: date,
    frequency: EconomicPublicationFrequencyChoices | str,
    mode: IndicatorDisplayModeChoices | str,
) -> date | None:
    """Return the calendar period a mode change should compare 'period' against."""
    lookback_months: int = get_lookback_months_for_mode_change(
        frequency=frequency, mode=mode
    )
    if lookback_months == 0:
        return None
    return period - relativedelta(months=lookback_months)


def get_lag_for_mode_change_calculation(
    frequency: EconomicPublicationFrequencyChoices | str,
    mode: IndicatorDisplayModeChoices | str,
) -> int:
    """Return a dense-series observation lag (history window sizing only).

    Mode transforms must use 'get_lookback_period_for_mode_change' so missing
    months do not shift YoY onto the wrong calendar period.
    """
    mode_value: str = (
        mode.value if isinstance(mode, IndicatorDisplayModeChoices) else str(mode)
    )
    lookback_months: int = get_lookback_months_for_mode_change(
        frequency=frequency, mode=mode
    )
    if lookback_months == 0:
        return 0
    frequency_value: str = (
        frequency.value
        if isinstance(frequency, EconomicPublicationFrequencyChoices)
        else str(frequency)
    )
    if frequency_value == EconomicPublicationFrequencyChoices.QUARTERLY.value:
        # One quarter ≈ three calendar months.
        return max(1, lookback_months // 3)
    if frequency_value == EconomicPublicationFrequencyChoices.ANNUAL.value:
        return max(1, lookback_months // 12)
    if mode_value == IndicatorDisplayModeChoices.MONTH.value:
        return 1
    return lookback_months


def get_number_of_months_to_calculate_mode_change(
    frequency: EconomicPublicationFrequencyChoices | str,
    mode: IndicatorDisplayModeChoices | str,
) -> int:
    """Return how many months of history to load for current + previous mode values."""
    lookback_months: int = get_lookback_months_for_mode_change(
        frequency=frequency, mode=mode
    )
    if lookback_months == 0:
        # Raw: latest value plus the prior available observation.
        return 24
    # Previous observation (~one period) plus that observation's lookback.
    return lookback_months * 2 + 2


class TimedEconomicDataValue(NamedTuple):
    """One dated level in an economic time series."""

    period: date
    value: float


class IndicatorValueTriplet(NamedTuple):
    """Current / previous / change values for an indicator time series."""

    current: float | None
    previous: float | None
    change: float | None


_LEVEL_AND_SHARE_DISPLAY_MODES: frozenset[str] = frozenset(
    {
        IndicatorDisplayModeChoices.RAW,
        IndicatorDisplayModeChoices.VS_GDP,
        IndicatorDisplayModeChoices.YTD_RAW,
        IndicatorDisplayModeChoices.YTD_YOY,
        IndicatorDisplayModeChoices.YTD_VS_GDP,
        IndicatorDisplayModeChoices.REL_QOQ,
        IndicatorDisplayModeChoices.REL_YOY,
        IndicatorDisplayModeChoices.CONTR_QOQ,
        IndicatorDisplayModeChoices.CONTR_YOY,
        IndicatorDisplayModeChoices.YTD_REL_QOQ,
        IndicatorDisplayModeChoices.YTD_REL_YOY,
        IndicatorDisplayModeChoices.YTD_CONTR_QOQ,
        IndicatorDisplayModeChoices.YTD_CONTR_YOY,
    }
)


def _get_latest_value_triplet(
    economic_data_time_series: list[TimedEconomicDataValue],
) -> IndicatorValueTriplet:
    """Return the latest level triplet for Raw / vsGDP / Rel / Contr / YTD modes."""
    # vsGDP callers pass an already-scaled % of GDP series; treat like Raw.
    # Rel / Contr / YTD share math runs in the recap or charts UI only.
    # The series is newest-first, so index 0 is the latest value.
    current_value: float = economic_data_time_series[0].value
    # The series is newest-first, so index 1 is the prior value for the change.
    previous_value: float | None = (
        economic_data_time_series[1].value
        if len(economic_data_time_series) > 1
        else None
    )
    return IndicatorValueTriplet(
        current=current_value,
        previous=previous_value,
        change=calculate_value_change(
            current=current_value,
            previous=previous_value,
            value_change_type=ValueChangeType.ABSOLUTE,
        ),
    )


def _get_latest_growth_triplet(
    economic_data_time_series: list[TimedEconomicDataValue],
    *,
    frequency: EconomicPublicationFrequencyChoices | str,
    mode_value: str,
) -> IndicatorValueTriplet:
    """Return the latest growth triplet using calendar lookback periods."""
    # Usage of dict: keys are observation periods; values are raw levels.
    value_by_period: dict[date, float] = {
        timed_value.period: timed_value.value
        for timed_value in economic_data_time_series
    }
    # The series is newest-first, so index 0 is the latest observation period.
    latest_period: date = economic_data_time_series[0].period
    current_value: float | None = _get_percent_change_at_period(
        value_by_period=value_by_period,
        period=latest_period,
        frequency=frequency,
        mode_value=mode_value,
    )
    previous_value: float | None = (
        _get_percent_change_at_period(
            value_by_period=value_by_period,
            period=economic_data_time_series[1].period,
            frequency=frequency,
            mode_value=mode_value,
        )
        if len(economic_data_time_series) > 1
        else None
    )
    change: float | None = (
        current_value - previous_value
        if current_value is not None and previous_value is not None
        else None
    )
    return IndicatorValueTriplet(
        current=current_value, previous=previous_value, change=change
    )


def _get_percent_change_at_period(
    # Usage of dict: keys are observation period dates; values are numeric levels.
    value_by_period: dict[date, float],
    period: date,
    *,
    frequency: EconomicPublicationFrequencyChoices | str,
    mode_value: str,
) -> float | None:
    """Compute one MoM / QoQ / QoQy / YoY value at 'period' via calendar lookback."""
    lookback_period: date | None = get_lookback_period_for_mode_change(
        period=period, frequency=frequency, mode=mode_value
    )
    if lookback_period is None:
        return None
    current_level: float | None = value_by_period.get(period)
    lookback_level: float | None = value_by_period.get(lookback_period)
    if current_level is None or lookback_level is None:
        return None
    value_change_type: ValueChangeType = (
        ValueChangeType.ANNUALIZED_PERCENT
        if mode_value == IndicatorDisplayModeChoices.ANNUALIZED_QUARTER.value
        else ValueChangeType.PERCENT
    )
    annualized_ratio: float | None = (
        4.0
        if mode_value == IndicatorDisplayModeChoices.ANNUALIZED_QUARTER.value
        else None
    )
    return calculate_value_change(
        current=current_level,
        previous=lookback_level,
        value_change_type=value_change_type,
        annualized_ratio=annualized_ratio,
    )


def change_triplet_values_for_mode(
    economic_data_time_series: list[TimedEconomicDataValue],
    *,
    frequency: EconomicPublicationFrequencyChoices | str,
    mode: IndicatorDisplayModeChoices | str,
) -> IndicatorValueTriplet:
    """Change newest / previous indicator values (and their delta) into 'mode'.

    Input is a newest-first dated raw series ('[0]' = latest). Growth modes
    compare each value to the matching calendar lookback period (not a fixed
    observation count), so a missing month cannot shift YoY onto the wrong
    prior month. Output is only the current / previous / change triplet.
    """
    mode_value: str = (
        mode.value if isinstance(mode, IndicatorDisplayModeChoices) else str(mode)
    )
    if not economic_data_time_series:
        return IndicatorValueTriplet(current=None, previous=None, change=None)

    if mode_value in _LEVEL_AND_SHARE_DISPLAY_MODES:
        return _get_latest_value_triplet(
            economic_data_time_series=economic_data_time_series
        )

    return _get_latest_growth_triplet(
        economic_data_time_series=economic_data_time_series,
        frequency=frequency,
        mode_value=mode_value,
    )
