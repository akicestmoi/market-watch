"""Composition panel types and share-series builders."""

from datetime import date
from typing import NamedTuple, TypedDict

from core.services.calculations.time_series import TimeSeriesPoint
from data_visualization.services.config import (
    GDP_TREND_ONLY_SERIES_LABELS,
    CompositionPanelConfig,
)
from data_visualization.services.economic_charts.line_charts.series_modes import (
    ChartDataPoint,
)
from data_visualization.services.economic_charts.line_charts.series_window_alignment import (
    format_period,
)
from data_visualization.services.time_series import scale_amount_between_magnitudes
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    IndicatorAmountMagnitudeChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorExpansionRelationChoices,
)


class CompositionPieSlice(TypedDict):
    """One child's share of the parent for a single pie period."""

    name: str
    share: float


class _CompositionMultiselectIndicator(TypedDict):
    """One indicator entry in the composition multiselect."""

    series_label: str
    name: str
    description: str
    include_in_pie: bool


class CompositionLocationOption(TypedDict):
    """One country choice on a composition card country dropdown."""

    code: str
    label: str


class CompositionLocationData(TypedDict):
    """Per-country composition payload inside one card."""

    # Usage of dict: breakdown mode label → line points for that mode.
    line_data_by_mode: dict[str, list[ChartDataPoint]]
    # Usage of dict: breakdown mode label → Y-axis title.
    value_axis_label_by_mode: dict[str, str]
    multiselect_indicators: list[_CompositionMultiselectIndicator]
    default_selected_series_labels: list[str]
    # Usage of dict: pie granularity → formatted period → pie slices.
    pie_by_period_by_granularity: dict[str, dict[str, list[CompositionPieSlice]]]
    # Usage of dict: pie granularity → newest-first period labels.
    periods_by_granularity: dict[str, list[str]]
    available_pie_granularities: list[str]
    default_pie_granularity: str
    available_breakdown_modes: list[str]
    default_breakdown_mode: str
    mode_in_trend_panel: bool


class CompositionChartPanel(TypedDict):
    """Combined Trend + Share composition card for one parent series."""

    category: str
    panel_id: str
    title: str
    trend_title: str
    pie_title: str
    available_locations: list[CompositionLocationOption]
    default_location: str
    # Usage of dict: location code → per-country composition payload.
    by_location: dict[str, CompositionLocationData]


class CompositionSharePoint(NamedTuple):
    """One child's share of its parent on a single period."""

    period: date
    period_label: str
    share_percent: float


def scale_composition_value_to_parent_unit(
    value: float,
    child_unit: str,
    parent_unit: str,
) -> float:
    """Align child and parent amount magnitudes before dividing into a share."""
    amount_units: set[IndicatorBaseUnitChoices] = {
        IndicatorBaseUnitChoices.K,
        IndicatorBaseUnitChoices.M,
        IndicatorBaseUnitChoices.B,
    }
    if (
        child_unit in amount_units
        and parent_unit in amount_units
        and child_unit != parent_unit
    ):
        return scale_amount_between_magnitudes(
            value=value,
            from_magnitude=IndicatorAmountMagnitudeChoices(value=child_unit),
            to_magnitude=IndicatorAmountMagnitudeChoices(value=parent_unit),
        )
    return value


def _build_composition_share_series(
    *,
    child_points: list[TimeSeriesPoint],
    parent_value_by_period: dict[date, float],
    child_unit: str,
    parent_unit: str,
    frequency: EconomicPublicationFrequencyChoices,
    year_only: bool,
) -> list[CompositionSharePoint]:
    """Return each overlapping period as the child's share of the parent, in percent."""
    share_points: list[CompositionSharePoint] = []
    for child_point in child_points:
        parent_value: float | None = parent_value_by_period.get(child_point.period)
        if parent_value is None or parent_value == 0:
            continue
        if year_only and child_point.period.month != 1:
            # Annual composition uses calendar-year totals stamped on January 1.
            continue
        scaled_child_value: float = scale_composition_value_to_parent_unit(
            value=child_point.value, child_unit=child_unit, parent_unit=parent_unit
        )
        period_frequency: EconomicPublicationFrequencyChoices = (
            EconomicPublicationFrequencyChoices.ANNUAL if year_only else frequency
        )
        share_points.append(
            CompositionSharePoint(
                period=child_point.period,
                period_label=format_period(
                    period_date=child_point.period, frequency=period_frequency
                ),
                share_percent=(scaled_child_value / parent_value) * 100.0,
            )
        )
    return share_points


