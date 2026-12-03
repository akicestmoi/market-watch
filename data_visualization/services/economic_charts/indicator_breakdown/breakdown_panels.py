"""Composition panel assembly."""

from core.services.calculations.time_series import TimeSeriesPoint
from data_visualization.services.config import (
    COMPOSITION_PANEL_CONFIGS,
    ECONOMIC_CHARTS_CROSS_REGION_LOCATIONS,
    SHARE_BREAKDOWN_MODE,
    ChartPeriodWindow,
    CompositionPanelConfig,
)
from data_visualization.services.economic_charts.indicator_breakdown.composition_config import (
    CompositionChartPanel,
    CompositionLocationData,
    CompositionLocationOption,
    CompositionParentAndChildren,
    CompositionPieSlice,
    CompositionSharePoint,
    CompositionShareTables,
    get_composition_parent_and_children,
    get_composition_share_series_by_child,
    get_composition_share_tables,
    list_composition_multiselect_indicators,
    list_composition_periods_newest_first,
    list_default_composition_series_labels,
)
from data_visualization.services.economic_charts.indicator_breakdown.trend_and_pie_charts import (
    PiePayloadsByGranularity,
    build_line_data_by_mode,
    build_pie_payloads_by_granularity,
    get_breakdown_mode_axis_label,
    get_default_pie_granularity,
)
from data_visualization.services.economic_charts.line_charts.series_window_alignment import (
    get_time_series_by_indicator_id,
)
from economic_overview.models.common import EconomicDataLocationChoices
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
)


def _list_composition_series_labels_with_data(
    *,
    share_tables: CompositionShareTables,
    trend_only_indicators: list[EconomicIndicatorInformationModel],
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
) -> set[str]:
    """Return pie and trend-only series labels that have data for composition."""
    series_labels_with_data: set[str] = set(
        share_tables.share_series_by_child_series_label
    )
    for trend_only_indicator in trend_only_indicators:
        if time_series_by_indicator_id.get(trend_only_indicator.id):
            series_labels_with_data.add(trend_only_indicator.series_label)
    return series_labels_with_data


def _build_composition_location_data_from_share_tables(
    *,
    panel: CompositionPanelConfig,
    parent_indicator: EconomicIndicatorInformationModel,
    pie_child_indicators: list[EconomicIndicatorInformationModel],
    trend_only_indicators: list[EconomicIndicatorInformationModel],
    line_child_indicators: list[EconomicIndicatorInformationModel],
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
    share_tables: CompositionShareTables,
    period_window: ChartPeriodWindow,
    pie_series_labels: set[str],
    series_labels_with_data: set[str],
    pie_by_period_by_granularity: dict[str, dict[str, list[CompositionPieSlice]]],
    periods_by_granularity: dict[str, list[str]],
) -> CompositionLocationData:
    """Build the composition payload once pie tables and series labels are ready."""
    # Usage of dict: breakdown mode label → Y-axis title.
    value_axis_label_by_mode: dict[str, str] = {
        display_mode: get_breakdown_mode_axis_label(
            panel=panel, display_mode=display_mode
        )
        for display_mode in panel["breakdown_modes"]
    }
    return CompositionLocationData(
        line_data_by_mode=build_line_data_by_mode(
            panel=panel,
            parent_indicator=parent_indicator,
            line_child_indicators=line_child_indicators,
            time_series_by_indicator_id=time_series_by_indicator_id,
            share_series_by_child_series_label=(
                share_tables.share_series_by_child_series_label
            ),
            period_window=period_window,
        ),
        value_axis_label_by_mode=value_axis_label_by_mode,
        multiselect_indicators=list_composition_multiselect_indicators(
            pie_child_indicators=pie_child_indicators,
            trend_only_indicators=trend_only_indicators,
            series_labels_with_data=series_labels_with_data,
        ),
        default_selected_series_labels=list_default_composition_series_labels(
            share_by_period_and_child=share_tables.share_by_period_and_child,
            periods=list_composition_periods_newest_first(share_tables=share_tables),
            pie_series_labels=pie_series_labels,
            series_labels_with_data=series_labels_with_data,
            default_select_all_series=panel["default_select_all_series"],
        ),
        pie_by_period_by_granularity=pie_by_period_by_granularity,
        periods_by_granularity=periods_by_granularity,
        available_pie_granularities=list(panel["pie_granularities"]),
        default_pie_granularity=get_default_pie_granularity(panel=panel),
        available_breakdown_modes=list(panel["breakdown_modes"]),
        default_breakdown_mode=SHARE_BREAKDOWN_MODE,
        mode_in_trend_panel=panel["mode_in_trend_panel"],
    )


def _get_composition_location_data_from_share_tables(
    *,
    panel: CompositionPanelConfig,
    parent_indicator: EconomicIndicatorInformationModel,
    pie_child_indicators: list[EconomicIndicatorInformationModel],
    trend_only_indicators: list[EconomicIndicatorInformationModel],
    line_child_indicators: list[EconomicIndicatorInformationModel],
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
    share_tables: CompositionShareTables,
    period_window: ChartPeriodWindow,
) -> CompositionLocationData:
    """Assemble the per-country composition payload from share tables."""
    pie_series_labels: set[str] = {
        child_indicator.series_label for child_indicator in pie_child_indicators
    }
    series_labels_with_data: set[str] = _list_composition_series_labels_with_data(
        share_tables=share_tables,
        trend_only_indicators=trend_only_indicators,
        time_series_by_indicator_id=time_series_by_indicator_id,
    )
    pie_payloads: PiePayloadsByGranularity = build_pie_payloads_by_granularity(
        panel=panel,
        parent_indicator=parent_indicator,
        pie_child_indicators=pie_child_indicators,
        time_series_by_indicator_id=time_series_by_indicator_id,
        share_tables=share_tables,
        pie_series_labels=pie_series_labels,
    )
    return _build_composition_location_data_from_share_tables(
        panel=panel,
        parent_indicator=parent_indicator,
        pie_child_indicators=pie_child_indicators,
        trend_only_indicators=trend_only_indicators,
        line_child_indicators=line_child_indicators,
        time_series_by_indicator_id=time_series_by_indicator_id,
        share_tables=share_tables,
        period_window=period_window,
        pie_series_labels=pie_series_labels,
        series_labels_with_data=series_labels_with_data,
        pie_by_period_by_granularity=pie_payloads.pie_by_period_by_granularity,
        periods_by_granularity=pie_payloads.periods_by_granularity,
    )


