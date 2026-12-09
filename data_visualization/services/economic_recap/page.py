"""Build and cache the economic recap payload (and hidden Nominal GDP cells)."""

from pydantic import TypeAdapter

from core.models import LocationChoices
from data_visualization.services.cache import (
    EconomicDataDisplayCacheType,
    VisualizationPageCacheName,
    get_cached_visualization_page,
    set_cached_visualization_page,
)
from data_visualization.services.config import NOMINAL_GDP_SERIES_LABEL
from data_visualization.services.economic_recap.table_content.table_lines import (
    EconomicRecapItem,
    RealGdpSeriesByLocation,
    RecapLineGrouping,
    RecapLineWithItems,
    get_real_gdp_series_by_location,
    get_realized_annual_gdp_growth_series_by_location,
    get_recap_item_from_economic_data_values,
    get_time_series_by_indicator_id,
    group_indicators_by_recap_line,
    list_recap_lines_with_items,
)
from data_visualization.services.economic_recap.table_structure import (
    EconomicRecapCategoryGroup,
    list_economic_recap_category_groups,
)
from economic_overview.models.economic_indicators import (
    EconomicDataModel,
    EconomicIndicatorInformationModel,
)

_RECAP_CACHE_ADAPTER: TypeAdapter[list[EconomicRecapCategoryGroup]] = TypeAdapter[
    list[EconomicRecapCategoryGroup]
](type=list[EconomicRecapCategoryGroup])
_NOMINAL_GDP_CACHE_ADAPTER: TypeAdapter[list[EconomicRecapItem]] = TypeAdapter[
    list[EconomicRecapItem]
](type=list[EconomicRecapItem])


def _build_economic_recap_data(
    locations: list[LocationChoices],
) -> list[EconomicRecapCategoryGroup]:
    """Build the economic recap for the requested locations."""
    indicators: list[EconomicIndicatorInformationModel] = list(
        EconomicIndicatorInformationModel.objects.filter(
            location__in=[location.value for location in locations],
            is_hidden=False,
        ).order_by("id")
    )
    line_grouping: RecapLineGrouping = group_indicators_by_recap_line(
        indicators=indicators
    )
    # Usage of dict: keys are EconomicIndicatorInformationModel primary keys.
    time_series_by_indicator_id: dict[int, list[EconomicDataModel]] = (
        get_time_series_by_indicator_id(
            indicator_ids=[indicator.id for indicator in indicators]
        )
    )
    real_gdp_series: RealGdpSeriesByLocation = get_real_gdp_series_by_location(
        indicators=indicators,
        time_series_by_indicator_id=time_series_by_indicator_id,
    )
    # Usage of dict: keys are location codes; values are annual GDP series values.
    realized_annual_series_by_location: dict[str, list[EconomicDataModel]] = (
        get_realized_annual_gdp_growth_series_by_location(locations=locations)
    )
    recap_lines_by_key: list[RecapLineWithItems] = list_recap_lines_with_items(
        line_grouping=line_grouping,
        locations=locations,
        time_series_by_indicator_id=time_series_by_indicator_id,
        real_gdp_series=real_gdp_series,
        realized_annual_series_by_location=realized_annual_series_by_location,
    )
    return list_economic_recap_category_groups(recap_lines_by_key=recap_lines_by_key)


def get_economic_recap_page_payload(
    locations: list[LocationChoices],
) -> list[EconomicRecapCategoryGroup]:
    """Get economic recap data.

    Lines are keyed by the series label when that label is unique per location
    (so US/FR/JP GDP share one line). Duplicate series labels in the same
    location use the full name instead. Each line includes exactly one cell
    per requested location.

    Results are Redis-cached (versioned by economic-data / indicator table state).
    """
    fingerprint: str = ",".join(sorted(location.value for location in locations))
    cached_recap: list[EconomicRecapCategoryGroup] | None = (
        get_cached_visualization_page(
            cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
            fingerprint=fingerprint,
            adapter=_RECAP_CACHE_ADAPTER,
            cache_type=EconomicDataDisplayCacheType.RECAP,
        )
    )
    if cached_recap is not None:
        return cached_recap

    economic_recap_data: list[EconomicRecapCategoryGroup] = _build_economic_recap_data(
        locations=locations
    )
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
        fingerprint=fingerprint,
        payload=economic_recap_data,
        cache_type=EconomicDataDisplayCacheType.RECAP,
    )
    return economic_recap_data


def _build_nominal_gdp_recap_items(
    locations: list[LocationChoices],
) -> list[EconomicRecapItem]:
    """Build hidden Nominal GDP cells for the requested locations."""
    indicators: list[EconomicIndicatorInformationModel] = list(
        EconomicIndicatorInformationModel.objects.filter(
            location__in=[location.value for location in locations],
            series_label=NOMINAL_GDP_SERIES_LABEL,
            is_hidden=True,
        ).order_by("id")
    )
    # Usage of dict: keys are EconomicIndicatorInformationModel primary keys.
    time_series_by_indicator_id: dict[int, list[EconomicDataModel]] = (
        get_time_series_by_indicator_id(
            indicator_ids=[indicator.id for indicator in indicators]
        )
    )
    # Usage of dict: keys are location codes; at most one Nominal GDP per location.
    indicator_by_location: dict[str, EconomicIndicatorInformationModel] = {
        indicator.location: indicator for indicator in indicators
    }
    nominal_gdp_items: list[EconomicRecapItem] = []
    for location in locations:
        indicator: EconomicIndicatorInformationModel | None = indicator_by_location.get(
            location.value
        )
        if indicator is None:
            continue
        nominal_gdp_items.append(
            get_recap_item_from_economic_data_values(
                indicator=indicator,
                location=location,
                line_name=NOMINAL_GDP_SERIES_LABEL,
                economic_data_values=time_series_by_indicator_id.get(
                    indicator.id,
                    [],
                ),
            )
        )
    return nominal_gdp_items


def get_nominal_gdp_recap_items(
    locations: list[LocationChoices],
) -> list[EconomicRecapItem]:
    """Return hidden Nominal GDP cells for live vsGDP (never shown as recap lines).

    Cached separately from the visible recap so expand math can divide
    nominal outstanding / flow levels by Nominal GDP without listing it.
    Real printed levels use the visible Real GDP series instead.
    """
    fingerprint: str = "nominal_gdp:" + ",".join(
        sorted(location.value for location in locations)
    )
    cached_nominal_gdp_items: list[EconomicRecapItem] | None = (
        get_cached_visualization_page(
            cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
            fingerprint=fingerprint,
            adapter=_NOMINAL_GDP_CACHE_ADAPTER,
            cache_type=EconomicDataDisplayCacheType.RECAP,
        )
    )
    if cached_nominal_gdp_items is not None:
        return cached_nominal_gdp_items

    nominal_gdp_items: list[EconomicRecapItem] = _build_nominal_gdp_recap_items(
        locations=locations
    )
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
        fingerprint=fingerprint,
        payload=nominal_gdp_items,
        cache_type=EconomicDataDisplayCacheType.RECAP,
    )
    return nominal_gdp_items
