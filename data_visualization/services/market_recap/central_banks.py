"""Central-bank key-rate cards for the market-recap same-day events strip."""

from datetime import date

from central_banks_overview.services.central_banks_data import (
    get_decision_day_key_rates,
)
from data_visualization.services.economic_recap.table_content.display_values import (
    format_indicator_value,
)
from data_visualization.services.market_recap.common import (
    DayEvent,
    DayEventFormattedChange,
    format_day_event_change,
)
from economic_overview.models.common import IndicatorBaseUnitChoices
from market_overview.models.common import LocationChoices


def get_day_central_bank_events(event_date: date) -> list[DayEvent]:
    """Return key interest rates for monetary-policy decisions on 'event_date'.

    On a meeting day, emit one card per key rate (current / previous / change)
    instead of a generic 'Rates Decision' label.
    """
    day_events: list[DayEvent] = []
    for decision_day_key_rate in get_decision_day_key_rates(event_date=event_date):
        location_label: str = str(
            LocationChoices(
                value=decision_day_key_rate["central_bank"].get_location()
            ).label
        )
        formatted_value_change: DayEventFormattedChange = format_day_event_change(
            change=decision_day_key_rate["change_value"],
            base_unit=IndicatorBaseUnitChoices.PERCENT,
        )
        day_events.append(
            DayEvent(
                name=decision_day_key_rate["full_name"],
                location=location_label,
                mode="",
                value=format_indicator_value(
                    value=decision_day_key_rate["current_value"],
                    base_unit=IndicatorBaseUnitChoices.PERCENT,
                    include_unit_label=True,
                    digits=2,
                ),
                previous=format_indicator_value(
                    value=decision_day_key_rate["previous_value"],
                    base_unit=IndicatorBaseUnitChoices.PERCENT,
                    include_unit_label=True,
                    digits=2,
                ),
                change=formatted_value_change.change,
                change_class=formatted_value_change.change_class,
                is_holiday=False,
            )
        )
    return day_events
