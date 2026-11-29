"""Scrape US Treasury yields from the Treasury department."""

import logging
import xml.etree.ElementTree as ET
from datetime import date

import requests
from cachetools.func import ttl_cache

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from market_overview.services.config import DEPT_TREASURY_RATE_URL
from market_overview.services.scrapers.common import (
    ScrapingResult,
    YieldCurveScrapResult,
    YieldTermRate,
    get_yield_from_curve_by_ticker,
)

logger: logging.Logger = logging.getLogger(name=__name__)
# Usage of dict: keys are UST tickers; values are Treasury BC_* term labels.
_UST_TICKER_TO_TERM: dict[str, str] = {
    "UST1M": "1MONTH",
    "UST2M": "2MONTH",
    "UST3M": "3MONTH",
    "UST6M": "6MONTH",
    "UST1Y": "1YEAR",
    "UST2Y": "2YEAR",
    "UST3Y": "3YEAR",
    "UST5Y": "5YEAR",
    "UST7Y": "7YEAR",
    "UST10Y": "10YEAR",
    "UST20Y": "20YEAR",
}


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _get_treasury_yield_curve_from_dep_treasury(
    target_date: date,
) -> YieldCurveScrapResult:
    """
    Scrap entire UST yield curves from Treasury department.

    Source: https://home.treasury.gov/
    """
    response: requests.Response = requests.get(
        url=f"{DEPT_TREASURY_RATE_URL}&field_tdr_date_value={target_date.year}"
    )
    if response.status_code >= 400:
        logger.warning(msg=f"Error scraping Treasury yield curve: {response.text}")
        return YieldCurveScrapResult(rates=[], error=response.text)

    rates: list[YieldTermRate] = []
    root: ET.Element = ET.fromstring(response.content)
    sdmx_namespaces: dict[str, str] = {
        "atom": "http://www.w3.org/2005/Atom",
        "m": "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata",
        "d": "http://schemas.microsoft.com/ado/2007/08/dataservices",
    }
    for entry in root.findall(path="atom:entry", namespaces=sdmx_namespaces):
        obs_date: ET.Element | None = entry.find(
            path="atom:content/m:properties/d:NEW_DATE", namespaces=sdmx_namespaces
        )
        if (
            obs_date is None
            or obs_date.text is None
            or not obs_date.text.startswith(target_date.isoformat())
        ):
            continue
        props: ET.Element | None = entry.find(
            path="atom:content/m:properties", namespaces=sdmx_namespaces
        )
        if props is None:
            break
        for child in props:
            tag: str = child.tag.split(sep="}")[1]  # Remove namespace
            if tag.startswith("BC_"):
                term: str = tag.replace("BC_", "")
                if child.text is None:
                    continue
                try:
                    rates.append(YieldTermRate(term=term, rate=float(child.text)))
                except (
                    TypeError,
                    ValueError,
                ):
                    continue
        break

    return YieldCurveScrapResult(rates=rates, error=None)


def get_treasury_yield_from_dep_treasury(
    target_date: date, ticker: str
) -> ScrapingResult:
    """Infer UST yield from Treasury department yield curve."""
    return get_yield_from_curve_by_ticker(
        ticker=ticker,
        ticker_to_term=_UST_TICKER_TO_TERM,
        curve=_get_treasury_yield_curve_from_dep_treasury(target_date=target_date),
    )
