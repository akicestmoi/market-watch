"""Fetch and ingest public holidays used for price completeness checks."""

import logging
from datetime import date, datetime, timedelta
from typing import TypedDict

import requests
from django.db.models import QuerySet
from pydantic import TypeAdapter, ValidationError

from core.models import LocationChoices
from core.services.cache import bump_all_versioned_redis_caches
from market_overview.models.holidays import HolidayModel
from market_overview.services.config import HOLIDAY_API_URL

logger: logging.Logger = logging.getLogger(name=__name__)


class _HolidayApiItem(TypedDict):
    """One public holiday from the Nager.Date API (fields we consume)."""

    date: str
    localName: str
    countryCode: str


_HOLIDAY_API_ITEMS_ADAPTER: TypeAdapter[list[_HolidayApiItem]] = TypeAdapter[
    list[_HolidayApiItem]
](type=list[_HolidayApiItem])


def _call_holiday_api(year: int, location: LocationChoices) -> list[_HolidayApiItem]:
    """Call the holiday API for a given year and location."""
    url: str = f"{HOLIDAY_API_URL}{year}/{location.value}"
    response: requests.Response = requests.get(url=url)
    response.raise_for_status()
    try:
        return _HOLIDAY_API_ITEMS_ADAPTER.validate_python(response.json())
    except ValidationError:
        return []


def _ingest_holidays(
    year: int,
    location: LocationChoices,
    filter_start_date: date | None,
    filter_end_date: date | None,
) -> None:
    """Ingest holidays for a given country code."""
    data: list[_HolidayApiItem] = _call_holiday_api(year=year, location=location)
    for holiday in data:
        holiday_date: date = datetime.strptime(holiday["date"], "%Y-%m-%d").date()
        if filter_start_date and holiday_date < filter_start_date:
            continue
        if filter_end_date and holiday_date > filter_end_date:
            continue
        HolidayModel.objects.update_or_create(
            date=holiday_date,
            name=holiday["localName"],
            location=holiday["countryCode"],
        )


def ingest_one_year_holidays(
    holiday_start_date: date, location: LocationChoices
) -> None:
    """Ingest one year of holidays for a given country code."""
    holiday_end_date: date = holiday_start_date + timedelta(days=364)
    holiday_years: set[int] = {holiday_start_date.year, holiday_end_date.year}

    for year in holiday_years:
        logger.info(msg=f"Ingesting holidays for {location} in {year}")
        _ingest_holidays(
            year=year,
            location=location,
            filter_start_date=holiday_start_date,
            filter_end_date=holiday_end_date,
        )
    bump_all_versioned_redis_caches()


def get_holidays(
    location: LocationChoices | None = None,
    year: int | None = None,
    months: list[int] = [],
) -> QuerySet[HolidayModel, HolidayModel]:
    """Get holidays for a given year, location, and months."""
    queryset: QuerySet[HolidayModel] = HolidayModel.objects.all()
    if location:
        queryset = queryset.filter(location=location)
    if year:
        queryset = queryset.filter(date__year=year)
    if months:
        queryset = queryset.filter(date__month__in=months)
    return queryset


def is_holiday_at_location(target_date: date, location: LocationChoices) -> bool:
    """Return whether 'target_date' is a stored public holiday at 'location'."""
    return HolidayModel.objects.filter(date=target_date, location=location).exists()


def are_us_fr_jp_all_on_holiday(target_date: date) -> bool:
    """Return whether US, France, and Japan are all on holiday on 'target_date'."""
    return all(
        is_holiday_at_location(target_date=target_date, location=location)
        for location in LocationChoices.main_coverage()
    )


def delete_holidays_before_date(holiday_date: date) -> None:
    """Delete holidays before a given date."""
    HolidayModel.objects.filter(date__lt=holiday_date).delete()
