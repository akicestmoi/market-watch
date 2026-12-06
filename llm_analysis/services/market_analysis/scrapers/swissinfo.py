"""Swissinfo news scraper (Bloomberg Markets Wrap)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, Tag
from cachetools.func import ttl_cache

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from core.services.scraping import parse_datetime, select_one_tag, select_tags
from llm_analysis.services.config import SWISSINFO_LIST_URL
from llm_analysis.services.market_analysis.scrapers.common import (
    ArticleLink,
    ScrapingResult,
    scrap_article_from_listing,
)

# Markets Wrap covers the US cash session; overnight Europe publishes land on
# the prior New York calendar date (e.g. Sat 01:32 Paris → Friday session).
_SWISSINFO_SESSION_TIMEZONE: ZoneInfo = ZoneInfo(key="America/New_York")


def _parse_swissinfo_market_wrap_card(
    html: str, reporting_date: date
) -> ArticleLink | None:
    """Pick the Markets Wrap teaser card whose US session date matches."""
    soup: BeautifulSoup = BeautifulSoup(markup=html, features="lxml")

    for card in select_tags(root=soup, selector="article.teaser-wide-card"):
        title_el: Tag | None = select_one_tag(
            root=card, selector=".teaser-wide-card__title"
        )
        link_el: Tag | None = select_one_tag(
            root=card, selector="a.teaser-wide-card__link[href]"
        )
        time_el: Tag | None = select_one_tag(root=card, selector="time[datetime]")
        if not isinstance(title_el, Tag) or not isinstance(link_el, Tag):
            continue
        title: str = " ".join(title_el.get_text(separator=" ", strip=True).split())
        if "markets wrap" not in title.lower():
            continue
        datetime_attr: str | list[str] | None = (
            time_el.get("datetime") if isinstance(time_el, Tag) else None
        )
        card_datetime: datetime | None = (
            parse_datetime(value=datetime_attr)
            if isinstance(datetime_attr, str)
            else None
        )
        if card_datetime is None:
            continue
        card_session_date: date = card_datetime.astimezone(
            tz=_SWISSINFO_SESSION_TIMEZONE
        ).date()
        if card_session_date != reporting_date:
            continue
        href_attr: str | list[str] | None = link_el.get("href")
        if not isinstance(href_attr, str):
            continue
        return ArticleLink(
            title=title,
            url=href_attr,
        )
    return None


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def scrap_swissinfo_market_wrap(reporting_date: date) -> ScrapingResult:
    """Scrape Swissinfo Bloomberg listing → Markets Wrap for 'reporting_date'."""
    return scrap_article_from_listing(
        listing_url=SWISSINFO_LIST_URL,
        reporting_date=reporting_date,
        parse_listing_card=_parse_swissinfo_market_wrap_card,
        source_label="Swissinfo Markets Wrap",
    )
