"""Market charts page view."""

import json
from datetime import date, datetime
from typing import NamedTuple

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from core.services.calendar import (
    get_local_today,
    get_market_watch_as_of_date,
    get_previous_business_day,
)
from data_visualization.services.market_charts import (
    ChartDuration,
    MarketChartsData,
    MarketChartsDropdownValues,
    MarketChartsFrontData,
    MarketChartsLabels,
    get_market_charts_data,
    get_market_charts_dropdown_values,
    get_market_charts_labels,
)
from market_overview.models.common import LocationChoices


# Usage of dict: GET param names mapped to default string values.
def _get_market_charts_default_values() -> dict[str, str | None]:
    """Return default GET param values for the market charts page."""
    as_of: date = get_market_watch_as_of_date()
    return {
        "reference_date": as_of.isoformat(),
        "previous_curve_date": get_previous_business_day(as_of=as_of).isoformat(),
        "yield_curve_location": str(LocationChoices.US.label),
        "equity_index_name": "SP500",
        "fx_name": "EURUSD",
        "crypto_name": "BTC",
        "commodity_name": "Gold",
        "main_rate": "UST10Y",
        "spread_rate": None,
        "equity_index_chart_duration": ChartDuration.ONE_MONTH.value,
        "fx_chart_duration": ChartDuration.ONE_MONTH.value,
        "crypto_chart_duration": ChartDuration.ONE_MONTH.value,
        "commodity_chart_duration": ChartDuration.ONE_MONTH.value,
        "spread_rates_chart_duration": ChartDuration.ONE_MONTH.value,
        "equity_index_name_compare": None,
        "fx_name_compare": None,
        "crypto_name_compare": None,
        "commodity_name_compare": None,
    }


# Usage of dict: template error_messages keys by field name.
def _collect_market_charts_validation_errors(
    reference_date: date,
    previous_curve_date: date,
) -> dict[str, str]:
    """Collect validation errors for market charts date inputs."""
    # Usage of dict: template error_messages keys by field name.
    errors: dict[str, str] = {}
    paris_today: date = get_local_today()
    if reference_date >= paris_today:
        errors["reference_date"] = (
            f"Reference date {reference_date} must be before today {paris_today}."
        )

    if reference_date <= previous_curve_date:
        errors["previous_curve_date"] = (
            f"Reference date {reference_date} must be greater than the previous curve date {previous_curve_date}."
        )
    return errors


# Usage of dict: GET param names mapped to default string values.
def _get_market_charts_query_value(
    request: HttpRequest,
    key: str,
    default_values: dict[str, str | None],
) -> str | None:
    """Return one market-charts GET value, falling back to the page default."""
    if key in request.GET:
        return request.GET.get(key)
    return default_values[key]


class _MarketChartsParsedFrontData(NamedTuple):
    """Raw GET bag for the template plus typed chart front data."""

    # Usage of dict: raw GET param bag for selected_values JSON.
    raw_front_data: dict[str, str | None]
    front_data: MarketChartsFrontData


# Usage of dict: raw GET param bag for selected_values JSON.
def _get_required_market_charts_string(
    raw_front_data: dict[str, str | None],
    key: str,
) -> str:
    """Return a non-None string for a required market-charts front-data field."""
    value: str | None = raw_front_data[key]
    return value if value is not None else ""


# Usage of dict: raw GET param bag for selected_values JSON.
def _get_market_charts_duration(
    raw_front_data: dict[str, str | None],
    duration_key: str,
) -> ChartDuration:
    """Parse one chart-duration GET param into a ChartDuration value."""
    return ChartDuration(
        value=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key=duration_key
        ),
    )


class _MarketChartsReferenceDates(NamedTuple):
    """Reference and previous-curve dates from market-charts GET params."""

    reference_date: date
    previous_curve_date: date


# Usage of dict: raw GET param bag for selected_values JSON.
def _parse_market_charts_front_reference_dates(
    raw_front_data: dict[str, str | None],
) -> _MarketChartsReferenceDates:
    """Parse reference and previous-curve dates from the raw GET param bag."""
    reference_date: date = datetime.fromisoformat(
        _get_required_market_charts_string(
            raw_front_data=raw_front_data, key="reference_date"
        )
    ).date()
    previous_curve_date: date = datetime.fromisoformat(
        _get_required_market_charts_string(
            raw_front_data=raw_front_data, key="previous_curve_date"
        )
    ).date()
    return _MarketChartsReferenceDates(
        reference_date=reference_date,
        previous_curve_date=previous_curve_date,
    )


