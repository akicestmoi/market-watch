"""Shared helpers for data_visualization page views."""

from datetime import date, datetime
from typing import NamedTuple, TypedDict

from django.http import HttpRequest

from core.services.calendar import (
    get_market_watch_as_of_date,
    get_previous_business_day,
)


class RecapReferenceDates(NamedTuple):
    """Reference and previous dates parsed from a recap page query string."""

    reference_date: date
    previous_date: date
    default_reference_date: date
    default_previous_date: date


def parse_recap_reference_and_previous_dates(
    request: HttpRequest,
) -> RecapReferenceDates:
    """Parse reference and previous dates from GET params with market-watch defaults."""
    default_reference_date: date = get_market_watch_as_of_date()
    reference_date_raw: str = request.GET.get(
        "reference_date",
        default_reference_date.isoformat(),
    )
    reference_date: date = datetime.fromisoformat(reference_date_raw).date()

    default_previous_date: date = get_previous_business_day(
        as_of=default_reference_date
    )
    previous_date_raw: str = request.GET.get(
        "previous_date",
        default_previous_date.isoformat(),
    )
    previous_date: date = datetime.fromisoformat(previous_date_raw).date()
    return RecapReferenceDates(
        reference_date=reference_date,
        previous_date=previous_date,
        default_reference_date=default_reference_date,
        default_previous_date=default_previous_date,
    )


class RecapDatesBaseContext(TypedDict):
    """Shared ISO date strings for recap pages with reference/previous controls."""

    reference_date: str
    previous_date: str
    default_reference_date: str
    default_previous_date: str


def get_recap_dates_base_context(dates: RecapReferenceDates) -> RecapDatesBaseContext:
    """
    Return ISO date strings shared by recap pages that use reference/previous
    dates.
    """
    return RecapDatesBaseContext(
        reference_date=dates.reference_date.isoformat(),
        previous_date=dates.previous_date.isoformat(),
        default_reference_date=dates.default_reference_date.isoformat(),
        default_previous_date=dates.default_previous_date.isoformat(),
    )
