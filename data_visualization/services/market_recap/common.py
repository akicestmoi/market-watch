"""Shared day-event card types and change formatting for market recap."""

from enum import StrEnum
from typing import NamedTuple, TypedDict

from data_visualization.services.economic_recap.table_content.display_values import (
    format_indicator_value,
)
from economic_overview.models.common import IndicatorAmountMagnitudeChoices
from economic_overview.models.economic_indicators import IndicatorDisplayModeChoices


class DayEventChangeClass(StrEnum):
    """CSS modifier for day-event change direction."""

    POSITIVE = "is-positive"
    NEGATIVE = "is-negative"
    UNCHANGED = "is-unchanged"
    NONE = ""


class DayEvent(TypedDict):
    """Event that occurred on the market-recap target date."""

    name: str
    location: str  # Display label (Choices.label), not the stored code
    mode: str  # Indicator display mode label; empty for holidays / key rates
    value: str  # Formatted current release value; empty for holidays / unknown
    previous: str  # Formatted prior-period value; empty when unavailable
    change: str  # Signed level change vs previous; empty when unavailable
    change_class: DayEventChangeClass
    is_holiday: bool


class DayEventsLocationGroup(TypedDict):
    """Same-day events for one location card."""

    location: str
    events: list[DayEvent]


class DayEventFormattedChange(NamedTuple):
    """Signed change text and CSS class for a day-event card cell."""

    change: str
    change_class: DayEventChangeClass


def format_day_event_change(
    change: float | None,
    *,
    base_unit: str = "",
    base_currency: str = "",
    mode: IndicatorDisplayModeChoices | str = IndicatorDisplayModeChoices.RAW,
    amount_magnitude: IndicatorAmountMagnitudeChoices | None = None,
) -> DayEventFormattedChange:
    """Build signed change text and CSS class for a day-event card cell."""
    if change is None:
        return DayEventFormattedChange(
            change="",
            change_class=DayEventChangeClass.NONE,
        )
    formatted_magnitude: str = format_indicator_value(
        value=abs(change),
        base_unit=base_unit,
        base_currency=base_currency,
        mode=mode,
        include_unit_label=True,
        digits=2,
        amount_magnitude=amount_magnitude,
    )
    if change > 0:
        return DayEventFormattedChange(
            change=f"+{formatted_magnitude}",
            change_class=DayEventChangeClass.POSITIVE,
        )
    if change < 0:
        return DayEventFormattedChange(
            change=f"-{formatted_magnitude}",
            change_class=DayEventChangeClass.NEGATIVE,
        )
    return DayEventFormattedChange(
        change="(unch)",
        change_class=DayEventChangeClass.UNCHANGED,
    )
