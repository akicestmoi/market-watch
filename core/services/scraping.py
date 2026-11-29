"""Shared HTTP / HTML fetch and datetime-parse helpers for scrapers."""

import logging
from datetime import UTC, datetime
from logging import Logger
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup, Tag
from dateutil import parser as date_parser
from requests.models import Response

logger: Logger = logging.getLogger(name=__name__)


def fetch_html(url: str) -> BeautifulSoup | None:
    """Fetch and parse HTML from a URL with error handling."""
    try:
        response: Response = requests.get(url=url, timeout=10)
        if response.status_code >= 400:
            logger.warning("Error fetching %s: HTTP %s", url, response.status_code)
            return None
        return BeautifulSoup(markup=response.text, features="html.parser")
    except requests.RequestException as exc:
        logger.error("Error fetching %s: %s", url, exc)
        return None


def select_tags(root: BeautifulSoup | Tag, selector: str) -> list[Tag]:
    """Return CSS-matched tags (types-beautifulsoup4 leaves select partially unknown)."""
    # types-beautifulsoup4: select namespaces param is Unknown.
    return list(root.select(selector))  # pyright: ignore[reportUnknownMemberType]


def select_one_tag(root: BeautifulSoup | Tag, selector: str) -> Tag | None:
    """Return the first CSS-matched tag, or None."""
    # types-beautifulsoup4: select_one namespaces param is Unknown.
    return root.select_one(selector)  # pyright: ignore[reportUnknownMemberType]


def parse_datetime(
    value: str | None,
    *,
    naive_timezone: str | ZoneInfo | None = None,
) -> datetime | None:
    """Parse an ISO / RFC-ish datetime string to UTC-aware datetime when possible.

    Aware inputs keep their offset and are normalized to UTC. Naive inputs use
    'naive_timezone' when given (source local time, e.g. America/New_York for
    US releases); otherwise they are treated as UTC.
    """
    if not value:
        return None
    try:
        parsed_datetime: datetime = date_parser.parse(timestr=value)
    except TypeError, ValueError, OverflowError:
        return None
    if parsed_datetime.tzinfo is None:
        if naive_timezone is None:
            parsed_datetime = parsed_datetime.replace(tzinfo=UTC)
        else:
            source_zone: ZoneInfo = (
                ZoneInfo(key=naive_timezone)
                if isinstance(naive_timezone, str)
                else naive_timezone
            )
            parsed_datetime = parsed_datetime.replace(tzinfo=source_zone)
    return parsed_datetime.astimezone(tz=UTC)
