"""Policy-rate context for the economic-analysis context."""

from datetime import date
from typing import NamedTuple

from django.db.models import QuerySet

from central_banks_overview.models import CentralBankChoices, CentralBankDataModel
from core.models import LocationChoices


class PolicyRateSeries(NamedTuple):
    """Stored central-bank series used as the policy rate."""

    central_bank: CentralBankChoices
    short_name: str


_POLICY_RATE_BY_LOCATION: dict[LocationChoices, PolicyRateSeries] = {
    LocationChoices.US: PolicyRateSeries(
        central_bank=CentralBankChoices.FRB,
        short_name="FRB_FEDFUNDS",
    ),
    LocationChoices.FR: PolicyRateSeries(
        central_bank=CentralBankChoices.ECB,
        short_name="ECB_Deposit",
    ),
    LocationChoices.JP: PolicyRateSeries(
        central_bank=CentralBankChoices.BOJ,
        short_name="BOJ_MUTAN",
    ),
}


def get_policy_rate_series(*, location: str) -> PolicyRateSeries:
    """Return the policy-rate series for a recap country."""
    try:
        location_choice: LocationChoices = LocationChoices(location)
    except ValueError as error:
        raise ValueError(
            f"Unknown location {location!r} for the policy rate."
        ) from error
    series: PolicyRateSeries | None = _POLICY_RATE_BY_LOCATION.get(location_choice)
    if series is None:
        raise ValueError(
            f"No policy-rate series is configured for location {location!r}."
        )
    return series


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


def _forward_fill_month_starts(
    *, month_starts: list[tuple[date, float]], through: date
) -> list[tuple[date, float]]:
    """Carry each rate forward through every month-start until 'through'."""
    if not month_starts:
        return []
    # Usage of dict: keys are year and month; the value is that month's rate.
    by_month: dict[tuple[int, int], float] = {
        (point_date.year, point_date.month): value for point_date, value in month_starts
    }
    # The series is oldest-first, so index 0 is the first stored month.
    first_month: date = month_starts[0][0]
    filled: list[tuple[date, float]] = []
    year: int = first_month.year
    month: int = first_month.month
    carried_rate: float | None = None
    while date(year=year, month=month, day=1) <= through:
        month_rate: float | None = by_month.get((year, month))
        if month_rate is not None:
            carried_rate = month_rate
        if carried_rate is not None:
            filled.append((date(year=year, month=month, day=1), carried_rate))
        if month == 12:
            year += 1
            month = 1
        else:
            month += 1
    return filled


def list_policy_rate_month_start_points(
    *, location: str, period_end: date
) -> list[tuple[date, float]]:
    """Return month-start policy rates, carried forward through the period end."""
    series: PolicyRateSeries = get_policy_rate_series(location=location)
    rows: QuerySet[CentralBankDataModel] = CentralBankDataModel.objects.filter(
        central_bank=series.central_bank,
        short_name=series.short_name,
        date__lte=period_end,
        value__isnull=False,
    )
    points: list[tuple[date, float]] = [
        (row.date, row.value) for row in rows if row.value is not None
    ]
    return _forward_fill_month_starts(
        month_starts=_list_month_start_points(points=points),
        through=period_end,
    )