class CompositionParentAndChildren(NamedTuple):
    """Parent indicator plus pie children and Trend-only line series."""

    parent_indicator: EconomicIndicatorInformationModel
    pie_child_indicators: list[EconomicIndicatorInformationModel]
    trend_only_indicators: list[EconomicIndicatorInformationModel]


def _list_composition_child_indicators(
    location: EconomicDataLocationChoices,
    panel: CompositionPanelConfig,
    *,
    parent_series_label: str,
) -> list[EconomicIndicatorInformationModel]:
    """Return COMPONENT children of one parent series for this panel slot."""
    return list(
        EconomicIndicatorInformationModel.objects.filter(
            location=location.value,
            category=panel["category"].value,
            subcategory=panel["subcategory"].value,
            parent_series_label=parent_series_label,
            expansion_relation=IndicatorExpansionRelationChoices.COMPONENT,
            is_hidden=False,
        ).order_by("id")
    )


def _list_composition_trend_only_indicators(
    location: EconomicDataLocationChoices,
    panel: CompositionPanelConfig,
) -> list[EconomicIndicatorInformationModel]:
    """Return Trend-only series (Exports / Imports) that are not pie slices."""
    if not panel["trend_only_series_labels"]:
        return []
    return list(
        EconomicIndicatorInformationModel.objects.filter(
            location=location.value,
            category=panel["category"].value,
            subcategory=panel["subcategory"].value,
            series_label__in=panel["trend_only_series_labels"],
            is_hidden=False,
        ).order_by("id")
    )


def get_composition_parent_and_children(
    location: EconomicDataLocationChoices,
    panel: CompositionPanelConfig,
) -> CompositionParentAndChildren | None:
    """Load the parent, pie children, and Trend-only series, or None when missing."""
    parent_indicator: EconomicIndicatorInformationModel | None = (
        EconomicIndicatorInformationModel.objects.filter(
            location=location.value,
            series_label=panel["parent_series_label"],
            category=panel["category"].value,
            subcategory=panel["subcategory"].value,
            is_hidden=False,
        )
        .order_by("id")
        .first()
    )
    if parent_indicator is None:
        return None
    pie_child_indicators: list[EconomicIndicatorInformationModel] = (
        _list_composition_child_indicators(
            location=location,
            panel=panel,
            parent_series_label=panel["pie_child_parent_series_label"],
        )
    )
    if not pie_child_indicators:
        return None
    return CompositionParentAndChildren(
        parent_indicator=parent_indicator,
        pie_child_indicators=pie_child_indicators,
        trend_only_indicators=_list_composition_trend_only_indicators(
            location=location, panel=panel
        ),
    )


def get_composition_share_series_by_child(
    *,
    parent_indicator: EconomicIndicatorInformationModel,
    child_indicators: list[EconomicIndicatorInformationModel],
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
    year_only: bool,
) -> dict[str, list[CompositionSharePoint]]:
    """Return each child's share-of-parent series keyed by series label."""
    parent_points: list[TimeSeriesPoint] = time_series_by_indicator_id.get(
        parent_indicator.id, []
    )
    if not parent_points:
        return {}
    # Usage of dict: period date → parent level.
    parent_value_by_period: dict[date, float] = {
        point.period: point.value for point in parent_points
    }
    # Usage of dict: child series label → share observations.
    share_series_by_child_series_label: dict[str, list[CompositionSharePoint]] = {}
    for child_indicator in child_indicators:
        share_points: list[CompositionSharePoint] = _build_composition_share_series(
            child_points=time_series_by_indicator_id.get(child_indicator.id, []),
            parent_value_by_period=parent_value_by_period,
            child_unit=child_indicator.base_unit,
            parent_unit=parent_indicator.base_unit,
            frequency=EconomicPublicationFrequencyChoices(
                value=child_indicator.frequency
            ),
            year_only=year_only,
        )
        if share_points:
            share_series_by_child_series_label[child_indicator.series_label] = (
                share_points
            )
    return share_series_by_child_series_label


