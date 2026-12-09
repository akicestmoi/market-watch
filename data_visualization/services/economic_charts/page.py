"""Redis-cached full economic charts page payload assembly."""

from collections.abc import Mapping
from typing import TypedDict

from pydantic import TypeAdapter

from core.models import LocationChoices
from data_visualization.services.cache import (
    EconomicDataDisplayCacheType,
    VisualizationPageCacheName,
    get_cached_visualization_page,
    set_cached_visualization_page,
)
from data_visualization.services.config import ChartPeriodWindow
from data_visualization.services.economic_charts.indicator_breakdown.breakdown_panels import (
    get_composition_chart_panels,
)
from data_visualization.services.economic_charts.indicator_breakdown.composition_config import (
    CompositionChartPanel,
)
from data_visualization.services.economic_charts.indicator_selection import (
    EconomicChartsDropdownValues,
    SelectedIndicatorsByCategorySubcategory,
    get_economic_charts_dropdown_values,
    get_selected_indicators_by_category_subcategory,
)
from data_visualization.services.economic_charts.industry_profitability import (
    IndustryProfitabilityPanel,
    get_industry_profitability_panels,
)
from data_visualization.services.economic_charts.line_charts.charts_data import (
    EconomicChartsData,
    get_economic_charts_data,
)
from data_visualization.services.economic_charts.trade_rankings import (
    TradeRankingChartsPanel,
    get_trade_ranking_panels,
)


class EconomicChartsPagePayload(TypedDict):
    """Dropdown and chart panel payloads for the economic charts template."""

    dropdown_values: EconomicChartsDropdownValues
    economic_data: list[EconomicChartsData]
    composition_panels: list[CompositionChartPanel]
    industry_profitability_panels: list[IndustryProfitabilityPanel]
    trade_ranking_panels: list[TradeRankingChartsPanel]


_ECONOMIC_CHARTS_PAGE_ADAPTER: TypeAdapter[EconomicChartsPagePayload] = TypeAdapter[
    EconomicChartsPagePayload
](type=EconomicChartsPagePayload)


def _format_economic_charts_page_cache_fingerprint(
    *,
    region_key: str,
    period_window: ChartPeriodWindow,
    selected_countries: list[LocationChoices],
    # Usage of dict: keys are economic charts GET params; values are wire strings.
    front_data: Mapping[str, str],
) -> str:
    """Build a stable Redis fingerprint for one economic charts page request."""
    country_codes: str = ",".join(
        sorted(country.value for country in selected_countries)
    )
    indicator_tokens: list[str] = [
        f"{key}={front_data[key]}"
        for key in sorted(front_data.keys())
        if key not in ("region", "period_window")
    ]
    return (
        f"{region_key}|{period_window.value}|{country_codes}|"
        f"{'|'.join(indicator_tokens)}"
    )


def _build_economic_charts_page_payload(
    *,
    region_key: str,
    location: LocationChoices | None,
    cross_region: bool,
    period_window: ChartPeriodWindow,
    selected_countries: list[LocationChoices],
    # Usage of dict: keys are economic charts GET params; values are wire strings.
    front_data: Mapping[str, str],
) -> EconomicChartsPagePayload:
    """Load dropdown options and chart panel data for one economic charts page."""
    dropdown_values: EconomicChartsDropdownValues = get_economic_charts_dropdown_values(
        cross_region=cross_region,
        location=location,
    )
    selected_indicators_by_chart: list[SelectedIndicatorsByCategorySubcategory] = (
        get_selected_indicators_by_category_subcategory(
            region_key=region_key,
            front_data=front_data,
        )
    )
    economic_data: list[EconomicChartsData] = get_economic_charts_data(
        location=location,
        selected_indicators_by_chart=selected_indicators_by_chart,
        period_window=period_window,
        cross_region=cross_region,
        countries=selected_countries if cross_region else None,
    )
    composition_panels: list[CompositionChartPanel] = get_composition_chart_panels(
        location=location,
        period_window=period_window,
        cross_region=cross_region,
    )
    industry_profitability_panels: list[IndustryProfitabilityPanel] = (
        get_industry_profitability_panels(
            location=location,
            cross_region=cross_region,
            period_window=period_window,
        )
    )
    trade_ranking_panels: list[TradeRankingChartsPanel] = get_trade_ranking_panels(
        location=location,
        cross_region=cross_region,
    )
    return EconomicChartsPagePayload(
        dropdown_values=dropdown_values,
        economic_data=economic_data,
        composition_panels=composition_panels,
        industry_profitability_panels=industry_profitability_panels,
        trade_ranking_panels=trade_ranking_panels,
    )


def get_economic_charts_page_payload(
    *,
    region_key: str,
    location: LocationChoices | None,
    cross_region: bool,
    period_window: ChartPeriodWindow,
    selected_countries: list[LocationChoices],
    # Usage of dict: keys are economic charts GET params; values are wire strings.
    front_data: Mapping[str, str],
) -> EconomicChartsPagePayload:
    """Return a Redis-cached economic charts page payload for one filter state."""
    fingerprint: str = _format_economic_charts_page_cache_fingerprint(
        region_key=region_key,
        period_window=period_window,
        selected_countries=selected_countries,
        front_data=front_data,
    )
    cached_payload: EconomicChartsPagePayload | None = get_cached_visualization_page(
        cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
        fingerprint=fingerprint,
        adapter=_ECONOMIC_CHARTS_PAGE_ADAPTER,
        cache_type=EconomicDataDisplayCacheType.CHARTS_PAGE,
    )
    if cached_payload is not None:
        return cached_payload

    payload: EconomicChartsPagePayload = _build_economic_charts_page_payload(
        region_key=region_key,
        location=location,
        cross_region=cross_region,
        period_window=period_window,
        selected_countries=selected_countries,
        front_data=front_data,
    )
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
        fingerprint=fingerprint,
        payload=payload,
        cache_type=EconomicDataDisplayCacheType.CHARTS_PAGE,
    )
    return payload
