"""Group indicators into table lines and fill per-location cells."""

from collections import defaultdict
from collections.abc import Iterator
from typing import NamedTuple, TypedDict

from data_visualization.services.config import (
    REAL_GDP_SERIES_LABEL,
    TIME_SERIES_HISTORY_WINDOW,
)
from data_visualization.services.economic_recap.table_content.annual_gdp_growth import (
    AnnualGdpGrowthTriplet,
    EconomicRecapTimeSeriesValue,
    compute_annual_gdp_growth_triplet,
    list_gdp_level_points_newest_first,
)
from data_visualization.services.economic_recap.table_content.display_values import (
    get_indicator_price_basis,
)
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
    IndicatorBaseCurrencyChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
    IndicatorExpansionRelationChoices,
    IndicatorMeasureTypeChoices,
    IndicatorPriceBasisChoices,
)
from economic_overview.services.config.common import (
    ANNUAL_GDP_GROWTH_SERIES_LABEL,
    ANNUALIZED_ABS_LEVEL_TICKERS,
    REALIZED_ANNUAL_GDP_GROWTH_SERIES_LABEL,
    VS_GDP_SERIES_LABELS,
)
from economic_overview.services.config.eurostat import NON_SEASONALLY_ADJUSTED_TICKERS


class RecapLineKey(NamedTuple):
    """Identity of one aligned recap table line."""

    category: EconomicDataCategoryChoices
    subcategory: EconomicDataSubcategoryChoices
    line_name: str


class _IndicatorAtLocation(NamedTuple):
    """One indicator contributing a cell on a recap line."""

    location: EconomicDataLocationChoices
    indicator: EconomicIndicatorInformationModel


class RecapLineGrouping(NamedTuple):
    """Indicators grouped by recap line, plus a template indicator per line."""

    # Usage of dict: keys are runtime (category, subcategory, line_name) pairs.
    indicators_at_locations_for_line: dict[RecapLineKey, list[_IndicatorAtLocation]]
    # Usage of dict: keys are the same line keys; value is the first indicator seen.
    template_indicator_by_line: dict[RecapLineKey, EconomicIndicatorInformationModel]


def _format_recap_line_unit_parenthesis(
    indicators: list[EconomicIndicatorInformationModel],
    *,
    mode: IndicatorDisplayModeChoices = IndicatorDisplayModeChoices.RAW,
) -> str:
    """Return a base-year suffix for index series; amount and percent stay off the name.

    Rates and amount magnitudes are shown on Current / Previous / Change cells
    instead of '(in %)' / amount units on the line title. When locations disagree
    on base year, join with ' / ' and short location codes
    (e.g. '(base year: 2010 US / 2025 FR)').
    """
    if mode != IndicatorDisplayModeChoices.RAW:
        return ""
    if not indicators:
        return ""

    base_units: set[str] = {indicator.base_unit for indicator in indicators}
    if IndicatorBaseUnitChoices.INDEX not in base_units:
        return ""
    base_years_with_locations: list[tuple[int | None, str]] = [
        (indicator.base_year, indicator.location)
        for indicator in indicators
        if indicator.base_year is not None
    ]
    if not base_years_with_locations:
        return ""
    unique_base_years: set[int] = {
        year for year, _ in base_years_with_locations if year is not None
    }
    if len(unique_base_years) == 1:
        # Every location shares this base year, so any pair's year is fine.
        shared_base_year: int = next(iter(unique_base_years))
        return f"(base year: {shared_base_year})"
    base_year_parts: list[str] = [
        f"{base_year} {location}"
        for base_year, location in base_years_with_locations
        if base_year is not None
    ]
    return f"(base year: {' / '.join(base_year_parts)})"


