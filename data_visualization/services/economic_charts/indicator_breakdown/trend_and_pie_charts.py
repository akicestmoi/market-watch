"""Pie and breakdown-mode line chart builders."""

from datetime import date
from typing import NamedTuple

from dateutil.relativedelta import relativedelta

from core.services.calculations.time_series import TimeSeriesPoint
from data_visualization.services.config import (
    SHARE_BREAKDOWN_MODE,
    ChartPeriodWindow,
    CompositionPanelConfig,
)
from data_visualization.services.economic_charts.indicator_breakdown.composition_config import (
    CompositionPieSlice,
    CompositionSharePoint,
    CompositionShareTables,
    list_composition_periods_newest_first,
    scale_composition_value_to_parent_unit,
)
from data_visualization.services.economic_charts.line_charts.series_modes import (
    ChartDataPoint,
)
from data_visualization.services.economic_charts.line_charts.series_window_alignment import (
    filter_time_series_by_period_window,
    format_period,
)
from data_visualization.services.time_series import (
    convert_points_to_period_level,
    transform_time_series_for_display_mode,
)
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
)
from economic_overview.services.config.common import ANNUALIZED_ABS_LEVEL_TICKERS


def _list_share_mode_line_data(
    share_series_by_child_series_label: dict[str, list[CompositionSharePoint]],
    period_window: ChartPeriodWindow,
) -> list[ChartDataPoint]:
    """Return share line points for every child inside the period window."""
    line_data: list[ChartDataPoint] = []
    for child_series_label, share_points in share_series_by_child_series_label.items():
        filtered_points: list[TimeSeriesPoint] = filter_time_series_by_period_window(
            time_series=[
                TimeSeriesPoint(
                    period=share_point.period, value=share_point.share_percent
                )
                for share_point in share_points
            ],
            period_window=period_window,
        )
        # Usage of dict: period date → formatted label for the filtered window.
        period_label_by_date: dict[date, str] = {
            share_point.period: share_point.period_label for share_point in share_points
        }
        for filtered_point in filtered_points:
            period_label: str | None = period_label_by_date.get(filtered_point.period)
            if period_label is None:
                continue
            line_data.append(
                ChartDataPoint(
                    period=period_label,
                    data_value=filtered_point.value,
                    indicator_name=child_series_label,
                    unit_label="%",
                )
            )
    line_data.sort(
        key=lambda point: (point["period"], point["indicator_name"]),
        reverse=True,
    )
    return line_data


def _list_level_mode_line_data(
    *,
    child_indicators: list[EconomicIndicatorInformationModel],
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
    period_window: ChartPeriodWindow,
    mode: IndicatorDisplayModeChoices,
    year_only: bool,
) -> list[ChartDataPoint]:
    """Return level-based breakdown points for one display mode."""
    line_data: list[ChartDataPoint] = []
    for child_indicator in child_indicators:
        frequency: EconomicPublicationFrequencyChoices = (
            EconomicPublicationFrequencyChoices(value=child_indicator.frequency)
        )
        source_points: list[TimeSeriesPoint] = time_series_by_indicator_id.get(
            child_indicator.id, []
        )
        if year_only:
            source_points = [
                point for point in source_points if point.period.month == 1
            ]
        transformed_points: list[TimeSeriesPoint] = (
            transform_time_series_for_display_mode(
                points=source_points, frequency=frequency, mode=mode
            )
        )
        filtered_points: list[TimeSeriesPoint] = filter_time_series_by_period_window(
            time_series=transformed_points, period_window=period_window
        )
        period_frequency: EconomicPublicationFrequencyChoices = (
            EconomicPublicationFrequencyChoices.ANNUAL if year_only else frequency
        )
        unit_label: str = "%" if mode != IndicatorDisplayModeChoices.RAW else ""
        for filtered_point in filtered_points:
            line_data.append(
                ChartDataPoint(
                    period=format_period(
                        period_date=filtered_point.period, frequency=period_frequency
                    ),
                    data_value=filtered_point.value,
                    indicator_name=child_indicator.series_label,
                    unit_label=unit_label,
                )
            )
    line_data.sort(
        key=lambda point: (point["period"], point["indicator_name"]),
        reverse=True,
    )
    return line_data


def _get_lookback_months_for_rel_contr_mode(mode: IndicatorDisplayModeChoices) -> int:
    """Return calendar months to look back for Rel / Contr modes."""
    if mode in {
        IndicatorDisplayModeChoices.REL_QOQ,
        IndicatorDisplayModeChoices.CONTR_QOQ,
    }:
        return 3
    return 12


