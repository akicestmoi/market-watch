"""Coverage period helpers for economic recaps."""

from datetime import date
from typing import NamedTuple

from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from llm_analysis.models import EconomicRecapHorizonChoices

_QUARTER_START_MONTHS: frozenset[int] = frozenset({1, 4, 7, 10})


_QUARTER_START_MONTH_BY_QUARTER: dict[int, int] = {1: 1, 2: 4, 3: 7, 4: 10}


_QUARTER_END_MONTH_BY_QUARTER: dict[int, int] = {1: 3, 2: 6, 3: 9, 4: 12}


class _YearAndQuarter(NamedTuple):
    """A calendar year and quarter number."""

    year: int
    quarter: int


class EconomicRecapPeriod(NamedTuple):
    """One quarterly or annual recap window."""

    horizon: EconomicRecapHorizonChoices
    year: int
    quarter: int | None


def is_quarter_start_day(*, as_of: date) -> bool:
    """Return whether 'as_of' is 1 January, 1 April, 1 July, or 1 October."""
    return as_of.day == 1 and as_of.month in _QUARTER_START_MONTHS


def get_calendar_quarter(*, as_of: date) -> int:
    """Return the calendar quarter (1–4) that contains 'as_of'."""
    return (as_of.month - 1) // 3 + 1


def _get_quarter_before(
    *, year: int, quarter: int, quarters_back: int
) -> _YearAndQuarter:
    """Return the year and quarter that many quarters before the given one."""
    quarter_index: int = year * 4 + (quarter - 1) - quarters_back
    return _YearAndQuarter(year=quarter_index // 4, quarter=quarter_index % 4 + 1)


def get_quarterly_economic_recap_period(*, as_of: date) -> EconomicRecapPeriod | None:
    """Return the quarter-minus-two target when 'as_of' starts a quarter."""
    if not is_quarter_start_day(as_of=as_of):
        return None
    target: _YearAndQuarter = _get_quarter_before(
        year=as_of.year,
        quarter=get_calendar_quarter(as_of=as_of),
        quarters_back=2,
    )
    return EconomicRecapPeriod(
        horizon=EconomicRecapHorizonChoices.QUARTERLY,
        year=target.year,
        quarter=target.quarter,
    )


def get_annual_economic_recap_period(*, as_of: date) -> EconomicRecapPeriod | None:
    """Return Y−2 on 1 January and Y−1 on the other quarter-start days."""
    if not is_quarter_start_day(as_of=as_of):
        return None
    years_back: int = 2 if as_of.month == 1 else 1
    return EconomicRecapPeriod(
        horizon=EconomicRecapHorizonChoices.ANNUAL,
        year=as_of.year - years_back,
        quarter=None,
    )


def get_default_quarterly_recap_period(*, today: date) -> EconomicRecapPeriod:
    """Return the empty-modal quarterly default: the current quarter minus two."""
    target: _YearAndQuarter = _get_quarter_before(
        year=today.year,
        quarter=get_calendar_quarter(as_of=today),
        quarters_back=2,
    )
    return EconomicRecapPeriod(
        horizon=EconomicRecapHorizonChoices.QUARTERLY,
        year=target.year,
        quarter=target.quarter,
    )


def get_default_annual_recap_year(*, today: date) -> int:
    """Return the annual dropdown default: Y−2 before 1 April, otherwise Y−1."""
    if today.month < 4:
        return today.year - 2
    return today.year - 1


def get_observation_period_limit(
    *,
    frequency: str,
    year: int,
    quarter: int | None,
    period_end: date,
) -> date:
    """Return the latest period date an observation may use for this recap.

    Monthly and quarterly series stop at the reporting period end. On a quarterly
    context, annual series stop at the previous completed calendar year so a
    half-finished year is not treated as the latest annual print.
    """
    if (
        frequency == EconomicPublicationFrequencyChoices.ANNUAL.value
        and quarter is not None
    ):
        return date(year=year - 1, month=12, day=31)
    return period_end


class QuarterDateRange(NamedTuple):
    """Inclusive first and last calendar days of one quarter."""

    start: date
    end: date


def _get_quarter_end(*, year: int, quarter: int) -> date:
    """Return the last calendar day of a quarter."""
    end_month: int = _QUARTER_END_MONTH_BY_QUARTER[quarter]
    if end_month == 12:
        return date(year=year, month=12, day=31)
    next_month: date = date(year=year, month=end_month + 1, day=1)
    return date.fromordinal(next_month.toordinal() - 1)


def get_quarter_date_range(*, year: int, quarter: int) -> QuarterDateRange:
    """Return the inclusive first and last calendar days of a quarter."""
    return QuarterDateRange(
        start=date(year=year, month=_QUARTER_START_MONTH_BY_QUARTER[quarter], day=1),
        end=_get_quarter_end(year=year, quarter=quarter),
    )


def has_economic_recap_period_ended(
    *,
    horizon: EconomicRecapHorizonChoices,
    year: int,
    quarter: int | None,
    today: date,
) -> bool:
    """Return whether the reporting quarter or year has finished before 'today'."""
    if horizon == EconomicRecapHorizonChoices.ANNUAL:
        return date(year=year, month=12, day=31) < today
    if quarter is None:
        return False
    return _get_quarter_end(year=year, quarter=quarter) < today