def group_indicators_by_recap_line(
    indicators: list[EconomicIndicatorInformationModel],
) -> RecapLineGrouping:
    """Group indicators into cross-location recap lines."""
    # Usage of dict: keys are runtime (series label, category, location) triples.
    # Count within category so MACRO 'Business Investment' is not forced onto
    # the long series name just because BUSINESS also had that line.
    type_count_in_category_location: dict[tuple[str, str, str], int] = defaultdict(int)
    for indicator in indicators:
        type_count_in_category_location[
            (indicator.series_label, indicator.category, indicator.location)
        ] += 1

    # Usage of dict: keys are runtime line keys from the DB query.
    indicators_at_locations_for_line: dict[RecapLineKey, list[_IndicatorAtLocation]] = (
        defaultdict(list)
    )
    template_indicator_by_line: dict[
        RecapLineKey, EconomicIndicatorInformationModel
    ] = {}
    for indicator in indicators:
        # Shared series label when unique in-category; else full name (e.g. Tankan).
        line_name: str = (
            indicator.full_name
            if type_count_in_category_location[
                (indicator.series_label, indicator.category, indicator.location)
            ]
            > 1
            else indicator.series_label
        )
        recap_line_key: RecapLineKey = RecapLineKey(
            category=EconomicDataCategoryChoices(value=indicator.category),
            subcategory=EconomicDataSubcategoryChoices(value=indicator.subcategory),
            line_name=line_name,
        )
        indicators_at_locations_for_line[recap_line_key].append(
            _IndicatorAtLocation(
                location=EconomicDataLocationChoices(value=indicator.location),
                indicator=indicator,
            )
        )
        template_indicator_by_line.setdefault(recap_line_key, indicator)
    return RecapLineGrouping(
        indicators_at_locations_for_line=indicators_at_locations_for_line,
        template_indicator_by_line=template_indicator_by_line,
    )


def get_time_series_by_indicator_id(
    indicator_ids: list[int],
) -> dict[
    int, list[EconomicDataModel]
]:  # Usage of dict: keys are runtime indicator PKs.
    """Fetch newest-first absolute economic data (cap: TIME_SERIES_HISTORY_WINDOW)."""
    if not indicator_ids:
        return {}
    time_series_by_indicator_id: defaultdict[int, list[EconomicDataModel]] = (
        defaultdict(list)
    )
    economic_data_values: Iterator[EconomicDataModel] = (
        EconomicDataModel.objects.filter(
            indicator_id__in=indicator_ids,
            data_value__isnull=False,
            period__isnull=False,
        )
        .select_related("indicator")
        .order_by("indicator_id", "-period")
        .iterator(chunk_size=2000)
    )
    for economic_data_value in economic_data_values:
        indicator_pk: int = economic_data_value.indicator.pk
        economic_data_time_series: list[EconomicDataModel] = (
            time_series_by_indicator_id[indicator_pk]
        )
        if len(economic_data_time_series) >= TIME_SERIES_HISTORY_WINDOW:
            continue
        economic_data_time_series.append(economic_data_value)
    return time_series_by_indicator_id


class EconomicRecapItem(TypedDict):
    """One location cell in the economic recap table."""

    category: EconomicDataCategoryChoices
    subcategory: EconomicDataSubcategoryChoices
    location: EconomicDataLocationChoices
    name: str
    display_name: str
    frequency: EconomicPublicationFrequencyChoices
    source: EconomicDataSourceChoices
    technical_name: str
    description: str
    source_url: str
    measure_type: IndicatorMeasureTypeChoices
    # True when the printed level is an annualized rate (SAAR / JP), not the period sum.
    is_annualized: bool
    # False for NSA Eurostat seeds (e.g. corporate GFCF); True otherwise.
    is_seasonally_adjusted: bool
    # Nominal / real price basis for the bubble and vsGDP denominator matching.
    price_basis: IndicatorPriceBasisChoices | None
    parent_series_label: str
    expansion_relation: IndicatorExpansionRelationChoices | str
    base_year: int | None
    base_unit: IndicatorBaseUnitChoices | None
    base_currency: IndicatorBaseCurrencyChoices | None
    default_mode: IndicatorDisplayModeChoices
    # True when the line offers vsGDP (outstanding / matching-price-basis GDP).
    supports_vs_gdp: bool
    current: float | None
    previous: float | None
    change: float | None
    period: str | None  # Display period label
    time_series: list[EconomicRecapTimeSeriesValue]


