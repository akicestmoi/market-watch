"""Equity-index context for the economic-analysis context."""

from datetime import date
from typing import NamedTuple

from django.db.models import QuerySet

from core.models import LocationChoices
from market_overview.models.market_prices import MarketPriceModel


class EquityIndexSeriesConfig(NamedTuple):
    """One equity index to load for a country."""

    short_name: str
    display_name: str


# Price tickers used by the economic recap (not the sector-analysis SPX code).
EQUITY_INDEX_SERIES_BY_LOCATION: dict[str, list[EquityIndexSeriesConfig]] = {
    LocationChoices.US.value: [
        EquityIndexSeriesConfig(short_name="SP500", display_name="S&P 500"),
        EquityIndexSeriesConfig(short_name="DJIA", display_name="Dow Jones"),
        EquityIndexSeriesConfig(short_name="NASDAQ100", display_name="Nasdaq 100"),
    ],
    LocationChoices.FR.value: [
        EquityIndexSeriesConfig(short_name="CAC40", display_name="CAC 40"),
    ],
    LocationChoices.JP.value: [
        EquityIndexSeriesConfig(short_name="NIKKEI225", display_name="Nikkei 225"),
    ],
}


def _list_month_start_points(
    *, points: list[tuple[date, float]]
) -> list[tuple[date, float]]:
    """Keep the last print in each month, dated the first of that month."""
    # Usage of dict: keys are year and month; the value is the latest print that month.
    by_month: dict[tuple[int, int], tuple[date, float]] = {}
    for point_date, value in points:
        key: tuple[int, int] = (point_date.year, point_date.month)
        stored: tuple[date, float] | None = by_month.get(key)
        if stored is None:
            by_month[key] = (point_date, value)
            continue
        stored_date, _stored_value = stored
        if point_date >= stored_date:
            by_month[key] = (point_date, value)
    month_start_points: list[tuple[date, float]] = []
    for year, month in sorted(by_month):
        _point_date, level = by_month[(year, month)]
        month_start_points.append((date(year=year, month=month, day=1), level))
    return month_start_points


class EquityIndexHistory(NamedTuple):
    """Month-start equity closes and the index display name."""

    points: list[tuple[date, float]]
    name: str
    short_name: str


def _list_equity_index_month_start_points_for_short_name(
    *, short_name: str, display_name: str, period_end: date
) -> EquityIndexHistory:
    """Return month-start closes for one market-price ticker."""
    rows: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
        asset__short_name=short_name,
        date__lte=period_end,
        price__isnull=False,
    )
    points: list[tuple[date, float]] = [
        (row.date, row.price) for row in rows if row.price is not None
    ]
    return EquityIndexHistory(
        points=_list_month_start_points(points=points),
        name=display_name,
        short_name=short_name,
    )


def list_equity_index_histories(
    *, location: str, period_end: date
) -> list[EquityIndexHistory]:
    """Return each configured equity index for the country through 'period_end'."""
    series_configs: list[EquityIndexSeriesConfig] | None = (
        EQUITY_INDEX_SERIES_BY_LOCATION.get(location)
    )
    if series_configs is None:
        raise ValueError(f"No equity index is configured for location {location!r}.")
    return [
        _list_equity_index_month_start_points_for_short_name(
            short_name=series_config.short_name,
            display_name=series_config.display_name,
            period_end=period_end,
        )
        for series_config in series_configs
    ]
