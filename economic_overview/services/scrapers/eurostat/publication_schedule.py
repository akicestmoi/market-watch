"""Eurostat publication release calendar scraping."""

import json
import logging
from datetime import datetime, timedelta
from typing import TypedDict

import pandas as pd
import requests
from cachetools.func import ttl_cache
from django.utils import timezone
from pydantic import TypeAdapter, ValidationError

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from economic_overview.services.config.eurostat import (
    EUROSTAT_CALENDAR_TITLE_BY_TECHNICAL_NAME,
    EUROSTAT_PUBLICATION_LOOKAHEAD_DAYS,
    EUROSTAT_PUBLICATION_SCHEDULE_URL,
)
from economic_overview.services.scrapers.common import filter_upcoming_publication_dates

logger: logging.Logger = logging.getLogger(name=__name__)


class _EurostatCalendarEvent(TypedDict, total=False):
    """One FullCalendar event from Eurostat eventsJson (fields we read)."""

    title: str
    start: str


class _EurostatPublicationScheduleRow(TypedDict):
    """One normalized Eurostat publication schedule entry before DataFrame load."""

    name: str
    publication_date: str | None


_EUROSTAT_CALENDAR_EVENTS_ADAPTER: TypeAdapter[list[_EurostatCalendarEvent]] = (
    TypeAdapter[list[_EurostatCalendarEvent]](type=list[_EurostatCalendarEvent])
)


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _get_eurostat_publication_schedule() -> pd.DataFrame:
    """Get Eurostat publication schedule.

    Source: https://ec.europa.eu/eurostat/news/release-calendar/
    JSON feed: https://ec.europa.eu/eurostat/o/calendars/eventsJson
    Event 'start' values are UTC ('…Z'); the UI labels Europe/Luxembourg.
    """
    default_df: pd.DataFrame = pd.DataFrame(columns=["name", "publication_date"])
    range_start: datetime = timezone.now()
    range_end: datetime = range_start + timedelta(
        days=EUROSTAT_PUBLICATION_LOOKAHEAD_DAYS
    )
    response: requests.Response = requests.get(
        url=EUROSTAT_PUBLICATION_SCHEDULE_URL,
        params={
            "start": range_start.strftime(format="%Y-%m-%dT%H:%M:%SZ"),
            "end": range_end.strftime(format="%Y-%m-%dT%H:%M:%SZ"),
        },
        timeout=60,
    )
    if response.status_code >= 400:
        logger.warning(
            msg=f"Error scraping Eurostat publication schedule: {response.text}"
        )
        return default_df

    try:
        raw_payload: dict[str, object] | list[object] = json.loads(s=response.content)
        events: list[_EurostatCalendarEvent] = (
            _EUROSTAT_CALENDAR_EVENTS_ADAPTER.validate_python(raw_payload)
        )
    except (
        TypeError,
        json.JSONDecodeError,
        ValidationError,
    ):
        logger.warning(msg="Invalid Eurostat publication schedule JSON")
        return default_df

    records: list[_EurostatPublicationScheduleRow] = []
    for event in events:
        records.append(
            _EurostatPublicationScheduleRow(
                name=event.get("title", ""),
                publication_date=event.get("start"),
            )
        )

    df: pd.DataFrame = pd.DataFrame(data=records)
    if df.empty:
        return default_df
    df["publication_date"] = pd.to_datetime(arg=df["publication_date"], utc=True)
    df = df.sort_values(by="publication_date").reset_index(drop=True)
    return df


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_publication_dates_from_eurostat(name: str) -> list[datetime]:
    """Get upcoming publication dates from Eurostat."""
    calendar_title: str | None = EUROSTAT_CALENDAR_TITLE_BY_TECHNICAL_NAME.get(
        name, name
    )
    publication_schedule: pd.DataFrame = _get_eurostat_publication_schedule()
    publication_date_series: pd.Series = publication_schedule[
        publication_schedule["name"] == calendar_title
    ]["publication_date"]
    publication_datetimes: list[datetime] = [
        pd_timestamp.to_pydatetime()
        for pd_timestamp in publication_date_series.tolist()
    ]
    return filter_upcoming_publication_dates(
        publication_datetimes=publication_datetimes
    )
