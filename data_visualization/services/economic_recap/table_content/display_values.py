"""Formatting and scaling helpers for economic recap values."""

from typing import NamedTuple

from economic_overview.models.common import (
    INDICATOR_CURRENCY_SYMBOL_BY_CODE,
    IndicatorAmountMagnitudeChoices,
    IndicatorBaseCurrencyChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.economic_indicators import (
    IndicatorDisplayModeChoices,
    IndicatorPriceBasisChoices,
)
from economic_overview.services.config.common import (
    NOMINAL_PRICE_BASIS_SERIES_LABELS,
    REAL_PRICE_BASIS_SERIES_LABELS,
)


class _ScaledAmount(NamedTuple):
    """Value scaled so its absolute magnitude stays at most 999."""

    value: float
    magnitude: IndicatorAmountMagnitudeChoices
    currency: IndicatorBaseCurrencyChoices | None


def get_indicator_price_basis(
    series_label: str,
) -> IndicatorPriceBasisChoices | None:
    """Return nominal / real when the printed level has a GDP price basis."""
    if series_label in REAL_PRICE_BASIS_SERIES_LABELS:
        return IndicatorPriceBasisChoices.REAL
    if series_label in NOMINAL_PRICE_BASIS_SERIES_LABELS:
        return IndicatorPriceBasisChoices.NOMINAL
    return None


def format_amount_unit_label(
    magnitude: IndicatorAmountMagnitudeChoices,
    currency: IndicatorBaseCurrencyChoices | None = None,
) -> str:
    """Return a compact amount label such as 'b$', 't€', or 'm'."""
    magnitude_label: str = magnitude.value.lower()
    if currency is None:
        return magnitude_label
    currency_symbol: str = INDICATOR_CURRENCY_SYMBOL_BY_CODE.get(
        currency, currency.value
    )
    return f"{magnitude_label}{currency_symbol}"


def _scale_amount_for_display(
    value: float,
    amount_magnitude: IndicatorAmountMagnitudeChoices,
    base_currency: IndicatorBaseCurrencyChoices | None = None,
) -> _ScaledAmount:
    """Divide by 1_000 until 'abs(value) <= 999', bumping K→M→B→T."""
    magnitude_order: list[IndicatorAmountMagnitudeChoices] = (
        IndicatorAmountMagnitudeChoices.ordered()
    )
    scaled_magnitude: IndicatorAmountMagnitudeChoices = amount_magnitude
    scaled_value: float = float(value)
    while abs(scaled_value) > 999:
        next_magnitude_index: int = magnitude_order.index(scaled_magnitude) + 1
        if next_magnitude_index >= len(magnitude_order):
            break
        scaled_value /= 1000.0
        scaled_magnitude = magnitude_order[next_magnitude_index]
    return _ScaledAmount(
        value=scaled_value, magnitude=scaled_magnitude, currency=base_currency
    )


def _scale_value_to_magnitude(
    value: float,
    from_magnitude: IndicatorAmountMagnitudeChoices,
    to_magnitude: IndicatorAmountMagnitudeChoices,
) -> float:
    """Convert an amount along the K→M→B→T ladder to a fixed magnitude."""
    magnitude_order: list[IndicatorAmountMagnitudeChoices] = (
        IndicatorAmountMagnitudeChoices.ordered()
    )
    from_index: int = magnitude_order.index(from_magnitude)
    to_index: int = magnitude_order.index(to_magnitude)
    return float(value) / (1000.0 ** (to_index - from_index))


def get_shared_amount_magnitude(
    *,
    current: float | None,
    previous: float | None,
    change: float | None,
    base_unit: str,
) -> IndicatorAmountMagnitudeChoices | None:
    """Pick one amount magnitude for Current / Previous / Change (Current first)."""
    if base_unit not in {
        IndicatorBaseUnitChoices.K,
        IndicatorBaseUnitChoices.M,
        IndicatorBaseUnitChoices.B,
    }:
        return None
    reference_value: float | None = (
        current if current is not None else previous if previous is not None else change
    )
    if reference_value is None:
        return IndicatorAmountMagnitudeChoices(value=base_unit)
    return _scale_amount_for_display(
        value=reference_value,
        amount_magnitude=IndicatorAmountMagnitudeChoices(value=base_unit),
        base_currency=None,
    ).magnitude


def _format_spaced_number(value: float, digits: int = 2) -> str:
    """Format with space thousands separators, e.g. '1 234.56'."""
    sign: str = "-" if value < 0 else ""
    absolute_value: float = abs(value)
    formatted_number: str = f"{absolute_value:.{digits}f}"
    integer_part, _, decimal_part = formatted_number.partition(".")
    spaced_integer: str = ""
    digits_reversed: str = integer_part[::-1]
    for index, digit in enumerate(digits_reversed):
        if index and index % 3 == 0:
            spaced_integer += " "
        spaced_integer += digit
    spaced_integer = spaced_integer[::-1]
    if digits > 0:
        return f"{sign}{spaced_integer}.{decimal_part}"
    return f"{sign}{spaced_integer}"


def _format_raw_indicator_value_for_display(
    value: float,
    *,
    base_unit: str,
    base_currency: str,
    include_unit_label: bool,
    digits: int,
    amount_magnitude: IndicatorAmountMagnitudeChoices | None,
) -> str:
    """Format one raw or YTD-raw indicator value with unit labels when applicable."""
    if base_unit == IndicatorBaseUnitChoices.PERCENT.value:
        formatted_number: str = _format_spaced_number(value=value, digits=digits)
        return f"{formatted_number} %" if include_unit_label else formatted_number
    if base_unit in {
        IndicatorBaseUnitChoices.K,
        IndicatorBaseUnitChoices.M,
        IndicatorBaseUnitChoices.B,
    }:
        base_magnitude: IndicatorAmountMagnitudeChoices = (
            IndicatorAmountMagnitudeChoices(value=base_unit)
        )
        base_currency_enum: IndicatorBaseCurrencyChoices | None = (
            IndicatorBaseCurrencyChoices(value=base_currency) if base_currency else None
        )
        if amount_magnitude is None:
            scaled_amount: _ScaledAmount = _scale_amount_for_display(
                value=value,
                amount_magnitude=base_magnitude,
                base_currency=base_currency_enum,
            )
        else:
            scaled_amount = _ScaledAmount(
                value=_scale_value_to_magnitude(
                    value=value,
                    from_magnitude=base_magnitude,
                    to_magnitude=amount_magnitude,
                ),
                magnitude=amount_magnitude,
                currency=base_currency_enum,
            )
        formatted_number = _format_spaced_number(
            value=scaled_amount.value, digits=digits
        )
        if not include_unit_label:
            return formatted_number
        unit_label: str = format_amount_unit_label(
            magnitude=scaled_amount.magnitude, currency=scaled_amount.currency
        )
        return f"{formatted_number} {unit_label}"
    # INDEX or undocumented blank unit — number only.
    return _format_spaced_number(value=value, digits=digits)


def format_indicator_value(
    value: float | None,
    *,
    base_unit: str = "",
    base_currency: str = "",
    mode: IndicatorDisplayModeChoices | str = IndicatorDisplayModeChoices.RAW,
    include_unit_label: bool = True,
    digits: int = 2,
    amount_magnitude: IndicatorAmountMagnitudeChoices | None = None,
) -> str:
    """Format a single indicator value for UI / LLM display.

    Amounts append a compact magnitude + currency symbol ('1.50 t$'). Pass
    'amount_magnitude' to keep Current / Previous / Change on one scale.
    Percent and growth modes append ' %'. Index series have no unit suffix.
    """
    if value is None:
        return ""
    mode_value: str = (
        mode.value if isinstance(mode, IndicatorDisplayModeChoices) else str(mode)
    )
    # YTDRaw keeps amount / index units; every other non-Raw mode is a percent.
    if mode_value not in {
        IndicatorDisplayModeChoices.RAW,
        IndicatorDisplayModeChoices.YTD_RAW,
    }:
        formatted_number: str = _format_spaced_number(value=value, digits=digits)
        return f"{formatted_number} %" if include_unit_label else formatted_number
    return _format_raw_indicator_value_for_display(
        value=value,
        base_unit=base_unit,
        base_currency=base_currency,
        include_unit_label=include_unit_label,
        digits=digits,
        amount_magnitude=amount_magnitude,
    )
