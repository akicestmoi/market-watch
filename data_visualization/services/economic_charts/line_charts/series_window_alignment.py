"""Formatting, period windowing, and cross-region time-series alignment."""

from datetime import date
from typing import NamedTuple

from dateutil.relativedelta import relativedelta

from core.services.calculations.time_series import TimeSeriesPoint
from data_visualization.services.config import (
    CHART_PERIOD_WINDOW_YEARS,
    CROSS_REGION_TIME_SERIES_ALIGNMENT_FOR_LINE_CHART_COMPARISON,
    ChartPeriodWindow,
    CrossRegionTimeSeriesAlignment,
)
from data_visualization.services.economic_recap.table_content.display_values import (
    format_amount_unit_label,
)
from economic_overview.models.common import (
    IndicatorAmountMagnitudeChoices,
    IndicatorBaseCurrencyChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataLocationChoices,
    EconomicDataModel,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
    IndicatorPriceBasisChoices,
)


def _get_quarter_start(period: date) -> date:
    """Return the first day of the calendar quarter that contains 'period'."""
    quarter_month: int = ((period.month - 1) // 3) * 3 + 1
    return date(year=period.year, month=quarter_month, day=1)


def format_period(
    period_date: date, frequency: EconomicPublicationFrequencyChoices
) -> str:
    """Return the axis label for one period at the series publication frequency."""
    if frequency == EconomicPublicationFrequencyChoices.MONTHLY:
        return period_date.strftime(format="%Y-%m")
    if frequency == EconomicPublicationFrequencyChoices.QUARTERLY:
        quarter: int = (period_date.month - 1) // 3 + 1
        return f"{period_date.year}Q{quarter}"
    if frequency == EconomicPublicationFrequencyChoices.ANNUAL:
        return str(period_date.year)
    return period_date.isoformat()


def format_series_legend_label(
    indicator: EconomicIndicatorInformationModel,
    mode: IndicatorDisplayModeChoices,
    *,
    include_location: bool = False,
) -> str:
    """Return the series legend label.

    A short mode tag is appended when the mode is not Raw.

    Raw keeps the bare display name (index base-year paren when present). Percent
    and amount units stay off the name (Y-axis / tooltips carry them). Growth
    modes use the plain type. When 'include_location' is true, prefix with the
    country display label so multi-country series stay distinct.
    """
    if mode in {
        IndicatorDisplayModeChoices.RAW,
        IndicatorDisplayModeChoices.VS_GDP,
    }:
        base_label: str = indicator.get_display_name()
    else:
        base_label = indicator.series_label
    # Raw keeps the bare name; every other mode appends its choice value.
    labeled: str = (
        base_label
        if mode == IndicatorDisplayModeChoices.RAW
        else f"{base_label} ({mode.value})"
    )
    if not include_location:
        return labeled
    location_label: str = str(
        EconomicDataLocationChoices(value=indicator.location).label
    )
    return f"{location_label} — {labeled}"


def filter_time_series_by_period_window(
    time_series: list[TimeSeriesPoint],
    period_window: ChartPeriodWindow,
) -> list[TimeSeriesPoint]:
    """Drop points older than the window before the latest period, or keep all for Max."""
    if not time_series:
        return []
    history_years: int | None = CHART_PERIOD_WINDOW_YEARS[period_window]
    if history_years is None:
        return time_series
    max_period: date = max(point.period for point in time_series)
    # Approximate year cutoff: same month and day, that many years earlier.
    try:
        cutoff: date = max_period.replace(year=max_period.year - history_years)
    except ValueError:
        # 29 February becomes 28 February when the earlier year is not a leap year.
        cutoff = max_period.replace(
            month=2, day=28, year=max_period.year - history_years
        )
    return [point for point in time_series if point.period >= cutoff]


def format_value_axis_label(
    *,
    mode: IndicatorDisplayModeChoices,
    base_unit: IndicatorBaseUnitChoices | None = None,
    base_currency: IndicatorBaseCurrencyChoices | None = None,
    price_basis: IndicatorPriceBasisChoices | None = None,
    base_year: int | None = None,
) -> str:
    """Return the Y-axis title for one economic chart series.

    Prefer the unit wording alone ('%', 'in b€', '% of nominal GDP'). Index
    series use 'Index Level' with the base year when it is known. Levels with
    no amount or index unit keep 'Data Value'.
    """
    if mode in {
        IndicatorDisplayModeChoices.VS_GDP,
        IndicatorDisplayModeChoices.YTD_VS_GDP,
    }:
        if price_basis == IndicatorPriceBasisChoices.REAL:
            return "% of real GDP"
        return "% of nominal GDP"
    if (
        mode
        not in {
            IndicatorDisplayModeChoices.RAW,
            IndicatorDisplayModeChoices.YTD_RAW,
        }
        or base_unit == IndicatorBaseUnitChoices.PERCENT
    ):
        if (
            base_unit == IndicatorBaseUnitChoices.PERCENT
            and price_basis == IndicatorPriceBasisChoices.NOMINAL
        ):
            return "% of nominal GDP"
        if (
            base_unit == IndicatorBaseUnitChoices.PERCENT
            and price_basis == IndicatorPriceBasisChoices.REAL
        ):
            return "% of real GDP"
        return "%"
    if base_unit == IndicatorBaseUnitChoices.INDEX:
        if base_year is not None:
            return f"Index Level (base year: {base_year})"
        return "Index Level"
    if base_unit in {
        IndicatorBaseUnitChoices.K,
        IndicatorBaseUnitChoices.M,
        IndicatorBaseUnitChoices.B,
    }:
        unit_label: str = format_amount_unit_label(
            magnitude=IndicatorAmountMagnitudeChoices(value=base_unit),
            currency=base_currency,
        )
        return f"in {unit_label}"
    return "Data Value"


def get_value_axis_label(
    axis_labels: list[str],
) -> str:
    """Return the shared axis title when all series agree; otherwise 'Data Value'."""
    unique_labels: list[str] = list(dict.fromkeys(axis_labels))
    if len(unique_labels) == 1:
        # All series share one axis title; index 0 is that shared label.
        return unique_labels[0]
    return "Data Value"


def extract_unit_label_from_axis_label(axis_label: str) -> str:
    """Pull the compact unit fragment out of a Y-axis title for tooltips."""
    if not axis_label or axis_label == "Data Value":
        return ""
    if axis_label.startswith("Index Level"):
        return ""
    return axis_label


def parse_base_unit(base_unit: str) -> IndicatorBaseUnitChoices | None:
    """Return the stored unit as an enum, or None when the series has no unit."""
    if not base_unit:
        return None
    return IndicatorBaseUnitChoices(value=base_unit)


def parse_base_currency(base_currency: str) -> IndicatorBaseCurrencyChoices | None:
    """Return the stored currency as an enum, or None when the series has none."""
    if not base_currency:
        return None
    return IndicatorBaseCurrencyChoices(value=base_currency)


def get_time_series_by_indicator_id(
    indicators: list[EconomicIndicatorInformationModel],
) -> dict[int, list[TimeSeriesPoint]]:
    """Fetch raw absolute time series from the DB, keyed by indicator id.

    Keying by id (not name) avoids merging points when two indicators share a name.
    """
    # Usage of dict: keys are runtime indicator ids from the DB query.
    time_series_by_indicator_id: dict[int, list[TimeSeriesPoint]] = {
        indicator.id: [] for indicator in indicators
    }
    if not indicators:
        return time_series_by_indicator_id

    for economic_data_value in (
        EconomicDataModel.objects.filter(
            indicator_id__in=time_series_by_indicator_id.keys(),
            period__isnull=False,
            data_value__isnull=False,
        )
        .select_related("indicator")
        .order_by("period")
    ):
        period: date | None = economic_data_value.period
        data_value: float | None = economic_data_value.data_value
        if period is None or data_value is None:
            continue
        time_series_by_indicator_id[economic_data_value.indicator.pk].append(
            TimeSeriesPoint(
                period=period,
                value=float(data_value),
            )
        )
    return time_series_by_indicator_id


def _aggregate_monthly_points_to_quarterly_mean(
    points: list[TimeSeriesPoint],
) -> list[TimeSeriesPoint]:
    """Average monthly values into one point per calendar quarter (quarter start).

    Partial quarters keep the mean of the months that are already available.
    """
    if not points:
        return []
    # Usage of dict: quarter-start → monthly values inside that quarter.
    values_by_quarter: dict[date, list[float]] = {}
    for point in points:
        quarter_start: date = _get_quarter_start(period=point.period)
        values_by_quarter.setdefault(quarter_start, []).append(point.value)
    return [
        TimeSeriesPoint(
            period=quarter_start,
            value=sum(quarter_values) / len(quarter_values),
        )
        for quarter_start, quarter_values in sorted(values_by_quarter.items())
    ]


def _interpolate_points_to_monthly(
    points: list[TimeSeriesPoint],
) -> list[TimeSeriesPoint]:
    """Linearly fill month-start points between sparse observation dates."""
    if not points:
        return []
    ordered_points: list[TimeSeriesPoint] = sorted(
        points, key=lambda point: point.period
    )
    if len(ordered_points) == 1:
        # A single observation is repeated at its month start; no span to interpolate.
        only_point: TimeSeriesPoint = ordered_points[0]
        return [
            TimeSeriesPoint(
                period=date(
                    year=only_point.period.year, month=only_point.period.month, day=1
                ),
                value=only_point.value,
            )
        ]
    # Usage of dict: month-start → observed or interpolated value.
    value_by_month: dict[date, float] = {}
    for left_index in range(len(ordered_points) - 1):
        left_point: TimeSeriesPoint = ordered_points[left_index]
        right_point: TimeSeriesPoint = ordered_points[left_index + 1]
        left_month: date = date(
            year=left_point.period.year, month=left_point.period.month, day=1
        )
        right_month: date = date(
            year=right_point.period.year, month=right_point.period.month, day=1
        )
        value_by_month[left_month] = left_point.value
        months_between: int = (right_month.year - left_month.year) * 12 + (
            right_month.month - left_month.month
        )
        if months_between <= 0:
            continue
        for step in range(1, months_between):
            month_period: date = left_month + relativedelta(months=step)
            weight: float = step / months_between
            value_by_month[month_period] = (
                left_point.value + (right_point.value - left_point.value) * weight
            )
        value_by_month[right_month] = right_point.value
    return [
        TimeSeriesPoint(period=month_period, value=month_value)
        for month_period, month_value in sorted(value_by_month.items())
    ]


class AlignedCrossRegionSeries(NamedTuple):
    """Cross-Region points after frequency alignment, and the frequency they use."""

    points: list[TimeSeriesPoint]
    frequency: EconomicPublicationFrequencyChoices


def align_cross_region_time_series(
    points: list[TimeSeriesPoint],
    *,
    source_frequency: EconomicPublicationFrequencyChoices,
    series_label: str,
) -> AlignedCrossRegionSeries:
    """Align points to a shared cadence for Cross-Region line-chart comparison."""
    alignment: CrossRegionTimeSeriesAlignment | None = (
        CROSS_REGION_TIME_SERIES_ALIGNMENT_FOR_LINE_CHART_COMPARISON.get(series_label)
    )
    if alignment is None:
        return AlignedCrossRegionSeries(points=points, frequency=source_frequency)
    match alignment:
        case CrossRegionTimeSeriesAlignment.MEAN:
            if source_frequency != EconomicPublicationFrequencyChoices.MONTHLY:
                return AlignedCrossRegionSeries(
                    points=points, frequency=source_frequency
                )
            return AlignedCrossRegionSeries(
                points=_aggregate_monthly_points_to_quarterly_mean(points=points),
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            )
        case CrossRegionTimeSeriesAlignment.LINEAR_INTERPOLATION:
            if source_frequency == EconomicPublicationFrequencyChoices.MONTHLY:
                return AlignedCrossRegionSeries(
                    points=points, frequency=source_frequency
                )
            return AlignedCrossRegionSeries(
                points=_interpolate_points_to_monthly(points=points),
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
            )
