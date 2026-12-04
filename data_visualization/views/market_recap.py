"""Market recap page view."""

import json
from datetime import date, timedelta
from typing import NotRequired, TypedDict

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from core.services.calendar import (
    format_iso_week_label,
    get_iso_week_friday,
    get_iso_week_monday,
    get_local_today,
    is_weekly_recap_calendar_unlocked,
)
from data_visualization.services.config import FX_MATRIX_ORDER
from data_visualization.services.market_recap.common import DayEventsLocationGroup
from data_visualization.services.market_recap.day_events_recap import (
    get_day_events_grouped_by_location,
)
from data_visualization.services.market_recap.fx_metrics import (
    FxCurrencyMetrics,
    list_fx_currency_metrics,
)
from data_visualization.services.market_recap.prices import (
    DisplayData,
    FxMatrixEntry,
    format_market_prices_for_recap_display,
    get_fx_prices_matrix,
)
from data_visualization.views.common import (
    RecapDatesBaseContext,
    RecapReferenceDates,
    get_recap_dates_base_context,
    parse_recap_reference_and_previous_dates,
)
from market_overview.models.market_prices import AssetClassChoices, MarketPriceModel
from market_overview.services.market_data import (
    get_all_asset_prices_for_date,
    get_all_asset_prices_for_date_without_holidays,
)


class _MarketRecapValidationErrors(TypedDict, total=False):
    """Closed set of market-recap validation error messages by field name."""

    reference_date: str
    previous_date: str
    reference_market_prices: str
    previous_market_prices: str


class _MarketRecapWeekHeader(TypedDict):
    """Week label, pager Fridays, and weekly-recap unlock for the market recap page."""

    week_label: str
    week_friday: str
    week_monday: str
    previous_week_friday: str
    next_week_friday: str
    weekly_recap_unlocked: bool
    paris_today: str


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
    fx_currency_metrics: list[FxCurrencyMetrics]
    day_events_by_location: list[DayEventsLocationGroup]
    week_label: str
    week_friday: str
    week_monday: str
    previous_week_friday: str
    next_week_friday: str
    weekly_recap_unlocked: bool
    paris_today: str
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


def _get_market_recap_week_header(reference_date: date) -> _MarketRecapWeekHeader:
    """Build week header fields for the market recap page from the reference session date."""
    week_friday: date = get_iso_week_friday(day=reference_date)
    week_monday: date = get_iso_week_monday(day=reference_date)
    previous_week_friday: date = week_friday - timedelta(days=7)
    next_week_friday: date = week_friday + timedelta(days=7)
    paris_today: date = get_local_today()
    return _MarketRecapWeekHeader(
        week_label=format_iso_week_label(week_friday=week_friday),
        week_friday=week_friday.isoformat(),
        week_monday=week_monday.isoformat(),
        previous_week_friday=previous_week_friday.isoformat(),
        next_week_friday=next_week_friday.isoformat(),
        weekly_recap_unlocked=is_weekly_recap_calendar_unlocked(
            week_friday=week_friday, today=paris_today
        ),
        paris_today=paris_today.isoformat(),
    )


def _build_market_recap_page_context(
    *,
    recap_dates: RecapReferenceDates,
    base_context: RecapDatesBaseContext,
    reference_market_prices: list[MarketPriceModel],
    previous_market_prices: list[MarketPriceModel],
    errors: _MarketRecapValidationErrors,
) -> _MarketRecapPageContext:
    """Assemble template context for the market recap page."""
    data_to_display: list[DisplayData] = format_market_prices_for_recap_display(
        reference_market_prices=reference_market_prices,
        previous_market_prices=previous_market_prices,
    )
    left_asset_classes: list[str] = [
        str(AssetClassChoices.EQUITY_INDEX.label),
        str(AssetClassChoices.COMMODITIES.label),
        str(AssetClassChoices.FX.label),
        str(AssetClassChoices.CRYPTO.label),
        str(AssetClassChoices.OTHERS.label),
    ]
    right_asset_classes: list[str] = [
        str(AssetClassChoices.RATES.label),
    ]
    week_header: _MarketRecapWeekHeader = _get_market_recap_week_header(
        reference_date=recap_dates.reference_date
    )
    context: _MarketRecapPageContext = _MarketRecapPageContext(
        reference_date=base_context["reference_date"],
        previous_date=base_context["previous_date"],
        default_reference_date=base_context["default_reference_date"],
        default_previous_date=base_context["default_previous_date"],
        data_to_display=data_to_display,
        left_asset_classes=left_asset_classes,
        right_asset_classes=right_asset_classes,
        fx_matrix=get_fx_prices_matrix(
            price_date=recap_dates.reference_date,
            previous_price_date=recap_dates.previous_date,
        ),
        fx_matrix_order=FX_MATRIX_ORDER,
        fx_currency_metrics=list_fx_currency_metrics(
            as_of=recap_dates.reference_date,
            previous_date=recap_dates.previous_date,
        ),
        day_events_by_location=get_day_events_grouped_by_location(
            event_date=recap_dates.reference_date
        ),
        week_label=week_header["week_label"],
        week_friday=week_header["week_friday"],
        week_monday=week_header["week_monday"],
        previous_week_friday=week_header["previous_week_friday"],
        next_week_friday=week_header["next_week_friday"],
        weekly_recap_unlocked=week_header["weekly_recap_unlocked"],
        paris_today=week_header["paris_today"],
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

    reference_market_prices: list[MarketPriceModel] = get_all_asset_prices_for_date(
        price_date=recap_dates.reference_date
    )
    previous_market_prices: list[MarketPriceModel] = (
        get_all_asset_prices_for_date_without_holidays(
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
