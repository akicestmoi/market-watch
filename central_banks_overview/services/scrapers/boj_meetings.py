"""Scrape BoJ Monetary Policy Meeting (MPM) dates from the BoJ website."""

import re
from datetime import datetime
from typing import NamedTuple

from bs4 import BeautifulSoup, NavigableString, Tag
from cachetools.func import ttl_cache

from central_banks_overview.services.config import (
    BOJ_ANNOUNCEMENT_HOUR,
    BOJ_ANNOUNCEMENT_MINUTE,
    BOJ_MPM_URL,
    BOJ_SOURCE_TIMEZONE,
)
from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from core.services.calendar import convert_local_wall_time_to_utc
from core.services.scraping import fetch_html


class _MonthDay(NamedTuple):
    """Calendar month and day of month."""

    month: int
    day: int


_BOJ_MONTH_PATTERN: re.Pattern[str] = re.compile(pattern=r"(\d{1,2})月")
_BOJ_DAY_PATTERN: re.Pattern[str] = re.compile(pattern=r"(\d{1,2})日")


def _normalize_boj_meeting_cell_text(cell_text: str) -> str:
    """Strip markup and normalize whitespace in a BoJ schedule cell."""
    text: str = re.sub(pattern=r"\[.*?\]", repl="", string=cell_text)
    text = re.sub(pattern=r"\([^)]*\)", repl="", string=text)
    text = text.replace("・", ",")
    return re.sub(pattern=r"\s+", repl=" ", string=text.strip())


def _collect_month_day_pairs_from_boj_text(text: str) -> list[_MonthDay]:
    """Parse month/day pairs from normalized BoJ meeting cell text."""
    month_day_pairs: list[_MonthDay] = []
    current_month: int | None = None

    for part in text.split(sep=","):
        part = part.strip()
        month_match: re.Match[str] | None = _BOJ_MONTH_PATTERN.search(string=part)
        day_match: re.Match[str] | None = _BOJ_DAY_PATTERN.search(string=part)

        if month_match:
            current_month = int(month_match.group(1))

        if current_month is not None and day_match:
            day: int = int(day_match.group(1))
            month_day_pairs.append(_MonthDay(month=current_month, day=day))

    return month_day_pairs


def _parse_boj_meeting_date(cell_text: str, year: int) -> datetime | None:
    """Parse BoJ meeting end date from a Japanese date string.

    Args:
        cell_text: Japanese date string (e.g., '4月30日（水）・5月 1日（木）')
        year: Base year for the meeting

    Returns:
        Meeting end date as datetime, or None if parsing fails.

    Example:
        '4月30日（水）・5月 1日（木）' → 2025-05-01 15:30 Asia/Tokyo (06:30 UTC)
    """
    month_day_pairs: list[_MonthDay] = _collect_month_day_pairs_from_boj_text(
        text=_normalize_boj_meeting_cell_text(cell_text=cell_text)
    )
    if not month_day_pairs:
        return None

    # Single-day meetings duplicate the only pair so start and end share one date.
    if len(month_day_pairs) == 1:
        month_day_pairs.append(month_day_pairs[0])

    # Index 0 is the first calendar day of the meeting window (start month).
    start: _MonthDay = month_day_pairs[0]
    # Index -1 is the last calendar day (announcement / end of the window).
    end: _MonthDay = month_day_pairs[-1]

    # Handle year rollover (Dec → Jan)
    end_year: int = year + 1 if end.month < start.month else year

    try:
        return convert_local_wall_time_to_utc(
            year=end_year,
            month=end.month,
            day=end.day,
            hour=BOJ_ANNOUNCEMENT_HOUR,
            minute=BOJ_ANNOUNCEMENT_MINUTE,
            source_timezone=BOJ_SOURCE_TIMEZONE,
        )
    except ValueError:
        return None


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def extract_boj_meeting_dates() -> list[datetime]:
    """Extract BoJ MPM (Monetary Policy Meeting) dates from the BoJ website.

    Returns:
        Sorted list of BoJ meeting dates (UTC timezone).

    Source: https://www.boj.or.jp/mopo/mpmsche_minu/index.htm
    """
    soup: BeautifulSoup | None = fetch_html(url=BOJ_MPM_URL)
    if not soup:
        return []

    meeting_dates: list[datetime] = []

    for table in soup.find_all(name="table"):
        if not isinstance(table, Tag):
            continue
        caption_element: Tag | NavigableString | None = table.find(
            name="caption", class_="non-caption"
        )
        if not isinstance(caption_element, Tag):
            continue
        caption: Tag = caption_element

        year_match: re.Match[str] | None = re.search(
            pattern=r"(\d{4})", string=caption.get_text()
        )
        if not year_match:
            continue

        year: int = int(year_match.group(1))

        tbody_element: Tag | NavigableString | None = table.find(name="tbody")
        if not isinstance(tbody_element, Tag):
            continue
        tbody: Tag = tbody_element

        for table_line in tbody.find_all(name="tr"):
            if not isinstance(table_line, Tag):
                continue
            first_td_element: Tag | NavigableString | None = table_line.find(name="td")
            if not isinstance(first_td_element, Tag):
                continue
            first_td: Tag = first_td_element

            cell_text: str = first_td.get_text(separator=" ", strip=True)
            meeting_date: datetime | None = _parse_boj_meeting_date(
                cell_text=cell_text, year=year
            )
            if meeting_date is not None:
                meeting_dates.append(meeting_date)

    return sorted(meeting_dates)