def _list_time_series_from_economic_data_values(
    economic_data_values: list[EconomicDataModel],
) -> list[EconomicRecapTimeSeriesValue]:
    """Build chronological time-series values from newest-first economic data."""
    return [
        EconomicRecapTimeSeriesValue(
            period=economic_data_value.get_period_display() or "",
            period_date=economic_data_value.period.isoformat(),
            value=float(economic_data_value.data_value),
        )
        for economic_data_value in reversed(economic_data_values)
        if economic_data_value.period is not None
        and economic_data_value.data_value is not None
    ]


class _RecapCurrentPreviousValues(NamedTuple):
    """Current and previous economic data values for one recap cell."""

    current_value: float | None
    previous_value: float | None
    period_display: str | None
    value_change: float | None


def _get_recap_current_previous_values(
    economic_data_values: list[EconomicDataModel],
) -> _RecapCurrentPreviousValues:
    """Read current, previous, period, and change from newest-first values."""
    padded_economic_data_values: list[EconomicDataModel | None] = (
        economic_data_values
        + [
            None,
            None,
        ]
    )
    # The series is newest-first, so index 0 is the current value (None if empty).
    current_economic_data_value: EconomicDataModel | None = padded_economic_data_values[
        0
    ]
    # The series is newest-first, so index 1 is the previous value for the change.
    previous_economic_data_value: EconomicDataModel | None = (
        padded_economic_data_values[1]
    )
    current_value: float | None = (
        current_economic_data_value.data_value
        if current_economic_data_value is not None
        else None
    )
    previous_value: float | None = (
        previous_economic_data_value.data_value
        if previous_economic_data_value is not None
        else None
    )
    period_display: str | None = (
        current_economic_data_value.get_period_display()
        if current_economic_data_value is not None
        else None
    )
    value_change: float | None = (
        current_value - previous_value
        if current_value is not None and previous_value is not None
        else None
    )
    return _RecapCurrentPreviousValues(
        current_value=current_value,
        previous_value=previous_value,
        period_display=period_display,
        value_change=value_change,
    )


def get_recap_item_from_economic_data_values(
    indicator: EconomicIndicatorInformationModel,
    location: EconomicDataLocationChoices,
    line_name: str,
    economic_data_values: list[EconomicDataModel],
) -> EconomicRecapItem:
    """Return one location cell from newest-first economic data values."""
    current_previous: _RecapCurrentPreviousValues = _get_recap_current_previous_values(
        economic_data_values=economic_data_values
    )
    return EconomicRecapItem(
        category=EconomicDataCategoryChoices(value=indicator.category),
        subcategory=EconomicDataSubcategoryChoices(value=indicator.subcategory),
        location=location,
        name=line_name,
        display_name=indicator.get_display_name(),
        frequency=EconomicPublicationFrequencyChoices(value=indicator.frequency),
        source=EconomicDataSourceChoices(value=indicator.source),
        technical_name=indicator.technical_name,
        description=indicator.description,
        source_url=indicator.source_url,
        measure_type=IndicatorMeasureTypeChoices(value=indicator.measure_type),
        is_annualized=indicator.ticker in ANNUALIZED_ABS_LEVEL_TICKERS,
        is_seasonally_adjusted=(
            indicator.ticker not in NON_SEASONALLY_ADJUSTED_TICKERS
        ),
        price_basis=get_indicator_price_basis(series_label=indicator.series_label),
        parent_series_label=indicator.parent_series_label,
        expansion_relation=indicator.expansion_relation,
        base_year=indicator.base_year,
        base_unit=(
            IndicatorBaseUnitChoices(value=indicator.base_unit)
            if indicator.base_unit
            else None
        ),
        base_currency=(
            IndicatorBaseCurrencyChoices(value=indicator.base_currency)
            if indicator.base_currency
            else None
        ),
        default_mode=IndicatorDisplayModeChoices(value=indicator.default_mode),
        supports_vs_gdp=indicator.series_label in VS_GDP_SERIES_LABELS,
        current=current_previous.current_value,
        previous=current_previous.previous_value,
        change=current_previous.value_change,
        period=current_previous.period_display,
        time_series=_list_time_series_from_economic_data_values(
            economic_data_values=economic_data_values
        ),
    )