class CompositionShareTables(NamedTuple):
    """Share series plus period pivots used to draw lines and pies."""

    # Usage of dict: child series label → share observations.
    share_series_by_child_series_label: dict[str, list[CompositionSharePoint]]
    # Usage of dict: formatted period → child series label → share percent.
    share_by_period_and_child: dict[str, dict[str, float]]
    # Usage of dict: formatted period label → underlying period date.
    period_date_by_label: dict[str, date]


def get_composition_share_tables(
    share_series_by_child_series_label: dict[str, list[CompositionSharePoint]],
) -> CompositionShareTables | None:
    """Pivot child share series into period tables for pies and defaults."""
    # Usage of dict: formatted period → child series label → share percent.
    share_by_period_and_child: dict[str, dict[str, float]] = {}
    # Usage of dict: formatted period label → underlying period date.
    period_date_by_label: dict[str, date] = {}
    for child_series_label, share_points in share_series_by_child_series_label.items():
        for share_point in share_points:
            period_date_by_label[share_point.period_label] = share_point.period
            share_by_period_and_child.setdefault(share_point.period_label, {})[
                child_series_label
            ] = share_point.share_percent
    if not share_by_period_and_child:
        return None
    return CompositionShareTables(
        share_series_by_child_series_label=share_series_by_child_series_label,
        share_by_period_and_child=share_by_period_and_child,
        period_date_by_label=period_date_by_label,
    )


def list_composition_periods_newest_first(
    share_tables: CompositionShareTables,
) -> list[str]:
    """Return formatted period labels newest-first for the pie dropdown."""
    return sorted(
        share_tables.share_by_period_and_child.keys(),
        key=lambda period_label: share_tables.period_date_by_label[period_label],
        reverse=True,
    )


def list_default_composition_series_labels(
    share_by_period_and_child: dict[str, dict[str, float]],
    periods: list[str],
    *,
    pie_series_labels: set[str],
    series_labels_with_data: set[str],
    default_select_all_series: bool,
) -> list[str]:
    """Return default Trend multiselect labels (all series, or top three pie shares)."""
    if default_select_all_series:
        return sorted(series_labels_with_data)
    # Index 0 is the latest period with any child share.
    latest_shares: dict[str, float] = {
        series_label: share
        for series_label, share in share_by_period_and_child[periods[0]].items()
        if series_label in pie_series_labels
    }
    # Top three pie contributors by latest share are the Trend chart defaults.
    return [
        child_series_label
        for child_series_label, _share in sorted(
            latest_shares.items(),
            key=lambda child_share: child_share[1],
            reverse=True,
        )[:3]
    ]


def list_composition_multiselect_indicators(
    pie_child_indicators: list[EconomicIndicatorInformationModel],
    trend_only_indicators: list[EconomicIndicatorInformationModel],
    series_labels_with_data: set[str],
) -> list[_CompositionMultiselectIndicator]:
    """Return composition-multiselect indicators that have line data."""
    multiselect_indicators: list[_CompositionMultiselectIndicator] = []
    for child_indicator in sorted(
        [*pie_child_indicators, *trend_only_indicators],
        key=lambda indicator: indicator.series_label,
    ):
        if child_indicator.series_label not in series_labels_with_data:
            continue
        multiselect_indicators.append(
            _CompositionMultiselectIndicator(
                series_label=child_indicator.series_label,
                name=child_indicator.series_label,
                description=child_indicator.description or "",
                include_in_pie=child_indicator.series_label
                not in GDP_TREND_ONLY_SERIES_LABELS,
            )
        )
    return multiselect_indicators
