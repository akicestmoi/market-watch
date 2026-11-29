"""Market recap page view."""

import json
from datetime import date
from typing import NotRequired, TypedDict

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

import market_overview.services.market_data as market_data
from core.services.calendar import get_local_today
from data_visualization.services.config import FX_MATRIX_ORDER
from data_visualization.services.market_recap import day_events_recap, prices
from data_visualization.services.market_recap.common import DayEventsLocationGroup
from data_visualization.services.market_recap.prices import DisplayData, FxMatrixEntry
from data_visualization.views.common import (
    RecapDatesBaseContext,
    RecapReferenceDates,
    get_recap_dates_base_context,
    parse_recap_reference_and_previous_dates,
)
from market_overview.models.market_prices import AssetClassChoices, MarketPriceModel


class _MarketRecapValidationErrors(TypedDict, total=False):
    """Closed set of market-recap validation error messages by field name."""

    reference_date: str
    previous_date: str
    reference_market_prices: str
    previous_market_prices: str


class _MarketRecapPageContext(TypedDict):
    """Template context for the market recap page."""

    reference_date: str
    previous_date: str
    default_reference_date: str
    default_previous_date: str
    data_to_display: list[DisplayData]
    left_asset_classes: list[str]
    right_asset_classes: list[str]
    fx_matrix: list[FxMatrixEntry]
    fx_matrix_order: list[str]
    day_events_by_location: list[DayEventsLocationGroup]
    error_messages: NotRequired[str]


def _collect_market_recap_validation_errors(
    dates: RecapReferenceDates,
    reference_market_prices: list[MarketPriceModel],
    previous_market_prices: list[MarketPriceModel],
) -> _MarketRecapValidationErrors:
    """Collect validation errors for the market recap date and price inputs."""
    errors: _MarketRecapValidationErrors = _MarketRecapValidationErrors()
    paris_today: date = get_local_today()
    if dates.reference_date >= paris_today:
        errors["reference_date"] = (
            f"Reference date {dates.reference_date} must be before today {paris_today}."
        )

    if dates.reference_date <= dates.previous_date:
        errors["previous_date"] = f"Reference date {
            dates.reference_date
        } must be greater than the previous date {dates.previous_date}."

    if not reference_market_prices:
        errors["reference_market_prices"] = (
            f"No data found for reference date {dates.reference_date}."
        )

    if not previous_market_prices:
        errors["previous_market_prices"] = (
            f"No data found for reference date {dates.previous_date}."
        )
    return errors


def _build_market_recap_page_context(
    *,
    recap_dates: RecapReferenceDates,
    base_context: RecapDatesBaseContext,
    reference_market_prices: list[MarketPriceModel],
    previous_market_prices: list[MarketPriceModel],
    errors: _MarketRecapValidationErrors,
) -> _MarketRecapPageContext:
    """Assemble template context for the market recap page."""
    data_to_display: list[DisplayData] = prices.format_market_prices_for_recap_display(
        reference_market_prices=reference_market_prices,
        previous_market_prices=previous_market_prices,
    )
    left_asset_classes: list[str] = [
        str(AssetClassChoices.STOCKS.label),
        str(AssetClassChoices.COMMODITIES.label),
        str(AssetClassChoices.FX.label),
        str(AssetClassChoices.CRYPTO.label),
        str(AssetClassChoices.OTHERS.label),
    ]
    right_asset_classes: list[str] = [
        str(AssetClassChoices.RATES.label),
    ]
    fx_matrix: list[FxMatrixEntry] = prices.get_fx_prices_matrix(
        price_date=recap_dates.reference_date,
        previous_price_date=recap_dates.previous_date,
    )
    day_events_by_location: list[DayEventsLocationGroup] = (
        day_events_recap.get_day_events_grouped_by_location(
            event_date=recap_dates.reference_date
        )
    )
    context: _MarketRecapPageContext = _MarketRecapPageContext(
        reference_date=base_context["reference_date"],
        previous_date=base_context["previous_date"],
        default_reference_date=base_context["default_reference_date"],
        default_previous_date=base_context["default_previous_date"],
        data_to_display=data_to_display,
        left_asset_classes=left_asset_classes,
        right_asset_classes=right_asset_classes,
        fx_matrix=fx_matrix,
        fx_matrix_order=FX_MATRIX_ORDER,
        day_events_by_location=day_events_by_location,
    )
    if errors:
        context["error_messages"] = json.dumps(obj=errors)
    return context


def market_recap_view(request: HttpRequest) -> HttpResponse:
    """Market recap view to render price changes."""
    recap_dates: RecapReferenceDates = parse_recap_reference_and_previous_dates(
        request=request
    )
    base_context: RecapDatesBaseContext = get_recap_dates_base_context(
        dates=recap_dates
    )

    reference_market_prices: list[MarketPriceModel] = (
        market_data.get_all_asset_prices_for_date(price_date=recap_dates.reference_date)
    )
    previous_market_prices: list[MarketPriceModel] = (
        market_data.get_all_asset_prices_for_date_without_holidays(
            price_date=recap_dates.previous_date
        )
    )
    errors: _MarketRecapValidationErrors = _collect_market_recap_validation_errors(
        dates=recap_dates,
        reference_market_prices=reference_market_prices,
        previous_market_prices=previous_market_prices,
    )
    context: _MarketRecapPageContext = _build_market_recap_page_context(
        recap_dates=recap_dates,
        base_context=base_context,
        reference_market_prices=reference_market_prices,
        previous_market_prices=previous_market_prices,
        errors=errors,
    )
    return render(
        request=request,
        template_name="data_visualization/market_recap.html",
        context=context,
    )