def _list_rel_contr_points_for_child(
    *,
    child_indicator: EconomicIndicatorInformationModel,
    child_value_by_period: dict[date, float],
    parent_value_by_period: dict[date, float],
    lookback_months: int,
    period_window: ChartPeriodWindow,
    year_only: bool,
) -> list[ChartDataPoint]:
    """Return Rel / Contr chart points for one child series."""
    frequency: EconomicPublicationFrequencyChoices = (
        EconomicPublicationFrequencyChoices(value=child_indicator.frequency)
    )
    period_frequency: EconomicPublicationFrequencyChoices = (
        EconomicPublicationFrequencyChoices.ANNUAL if year_only else frequency
    )
    transformed_points: list[TimeSeriesPoint] = []
    for period, child_value in sorted(child_value_by_period.items()):
        if year_only and period.month != 1:
            continue
        prior_period: date = period + relativedelta(months=-lookback_months)
        prior_child: float | None = child_value_by_period.get(prior_period)
        prior_parent: float | None = parent_value_by_period.get(prior_period)
        if prior_child is None or prior_parent is None or prior_parent == 0:
            continue
        contribution: float = ((child_value - prior_child) / prior_parent) * 100.0
        transformed_points.append(TimeSeriesPoint(period=period, value=contribution))
    return [
        ChartDataPoint(
            period=format_period(
                period_date=filtered_point.period, frequency=period_frequency
            ),
            data_value=filtered_point.value,
            indicator_name=child_indicator.series_label,
            unit_label="%",
        )
        for filtered_point in filter_time_series_by_period_window(
            time_series=transformed_points, period_window=period_window
        )
    ]


def _list_rel_contr_mode_line_data(
    *,
    child_indicators: list[EconomicIndicatorInformationModel],
    parent_indicator: EconomicIndicatorInformationModel,
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
    period_window: ChartPeriodWindow,
    mode: IndicatorDisplayModeChoices,
    year_only: bool,
) -> list[ChartDataPoint]:
    """Return Rel / Contr points: child change over prior parent level, in percent."""
    parent_points: list[TimeSeriesPoint] = time_series_by_indicator_id.get(
        parent_indicator.id, []
    )
    # Usage of dict: period date → parent level.
    parent_value_by_period: dict[date, float] = {
        point.period: point.value for point in parent_points
    }
    lookback_months: int = _get_lookback_months_for_rel_contr_mode(mode=mode)
    line_data: list[ChartDataPoint] = []
    for child_indicator in child_indicators:
        # Usage of dict: period date → child level.
        child_value_by_period: dict[date, float] = {
            point.period: point.value
            for point in time_series_by_indicator_id.get(child_indicator.id, [])
        }
        line_data.extend(
            _list_rel_contr_points_for_child(
                child_indicator=child_indicator,
                child_value_by_period=child_value_by_period,
                parent_value_by_period=parent_value_by_period,
                lookback_months=lookback_months,
                period_window=period_window,
                year_only=year_only,
            )
        )
    line_data.sort(
        key=lambda point: (point["period"], point["indicator_name"]),
        reverse=True,
    )
    return line_data


def get_breakdown_mode_axis_label(
    panel: CompositionPanelConfig,
    display_mode: str,
) -> str:
    """Return the Y-axis title for one breakdown mode."""
    if display_mode == SHARE_BREAKDOWN_MODE:
        return panel["share_axis_label"]
    if display_mode == IndicatorDisplayModeChoices.RAW.value:
        return "Level"
    return f"{display_mode} (%)"