# Usage of dict: raw GET param bag for selected_values JSON.
def _get_market_charts_front_data(
    raw_front_data: dict[str, str | None],
) -> MarketChartsFrontData:
    """Build typed market-charts front data from the raw GET param bag."""
    reference_dates: _MarketChartsReferenceDates = (
        _parse_market_charts_front_reference_dates(raw_front_data=raw_front_data)
    )
    spread_rate: str | None = raw_front_data["spread_rate"]
    return MarketChartsFrontData(
        reference_date=reference_dates.reference_date,
        previous_curve_date=reference_dates.previous_curve_date,
        yield_curve_location=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key="yield_curve_location"
        ),
        equity_index_name=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key="equity_index_name"
        ),
        fx_name=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key="fx_name"
        ),
        crypto_name=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key="crypto_name"
        ),
        commodity_name=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key="commodity_name"
        ),
        main_rate=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key="main_rate"
        ),
        spread_rate=spread_rate if spread_rate else None,
        equity_index_chart_duration=_get_market_charts_duration(
            raw_front_data=raw_front_data, duration_key="equity_index_chart_duration"
        ),
        fx_chart_duration=_get_market_charts_duration(
            raw_front_data=raw_front_data, duration_key="fx_chart_duration"
        ),
        crypto_chart_duration=_get_market_charts_duration(
            raw_front_data=raw_front_data, duration_key="crypto_chart_duration"
        ),
        commodity_chart_duration=_get_market_charts_duration(
            raw_front_data=raw_front_data, duration_key="commodity_chart_duration"
        ),
        spread_rates_chart_duration=_get_market_charts_duration(
            raw_front_data=raw_front_data, duration_key="spread_rates_chart_duration"
        ),
        equity_index_name_compare=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key="equity_index_name_compare"
        ),
        fx_name_compare=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key="fx_name_compare"
        ),
        crypto_name_compare=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key="crypto_name_compare"
        ),
        commodity_name_compare=_get_required_market_charts_string(
            raw_front_data=raw_front_data, key="commodity_name_compare"
        ),
    )


# Usage of dict: GET param names mapped to default string values.
def _parse_market_charts_front_data(
    request: HttpRequest,
    default_values: dict[str, str | None],
) -> _MarketChartsParsedFrontData:
    """Parse GET params into the selected-values bag and typed front data."""
    # Usage of dict: raw GET param bag for selected_values JSON.
    raw_front_data: dict[str, str | None] = {
        key: _get_market_charts_query_value(
            request=request, key=key, default_values=default_values
        )
        for key in default_values
    }
    return _MarketChartsParsedFrontData(
        raw_front_data=raw_front_data,
        front_data=_get_market_charts_front_data(raw_front_data=raw_front_data),
    )


def market_charts_view(request: HttpRequest) -> HttpResponse:
    """Market Charts View."""
    # Usage of dict: GET param names mapped to default string values.
    default_values: dict[str, str | None] = _get_market_charts_default_values()
    parsed_front_data: _MarketChartsParsedFrontData = _parse_market_charts_front_data(
        request=request, default_values=default_values
    )
    front_data: MarketChartsFrontData = parsed_front_data.front_data
    reference_date: date = front_data["reference_date"]
    previous_curve_date: date = front_data["previous_curve_date"]
    # Usage of dict: template error_messages keys by field name.
    errors: dict[str, str] = _collect_market_charts_validation_errors(
        reference_date=reference_date, previous_curve_date=previous_curve_date
    )

    # Usage of dict: selected control values passed to the template as JSON.
    selected_values: dict[str, str | None] = {
        **parsed_front_data.raw_front_data,
        "previous_curve_date": previous_curve_date.isoformat(),
    }

    dropdown_values: MarketChartsDropdownValues = get_market_charts_dropdown_values()
    labels: MarketChartsLabels = get_market_charts_labels(
        dropdown_values=dropdown_values, front_data=front_data
    )
    charts_data: MarketChartsData = get_market_charts_data(
        reference_date=reference_date,
        previous_curve_date=previous_curve_date,
        front_data=front_data,
    )

    # Usage of dict: Django template context for the market charts page.
    context: dict[str, object] = {
        "reference_date": reference_date.isoformat(),
        "previous_curve_date": previous_curve_date.isoformat(),
        "default_reference_date": default_values["reference_date"],
        "default_previous_curve_date": default_values["previous_curve_date"],
        "dropdown_values": json.dumps(obj=dropdown_values, default=str),
        "selected_values": json.dumps(obj=selected_values),
        "labels": json.dumps(obj=labels),
        "market_data": json.dumps(obj=charts_data, default=str),
    }
    if errors:
        context["error_messages"] = json.dumps(obj=errors)
    return render(
        request=request,
        template_name="data_visualization/market_charts.html",
        context=context,
    )
