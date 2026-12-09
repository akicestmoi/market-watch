"""Chart data assembly and cached economic charts entry point."""

from typing import NamedTuple, TypedDict

from django.db.models import Q
from pydantic import TypeAdapter

from core.models import LocationChoices
from core.services.calculations.time_series import TimeSeriesPoint
from data_visualization.services.cache import (
    EconomicDataDisplayCacheType,
    VisualizationPageCacheName,
    get_cached_visualization_page,
    set_cached_visualization_page,
)
from data_visualization.services.config import (
    CROSS_REGION_PREFERRED_INDICATORS_FOR_LINE_CHART_COMPARISON,
    ECONOMIC_CHARTS_CROSS_REGION_LOCATIONS,
    NOMINAL_GDP_SERIES_LABEL,
    REAL_GDP_SERIES_LABEL,
    ChartPeriodWindow,
)
from data_visualization.services.economic_charts.common import (
    CategorySubcategoryPair,
    list_category_subcategory_pairs,
)
from data_visualization.services.economic_charts.indicator_selection import (
    SelectedIndicatorsByCategorySubcategory,
    get_indicator_for_line_chart_comparison,
)
from data_visualization.services.economic_charts.line_charts.series_modes import (
    EMPTY_GDP_SERIES_MAPS,
    CategoryChartSeries,
    ChartDataPoint,
    DisplayModeTimeSeries,
    GdpSeriesMaps,
    GdpSeriesMeta,
    IndicatorLocationTypeKey,
    SelectedIndicatorAndMode,
    SelectedIndicatorAndModeWithLocation,
    attach_series_locations_to_selected_indicators_and_modes,
    get_time_series_for_display_mode,
    parse_selected_indicator_and_mode,
)
from data_visualization.services.economic_charts.line_charts.series_window_alignment import (
    AlignedCrossRegionSeries,
    align_cross_region_time_series,
    extract_unit_label_from_axis_label,
    filter_time_series_by_period_window,
    format_period,
    format_series_legend_label,
    format_value_axis_label,
    get_time_series_by_indicator_id,
    get_value_axis_label,
    parse_base_currency,
    parse_base_unit,
)
from data_visualization.services.economic_recap.table_content.display_values import (
    get_indicator_price_basis,
)
from data_visualization.services.time_series import (
    transform_time_series_for_display_mode,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
)


def _format_chart_series_legend_label(
    indicator: EconomicIndicatorInformationModel,
    mode: IndicatorDisplayModeChoices,
    detailed_selection: list[SelectedIndicatorAndModeWithLocation],
    *,
    legend_location_only: bool,
) -> str:
    """Return the legend label for one plotted series."""
    if legend_location_only:
        return str(LocationChoices(value=indicator.location).label)
    return format_series_legend_label(
        indicator=indicator,
        mode=mode,
        include_location=len({entry.location for entry in detailed_selection}) > 1,
    )


def _get_aligned_source_points_for_chart(
    source_points: list[TimeSeriesPoint],
    *,
    frequency: EconomicPublicationFrequencyChoices,
    series_label: str,
    legend_location_only: bool,
) -> DisplayModeTimeSeries:
    """Align Cross-Region cadences when needed; otherwise return points unchanged."""
    if not legend_location_only:
        return DisplayModeTimeSeries(points=source_points, frequency=frequency)
    aligned_series: AlignedCrossRegionSeries = align_cross_region_time_series(
        points=source_points,
        source_frequency=frequency,
        series_label=series_label,
    )
    return DisplayModeTimeSeries(
        points=aligned_series.points, frequency=aligned_series.frequency
    )


class _SelectionChartPoints(NamedTuple):
    """Plotted points and Y-axis label for one selected series."""

    chart_data_points: list[ChartDataPoint]
    series_axis_label: str


def _list_windowed_chart_data_points(
    display_mode_time_series: DisplayModeTimeSeries,
    *,
    mode: IndicatorDisplayModeChoices,
    period_window: ChartPeriodWindow,
    series_legend_label: str,
    series_unit_label: str,
) -> list[ChartDataPoint]:
    """Apply mode change and period window, then format chart data points."""
    time_series_in_period_window: list[TimeSeriesPoint] = (
        filter_time_series_by_period_window(
            time_series=transform_time_series_for_display_mode(
                points=display_mode_time_series.points,
                frequency=display_mode_time_series.frequency,
                mode=mode,
            ),
            period_window=period_window,
        )
    )
    return [
        ChartDataPoint(
            period=format_period(
                period_date=point.period, frequency=display_mode_time_series.frequency
            ),
            data_value=point.value,
            indicator_name=series_legend_label,
            unit_label=series_unit_label,
        )
        for point in time_series_in_period_window
    ]


