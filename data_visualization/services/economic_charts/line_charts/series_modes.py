"""GDP denominators and display-mode time-series transforms."""

from typing import NamedTuple, TypedDict

from core.services.calculations.time_series import TimeSeriesPoint
from data_visualization.services.config import (
    ECONOMIC_CHARTS_CROSS_REGION_LOCATIONS,
    YTD_CHART_MODES,
)
from data_visualization.services.economic_charts.line_charts.series_window_alignment import (
    parse_base_unit,
)
from data_visualization.services.economic_recap.table_content.display_values import (
    get_indicator_price_basis,
)
from data_visualization.services.time_series import (
    build_vs_gdp_time_series,
    build_year_to_date_cumulative_time_series,
    build_ytd_vs_gdp_time_series,
    build_ytd_yoy_time_series,
    collapse_ytd_time_series_to_annual_points,
    convert_points_to_period_level,
)
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
    IndicatorMeasureTypeChoices,
    IndicatorPriceBasisChoices,
)
from economic_overview.services.config.common import ANNUALIZED_ABS_LEVEL_TICKERS


class SelectedIndicatorAndMode(TypedDict):
    """One selected series label with its Raw/QoQ/YoY mode and optional country."""

    series_label: str  # Indicator type display label from the UI
    mode: IndicatorDisplayModeChoices
    location: EconomicDataLocationChoices | None


def parse_selected_indicator_and_mode(
    raw_selection: str,
) -> SelectedIndicatorAndMode:
    """Parse '[Location|]Type[|MODE]' into type, mode, and an optional location."""
    selection_text: str = (raw_selection or "").strip()
    if not selection_text:
        return SelectedIndicatorAndMode(
            series_label="", mode=IndicatorDisplayModeChoices.RAW, location=None
        )

    tokens: list[str] = [
        token.strip() for token in selection_text.split(sep="|") if token.strip()
    ]
    location_values: set[str] = {choice.value for choice in EconomicDataLocationChoices}
    mode_values: set[str] = {mode.value for mode in IndicatorDisplayModeChoices}

    location: EconomicDataLocationChoices | None = None
    # Selection may start with a location (e.g. FR|GDP|YOY); index 0 is that location.
    if tokens and tokens[0] in location_values:
        # list.pop's index argument is positional-only.
        location = EconomicDataLocationChoices(value=tokens.pop(0))

    mode: IndicatorDisplayModeChoices = IndicatorDisplayModeChoices.RAW
    # Selection may end with a display mode; index -1 is that mode when present.
    if tokens and tokens[-1] in mode_values:
        # list.pop's index argument is positional-only.
        mode = IndicatorDisplayModeChoices(value=tokens.pop(-1))

    if len(tokens) != 1:
        raise ValueError(f"Invalid indicator selection: {raw_selection}")
    # What remains after removing optional location and mode is the series label.
    return SelectedIndicatorAndMode(
        series_label=tokens[0], mode=mode, location=location
    )


class SelectedIndicatorAndModeWithLocation(NamedTuple):
    """Selected indicator+mode with the concrete location whose series to load."""

    selected_indicator_and_mode: SelectedIndicatorAndMode
    location: EconomicDataLocationChoices


class IndicatorLocationTypeKey(NamedTuple):
    """Lookup key for an indicator by location code and type."""

    location: str
    series_label: str


def attach_series_locations_to_selected_indicators_and_modes(
    region: EconomicDataLocationChoices | None,
    selected_indicators_and_modes: list[SelectedIndicatorAndMode],
    *,
    cross_region: bool,
    countries: list[EconomicDataLocationChoices] | None = None,
) -> list[SelectedIndicatorAndModeWithLocation]:
    """Return the DB location to load for each selected indicator+mode.

    Single-region uses the page region when the selection has no country.
    Cross-Region expands generic 'Type|MODE' selections across 'countries'
    (default: every Cross-Region location). Selections that already start with
    a location code (e.g. 'FR|GDP|YOY') keep that country when it is still in
    the active country set.
    """
    active_countries: list[EconomicDataLocationChoices] = (
        list(countries)
        if countries is not None
        else list(ECONOMIC_CHARTS_CROSS_REGION_LOCATIONS)
    )
    active_country_codes: set[str] = {country.value for country in active_countries}
    with_locations: list[SelectedIndicatorAndModeWithLocation] = []
    for selected_indicator_and_mode in selected_indicators_and_modes:
        series_location: EconomicDataLocationChoices | None = (
            selected_indicator_and_mode["location"]
        )
        if series_location is None:
            if cross_region:
                for country in active_countries:
                    with_locations.append(
                        SelectedIndicatorAndModeWithLocation(
                            selected_indicator_and_mode=selected_indicator_and_mode,
                            location=country,
                        )
                    )
                continue
            assert region is not None
            series_location = region
        elif cross_region and series_location.value not in active_country_codes:
            continue
        with_locations.append(
            SelectedIndicatorAndModeWithLocation(
                selected_indicator_and_mode=selected_indicator_and_mode,
                location=series_location,
            )
        )
    return with_locations