class _RecapLineSharedFields(NamedTuple):
    """Shared display and unit fields for every cell on one recap line."""

    display_name: str
    frequency: EconomicPublicationFrequencyChoices
    indicator_default_display_mode: IndicatorDisplayModeChoices
    base_year: int | None
    base_unit: IndicatorBaseUnitChoices | None
    base_currency: IndicatorBaseCurrencyChoices | None
    is_annual_gdp_growth_line: bool


def _get_recap_line_shared_fields(
    indicators_at_locations: list[_IndicatorAtLocation],
    template_indicator: EconomicIndicatorInformationModel,
) -> _RecapLineSharedFields:
    """Return display name, units, and mode shared by every location on one line."""
    present_indicators: list[EconomicIndicatorInformationModel] = [
        entry.indicator for entry in indicators_at_locations
    ]
    indicator_default_display_mode: IndicatorDisplayModeChoices = (
        IndicatorDisplayModeChoices(value=template_indicator.default_mode)
    )
    unit_parenthesis: str = _format_recap_line_unit_parenthesis(
        indicators=present_indicators, mode=indicator_default_display_mode
    )
    display_name: str = (
        f"{template_indicator.series_label} {unit_parenthesis}".strip()
        if unit_parenthesis
        else template_indicator.series_label
    )
    base_unit: IndicatorBaseUnitChoices | None = (
        IndicatorBaseUnitChoices(value=template_indicator.base_unit)
        if template_indicator.base_unit
        else None
    )
    base_currency: IndicatorBaseCurrencyChoices | None = (
        IndicatorBaseCurrencyChoices(value=template_indicator.base_currency)
        if template_indicator.base_currency
        else None
    )
    return _RecapLineSharedFields(
        display_name=display_name,
        frequency=EconomicPublicationFrequencyChoices(
            value=template_indicator.frequency
        ),
        indicator_default_display_mode=indicator_default_display_mode,
        base_year=template_indicator.base_year,
        base_unit=base_unit,
        base_currency=base_currency,
        is_annual_gdp_growth_line=(
            template_indicator.series_label == ANNUAL_GDP_GROWTH_SERIES_LABEL
        ),
    )


def _get_missing_location_recap_item(
    recap_line_key: RecapLineKey,
    location: EconomicDataLocationChoices,
    shared_fields: _RecapLineSharedFields,
    template_indicator: EconomicIndicatorInformationModel,
) -> EconomicRecapItem:
    """Return an empty cell so every location column stays aligned."""
    return EconomicRecapItem(
        category=recap_line_key.category,
        subcategory=recap_line_key.subcategory,
        location=location,
        name=recap_line_key.line_name,
        display_name=shared_fields.display_name,
        frequency=shared_fields.frequency,
        source=EconomicDataSourceChoices(value=template_indicator.source),
        technical_name=template_indicator.technical_name,
        description="",
        source_url="",
        measure_type=IndicatorMeasureTypeChoices(value=template_indicator.measure_type),
        is_annualized=template_indicator.ticker in ANNUALIZED_ABS_LEVEL_TICKERS,
        is_seasonally_adjusted=(
            template_indicator.ticker not in NON_SEASONALLY_ADJUSTED_TICKERS
        ),
        price_basis=get_indicator_price_basis(series_label=recap_line_key.line_name),
        parent_series_label=template_indicator.parent_series_label,
        expansion_relation=template_indicator.expansion_relation,
        base_year=shared_fields.base_year,
        base_unit=shared_fields.base_unit,
        base_currency=shared_fields.base_currency,
        default_mode=shared_fields.indicator_default_display_mode,
        supports_vs_gdp=(recap_line_key.line_name in VS_GDP_SERIES_LABELS),
        current=None,
        previous=None,
        change=None,
        period=None,
        time_series=[],
    )