def _get_indicator_for_chart_selection(
    selection_with_location: SelectedIndicatorAndModeWithLocation,
    indicator_by_location_and_series_label: dict[
        IndicatorLocationTypeKey, EconomicIndicatorInformationModel
    ],
) -> EconomicIndicatorInformationModel | None:
    """Return the chart indicator for one selection, or None when missing."""
    selected: SelectedIndicatorAndMode = (
        selection_with_location.selected_indicator_and_mode
    )
    return indicator_by_location_and_series_label.get(
        IndicatorLocationTypeKey(
            location=selection_with_location.location.value,
            series_label=selected["series_label"],
        )
    )


def _format_indicator_value_axis_label(
    indicator: EconomicIndicatorInformationModel,
    mode: IndicatorDisplayModeChoices,
) -> str:
    """Return the Y-axis title for one indicator and display mode."""
    return format_value_axis_label(
        mode=mode,
        base_unit=parse_base_unit(base_unit=indicator.base_unit),
        base_currency=parse_base_currency(base_currency=indicator.base_currency),
        price_basis=get_indicator_price_basis(series_label=indicator.series_label),
        base_year=indicator.base_year,
    )


def _list_chart_data_points_for_selection(
    selection_with_location: SelectedIndicatorAndModeWithLocation,
    *,
    indicator_by_location_and_series_label: dict[
        IndicatorLocationTypeKey, EconomicIndicatorInformationModel
    ],
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
    period_window: ChartPeriodWindow,
    gdp_series_maps: GdpSeriesMaps,
    detailed_selection: list[SelectedIndicatorAndModeWithLocation],
    legend_location_only: bool,
) -> _SelectionChartPoints | None:
    """Return plotted points and the Y-axis label for one selection, or None."""
    indicator: EconomicIndicatorInformationModel | None = (
        _get_indicator_for_chart_selection(
            selection_with_location=selection_with_location,
            indicator_by_location_and_series_label=indicator_by_location_and_series_label,
        )
    )
    if indicator is None:
        return None
    mode: IndicatorDisplayModeChoices = (
        selection_with_location.selected_indicator_and_mode["mode"]
    )
    series_axis_label: str = _format_indicator_value_axis_label(
        indicator=indicator, mode=mode
    )
    aligned_source: DisplayModeTimeSeries = _get_aligned_source_points_for_chart(
        source_points=time_series_by_indicator_id.get(indicator.id, []),
        frequency=EconomicPublicationFrequencyChoices(value=indicator.frequency),
        series_label=indicator.series_label,
        legend_location_only=legend_location_only,
    )
    display_mode_time_series: DisplayModeTimeSeries = get_time_series_for_display_mode(
        source_points=aligned_source.points,
        indicator=indicator,
        mode=mode,
        frequency=aligned_source.frequency,
        location_code=selection_with_location.location.value,
        gdp_series_maps=gdp_series_maps,
    )
    return _SelectionChartPoints(
        chart_data_points=_list_windowed_chart_data_points(
            display_mode_time_series=display_mode_time_series,
            mode=mode,
            period_window=period_window,
            series_legend_label=_format_chart_series_legend_label(
                indicator=indicator,
                mode=mode,
                detailed_selection=detailed_selection,
                legend_location_only=legend_location_only,
            ),
            series_unit_label=extract_unit_label_from_axis_label(
                axis_label=series_axis_label
            ),
        ),
        series_axis_label=series_axis_label,
    )


def _build_category_data_points(
    detailed_selection: list[SelectedIndicatorAndModeWithLocation],
    indicator_by_location_and_series_label: dict[
        IndicatorLocationTypeKey, EconomicIndicatorInformationModel
    ],
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
    period_window: ChartPeriodWindow,
    gdp_series_maps: GdpSeriesMaps,
    *,
    legend_location_only: bool = False,
) -> CategoryChartSeries:
    """Format chart points for every selection after mode and period-window filters."""
    category_data: list[ChartDataPoint] = []
    axis_labels: list[str] = []
    for selection_with_location in detailed_selection:
        selection_chart: _SelectionChartPoints | None = (
            _list_chart_data_points_for_selection(
                selection_with_location=selection_with_location,
                indicator_by_location_and_series_label=indicator_by_location_and_series_label,
                time_series_by_indicator_id=time_series_by_indicator_id,
                period_window=period_window,
                gdp_series_maps=gdp_series_maps,
                detailed_selection=detailed_selection,
                legend_location_only=legend_location_only,
            )
        )
        if selection_chart is None:
            continue
        axis_labels.append(selection_chart.series_axis_label)
        category_data.extend(selection_chart.chart_data_points)
    category_data.sort(
        key=lambda point: (point["period"], point["indicator_name"]),
        reverse=True,
    )
    return CategoryChartSeries(
        category_data=category_data,
        value_axis_label=get_value_axis_label(axis_labels=axis_labels),
    )


