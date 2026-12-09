"""Economic recap page view."""

import json
from datetime import date

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from core.services.calendar import get_local_today
from data_visualization.services.config import (
    ECONOMIC_RECAP_AS_OF_MONTH_LABELS,
    ECONOMIC_RECAP_LOCATIONS,
    ECONOMIC_RECAP_QUARTER_END_MONTH_BY_QUARTER,
)
from data_visualization.services.economic_recap.page import (
    get_economic_recap_page_payload,
    get_nominal_gdp_recap_items,
)
from data_visualization.services.economic_recap.table_content.table_lines import (
    EconomicRecapItem,
)
from data_visualization.services.economic_recap.table_filter import (
    EconomicRecapAsOfAvailability,
    EconomicRecapAsOfSelection,
    EconomicRecapComparisonChoices,
    EconomicRecapSelectedLocation,
    build_economic_recap_as_of_query_string,
    get_as_of_availability_for_economic_recap,
    get_selected_location_for_economic_recap,
    list_as_of_years_for_economic_recap,
    parse_economic_recap_as_of,
    parse_economic_recap_comparison,
)
from data_visualization.services.economic_recap.table_structure import (
    EconomicRecapCategoryGroup,
)


def _build_economic_analysis_json() -> str:
    """Serialize the locations and today's Paris quarter for the analysis popup."""
    today: date = get_local_today()
    return json.dumps(
        obj={
            "locations": [location.value for location in ECONOMIC_RECAP_LOCATIONS],
            "today_year": today.year,
            "today_quarter": (today.month - 1) // 3 + 1,
        }
    )


def _build_economic_recap_as_of_json(
    as_of_selection: EconomicRecapAsOfSelection,
    as_of_month_display: int | None,
    comparison: EconomicRecapComparisonChoices,
    as_of_availability: EconomicRecapAsOfAvailability,
) -> str:
    """Serialize as-of state for the economic recap front-end script."""
    return json.dumps(
        obj={
            "year": as_of_selection.year,
            "quarter": as_of_selection.quarter,
            "month": as_of_selection.month,
            "month_display": as_of_month_display,
            "end_date": (
                as_of_selection.end_date.isoformat()
                if as_of_selection.end_date is not None
                else None
            ),
            "comparison": comparison.value,
            "available_years": sorted(as_of_availability.years),
            "available_quarters": sorted(as_of_availability.quarters),
            "available_months": sorted(as_of_availability.months),
            "quarter_end_month_by_quarter": dict(
                ECONOMIC_RECAP_QUARTER_END_MONTH_BY_QUARTER
            ),
        }
    )


# Usage of dict: Django template context for the economic recap page.
def _build_economic_recap_template_context(
    selected_region: str,
    economic_data: list[EconomicRecapCategoryGroup],
    nominal_gdp_items: list[EconomicRecapItem],
    as_of_selection: EconomicRecapAsOfSelection,
    comparison: EconomicRecapComparisonChoices,
    as_of_availability: EconomicRecapAsOfAvailability,
    as_of_years: list[int],
    as_of_query: str,
    economic_analysis_json: str,
    # Usage of dict: Django template context keys for the page render payload.
) -> dict[str, object]:
    """Assemble template context for the economic recap page."""
    # Month dropdown only reflects an explicit month As-of (not quarter/year shortcuts).
    as_of_month_display: int | None = as_of_selection.month
    location_codes: list[str] = [selected_region]
    # Usage of dict: Django template context for the economic recap page.
    return {
        "regions": [location.value for location in ECONOMIC_RECAP_LOCATIONS],
        "selected_region": selected_region,
        "locations": location_codes,
        "economic_data": economic_data,
        "economic_data_json": json.dumps(obj=economic_data, default=str),
        "nominal_gdp_json": json.dumps(obj=nominal_gdp_items, default=str),
        "locations_json": json.dumps(obj=location_codes),
        "as_of_years": as_of_years,
        "as_of_year": as_of_selection.year,
        "as_of_quarter": as_of_selection.quarter,
        "as_of_month": as_of_selection.month,
        "as_of_month_display": as_of_month_display,
        "as_of_month_choices": [
            {"value": month, "label": ECONOMIC_RECAP_AS_OF_MONTH_LABELS[month]}
            for month in range(1, 13)
        ],
        "as_of_end_date": (
            as_of_selection.end_date.isoformat()
            if as_of_selection.end_date is not None
            else None
        ),
        "as_of_query": as_of_query,
        "as_of_available_years": sorted(as_of_availability.years),
        "as_of_available_quarters": sorted(as_of_availability.quarters),
        "as_of_available_months": sorted(as_of_availability.months),
        "comparison": comparison.value,
        "economic_analysis_json": economic_analysis_json,
        "as_of_json": _build_economic_recap_as_of_json(
            as_of_selection=as_of_selection,
            as_of_month_display=as_of_month_display,
            comparison=comparison,
            as_of_availability=as_of_availability,
        ),
    }


def economic_recap_view(request: HttpRequest) -> HttpResponse:
    """Economic Overview View."""
    selected: EconomicRecapSelectedLocation = get_selected_location_for_economic_recap(
        region=request.GET.get(key="region")
    )
    economic_data: list[EconomicRecapCategoryGroup] = get_economic_recap_page_payload(
        locations=[selected.selected_location]
    )
    nominal_gdp_items: list[EconomicRecapItem] = get_nominal_gdp_recap_items(
        locations=[selected.selected_location]
    )
    as_of_selection: EconomicRecapAsOfSelection = parse_economic_recap_as_of(
        as_of_year=request.GET.get(key="as_of_year"),
        as_of_quarter=request.GET.get(key="as_of_quarter"),
        as_of_month=request.GET.get(key="as_of_month"),
    )
    comparison: EconomicRecapComparisonChoices = parse_economic_recap_comparison(
        comparison=request.GET.get(key="comparison"),
        year=as_of_selection.year,
        quarter=as_of_selection.quarter,
        month=as_of_selection.month,
    )
    as_of_availability: EconomicRecapAsOfAvailability = (
        get_as_of_availability_for_economic_recap(
            economic_data=economic_data, year=as_of_selection.year
        )
    )
    # Usage of dict: Django template context keys for the page render payload.
    context: dict[str, object] = _build_economic_recap_template_context(
        selected_region=selected.selected_region,
        economic_data=economic_data,
        nominal_gdp_items=nominal_gdp_items,
        as_of_selection=as_of_selection,
        comparison=comparison,
        as_of_availability=as_of_availability,
        as_of_years=list_as_of_years_for_economic_recap(),
        as_of_query=build_economic_recap_as_of_query_string(
            selection=as_of_selection,
            comparison=comparison,
        ),
        economic_analysis_json=_build_economic_analysis_json(),
    )
    return render(
        request=request,
        template_name="economic_recap.html",
        context=context,
    )
