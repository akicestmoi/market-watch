"""Annual GDP growth computation for economic recap cells."""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from typing import NamedTuple, TypedDict

from economic_overview.models.economic_indicators import EconomicDataModel


class GdpLevelPoint(NamedTuple):
    """One Real GDP or annual-growth level used by annual GDP growth math."""

    period: date
    data_value: float


class EconomicRecapTimeSeriesValue(TypedDict):
    """One printed level for client-side Raw/QoQ/QoQy/YoY transforms."""

    period: str  # Display period label
    period_date: str  # ISO date string for the UI
    value: float


class AnnualGdpGrowthTriplet(NamedTuple):
    """Current trailing-4Q estimate, sourced realized annual growth, and change."""

    current: float | None
    previous: float | None
    change: float | None
    period: str | None
    time_series: list[EconomicRecapTimeSeriesValue]


def _aggregate_quarter_window_level(
    quarter_levels: list[float], *, is_annualized: bool
) -> float:
    """Combine four quarter printed levels into one annual-comparable level."""
    if is_annualized:
        return sum(quarter_levels) / len(quarter_levels)
    return sum(quarter_levels)


def _calculate_growth_percent(
    current_level: float, previous_level: float
) -> float | None:
    """Return percent growth from previous_level to current_level."""
    if previous_level == 0:
        return None
    return round((current_level / previous_level - 1.0) * 100.0, 10)


class _RealizedAnnualGdpGrowth(NamedTuple):
    """Closed-year annual GDP growth percent and the calendar year it covers."""

    growth_percent: float | None
    year: int | None


def _get_sourced_realized_annual_gdp_growth(
    realized_values_newest_first: Sequence[GdpLevelPoint],
    *,
    before_year: int,
) -> _RealizedAnnualGdpGrowth:
    """Return the latest closed-year annual GDP growth from a sourced series.

    Keeps the newest observation with 'period.year < before_year' so the
    Real GDP as-of year is never used as Previous.
    """
    for gdp_level_point in realized_values_newest_first:
        if gdp_level_point.period.year >= before_year:
            continue
        return _RealizedAnnualGdpGrowth(
            growth_percent=gdp_level_point.data_value,
            year=gdp_level_point.period.year,
        )
    return _RealizedAnnualGdpGrowth(growth_percent=None, year=None)


def _compute_calendar_year_growth_from_real_gdp(
    chronological_real_gdp: Sequence[GdpLevelPoint],
    *,
    is_annualized: bool,
    before_year: int,
) -> _RealizedAnnualGdpGrowth:
    """Derive closed-year growth from quarterly Real GDP when no annual series exists.

    Used for Japan (Cabinet Office), where the annual value rides the same
    quarterly estimates release as Real GDP.
    """
    # Usage of dict: calendar year → the quarterly printed levels in that year.
    levels_by_calendar_year: dict[int, list[float]] = defaultdict(list)
    for gdp_level_point in chronological_real_gdp:
        levels_by_calendar_year[gdp_level_point.period.year].append(
            gdp_level_point.data_value
        )

    complete_years: list[int] = sorted(
        year
        for year, year_levels in levels_by_calendar_year.items()
        if year < before_year and len(year_levels) >= 4
    )
    if len(complete_years) < 2:
        return _RealizedAnnualGdpGrowth(growth_percent=None, year=None)
    # Newest complete year before Period vs the year before it.
    realized_year: int = complete_years[-1]
    previous_year: int = complete_years[-2]
    if previous_year != realized_year - 1:
        return _RealizedAnnualGdpGrowth(growth_percent=None, year=None)
    # Annual growth uses the four calendar quarters of each complete year.
    current_year_level: float = _aggregate_quarter_window_level(
        quarter_levels=levels_by_calendar_year[realized_year][:4],
        is_annualized=is_annualized,
    )
    # Same four-quarter window for the prior year.
    previous_year_level: float = _aggregate_quarter_window_level(
        quarter_levels=levels_by_calendar_year[previous_year][:4],
        is_annualized=is_annualized,
    )
    return _RealizedAnnualGdpGrowth(
        growth_percent=_calculate_growth_percent(
            current_level=current_year_level, previous_level=previous_year_level
        ),
        year=realized_year,
    )


def _get_trailing_four_quarter_gdp_growth_estimate(
    chronological_real_gdp: Sequence[GdpLevelPoint],
    *,
    is_annualized: bool,
) -> float | None:
    """Return trailing-4Q-over-prior-4Q Real GDP growth when eight quarters exist."""
    if len(chronological_real_gdp) < 8:
        return None
    # Chronological series: the last four points are the trailing four quarters.
    recent_window: Sequence[GdpLevelPoint] = chronological_real_gdp[-4:]
    # The four quarters before that window are the prior four-quarter base.
    prior_window: Sequence[GdpLevelPoint] = chronological_real_gdp[-8:-4]
    recent_level: float = _aggregate_quarter_window_level(
        quarter_levels=[
            gdp_level_point.data_value for gdp_level_point in recent_window
        ],
        is_annualized=is_annualized,
    )
    prior_level: float = _aggregate_quarter_window_level(
        quarter_levels=[gdp_level_point.data_value for gdp_level_point in prior_window],
        is_annualized=is_annualized,
    )
    return _calculate_growth_percent(
        current_level=recent_level, previous_level=prior_level
    )