class EconomicChartsData(TypedDict):
    """Economic charts data for one category/subcategory chart."""

    category: str  # Display label (Choices.label)
    subcategory: str  # Display label (Choices.label)
    category_data: list[ChartDataPoint]
    value_axis_label: str  # Y-axis title, e.g. "%" / "in b$" / "Index Level"


_CHARTS_CACHE_ADAPTER: TypeAdapter[list[EconomicChartsData]] = TypeAdapter[
    list[EconomicChartsData]
](type=list[EconomicChartsData])


def _list_parsed_selected_indicators_and_modes(
    selected_raw: list[str],
) -> list[SelectedIndicatorAndMode]:
    """Parse raw selection strings, dropping blanks."""
    selected_indicators_and_modes: list[SelectedIndicatorAndMode] = []
    for raw_selection in selected_raw:
        parsed_selection: SelectedIndicatorAndMode = parse_selected_indicator_and_mode(
            raw_selection=raw_selection
        )
        if parsed_selection["series_label"]:
            selected_indicators_and_modes.append(parsed_selection)
    return selected_indicators_and_modes


def _get_indicator_visibility_filter(*, cross_region: bool) -> Q:
    """Return the ORM visibility filter for chart indicator loading.

    Cross-Region also keeps hidden twins listed for line-chart comparison
    (e.g. France monthly Eurostat unemployment).
    """
    visibility_filter: Q = Q(is_hidden=False)
    if not cross_region:
        return visibility_filter
    preferred_hidden_indicators_filter: Q = Q()
    for (
        (
            preferred_location,
            preferred_category,
            preferred_subcategory,
        ),
        preferred_full_name,
    ) in CROSS_REGION_PREFERRED_INDICATORS_FOR_LINE_CHART_COMPARISON.items():
        preferred_hidden_indicators_filter |= Q(
            is_hidden=True,
            location=preferred_location.value,
            category=preferred_category.value,
            subcategory=preferred_subcategory.value,
            full_name=preferred_full_name,
        )
    return Q(is_hidden=False) | preferred_hidden_indicators_filter


def _get_indicators_by_location_and_series_label(
    indicators: list[EconomicIndicatorInformationModel],
    *,
    cross_region: bool,
) -> dict[IndicatorLocationTypeKey, EconomicIndicatorInformationModel]:
    """Return one chart indicator per location and series label."""
    # Usage of dict: location×series label → id-ordered candidates.
    candidates_by_location_and_series_label: dict[
        IndicatorLocationTypeKey, list[EconomicIndicatorInformationModel]
    ] = {}
    for indicator in indicators:
        location_series_key: IndicatorLocationTypeKey = IndicatorLocationTypeKey(
            location=indicator.location, series_label=indicator.series_label
        )
        candidates_by_location_and_series_label.setdefault(
            location_series_key, []
        ).append(indicator)
    # Usage of dict: keys are runtime location×series label pairs from the DB query.
    indicator_by_location_and_series_label: dict[
        IndicatorLocationTypeKey, EconomicIndicatorInformationModel
    ] = {}
    for (
        location_series_key,
        candidates,
    ) in candidates_by_location_and_series_label.items():
        comparison_indicator: EconomicIndicatorInformationModel | None = (
            get_indicator_for_line_chart_comparison(
                candidates=candidates,
                cross_region=cross_region,
            )
        )
        if comparison_indicator is not None:
            indicator_by_location_and_series_label[location_series_key] = (
                comparison_indicator
            )
    return indicator_by_location_and_series_label


class _GdpSeriesMapForLocations(NamedTuple):
    """One GDP series label as points and meta maps keyed by location."""

    # Usage of dict: location code → GDP points.
    series_by_location: dict[str, list[TimeSeriesPoint]]
    # Usage of dict: location code → GDP ticker and unit.
    meta_by_location: dict[str, GdpSeriesMeta]


