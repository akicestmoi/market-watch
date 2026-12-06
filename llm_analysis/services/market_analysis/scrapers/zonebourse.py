"""Zonebourse market-close scrapers (US / Europe / France)."""

import logging
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from cachetools.func import ttl_cache
lazy from curl_cffi import requests as curl_requests

from core.models import LocationChoices
from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from llm_analysis.models import NewsSourceChoices
from llm_analysis.services.config import (
    HTTP_REQUEST_TIMEOUT_SECONDS,
    ZONEBOURSE_ACTUALITES_LIST_URL,
    ZONEBOURSE_BASE_URL,
    ZONEBOURSE_CAC40_NEWS_LIST_URL,
    ZONEBOURSE_INDICES_LIST_URL,
)
from llm_analysis.services.market_analysis.scrapers.common import (
    ArticleLink,
    ScrapingResult,
    TaggedScrapingResult,
    does_title_look_like_market_wrap,
    get_article_matching_published_date,
    scrap_tagged_region_closes,
)

logger: logging.Logger = logging.getLogger(name=__name__)


def _collect_zonebourse_candidates(
    html: str, close_cues: list[str]
) -> list[ArticleLink]:
    """Collect close/wrap article links from a Zonebourse listing page."""
    soup: BeautifulSoup = BeautifulSoup(markup=html, features="lxml")
    candidates: list[ArticleLink] = []
    seen_urls: set[str] = set()
    for link_el in soup.find_all(name="a", href=True):
        if not isinstance(link_el, Tag):
            continue
        href_attr: str | list[str] | None = link_el.get("href")
        if not isinstance(href_attr, str) or "/actualite-bourse/" not in href_attr:
            continue
        title: str = " ".join(link_el.get_text(separator=" ", strip=True).split())
        if len(title) < 20:
            continue
        if not does_title_look_like_market_wrap(title=title, close_cues=close_cues):
            continue
        article_url: str = urljoin(base=ZONEBOURSE_BASE_URL, url=href_attr)
        if article_url in seen_urls:
            continue
        seen_urls.add(article_url)
        candidates.append(ArticleLink(title=title, url=article_url))
    return candidates


def _scrap_zonebourse_region_close(
    *,
    reporting_date: date,
    close_cues: list[str],
    region_label: str,
) -> ScrapingResult:
    """Scan Zonebourse actualités + indices feeds for a region close wrap."""
    try:
        candidates: list[ArticleLink] = []
        seen_urls: set[str] = set()
        for listing_url in (
            ZONEBOURSE_CAC40_NEWS_LIST_URL,
            ZONEBOURSE_INDICES_LIST_URL,
            ZONEBOURSE_ACTUALITES_LIST_URL,
        ):
            listing_response: curl_requests.Response = curl_requests.get(
                url=listing_url,
                impersonate="chrome",
                timeout=HTTP_REQUEST_TIMEOUT_SECONDS,
            )
            listing_response.raise_for_status()
            for candidate in _collect_zonebourse_candidates(
                html=listing_response.text, close_cues=close_cues
            ):
                if candidate["url"] in seen_urls:
                    continue
                seen_urls.add(candidate["url"])
                candidates.append(candidate)
        scraping_result: ScrapingResult | None = get_article_matching_published_date(
            candidates=candidates, reporting_date=reporting_date
        )
        if scraping_result is None:
            return ScrapingResult(
                url=None,
                title=None,
                content=None,
                comment=(
                    f"No Zonebourse {region_label} close wrap found for "
                    f"{reporting_date.isoformat()}"
                ),
            )
        return scraping_result
    except Exception as exc:
        logger.error("Zonebourse %s scrape failed: %s", region_label, exc)
        return ScrapingResult(url=None, title=None, content=None, comment=str(exc))


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def scrap_zonebourse(
    reporting_date: date,
    region: LocationChoices | None = None,
) -> list[TaggedScrapingResult]:
    """Scrape Zonebourse US / Europe / France close wraps for 'reporting_date'.

    When 'region' is set, only that region's close wrap is scraped.
    """
    return scrap_tagged_region_closes(
        source=NewsSourceChoices.ZONEBOURSE,
        reporting_date=reporting_date,
        region=region,
        scrap_region_close=_scrap_zonebourse_region_close,
    )