def _get_recap_item_for_location_on_line(
    recap_line_key: RecapLineKey,
    location: EconomicDataLocationChoices,
    indicator_for_location: EconomicIndicatorInformationModel,
    shared_fields: _RecapLineSharedFields,
    # Usage of dict: keys are runtime indicator primary keys from the DB query.
    time_series_by_indicator_id: dict[int, list[EconomicDataModel]],
    # Usage of dict: location code → newest-first Real GDP economic data.
    real_gdp_series_by_location: dict[str, list[EconomicDataModel]],
    # Usage of dict: location code → Real GDP seed ticker (SAAR detection).
    real_gdp_ticker_by_location: dict[str, str],
    # Usage of dict: location code → newest-first sourced realized annual growth.
    realized_annual_series_by_location: dict[str, list[EconomicDataModel]],
) -> EconomicRecapItem:
    """Return one location cell for a recap line, including annual GDP growth math."""
    if shared_fields.is_annual_gdp_growth_line:
        real_gdp_ticker: str | None = real_gdp_ticker_by_location.get(location.value)
        if real_gdp_ticker is None:
            raise ValueError(
                "Real GDP ticker is missing for annual GDP growth "
                f"(location={location.value!r})."
            )
        growth_triplet: AnnualGdpGrowthTriplet = compute_annual_gdp_growth_triplet(
            real_gdp_values_newest_first=list_gdp_level_points_newest_first(
                economic_data_values_newest_first=real_gdp_series_by_location.get(
                    location.value, []
                )
            ),
            realized_annual_values_newest_first=list_gdp_level_points_newest_first(
                economic_data_values_newest_first=realized_annual_series_by_location.get(
                    location.value, []
                )
            ),
            is_annualized=real_gdp_ticker in ANNUALIZED_ABS_LEVEL_TICKERS,
        )
        recap_item: EconomicRecapItem = get_recap_item_from_economic_data_values(
            indicator=indicator_for_location,
            location=location,
            line_name=recap_line_key.line_name,
            economic_data_values=[],
        )
        recap_item["current"] = growth_triplet.current
        recap_item["previous"] = growth_triplet.previous
        recap_item["change"] = growth_triplet.change
        recap_item["period"] = growth_triplet.period
        recap_item["time_series"] = growth_triplet.time_series
        recap_item["is_annualized"] = False
    else:
        recap_item = get_recap_item_from_economic_data_values(
            indicator=indicator_for_location,
            location=location,
            line_name=recap_line_key.line_name,
            economic_data_values=time_series_by_indicator_id.get(
                indicator_for_location.id, []
            ),
        )
    recap_item["display_name"] = shared_fields.display_name
    return recap_item


def _build_recap_items_for_one_line(
    recap_line_key: RecapLineKey,
    indicators_at_locations: list[_IndicatorAtLocation],
    template_indicator: EconomicIndicatorInformationModel,
    locations: list[EconomicDataLocationChoices],
    # Usage of dict: keys are runtime indicator primary keys from the DB query.
    time_series_by_indicator_id: dict[int, list[EconomicDataModel]],
    # Usage of dict: location code → newest-first Real GDP economic data.
    real_gdp_series_by_location: dict[str, list[EconomicDataModel]],
    # Usage of dict: location code → Real GDP seed ticker (SAAR detection).
    real_gdp_ticker_by_location: dict[str, str],
    # Usage of dict: location code → newest-first sourced realized annual growth.
    realized_annual_series_by_location: dict[str, list[EconomicDataModel]],
) -> list[EconomicRecapItem]:
    """Build one cell per requested location for a single recap line."""
    shared_fields: _RecapLineSharedFields = _get_recap_line_shared_fields(
        indicators_at_locations=indicators_at_locations,
        template_indicator=template_indicator,
    )
    recap_items: list[EconomicRecapItem] = []
    for location in locations:
        indicator_for_location: EconomicIndicatorInformationModel | None = next(
            (
                entry.indicator
                for entry in indicators_at_locations
                if entry.location == location
            ),
            None,
        )
        if indicator_for_location is None:
            recap_items.append(
                _get_missing_location_recap_item(
                    recap_line_key=recap_line_key,
                    location=location,
                    shared_fields=shared_fields,
                    template_indicator=template_indicator,
                )
            )
            continue
        recap_items.append(
            _get_recap_item_for_location_on_line(
                recap_line_key=recap_line_key,
                location=location,
                indicator_for_location=indicator_for_location,
                shared_fields=shared_fields,
                time_series_by_indicator_id=time_series_by_indicator_id,
                real_gdp_series_by_location=real_gdp_series_by_location,
                real_gdp_ticker_by_location=real_gdp_ticker_by_location,
                realized_annual_series_by_location=realized_annual_series_by_location,
            )
        )
    return recap_items


