"""Scrape US Treasury yields from the Treasury department."""

import logging
import xml.etree.ElementTree as ET
from datetime import date
from typing import TypedDict

import requests
from cachetools.func import ttl_cache
from pydantic import TypeAdapter, ValidationError

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from market_overview.services.config import (
    DEPT_TREASURY_CURRENT_CURVE_URL,
    DEPT_TREASURY_RATE_URL,
)
from market_overview.services.scrapers.common import (
    ScrapingResult,
    YieldCurveScrapResult,
    YieldTermRate,
    get_yield_from_curve_by_ticker,
)

logger: logging.Logger = logging.getLogger(name=__name__)
# Usage of dict: keys are request header names; values are header strings.
_TREASURY_REQUEST_HEADERS: dict[str, str] = {"User-Agent": "Mozilla/5.0"}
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
    "UST30Y": "30YEAR",
}
# Usage of dict: keys are Treasury page labels; values are BC_* term codes.
_TREASURY_LABEL_TO_TERM: dict[str, str] = {
    "1 Mo": "1MONTH",
    "2 Mo": "2MONTH",
    "3 Mo": "3MONTH",
    "6 Mo": "6MONTH",
    "1 Yr": "1YEAR",
    "2 Yr": "2YEAR",
    "3 Yr": "3YEAR",
    "5 Yr": "5YEAR",
    "7 Yr": "7YEAR",
    "10 Yr": "10YEAR",
    "20 Yr": "20YEAR",
    "30 Yr": "30YEAR",
}
# Usage of dict: keys are XML namespace prefixes; values are namespace URIs.
_TREASURY_XML_NAMESPACES: dict[str, str] = {
    "atom": "http://www.w3.org/2005/Atom",
    "m": "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata",
    "d": "http://schemas.microsoft.com/ado/2007/08/dataservices",
}


class _TreasuryCurrentCurvePayload(TypedDict):
    """Latest par yield curve published beside the Treasury rates page."""

    effective_date: str
    # Usage of dict: keys are Treasury display labels such as '10 Yr'; values are rate strings.
    current: dict[str, str]


_CURRENT_CURVE_ADAPTER: TypeAdapter[_TreasuryCurrentCurvePayload] = TypeAdapter[
    _TreasuryCurrentCurvePayload
](type=_TreasuryCurrentCurvePayload)


def _list_yield_term_rates_from_treasury_xml(
    content: bytes,
    target_date: date,
) -> list[YieldTermRate]:
    """Read one day's BC_* yields from the Treasury XML feed.

    The live feed wraps entries in 'feed' inside 'pre', so entries are not
    direct children of the document root.
    Source: https://home.treasury.gov/
    """
    root: ET.Element = ET.fromstring(content)
    rates: list[YieldTermRate] = []
    for entry in root.findall(
        path=".//atom:entry", namespaces=_TREASURY_XML_NAMESPACES
    ):
        obs_date: ET.Element | None = entry.find(
            path="atom:content/m:properties/d:NEW_DATE",
            namespaces=_TREASURY_XML_NAMESPACES,
        )
        if (
            obs_date is None
            or obs_date.text is None
            or not obs_date.text.startswith(target_date.isoformat())
        ):
            continue
        props: ET.Element | None = entry.find(
            path="atom:content/m:properties",
            namespaces=_TREASURY_XML_NAMESPACES,
        )
        if props is None:
            break
        for child in props:
            tag: str = child.tag.split(sep="}")[-1]
            if not tag.startswith("BC_") or child.text is None:
                continue
            try:
                rates.append(
                    YieldTermRate(term=tag.removeprefix("BC_"), rate=float(child.text))
                )
            except TypeError, ValueError:
                continue
        break
    return rates


def _list_yield_term_rates_from_current_curve(
    target_date: date,
) -> list[YieldTermRate]:
    """Read the latest published curve when the yearly XML lags that day."""
    response: requests.Response = requests.get(
        url=DEPT_TREASURY_CURRENT_CURVE_URL,
        headers=_TREASURY_REQUEST_HEADERS,
        timeout=60,
    )
    if response.status_code >= 400:
        logger.warning(
            "Error scraping Treasury current curve: status %s",
            response.status_code,
        )
        return []
    try:
        payload: _TreasuryCurrentCurvePayload = _CURRENT_CURVE_ADAPTER.validate_python(
            response.json()
        )
    except ValidationError, ValueError:
        logger.warning("Treasury current curve payload was not usable.")
        return []
    if payload["effective_date"] != target_date.isoformat():
        return []
    rates: list[YieldTermRate] = []
    for label, rate_text in payload["current"].items():
        term: str | None = _TREASURY_LABEL_TO_TERM.get(label)
        if term is None:
            continue
        try:
            rates.append(YieldTermRate(term=term, rate=float(rate_text)))
        except TypeError, ValueError:
            continue
    return rates


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _get_treasury_yield_curve_from_dep_treasury(
    target_date: date,
) -> YieldCurveScrapResult:
    """Scrap the UST yield curve for one date from the Treasury department."""
    response: requests.Response = requests.get(
        url=f"{DEPT_TREASURY_RATE_URL}&field_tdr_date_value={target_date.year}",
        headers=_TREASURY_REQUEST_HEADERS,
        timeout=60,
    )
    if response.status_code >= 400:
        logger.warning(msg=f"Error scraping Treasury yield curve: {response.text}")
        return YieldCurveScrapResult(rates=[], error=response.text)
    rates: list[YieldTermRate] = _list_yield_term_rates_from_treasury_xml(
        content=response.content,
        target_date=target_date,
    )
    if not rates:
        rates = _list_yield_term_rates_from_current_curve(target_date=target_date)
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