class ChartDataPoint(TypedDict):
    """One plotted point on an economic chart."""

    period: str  # Display period label for the chart axis
    data_value: float
    indicator_name: str  # Series legend / indicator display label
    unit_label: str  # Compact unit for hover tooltips


class CategoryChartSeries(NamedTuple):
    """Chart points plus the shared y-axis label for one category."""

    category_data: list[ChartDataPoint]
    value_axis_label: str


class GdpSeriesMeta(NamedTuple):
    """Ticker and stored unit for one location's GDP series."""

    ticker: str
    base_unit: IndicatorBaseUnitChoices | None


class _GdpSeriesForLocation(NamedTuple):
    """GDP points and ticker/unit meta for one location."""

    points: list[TimeSeriesPoint]
    meta: GdpSeriesMeta


class GdpSeriesMaps(NamedTuple):
    """Nominal and real GDP series keyed by location for vsGDP modes."""

    # Usage of dict: location code → Nominal GDP points.
    nominal_series_by_location: dict[str, list[TimeSeriesPoint]]
    # Usage of dict: location code → Nominal GDP ticker and unit.
    nominal_meta_by_location: dict[str, GdpSeriesMeta]
    # Usage of dict: location code → Real GDP points.
    real_series_by_location: dict[str, list[TimeSeriesPoint]]
    # Usage of dict: location code → Real GDP ticker and unit.
    real_meta_by_location: dict[str, GdpSeriesMeta]


EMPTY_GDP_SERIES_MAPS: GdpSeriesMaps = GdpSeriesMaps(
    nominal_series_by_location={},
    nominal_meta_by_location={},
    real_series_by_location={},
    real_meta_by_location={},
)


class DisplayModeTimeSeries(NamedTuple):
    """Points after vsGDP / YTD transforms, and the frequency to plot them at."""

    points: list[TimeSeriesPoint]
    frequency: EconomicPublicationFrequencyChoices


def _get_gdp_series_for_location(
    location_code: str,
    price_basis: IndicatorPriceBasisChoices | None,
    gdp_series_maps: GdpSeriesMaps,
) -> _GdpSeriesForLocation:
    """Return the matching Nominal or Real GDP series for one location."""
    missing_gdp_series_meta: GdpSeriesMeta = GdpSeriesMeta(ticker="", base_unit=None)
    if price_basis == IndicatorPriceBasisChoices.REAL:
        return _GdpSeriesForLocation(
            points=gdp_series_maps.real_series_by_location.get(location_code, []),
            meta=gdp_series_maps.real_meta_by_location.get(
                location_code, missing_gdp_series_meta
            ),
        )
    return _GdpSeriesForLocation(
        points=gdp_series_maps.nominal_series_by_location.get(location_code, []),
        meta=gdp_series_maps.nominal_meta_by_location.get(
            location_code, missing_gdp_series_meta
        ),
    )


def _get_required_gdp_base_unit(
    gdp_series: _GdpSeriesForLocation,
    *,
    location_code: str,
) -> IndicatorBaseUnitChoices:
    """Return the GDP series unit, or raise when it is missing."""
    gdp_unit: IndicatorBaseUnitChoices | None = gdp_series.meta.base_unit
    if gdp_unit is None:
        raise ValueError(
            f"GDP base_unit is missing for location {location_code!r} "
            f"(ticker={gdp_series.meta.ticker!r})."
        )
    return gdp_unit


def _get_time_series_for_vs_gdp_display_mode(
    source_points: list[TimeSeriesPoint],
    *,
    indicator: EconomicIndicatorInformationModel,
    frequency: EconomicPublicationFrequencyChoices,
    location_code: str,
    gdp_series_maps: GdpSeriesMaps,
) -> DisplayModeTimeSeries:
    """Return outstanding / GDP points for vsGDP mode."""
    gdp_series: _GdpSeriesForLocation = _get_gdp_series_for_location(
        location_code=location_code,
        price_basis=get_indicator_price_basis(series_label=indicator.series_label),
        gdp_series_maps=gdp_series_maps,
    )
    return DisplayModeTimeSeries(
        points=build_vs_gdp_time_series(
            outstanding_points=source_points,
            outstanding_ticker=indicator.ticker,
            outstanding_unit=parse_base_unit(base_unit=indicator.base_unit),
            outstanding_measure_type=IndicatorMeasureTypeChoices(
                value=indicator.measure_type,
            ),
            outstanding_frequency=frequency,
            gdp_points=gdp_series.points,
            gdp_ticker=gdp_series.meta.ticker,
            gdp_unit=_get_required_gdp_base_unit(
                gdp_series=gdp_series, location_code=location_code
            ),
        ),
        frequency=frequency,
    )