class RealGdpSeriesByLocation(NamedTuple):
    """Real GDP time series and tickers keyed by location code."""

    # Usage of dict: location code → newest-first Real GDP economic data.
    series_by_location: dict[str, list[EconomicDataModel]]
    # Usage of dict: location code → Real GDP seed ticker (SAAR detection).
    ticker_by_location: dict[str, str]


def get_real_gdp_series_by_location(
    indicators: list[EconomicIndicatorInformationModel],
    time_series_by_indicator_id: dict[int, list[EconomicDataModel]],
) -> RealGdpSeriesByLocation:
    """Return Real GDP series and tickers per location for annual growth math."""
    series_by_location: dict[str, list[EconomicDataModel]] = {}
    ticker_by_location: dict[str, str] = {}
    for indicator in indicators:
        if indicator.series_label != REAL_GDP_SERIES_LABEL:
            continue
        series_by_location[indicator.location] = time_series_by_indicator_id.get(
            indicator.id, []
        )
        ticker_by_location[indicator.location] = indicator.ticker
    return RealGdpSeriesByLocation(
        series_by_location=series_by_location,
        ticker_by_location=ticker_by_location,
    )


def get_realized_annual_gdp_growth_series_by_location(
    locations: list[EconomicDataLocationChoices],
) -> dict[str, list[EconomicDataModel]]:
    """Return hidden national annual growth series per location for GDP Previous."""
    realized_annual_indicators: list[EconomicIndicatorInformationModel] = list(
        EconomicIndicatorInformationModel.objects.filter(
            location__in=[location.value for location in locations],
            series_label=REALIZED_ANNUAL_GDP_GROWTH_SERIES_LABEL,
            is_hidden=True,
        )
    )
    realized_time_series_by_indicator_id: dict[int, list[EconomicDataModel]] = (
        get_time_series_by_indicator_id(
            indicator_ids=[indicator.id for indicator in realized_annual_indicators],
        )
    )
    # Usage of dict: location code → newest-first sourced realized annual growth.
    return {
        indicator.location: realized_time_series_by_indicator_id.get(indicator.id, [])
        for indicator in realized_annual_indicators
    }


class RecapLineWithItems(NamedTuple):
    """One recap line key and its per-location cells."""

    recap_line_key: RecapLineKey
    recap_items: list[EconomicRecapItem]


def list_recap_lines_with_items(
    line_grouping: RecapLineGrouping,
    locations: list[EconomicDataLocationChoices],
    time_series_by_indicator_id: dict[int, list[EconomicDataModel]],
    real_gdp_series: RealGdpSeriesByLocation,
    realized_annual_series_by_location: dict[str, list[EconomicDataModel]],
) -> list[RecapLineWithItems]:
    """Return recap cells for every grouped line in catalog id discovery order."""
    recap_lines_by_key: list[RecapLineWithItems] = []
    for (
        recap_line_key,
        indicators_at_locations,
    ) in line_grouping.indicators_at_locations_for_line.items():
        recap_lines_by_key.append(
            RecapLineWithItems(
                recap_line_key=recap_line_key,
                recap_items=_build_recap_items_for_one_line(
                    recap_line_key=recap_line_key,
                    indicators_at_locations=indicators_at_locations,
                    template_indicator=line_grouping.template_indicator_by_line[
                        recap_line_key
                    ],
                    locations=locations,
                    time_series_by_indicator_id=time_series_by_indicator_id,
                    real_gdp_series_by_location=real_gdp_series.series_by_location,
                    real_gdp_ticker_by_location=real_gdp_series.ticker_by_location,
                    realized_annual_series_by_location=realized_annual_series_by_location,
                ),
            )
        )
    return recap_lines_by_key