def _get_one_gdp_series_map_for_locations(
    location_codes: set[str],
    *,
    series_label: str,
    is_hidden: bool,
) -> _GdpSeriesMapForLocations:
    """Load one GDP series label into points and meta maps keyed by location."""
    # Usage of dict: location code → GDP points.
    series_by_location: dict[str, list[TimeSeriesPoint]] = {}
    # Usage of dict: location code → GDP ticker and unit.
    meta_by_location: dict[str, GdpSeriesMeta] = {}
    gdp_indicators: list[EconomicIndicatorInformationModel] = list(
        EconomicIndicatorInformationModel.objects.filter(
            location__in=location_codes,
            series_label=series_label,
            is_hidden=is_hidden,
        ).order_by("id")
    )
    gdp_series_by_id: dict[int, list[TimeSeriesPoint]] = (
        get_time_series_by_indicator_id(indicators=gdp_indicators)
    )
    for gdp_indicator in gdp_indicators:
        series_by_location[gdp_indicator.location] = gdp_series_by_id.get(
            gdp_indicator.id, []
        )
        meta_by_location[gdp_indicator.location] = GdpSeriesMeta(
            ticker=gdp_indicator.ticker,
            base_unit=parse_base_unit(base_unit=gdp_indicator.base_unit),
        )
    return _GdpSeriesMapForLocations(
        series_by_location=series_by_location,
        meta_by_location=meta_by_location,
    )


def _get_gdp_series_maps_for_locations(
    location_codes: set[str],
) -> GdpSeriesMaps:
    """Load Nominal and Real GDP series for the selected locations."""
    nominal_gdp_map: _GdpSeriesMapForLocations = _get_one_gdp_series_map_for_locations(
        location_codes=location_codes,
        series_label=NOMINAL_GDP_SERIES_LABEL,
        is_hidden=True,
    )
    real_gdp_map: _GdpSeriesMapForLocations = _get_one_gdp_series_map_for_locations(
        location_codes=location_codes,
        series_label=REAL_GDP_SERIES_LABEL,
        is_hidden=False,
    )
    nominal_series_by_location: dict[str, list[TimeSeriesPoint]] = (
        nominal_gdp_map.series_by_location
    )
    nominal_meta_by_location: dict[str, GdpSeriesMeta] = (
        nominal_gdp_map.meta_by_location
    )
    real_series_by_location: dict[str, list[TimeSeriesPoint]] = (
        real_gdp_map.series_by_location
    )
    real_meta_by_location: dict[str, GdpSeriesMeta] = real_gdp_map.meta_by_location
    return GdpSeriesMaps(
        nominal_series_by_location=nominal_series_by_location,
        nominal_meta_by_location=nominal_meta_by_location,
        real_series_by_location=real_series_by_location,
        real_meta_by_location=real_meta_by_location,
    )


def _does_selection_need_vs_gdp(
    detailed_selection: list[SelectedIndicatorAndModeWithLocation],
) -> bool:
    """Return whether any selected mode needs Nominal or Real GDP series."""
    return any(
        selection_with_location.selected_indicator_and_mode["mode"]
        in {
            IndicatorDisplayModeChoices.VS_GDP,
            IndicatorDisplayModeChoices.YTD_VS_GDP,
        }
        for selection_with_location in detailed_selection
    )


def _list_chart_indicators_for_slot(
    *,
    category: EconomicDataCategoryChoices,
    subcategory: EconomicDataSubcategoryChoices,
    selected_locations: set[str],
    selected_series_labels: set[str],
    cross_region: bool,
) -> list[EconomicIndicatorInformationModel]:
    """Load visible (and Cross-Region preferred-hidden) indicators for one slot."""
    return list(
        EconomicIndicatorInformationModel.objects.filter(
            _get_indicator_visibility_filter(cross_region=cross_region),
            category=category.value,
            subcategory=subcategory.value,
            location__in=selected_locations,
            series_label__in=selected_series_labels,
        ).order_by("id")
    )


