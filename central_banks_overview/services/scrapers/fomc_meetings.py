"""Scrape FOMC meeting dates from the Federal Reserve website."""

import re
from datetime import datetime

from bs4 import BeautifulSoup, NavigableString, Tag
from cachetools.func import ttl_cache

from central_banks_overview.services.config import (
    FOMC_ANNOUNCEMENT_HOUR,
    FOMC_ANNOUNCEMENT_MINUTE,
    FOMC_MEETING_URL,
    FOMC_SOURCE_TIMEZONE,
    MONTH_NUMBER_BY_ABBREVIATION,
)
from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from core.services.calendar import convert_local_wall_time_to_utc
from core.services.scraping import fetch_html


def _parse_fomc_meeting_block_datetime(
    year: int,
    month_el: Tag,
    date_el: Tag,
) -> datetime | None:
    """Parse one FOMC meeting block into an announcement datetime in UTC."""
    month_text: str = month_el.get_text(strip=True).lower()
    date_text: str = date_el.get_text(strip=True)

    # Skip meetings with parentheses (unscheduled, notation, cancelled)
    # Must be a date range (e.g. "30-31")
    if "(" in date_text or "-" not in date_text:
        return None

    date_text = date_text.replace("*", "").strip()
    try:
        # Index 1 is the end day of the FOMC date range (e.g. "30-31" → 31).
        end_day: int = int(date_text.split(sep="-", maxsplit=1)[1])
    except ValueError, IndexError:
        return None

    # Month lookup keys are three-letter abbreviations (e.g. 'Jan' from 'January').
    months: list[str] = [
        month_token.strip()[:3]
        for month_token in re.split(pattern=r"[/\s]+", string=month_text)
        if month_token.strip()
    ]
    if not months:
        return None

    # Index 0 is start month; index -1 is end (same for a single month).
    start_month: int | None = MONTH_NUMBER_BY_ABBREVIATION.get(months[0])
    end_month: int | None = MONTH_NUMBER_BY_ABBREVIATION.get(months[-1])
    if not start_month or not end_month:
        return None

    meeting_year: int = year if start_month <= end_month else year + 1

    try:
        return convert_local_wall_time_to_utc(
            year=meeting_year,
            month=end_month,
            day=end_day,
            hour=FOMC_ANNOUNCEMENT_HOUR,
            minute=FOMC_ANNOUNCEMENT_MINUTE,
            source_timezone=FOMC_SOURCE_TIMEZONE,
        )
    except ValueError:
        return None


def _extract_fomc_meeting_dates_from_panel(panel: Tag) -> list[datetime]:
    """Extract FOMC meeting datetimes from one calendar year panel."""
    heading_element: Tag | NavigableString | None = panel.find(name="h4")
    if not isinstance(heading_element, Tag):
        return []
    heading: Tag = heading_element

    year_match: re.Match[str] | None = re.search(
        pattern=r"(\d{4})", string=heading.get_text(strip=True)
    )
    if not year_match:
        return []
    year: int = int(year_match.group(1))

    meeting_dates: list[datetime] = []
    for meeting_block in panel.find_all(
        name="div", class_=re.compile(pattern=r"fomc-meeting")
    ):
        if not isinstance(meeting_block, Tag):
            continue
        month_el_element: Tag | NavigableString | None = meeting_block.find(
            name="div", class_=re.compile(pattern="fomc-meeting__month")
        )
        date_el_element: Tag | NavigableString | None = meeting_block.find(
            name="div", class_=re.compile(pattern="fomc-meeting__date")
        )
        if not isinstance(month_el_element, Tag) or not isinstance(
            date_el_element, Tag
        ):
            continue
        month_el: Tag = month_el_element
        date_el: Tag = date_el_element

        meeting_datetime: datetime | None = _parse_fomc_meeting_block_datetime(
            year=year, month_el=month_el, date_el=date_el
        )
        if meeting_datetime is not None:
            meeting_dates.append(meeting_datetime)

    return meeting_dates


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def extract_fomc_meeting_dates() -> list[datetime]:
    """Extract FOMC meeting dates from the Federal Reserve website.

    Returns:
        Sorted list of future FOMC meeting dates (UTC timezone).

    Source: https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
    """
    soup: BeautifulSoup | None = fetch_html(url=FOMC_MEETING_URL)
    if not soup:
        return []

    meeting_dates: list[datetime] = []
    for panel in soup.find_all(name="div", class_="panel panel-default"):
        if not isinstance(panel, Tag):
            continue
        meeting_dates.extend(_extract_fomc_meeting_dates_from_panel(panel=panel))

    return sorted(meeting_dates)