def _build_composition_location_data(
    location: EconomicDataLocationChoices,
    period_window: ChartPeriodWindow,
    panel: CompositionPanelConfig,
) -> CompositionLocationData | None:
    """Build one country's composition payload for a panel config."""
    parent_and_children: CompositionParentAndChildren | None = (
        get_composition_parent_and_children(location=location, panel=panel)
    )
    if parent_and_children is None:
        return None
    parent_indicator: EconomicIndicatorInformationModel = (
        parent_and_children.parent_indicator
    )
    pie_child_indicators: list[EconomicIndicatorInformationModel] = (
        parent_and_children.pie_child_indicators
    )
    trend_only_indicators: list[EconomicIndicatorInformationModel] = (
        parent_and_children.trend_only_indicators
    )
    line_child_indicators: list[EconomicIndicatorInformationModel] = [
        *pie_child_indicators,
        *trend_only_indicators,
    ]
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]] = (
        get_time_series_by_indicator_id(
            indicators=[parent_indicator, *line_child_indicators]
        )
    )
    # Share mode and pies only use pie children; trend-only series stay on other modes.
    share_series_by_child_series_label: dict[str, list[CompositionSharePoint]] = (
        get_composition_share_series_by_child(
            parent_indicator=parent_indicator,
            child_indicators=pie_child_indicators,
            time_series_by_indicator_id=time_series_by_indicator_id,
            year_only=panel["year_only"],
        )
    )
    if not share_series_by_child_series_label:
        return None
    share_tables: CompositionShareTables | None = get_composition_share_tables(
        share_series_by_child_series_label=share_series_by_child_series_label
    )
    if share_tables is None:
        return None
    return _get_composition_location_data_from_share_tables(
        panel=panel,
        parent_indicator=parent_indicator,
        pie_child_indicators=pie_child_indicators,
        trend_only_indicators=trend_only_indicators,
        line_child_indicators=line_child_indicators,
        time_series_by_indicator_id=time_series_by_indicator_id,
        share_tables=share_tables,
        period_window=period_window,
    )


def _list_composition_locations(
    location: EconomicDataLocationChoices | None,
    *,
    cross_region: bool,
) -> list[EconomicDataLocationChoices]:
    """Return countries to build composition payloads for."""
    if cross_region:
        return list(ECONOMIC_CHARTS_CROSS_REGION_LOCATIONS)
    if location is None:
        return []
    return [location]


def _build_one_composition_panel(
    locations: list[EconomicDataLocationChoices],
    period_window: ChartPeriodWindow,
    panel: CompositionPanelConfig,
    *,
    default_location: EconomicDataLocationChoices | None,
) -> CompositionChartPanel | None:
    """Build one composition card across the requested locations."""
    # Usage of dict: location code → per-country composition payload.
    by_location: dict[str, CompositionLocationData] = {}
    available_locations: list[CompositionLocationOption] = []
    for location in locations:
        location_data: CompositionLocationData | None = (
            _build_composition_location_data(
                location=location, period_window=period_window, panel=panel
            )
        )
        if location_data is None:
            continue
        by_location[location.value] = location_data
        available_locations.append(
            CompositionLocationOption(code=location.value, label=str(location.label))
        )
    if not by_location:
        return None
    # available_locations follows 'locations' order, so index 0 is the
    # fallback default country.
    preferred_default: str = (
        default_location.value
        if default_location is not None and default_location.value in by_location
        # by_location is non-empty, so available_locations has a first country code.
        else available_locations[0]["code"]
    )
    return CompositionChartPanel(
        category=str(panel["category"].label),
        panel_id=panel["panel_id"],
        title=panel["title"],
        trend_title=panel["trend_title"],
        pie_title=panel["pie_title"],
        available_locations=available_locations,
        default_location=preferred_default,
        by_location=by_location,
    )


def get_composition_chart_panels(
    location: EconomicDataLocationChoices | None,
    period_window: ChartPeriodWindow,
    *,
    cross_region: bool,
) -> list[CompositionChartPanel]:
    """Build Budget and GDP composition cards for the charts page."""
    locations: list[EconomicDataLocationChoices] = _list_composition_locations(
        location=location, cross_region=cross_region
    )
    if not locations:
        return []
    panels: list[CompositionChartPanel] = []
    for panel_config in COMPOSITION_PANEL_CONFIGS:
        panel: CompositionChartPanel | None = _build_one_composition_panel(
            locations=locations,
            period_window=period_window,
            panel=panel_config,
            # locations is non-empty here, so index 0 is the cross-region default.
            default_location=location if not cross_region else locations[0],
        )
        if panel is not None:
            panels.append(panel)
    return panels
