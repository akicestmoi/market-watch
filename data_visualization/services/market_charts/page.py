"""Redis-cached market charts page payload assembly."""

from datetime import date
from typing import TypedDict

from pydantic import TypeAdapter

from data_visualization.services.cache import (
    MarketPriceDisplayCacheType,
    VisualizationPageCacheName,
    get_cached_visualization_page,
    set_cached_visualization_page,
)
from data_visualization.services.market_charts.charts_data import (
    MarketChartsData,
    MarketChartsDropdownValues,
    MarketChartsFrontData,
    MarketChartsLabels,
    get_market_charts_data,
    get_market_charts_dropdown_values,
    get_market_charts_labels,
)


class MarketChartsPagePayload(TypedDict):
    """Dropdowns, labels, and series data for the market charts page."""

    dropdown_values: MarketChartsDropdownValues
    labels: MarketChartsLabels
    market_data: MarketChartsData


_MARKET_CHARTS_PAGE_ADAPTER: TypeAdapter[MarketChartsPagePayload] = TypeAdapter[
    MarketChartsPagePayload
](type=MarketChartsPagePayload)


def _format_market_charts_page_fingerprint(front_data: MarketChartsFrontData) -> str:
    """Return a stable cache fingerprint for one market-charts front-data selection."""
    spread_rate: str = front_data["spread_rate"] or ""
    equity_index_name_compare: str = front_data["equity_index_name_compare"] or ""
    fx_name_compare: str = front_data["fx_name_compare"] or ""
    crypto_name_compare: str = front_data["crypto_name_compare"] or ""
    commodity_name_compare: str = front_data["commodity_name_compare"] or ""
    return "|".join(
        [
            front_data["reference_date"].isoformat(),
            front_data["previous_curve_date"].isoformat(),
            front_data["yield_curve_location"],
            front_data["equity_index_name"],
            front_data["fx_name"],
            front_data["crypto_name"],
            front_data["commodity_name"],
            front_data["main_rate"],
            spread_rate,
            front_data["equity_index_chart_duration"].value,
            front_data["fx_chart_duration"].value,
            front_data["crypto_chart_duration"].value,
            front_data["commodity_chart_duration"].value,
            front_data["spread_rates_chart_duration"].value,
            equity_index_name_compare,
            fx_name_compare,
            crypto_name_compare,
            commodity_name_compare,
        ]
    )


def get_market_charts_page_payload(
    *,
    front_data: MarketChartsFrontData,
) -> MarketChartsPagePayload:
    """Return market charts page payload, Redis-cached by front-data fingerprint."""
    fingerprint: str = _format_market_charts_page_fingerprint(front_data=front_data)
    cached_payload: MarketChartsPagePayload | None = get_cached_visualization_page(
        cache_name=VisualizationPageCacheName.MARKET_PRICE_DISPLAY,
        fingerprint=fingerprint,
        adapter=_MARKET_CHARTS_PAGE_ADAPTER,
        cache_type=MarketPriceDisplayCacheType.CHARTS,
    )
    if cached_payload is not None:
        return cached_payload

    reference_date: date = front_data["reference_date"]
    previous_curve_date: date = front_data["previous_curve_date"]
    dropdown_values: MarketChartsDropdownValues = get_market_charts_dropdown_values()
    labels: MarketChartsLabels = get_market_charts_labels(
        dropdown_values=dropdown_values,
        front_data=front_data,
    )
    market_data: MarketChartsData = get_market_charts_data(
        reference_date=reference_date,
        previous_curve_date=previous_curve_date,
        front_data=front_data,
    )
    page_payload: MarketChartsPagePayload = MarketChartsPagePayload(
        dropdown_values=dropdown_values,
        labels=labels,
        market_data=market_data,
    )
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.MARKET_PRICE_DISPLAY,
        fingerprint=fingerprint,
        payload=page_payload,
        cache_type=MarketPriceDisplayCacheType.CHARTS,
    )
    return page_payload
