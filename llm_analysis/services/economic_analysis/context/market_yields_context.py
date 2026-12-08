"""Government yield-curve context for the economic-analysis context."""

import math
from datetime import date
from typing import NamedTuple

from django.db.models import QuerySet

from llm_analysis.services.economic_analysis.context.economic_indicator.coverage_period import (
    QuarterDateRange,
    get_quarter_date_range,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    StatisticResult,
    get_available_statistic,
    get_unavailable_statistic,
)
from market_overview.models.market_prices import (
    AssetTypeChoices,
    MarketPriceModel,
)

_MARKET_YIELD_REFERENCE: str = (
    "Simple average of stored government-bond yield-curve prints in the period. "
    "Interbank rates are excluded. This is a market rate, not interest expenditure "
    "over debt."
)


_YIELD_HISTORY_QUARTERS: int = 40


class _CalendarQuarter(NamedTuple):
    """One calendar year and its quarter number."""

    year: int
    quarter: int


def _previous_quarter(*, year: int, quarter: int) -> _CalendarQuarter:
    """Return the calendar quarter before 'quarter' of 'year'."""
    if quarter == 1:
        return _CalendarQuarter(year=year - 1, quarter=4)
    return _CalendarQuarter(year=year, quarter=quarter - 1)


def _list_government_yield_prices(
    *, location: str, start: date, end: date
) -> list[float]:
    """Return government-bond yield prints for one location inside a date window."""
    prices: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
        asset__location=location,
        asset__asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
        date__gte=start,
        date__lte=end,
        price__isnull=False,
    )
    return [
        price
        for price in prices.values_list("price", flat=True)
        if price is not None and not math.isnan(price)
    ]


def list_government_yield_quarter_levels(
    *, location: str, end_year: int, end_quarter: int
) -> list[tuple[date, float]]:
    """Return quarterly average government yields, oldest first, through the period."""
    quarters: list[_CalendarQuarter] = []
    cursor: _CalendarQuarter = _CalendarQuarter(year=end_year, quarter=end_quarter)
    for _ in range(_YIELD_HISTORY_QUARTERS):
        quarters.append(cursor)
        cursor = _previous_quarter(year=cursor.year, quarter=cursor.quarter)
    levels: list[tuple[date, float]] = []
    for calendar_quarter in reversed(quarters):
        quarter_dates: QuarterDateRange = get_quarter_date_range(
            year=calendar_quarter.year, quarter=calendar_quarter.quarter
        )
        prices: list[float] = _list_government_yield_prices(
            location=location, start=quarter_dates.start, end=quarter_dates.end
        )
        if prices:
            levels.append((quarter_dates.start, sum(prices) / len(prices)))
    return levels


class _YearMonth(NamedTuple):
    """A calendar year and month used to group yield prints."""

    year: int
    month: int


def list_government_yield_month_start_levels(
    *, location: str, period_end: date
) -> list[tuple[date, float]]:
    """Return monthly average government yields, oldest first, through the period."""
    prices: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
        asset__location=location,
        asset__asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
        date__lte=period_end,
        price__isnull=False,
    ).order_by("date")
    # Usage of dict: keys are the months that have stored prints.
    prices_by_month: dict[_YearMonth, list[float]] = {}
    for row in prices:
        if row.price is None or math.isnan(row.price):
            continue
        month_key: _YearMonth = _YearMonth(year=row.date.year, month=row.date.month)
        existing_month_prices: list[float] | None = prices_by_month.get(month_key)
        if existing_month_prices is None:
            prices_by_month[month_key] = [row.price]
            continue
        existing_month_prices.append(row.price)
    month_start_levels: list[tuple[date, float]] = []
    for month_key in sorted(prices_by_month):
        averaged_month_prices: list[float] = prices_by_month[month_key]
        month_start_levels.append(
            (
                date(year=month_key.year, month=month_key.month, day=1),
                sum(averaged_month_prices) / len(averaged_month_prices),
            )
        )
    return month_start_levels


def _get_quarter_yield_statistic(
    *,
    location: str,
    year: int,
    quarter: int,
    cutoff: str,
) -> StatisticResult:
    """Return one quarter's average yield-curve rate, or why it is missing."""
    quarter_dates: QuarterDateRange = get_quarter_date_range(year=year, quarter=quarter)
    prices: list[float] = _list_government_yield_prices(
        location=location, start=quarter_dates.start, end=quarter_dates.end
    )
    horizon: str = f"{year} Q{quarter}"
    if not prices:
        return get_unavailable_statistic(
            tool="market_yield",
            reason=(
                f"No stored government-bond yields for {location} "
                f"between {quarter_dates.start.isoformat()} and "
                f"{quarter_dates.end.isoformat()}."
            ),
            transform="average yield-curve rate",
            horizon=horizon,
            unit="percent",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool="market_yield",
        value=sum(prices) / len(prices),
        transform="average yield-curve rate",
        horizon=horizon,
        reference_period=_MARKET_YIELD_REFERENCE,
        sample_size=len(prices),
        unit="percent",
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )


def list_market_yield_statistics(
    *,
    location: str,
    year: int,
    quarter: int | None,
    cutoff: str,
) -> list[StatisticResult]:
    """Return the period's yield-curve averages.

    A quarterly context gets that quarter only. An annual context gets Q1–Q4 of the
    reporting year.
    """
    if quarter is not None:
        return [
            _get_quarter_yield_statistic(
                location=location, year=year, quarter=quarter, cutoff=cutoff
            )
        ]
    return [
        _get_quarter_yield_statistic(
            location=location, year=year, quarter=quarter_number, cutoff=cutoff
        )
        for quarter_number in (1, 2, 3, 4)
    ]
