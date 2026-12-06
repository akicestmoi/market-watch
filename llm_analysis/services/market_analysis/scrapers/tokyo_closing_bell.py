"""Tokyo Closing Bell scraper (daily English Nikkei session wrap)."""

import re
from datetime import date, datetime
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from cachetools.func import ttl_cache

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from core.services.scraping import parse_datetime, select_one_tag, select_tags
from llm_analysis.services.config import TOKYO_CLOSING_BELL_LIST_URL
from llm_analysis.services.market_analysis.scrapers.common import (
    ArticleLink,
    ScrapingResult,
    scrap_article_from_listing,
)

_SESSION_DATE_IN_URL_PATTERN: re.Pattern[str] = re.compile(
    pattern=r"(?:^|/|-)(\d{4})-(\d{2})-(\d{2})(?:/|$)",
)


def _parse_session_date_from_url(url: str) -> date | None:
    """Extract 'YYYY-MM-DD' session date from a Tokyo Closing Bell URL slug."""
    match: re.Match[str] | None = _SESSION_DATE_IN_URL_PATTERN.search(string=url)
    if match is None:
        return None
    year, month, day = (int(part) for part in match.groups())
    return date(year=year, month=month, day=day)


def _parse_tokyo_closing_bell_card(
    html: str, reporting_date: date
) -> ArticleLink | None:
    """Pick the homepage post whose session date matches 'reporting_date'."""
    soup: BeautifulSoup = BeautifulSoup(markup=html, features="lxml")
    for card in select_tags(root=soup, selector="article"):
        title_el: Tag | None = select_one_tag(
            root=card, selector="h2 a, h2, .entry-title a, .entry-title"
        )
        link_el: Tag | None = select_one_tag(
            root=card, selector="h2 a, .entry-title a, a[rel=bookmark]"
        )
        time_el: Tag | None = select_one_tag(root=card, selector="time[datetime]")
        if not isinstance(title_el, Tag) or not isinstance(link_el, Tag):
            continue
        title: str = " ".join(title_el.get_text(separator=" ", strip=True).split())
        if "nikkei" not in title.lower():
            continue
        href_attr: str | list[str] | None = link_el.get("href")
        if not isinstance(href_attr, str):
            continue
        article_url: str = urljoin(base=TOKYO_CLOSING_BELL_LIST_URL, url=href_attr)
        session_date: date | None = _parse_session_date_from_url(url=article_url)
        if session_date is None:
            datetime_attr: str | list[str] | None = (
                time_el.get("datetime") if isinstance(time_el, Tag) else None
            )
            card_datetime: datetime | None = (
                parse_datetime(value=datetime_attr)
                if isinstance(datetime_attr, str)
                else None
            )
            session_date = card_datetime.date() if card_datetime is not None else None
        if session_date != reporting_date:
            continue
        return ArticleLink(title=title, url=article_url)
    return None


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def scrap_tokyo_closing_bell(reporting_date: date) -> ScrapingResult:
    """Scrape Tokyo Closing Bell homepage → Nikkei wrap for 'reporting_date'."""
    return scrap_article_from_listing(
        listing_url=TOKYO_CLOSING_BELL_LIST_URL,
        reporting_date=reporting_date,
        parse_listing_card=_parse_tokyo_closing_bell_card,
        source_label="Tokyo Closing Bell wrap",
    )
