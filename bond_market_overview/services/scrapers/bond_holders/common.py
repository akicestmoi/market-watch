"""Shared scraped-row shape and quarter-end helpers for bond-holder scrapers."""

from datetime import date
from decimal import Decimal
from typing import TypedDict

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderTypeChoices,
)
from core.services.calendar import get_month_end_date
from market_overview.models.common import LocationChoices

_QUARTER_START_MONTHS: set[int] = {1, 4, 7, 10}
_QUARTER_END_MONTHS: set[int] = {3, 6, 9, 12}


class ScrapedBondHolder(TypedDict):
    """One holder amount scraped from an official US, French, or Japanese source."""

    location: LocationChoices
    reference_date: date
    holder_type: BondHolderTypeChoices
    instrument_type: BondHolderInstrumentTypeChoices
    amount: Decimal


def get_quarter_end_date(*, period_date: date) -> date:
    """Return the quarter-end date for a quarter start or an already quarter-end date."""
    month_end: date = get_month_end_date(
        year=period_date.year,
        month=period_date.month,
    )
    if period_date == month_end and period_date.month in _QUARTER_END_MONTHS:
        return period_date
    if period_date.day == 1 and period_date.month in _QUARTER_START_MONTHS:
        end_month: int = period_date.month + 2
        return get_month_end_date(year=period_date.year, month=end_month)
    raise ValueError(
        f"Bond holder period {period_date.isoformat()} is not a quarter start or end."
    )


def does_reference_date_fall_in_window(
    *,
    reference_date: date,
    start_date: date,
    end_date: date,
) -> bool:
    """Return whether a quarter-end date sits inside the inclusive ingest window."""
    return start_date <= reference_date <= end_date