def build_line_data_by_mode(
    *,
    panel: CompositionPanelConfig,
    parent_indicator: EconomicIndicatorInformationModel,
    line_child_indicators: list[EconomicIndicatorInformationModel],
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
    share_series_by_child_series_label: dict[str, list[CompositionSharePoint]],
    period_window: ChartPeriodWindow,
) -> dict[str, list[ChartDataPoint]]:
    """Build breakdown line payloads for every configured mode."""
    # Usage of dict: breakdown mode label → line points.
    line_data_by_mode: dict[str, list[ChartDataPoint]] = {
        SHARE_BREAKDOWN_MODE: _list_share_mode_line_data(
            share_series_by_child_series_label=share_series_by_child_series_label,
            period_window=period_window,
        )
    }
    rel_contr_modes: set[str] = {
        IndicatorDisplayModeChoices.REL_QOQ.value,
        IndicatorDisplayModeChoices.REL_YOY.value,
        IndicatorDisplayModeChoices.CONTR_QOQ.value,
        IndicatorDisplayModeChoices.CONTR_YOY.value,
    }
    for display_mode in panel["breakdown_modes"]:
        if display_mode == SHARE_BREAKDOWN_MODE:
            continue
        if display_mode in rel_contr_modes:
            line_data_by_mode[display_mode] = _list_rel_contr_mode_line_data(
                child_indicators=line_child_indicators,
                parent_indicator=parent_indicator,
                time_series_by_indicator_id=time_series_by_indicator_id,
                period_window=period_window,
                mode=IndicatorDisplayModeChoices(value=display_mode),
                year_only=panel["year_only"],
            )
            continue
        line_data_by_mode[display_mode] = _list_level_mode_line_data(
            child_indicators=line_child_indicators,
            time_series_by_indicator_id=time_series_by_indicator_id,
            period_window=period_window,
            mode=IndicatorDisplayModeChoices(value=display_mode),
            year_only=panel["year_only"],
        )
    return line_data_by_mode


def _list_sorted_pie_slices(
    child_shares: dict[str, float],
) -> list[CompositionPieSlice]:
    """Return pie slices largest-share first."""
    return [
        CompositionPieSlice(name=child_series_label, share=share)
        for child_series_label, share in sorted(
            child_shares.items(),
            key=lambda child_share: child_share[1],
            reverse=True,
        )
    ]


def _get_composition_pie_by_period(
    share_by_period_and_child: dict[str, dict[str, float]],
    periods: list[str],
    *,
    pie_series_labels: set[str],
) -> dict[str, list[CompositionPieSlice]]:
    """Return pie slices per period for pie-eligible series only."""
    # Usage of dict: period label → pie slices for that period.
    pie_by_period: dict[str, list[CompositionPieSlice]] = {}
    for period_label in periods:
        child_shares: dict[str, float] = {
            series_label: share
            for series_label, share in share_by_period_and_child[period_label].items()
            if series_label in pie_series_labels
        }
        pie_by_period[period_label] = _list_sorted_pie_slices(child_shares=child_shares)
    return pie_by_period


def _get_common_year_through_period(
    series_points: list[list[TimeSeriesPoint]],
    year: int,
) -> date | None:
    """Return the latest period every series shares in 'year'.

    Returns None when any series is missing that year.
    """
    max_periods: list[date] = []
    for points in series_points:
        year_periods: list[date] = [
            point.period for point in points if point.period.year == year
        ]
        if not year_periods:
            return None
        max_periods.append(max(year_periods))
    return min(max_periods)


def _sum_year_flow_through_period(
    points: list[TimeSeriesPoint],
    *,
    year: int,
    through_period: date,
    is_annualized: bool,
    child_unit: str,
    parent_unit: str,
) -> float | None:
    """Sum period-level flow for 'year' through 'through_period'.

    Values are scaled to the parent unit before summing.
    """
    period_level_points: list[TimeSeriesPoint] = convert_points_to_period_level(
        points=points, is_annualized=is_annualized
    )
    year_points: list[TimeSeriesPoint] = [
        point
        for point in period_level_points
        if point.period.year == year and point.period <= through_period
    ]
    if not year_points:
        return None
    total: float = sum(
        scale_composition_value_to_parent_unit(
            value=point.value, child_unit=child_unit, parent_unit=parent_unit
        )
        for point in year_points
    )
    return total


def _get_year_share_pie_slices(
    *,
    year: int,
    through_period: date,
    parent_indicator: EconomicIndicatorInformationModel,
    parent_points: list[TimeSeriesPoint],
    pie_child_indicators: list[EconomicIndicatorInformationModel],
    child_points_by_label: dict[str, list[TimeSeriesPoint]],
) -> list[CompositionPieSlice] | None:
    """Return Share pie slices for one year through a common period, if computable."""
    parent_total: float | None = _sum_year_flow_through_period(
        points=parent_points,
        year=year,
        through_period=through_period,
        is_annualized=parent_indicator.ticker in ANNUALIZED_ABS_LEVEL_TICKERS,
        child_unit=parent_indicator.base_unit,
        parent_unit=parent_indicator.base_unit,
    )
    if parent_total is None or parent_total == 0:
        return None
    child_shares: dict[str, float] = {}
    for child_indicator in pie_child_indicators:
        child_total: float | None = _sum_year_flow_through_period(
            points=child_points_by_label[child_indicator.series_label],
            year=year,
            through_period=through_period,
            is_annualized=child_indicator.ticker in ANNUALIZED_ABS_LEVEL_TICKERS,
            child_unit=child_indicator.base_unit,
            parent_unit=parent_indicator.base_unit,
        )
        if child_total is None:
            continue
        child_shares[child_indicator.series_label] = (
            child_total / parent_total
        ) * 100.0
    if not child_shares:
        return None
    return _list_sorted_pie_slices(child_shares=child_shares)


