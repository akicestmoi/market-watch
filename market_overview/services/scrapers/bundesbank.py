"""Scrape Bund yields from the Bundesbank database."""

import logging
import xml.etree.ElementTree as ET
from datetime import date

import requests
from cachetools.func import ttl_cache

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from market_overview.services.config import BUNDESBANK_RATE_URL
from market_overview.services.scrapers.common import ScrapingResult

logger: logging.Logger = logging.getLogger(name=__name__)


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_bund_yield_from_bundesbank(target_date: date, ticker: str) -> ScrapingResult:
    """Extract Bunds yield from Bundesbank database.

    Source: https://www.bundesbank.de/en/statistics/time-series-databases/
    """
    response: requests.Response = requests.get(
        url=f"{BUNDESBANK_RATE_URL}/{ticker}?format=sdmx&lang=en"
    )
    if response.status_code >= 400:
        logger.warning(msg=f"Error scraping Bundesbank rates: {response.text}")
        return ScrapingResult(price=None, comment=response.text)
    root: ET.Element[str] = ET.fromstring(response.content)

    sdmx_namespaces: dict[str, str] = {
        "generic": "http://www.sdmx.org/resources/sdmxml/schemas/v2_1/data/generic"
    }
    for obs in root.findall(path=".//generic:Obs", namespaces=sdmx_namespaces):
        obs_date: ET.Element[str] | None = obs.find(
            path="generic:ObsDimension", namespaces=sdmx_namespaces
        )
        obs_value: ET.Element[str] | None = obs.find(
            path="generic:ObsValue", namespaces=sdmx_namespaces
        )
        if obs_date is None or obs_value is None:
            continue
        obs_date_value: str | None = obs_date.get("value")
        if obs_date_value != target_date.isoformat():
            continue
        obs_rate_raw: str | None = obs_value.get("value")
        if obs_rate_raw is None:
            continue
        return ScrapingResult(price=float(obs_rate_raw), comment="")
    return ScrapingResult(price=None, comment="Bunds rate not found.")