def _list_ytd_points_for_mode(
    source_points: list[TimeSeriesPoint],
    *,
    indicator: EconomicIndicatorInformationModel,
    mode: IndicatorDisplayModeChoices,
    frequency: EconomicPublicationFrequencyChoices,
    location_code: str,
    gdp_series_maps: GdpSeriesMaps,
) -> list[TimeSeriesPoint]:
    """Return year-to-date cumulative or vs-GDP points before annual collapse."""
    period_level_points: list[TimeSeriesPoint] = convert_points_to_period_level(
        points=source_points,
        is_annualized=indicator.ticker in ANNUALIZED_ABS_LEVEL_TICKERS,
    )
    if mode != IndicatorDisplayModeChoices.YTD_VS_GDP:
        return build_year_to_date_cumulative_time_series(
            points=period_level_points, frequency=frequency
        )
    if indicator.base_unit == IndicatorBaseUnitChoices.PERCENT.value:
        return build_year_to_date_cumulative_time_series(
            points=period_level_points, frequency=frequency
        )
    if not indicator.base_unit:
        raise ValueError(
            f"Indicator base_unit is missing for YTD vs GDP "
            f"(ticker={indicator.ticker!r})."
        )
    gdp_series: _GdpSeriesForLocation = _get_gdp_series_for_location(
        location_code=location_code,
        price_basis=get_indicator_price_basis(series_label=indicator.series_label),
        gdp_series_maps=gdp_series_maps,
    )
    return build_ytd_vs_gdp_time_series(
        outstanding_points=source_points,
        outstanding_ticker=indicator.ticker,
        outstanding_unit=indicator.base_unit,
        outstanding_frequency=frequency,
        gdp_points=gdp_series.points,
        gdp_ticker=gdp_series.meta.ticker,
        gdp_unit=_get_required_gdp_base_unit(
            gdp_series=gdp_series, location_code=location_code
        ),
    )


def _get_time_series_for_ytd_display_mode(
    source_points: list[TimeSeriesPoint],
    *,
    indicator: EconomicIndicatorInformationModel,
    mode: IndicatorDisplayModeChoices,
    frequency: EconomicPublicationFrequencyChoices,
    location_code: str,
    gdp_series_maps: GdpSeriesMaps,
) -> DisplayModeTimeSeries:
    """Return year-to-date points (cumulative, vsGDP, or YoY) as annual series."""
    ytd_points: list[TimeSeriesPoint] = _list_ytd_points_for_mode(
        source_points=source_points,
        indicator=indicator,
        mode=mode,
        frequency=frequency,
        location_code=location_code,
        gdp_series_maps=gdp_series_maps,
    )
    # YTDYoY compares each cumulative value to the same period a year earlier,
    # then collapses to one point per calendar year for the annual axis.
    if mode == IndicatorDisplayModeChoices.YTD_YOY:
        return DisplayModeTimeSeries(
            points=collapse_ytd_time_series_to_annual_points(
                ytd_points=build_ytd_yoy_time_series(ytd_points=ytd_points)
            ),
            frequency=EconomicPublicationFrequencyChoices.ANNUAL,
        )
    # YTD modes always plot one point per calendar year on the X-axis.
    return DisplayModeTimeSeries(
        points=collapse_ytd_time_series_to_annual_points(ytd_points=ytd_points),
        frequency=EconomicPublicationFrequencyChoices.ANNUAL,
    )


def get_time_series_for_display_mode(
    source_points: list[TimeSeriesPoint],
    *,
    indicator: EconomicIndicatorInformationModel,
    mode: IndicatorDisplayModeChoices,
    frequency: EconomicPublicationFrequencyChoices,
    location_code: str,
    gdp_series_maps: GdpSeriesMaps,
) -> DisplayModeTimeSeries:
    """Apply vsGDP / YTD transforms for one series before period-window filtering."""
    if (
        mode == IndicatorDisplayModeChoices.VS_GDP
        and indicator.base_unit != IndicatorBaseUnitChoices.PERCENT.value
    ):
        return _get_time_series_for_vs_gdp_display_mode(
            source_points=source_points,
            indicator=indicator,
            frequency=frequency,
            location_code=location_code,
            gdp_series_maps=gdp_series_maps,
        )
    if mode in YTD_CHART_MODES:
        return _get_time_series_for_ytd_display_mode(
            source_points=source_points,
            indicator=indicator,
            mode=mode,
            frequency=frequency,
            location_code=location_code,
            gdp_series_maps=gdp_series_maps,
        )
    return DisplayModeTimeSeries(points=source_points, frequency=frequency)
