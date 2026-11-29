"""Scrape rates from the New York Fed XML feed."""

import logging
import xml.etree.ElementTree as ET
from datetime import date

import requests
from cachetools.func import ttl_cache

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from market_overview.services.config import NY_FED_RATE_URL
from market_overview.services.scrapers.common import ScrapingResult

logger: logging.Logger = logging.getLogger(name=__name__)


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def scrap_rate_from_nyfed_xml(target_date: date, ticker: str) -> ScrapingResult:
    """Scrap rate from NY Fed XML.

    Source: https://www.newyorkfed.org/markets/reference-rates/
    """
    response: requests.Response = requests.get(
        url=f"{NY_FED_RATE_URL}&eventCodes={ticker}"
    )
    if response.status_code >= 400:
        logger.warning(msg=f"Error scraping rates from NY Fed XML: {response.text}")
        return ScrapingResult(price=None, comment=response.text)

    root: ET.Element[str] = ET.fromstring(text=response.content)
    for rate in root.findall(path=".//rate"):
        effective_date_el: ET.Element[str] | None = rate.find(path="effectiveDate")
        if effective_date_el is None or effective_date_el.text is None:
            continue
        if effective_date_el.text == target_date.isoformat():
            percent_rate_el: ET.Element[str] | None = rate.find(path="percentRate")
            if percent_rate_el is not None and percent_rate_el.text:
                return ScrapingResult(price=float(percent_rate_el.text), comment="")
    return ScrapingResult(price=None, comment="Rate not found.")