def _build_annual_gdp_growth_recap_time_series(
    *,
    realized: float | None,
    realized_year: int | None,
    estimate: float | None,
    period_label: str,
    period_date: str,
) -> list[EconomicRecapTimeSeriesValue]:
    """Append realized-year and current-year estimate points for the recap sparkline."""
    time_series: list[EconomicRecapTimeSeriesValue] = []
    if realized is not None and realized_year is not None:
        time_series.append(
            EconomicRecapTimeSeriesValue(
                period=str(realized_year),
                period_date=f"{realized_year:04d}-01-01",
                value=realized,
            )
        )
    if estimate is not None:
        time_series.append(
            EconomicRecapTimeSeriesValue(
                period=period_label,
                period_date=period_date,
                value=estimate,
            )
        )
    return time_series


def _get_realized_annual_gdp_growth_for_triplet(
    chronological_real_gdp: Sequence[GdpLevelPoint],
    realized_annual_values_newest_first: Sequence[GdpLevelPoint],
    *,
    is_annualized: bool,
    period_year: int,
) -> _RealizedAnnualGdpGrowth:
    """Return sourced realized annual growth, or closed-year fallback from Real GDP."""
    realized_annual_gdp_growth: _RealizedAnnualGdpGrowth = (
        _get_sourced_realized_annual_gdp_growth(
            realized_values_newest_first=realized_annual_values_newest_first,
            before_year=period_year,
        )
    )
    if realized_annual_gdp_growth.growth_percent is not None:
        return realized_annual_gdp_growth
    return _compute_calendar_year_growth_from_real_gdp(
        chronological_real_gdp=chronological_real_gdp,
        is_annualized=is_annualized,
        before_year=period_year,
    )


def _build_annual_gdp_growth_triplet_from_chronological(
    chronological: Sequence[GdpLevelPoint],
    realized_annual_values_newest_first: Sequence[GdpLevelPoint],
    *,
    is_annualized: bool,
) -> AnnualGdpGrowthTriplet:
    """Build one annual GDP growth triplet from chronological Real GDP values."""
    # Period label is the calendar year of the newest published Real GDP quarter.
    latest_quarter: GdpLevelPoint = chronological[-1]
    period_year: int = latest_quarter.period.year
    period_label: str = str(period_year)
    period_date: str = f"{period_year:04d}-01-01"
    estimate: float | None = _get_trailing_four_quarter_gdp_growth_estimate(
        chronological_real_gdp=chronological, is_annualized=is_annualized
    )
    realized_annual_gdp_growth: _RealizedAnnualGdpGrowth = (
        _get_realized_annual_gdp_growth_for_triplet(
            chronological_real_gdp=chronological,
            realized_annual_values_newest_first=realized_annual_values_newest_first,
            is_annualized=is_annualized,
            period_year=period_year,
        )
    )
    realized: float | None = realized_annual_gdp_growth.growth_percent
    realized_year: int | None = realized_annual_gdp_growth.year
    change: float | None = (
        estimate - realized if estimate is not None and realized is not None else None
    )
    time_series: list[EconomicRecapTimeSeriesValue] = (
        _build_annual_gdp_growth_recap_time_series(
            realized=realized,
            realized_year=realized_year,
            estimate=estimate,
            period_label=period_label,
            period_date=period_date,
        )
    )
    return AnnualGdpGrowthTriplet(
        current=estimate,
        previous=realized,
        change=change,
        period=period_label,
        time_series=time_series,
    )


def list_gdp_level_points_newest_first(
    economic_data_values_newest_first: Sequence[EconomicDataModel],
) -> list[GdpLevelPoint]:
    """Keep dated GDP levels from newest-first economic data values."""
    gdp_level_points: list[GdpLevelPoint] = []
    for economic_data_value in economic_data_values_newest_first:
        if economic_data_value.period is None or economic_data_value.data_value is None:
            continue
        gdp_level_points.append(
            GdpLevelPoint(
                period=economic_data_value.period,
                data_value=float(economic_data_value.data_value),
            )
        )
    return gdp_level_points


def compute_annual_gdp_growth_triplet(
    real_gdp_values_newest_first: Sequence[GdpLevelPoint],
    realized_annual_values_newest_first: Sequence[GdpLevelPoint],
    *,
    is_annualized: bool,
) -> AnnualGdpGrowthTriplet:
    """Build Current (trailing-4Q estimate) and Previous (sourced realized year).

    Period is the calendar year of the latest Real GDP quarter (e.g. 26Q3 → 2026).
    Period-level values (FR / Eurostat) sum four quarters; SAAR / annualized prints
    (US / JP) averages the four quarterly values. Previous prefers a hidden
    national annual growth series; when that series is empty, falls back to
    closed-calendar-year growth from Real GDP (Japan Cabinet Office path).
    """
    empty: AnnualGdpGrowthTriplet = AnnualGdpGrowthTriplet(
        current=None, previous=None, change=None, period=None, time_series=[]
    )
    if not real_gdp_values_newest_first:
        return empty
    chronological: list[GdpLevelPoint] = list(reversed(real_gdp_values_newest_first))
    return _build_annual_gdp_growth_triplet_from_chronological(
        chronological=chronological,
        realized_annual_values_newest_first=realized_annual_values_newest_first,
        is_annualized=is_annualized,
    )