def _list_detailed_selections_for_chart_slot(
    region: LocationChoices | None,
    selected_raw: list[str],
    *,
    cross_region: bool,
    countries: list[LocationChoices] | None,
) -> list[SelectedIndicatorAndModeWithLocation]:
    """Parse raw selections and attach the locations whose series to load."""
    selected_indicators_and_modes: list[SelectedIndicatorAndMode] = (
        _list_parsed_selected_indicators_and_modes(selected_raw=selected_raw)
    )
    if not selected_indicators_and_modes:
        return []
    if cross_region and len(selected_indicators_and_modes) > 1:
        # Cross-Region shows one series label across countries.
        selected_indicators_and_modes = selected_indicators_and_modes[:1]
    return attach_series_locations_to_selected_indicators_and_modes(
        region=region,
        selected_indicators_and_modes=selected_indicators_and_modes,
        cross_region=cross_region,
        countries=countries,
    )


def _get_empty_economic_charts_data(
    category: EconomicDataCategoryChoices,
    subcategory: EconomicDataSubcategoryChoices,
) -> EconomicChartsData:
    """Return an empty chart payload for one category and subcategory."""
    return EconomicChartsData(
        category=str(category.label),
        subcategory=str(subcategory.label),
        category_data=[],
        value_axis_label="Data Value",
    )


def _get_economic_charts_data_from_category_series(
    category: EconomicDataCategoryChoices,
    subcategory: EconomicDataSubcategoryChoices,
    category_chart_series: CategoryChartSeries,
) -> EconomicChartsData:
    """Wrap category chart points into the per-slot charts payload."""
    return EconomicChartsData(
        category=str(category.label),
        subcategory=str(subcategory.label),
        category_data=category_chart_series.category_data,
        value_axis_label=category_chart_series.value_axis_label,
    )


class _ChartSlotSeriesInputs(NamedTuple):
    """Indicators and GDP maps needed to plot one chart slot selection."""

    detailed_selection: list[SelectedIndicatorAndModeWithLocation]
    indicator_by_key: dict[IndicatorLocationTypeKey, EconomicIndicatorInformationModel]
    gdp_series_maps: GdpSeriesMaps


def _get_chart_slot_series_inputs(
    category: EconomicDataCategoryChoices,
    subcategory: EconomicDataSubcategoryChoices,
    region: LocationChoices | None,
    selected_raw: list[str],
    *,
    cross_region: bool,
    countries: list[LocationChoices] | None,
) -> _ChartSlotSeriesInputs | None:
    """Return series inputs for one chart slot, or None when nothing is selected."""
    detailed_selection: list[SelectedIndicatorAndModeWithLocation] = (
        _list_detailed_selections_for_chart_slot(
            region=region,
            selected_raw=selected_raw,
            cross_region=cross_region,
            countries=countries,
        )
    )
    if not detailed_selection:
        return None
    selected_locations: set[str] = {
        selection_with_location.location.value
        for selection_with_location in detailed_selection
    }
    indicators: list[EconomicIndicatorInformationModel] = (
        _list_chart_indicators_for_slot(
            category=category,
            subcategory=subcategory,
            selected_locations=selected_locations,
            selected_series_labels={
                selection_with_location.selected_indicator_and_mode["series_label"]
                for selection_with_location in detailed_selection
            },
            cross_region=cross_region,
        )
    )
    if not indicators:
        return None
    return _ChartSlotSeriesInputs(
        detailed_selection=detailed_selection,
        indicator_by_key=_get_indicators_by_location_and_series_label(
            indicators=indicators, cross_region=cross_region
        ),
        gdp_series_maps=(
            _get_gdp_series_maps_for_locations(location_codes=selected_locations)
            if _does_selection_need_vs_gdp(detailed_selection=detailed_selection)
            else EMPTY_GDP_SERIES_MAPS
        ),
    )


def _build_chart_data_for_one_category_subcategory(
    category: EconomicDataCategoryChoices,
    subcategory: EconomicDataSubcategoryChoices,
    region: LocationChoices | None,
    selected_raw: list[str],
    period_window: ChartPeriodWindow,
    *,
    cross_region: bool,
    countries: list[LocationChoices] | None = None,
) -> EconomicChartsData:
    """Build the chart series payload for one category and subcategory."""
    empty_chart: EconomicChartsData = _get_empty_economic_charts_data(
        category=category, subcategory=subcategory
    )
    series_inputs: _ChartSlotSeriesInputs | None = _get_chart_slot_series_inputs(
        category=category,
        subcategory=subcategory,
        region=region,
        selected_raw=selected_raw,
        cross_region=cross_region,
        countries=countries,
    )
    if series_inputs is None:
        return empty_chart
    return _get_economic_charts_data_from_category_series(
        category=category,
        subcategory=subcategory,
        category_chart_series=_build_category_data_points(
            detailed_selection=series_inputs.detailed_selection,
            indicator_by_location_and_series_label=series_inputs.indicator_by_key,
            time_series_by_indicator_id=get_time_series_by_indicator_id(
                indicators=list(series_inputs.indicator_by_key.values()),
            ),
            period_window=period_window,
            gdp_series_maps=series_inputs.gdp_series_maps,
            legend_location_only=cross_region,
        ),
    )