def _build_year_share_pie_by_period(
    *,
    parent_indicator: EconomicIndicatorInformationModel,
    pie_child_indicators: list[EconomicIndicatorInformationModel],
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
) -> dict[str, list[CompositionPieSlice]]:
    """Build year Share pies by summing flows through the common latest period."""
    parent_points: list[TimeSeriesPoint] = time_series_by_indicator_id.get(
        parent_indicator.id, []
    )
    child_points_by_label: dict[str, list[TimeSeriesPoint]] = {
        child_indicator.series_label: time_series_by_indicator_id.get(
            child_indicator.id, []
        )
        for child_indicator in pie_child_indicators
    }
    all_series_points: list[list[TimeSeriesPoint]] = [
        parent_points,
        *child_points_by_label.values(),
    ]
    years: list[int] = sorted(
        {point.period.year for points in all_series_points for point in points},
        reverse=True,
    )
    # Usage of dict: year label → pie slices.
    pie_by_period: dict[str, list[CompositionPieSlice]] = {}
    for year in years:
        through_period: date | None = _get_common_year_through_period(
            series_points=all_series_points, year=year
        )
        if through_period is None:
            continue
        year_slices: list[CompositionPieSlice] | None = _get_year_share_pie_slices(
            year=year,
            through_period=through_period,
            parent_indicator=parent_indicator,
            parent_points=parent_points,
            pie_child_indicators=pie_child_indicators,
            child_points_by_label=child_points_by_label,
        )
        if year_slices is not None:
            pie_by_period[str(year)] = year_slices
    return pie_by_period


def get_default_pie_granularity(panel: CompositionPanelConfig) -> str:
    """Return the default Share period granularity for this panel."""
    if "quarter" in panel["pie_granularities"]:
        return "quarter"
    # When quarter is not offered, the first configured granularity is the default.
    return panel["pie_granularities"][0]


class PiePayloadsByGranularity(NamedTuple):
    """Pie slices and period labels keyed by Share granularity."""

    pie_by_period_by_granularity: dict[str, dict[str, list[CompositionPieSlice]]]
    periods_by_granularity: dict[str, list[str]]


def build_pie_payloads_by_granularity(
    *,
    panel: CompositionPanelConfig,
    parent_indicator: EconomicIndicatorInformationModel,
    pie_child_indicators: list[EconomicIndicatorInformationModel],
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]],
    share_tables: CompositionShareTables,
    pie_series_labels: set[str],
) -> PiePayloadsByGranularity:
    """Return pie slices and period lists keyed by Share granularity."""
    quarter_periods: list[str] = list_composition_periods_newest_first(
        share_tables=share_tables
    )
    quarter_pie: dict[str, list[CompositionPieSlice]] = _get_composition_pie_by_period(
        share_by_period_and_child=share_tables.share_by_period_and_child,
        periods=quarter_periods,
        pie_series_labels=pie_series_labels,
    )
    # Usage of dict: pie granularity → period label → slices.
    pie_by_period_by_granularity: dict[str, dict[str, list[CompositionPieSlice]]] = {}
    # Usage of dict: pie granularity → newest-first period labels.
    periods_by_granularity: dict[str, list[str]] = {}
    if "quarter" in panel["pie_granularities"]:
        pie_by_period_by_granularity["quarter"] = quarter_pie
        periods_by_granularity["quarter"] = quarter_periods
    if "year" in panel["pie_granularities"]:
        if panel["year_only"]:
            pie_by_period_by_granularity["year"] = quarter_pie
            periods_by_granularity["year"] = quarter_periods
        else:
            year_pie: dict[str, list[CompositionPieSlice]] = (
                _build_year_share_pie_by_period(
                    parent_indicator=parent_indicator,
                    pie_child_indicators=pie_child_indicators,
                    time_series_by_indicator_id=time_series_by_indicator_id,
                )
            )
            pie_by_period_by_granularity["year"] = year_pie
            periods_by_granularity["year"] = list(year_pie.keys())
    return PiePayloadsByGranularity(
        pie_by_period_by_granularity=pie_by_period_by_granularity,
        periods_by_granularity=periods_by_granularity,
    )
