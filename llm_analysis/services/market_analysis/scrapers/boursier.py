"""Boursier.com news scraper (Clôture Paris daily wrap)."""

import logging
import re
from datetime import date
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from cachetools.func import ttl_cache
lazy from curl_cffi import requests as curl_requests

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from llm_analysis.services.config import (
    BOURSIER_DAY_URL_TEMPLATE,
    HTTP_REQUEST_TIMEOUT_SECONDS,
)
from llm_analysis.services.market_analysis.scrapers.common import (
    ArticleLink,
    ScrapingResult,
    extract_main_text,
)

logger: logging.Logger = logging.getLogger(name=__name__)


def _parse_boursier_cloture_link(html: str, base_url: str) -> ArticleLink | None:
    """Find the first article link whose visible text starts with 'Clôture Paris'."""
    soup: BeautifulSoup = BeautifulSoup(markup=html, features="lxml")
    cloture_paris_pattern: re.Pattern[str] = re.compile(
        pattern=r"^\s*Cl[oô]ture\s+Paris\b",
        flags=re.IGNORECASE,
    )

    for anchor in soup.find_all(name="a", href=True):
        if not isinstance(anchor, Tag):
            continue
        title: str = " ".join(anchor.get_text(separator=" ", strip=True).split())
        if not cloture_paris_pattern.match(string=title):
            continue
        href_attr: str | list[str] | None = anchor.get("href")
        if not isinstance(href_attr, str):
            continue
        href: str = href_attr.strip()
        if not href or href.startswith("#"):
            continue
        return ArticleLink(
            title=title,
            url=urljoin(base=base_url, url=href),
        )
    return None


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def scrap_boursier_cloture_paris(reporting_date: date) -> ScrapingResult:
    """Scrape Boursier day index → Clôture Paris article for 'reporting_date'."""
    listing_url: str = BOURSIER_DAY_URL_TEMPLATE.format(
        yyyymmdd=reporting_date.strftime(format="%Y%m%d")
    )
    try:
        article_listing_response: curl_requests.Response = curl_requests.get(
            url=listing_url,
            impersonate="chrome",
            timeout=HTTP_REQUEST_TIMEOUT_SECONDS,
        )
        article_listing_response.raise_for_status()
        article_link: ArticleLink | None = _parse_boursier_cloture_link(
            html=article_listing_response.text, base_url=listing_url
        )
        if not article_link:
            return ScrapingResult(
                url=None,
                title=None,
                content=None,
                comment=f"No 'Clôture Paris' article found on {listing_url}",
            )
        article_response: curl_requests.Response = curl_requests.get(
            url=article_link["url"],
            impersonate="chrome",
            timeout=HTTP_REQUEST_TIMEOUT_SECONDS,
        )
        article_response.raise_for_status()
        return ScrapingResult(
            url=article_link["url"],
            title=(article_link.get("title") or "")[:500],
            content=extract_main_text(html=article_response.text),
            comment=None,
        )
    except Exception as exc:
        logger.error("Boursier Clôture Paris scrape failed: %s", exc)
        return ScrapingResult(url=None, title=None, content=None, comment=str(exc))