def _build_charts_cache_fingerprint(
    location_key: str,
    selected_indicators_by_chart: list[SelectedIndicatorsByCategorySubcategory],
    period_window: ChartPeriodWindow,
    *,
    countries_key: str = "",
) -> str:
    """Return a stable cache key for region, countries, selections, and period window."""
    selection_parts: list[str] = []
    for selection in selected_indicators_by_chart:
        category_value: str = selection["category"].value
        subcategory_value: str = selection["subcategory"].value
        indicators: str = ",".join(selection.get("selected_indicators", []))
        selection_parts.append(f"{category_value}:{subcategory_value}:{indicators}")
    selection_parts.sort()
    return (
        f"{location_key}|{countries_key}|{period_window.value}|"
        f"{'|'.join(selection_parts)}"
    )


def _build_economic_charts_data(
    location: LocationChoices | None,
    selected_indicators_by_chart: list[SelectedIndicatorsByCategorySubcategory],
    period_window: ChartPeriodWindow,
    *,
    cross_region: bool,
    countries: list[LocationChoices] | None = None,
) -> list[EconomicChartsData]:
    """Build chart series payloads for every category and subcategory slot."""
    # Usage of dict: keys are category/subcategory pairs from the request.
    selected_raw_by_chart: dict[CategorySubcategoryPair, list[str]] = {
        CategorySubcategoryPair(
            category=selection["category"],
            subcategory=selection["subcategory"],
        ): selection.get("selected_indicators", [])
        for selection in selected_indicators_by_chart
    }
    return [
        _build_chart_data_for_one_category_subcategory(
            category=category_subcategory_pair.category,
            subcategory=category_subcategory_pair.subcategory,
            region=location,
            selected_raw=selected_raw_by_chart.get(category_subcategory_pair, []),
            period_window=period_window,
            cross_region=cross_region,
            countries=countries,
        )
        for category_subcategory_pair in list_category_subcategory_pairs()
    ]


def get_economic_charts_data(
    location: LocationChoices | None,
    selected_indicators_by_chart: (
        list[SelectedIndicatorsByCategorySubcategory] | None
    ) = None,
    period_window: ChartPeriodWindow = ChartPeriodWindow.TEN_YEARS,
    *,
    cross_region: bool = False,
    countries: list[LocationChoices] | None = None,
) -> list[EconomicChartsData]:
    """Return economic charts data for every category and subcategory slot.

    Cross-Region expands generic Type|MODE selections across 'countries'. Raw /
    QoQ / YoY transforms are Redis-cached (versioned by table state).
    """
    if selected_indicators_by_chart is None:
        selected_indicators_by_chart = []
    fingerprint_location: str = (
        "CROSS" if cross_region else (location.value if location is not None else "")
    )
    active_countries: list[LocationChoices] = (
        list(countries)
        if countries is not None
        else list(ECONOMIC_CHARTS_CROSS_REGION_LOCATIONS)
    )
    countries_key: str = (
        ",".join(country.value for country in active_countries) if cross_region else ""
    )
    fingerprint: str = _build_charts_cache_fingerprint(
        location_key=fingerprint_location,
        selected_indicators_by_chart=selected_indicators_by_chart,
        period_window=period_window,
        countries_key=countries_key,
    )
    cached_charts_data: list[EconomicChartsData] | None = get_cached_visualization_page(
        cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
        fingerprint=fingerprint,
        adapter=_CHARTS_CACHE_ADAPTER,
        cache_type=EconomicDataDisplayCacheType.CHARTS,
    )
    if cached_charts_data is not None:
        return cached_charts_data

    economic_charts_data: list[EconomicChartsData] = _build_economic_charts_data(
        location=location,
        selected_indicators_by_chart=selected_indicators_by_chart,
        period_window=period_window,
        cross_region=cross_region,
        countries=active_countries if cross_region else None,
    )
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
        fingerprint=fingerprint,
        payload=economic_charts_data,
        cache_type=EconomicDataDisplayCacheType.CHARTS,
    )
    return economic_charts_data
