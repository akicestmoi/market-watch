"""HTTP fetch, workbook download, and shared scrape plumbing for bond auctions."""

from __future__ import annotations

import logging
import re
import time
from datetime import date
from typing import NotRequired, TypedDict
from urllib.parse import urljoin

import requests
import xlrd
from bs4 import BeautifulSoup
from cachetools.func import ttl_cache
from curl_cffi import requests as curl_requests
from dateutil.relativedelta import relativedelta
from pydantic import TypeAdapter, ValidationError

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from market_overview.services.config import (
    AFT_OAT_KEY_FIGURES_URL,
    MOF_AUCTION_CALENDAR_MONTH_URL_TEMPLATE,
    US_TREASURY_AUCTIONS_API_URL,
    US_TREASURY_DIRECT_UPCOMING_URL,
)
from market_overview.services.scrapers.common import ScrapedBondAuction

logger: logging.Logger = logging.getLogger(name=__name__)

_AFT_HTTP_TIMEOUT_SECONDS: int = 60
_AFT_HTTP_MAX_ATTEMPTS: int = 3
_AFT_RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429})
AFT_MONTH_FETCH_PAUSE_SECONDS: float = 1.5
_AFT_HTML_RESULTS_LOOKBACK_MONTHS: int = 2
_AFT_OAT_HISTORY_XLSX_HREF_PATTERN: re.Pattern[str] = re.compile(
    pattern=r"hist_mlt\.xlsx", flags=re.IGNORECASE
)


def list_year_months_in_date_window(
    start_date: date,
    end_date: date,
) -> list[tuple[int, int]]:
    """List (year, month) pairs that overlap an inclusive date window."""
    year_months: list[tuple[int, int]] = []
    year: int = start_date.year
    month: int = start_date.month
    while (year, month) <= (end_date.year, end_date.month):
        year_months.append((year, month))
        if month == 12:
            year += 1
            month = 1
        else:
            month += 1
    return year_months


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def fetch_aft_page_html(
    url: str,
    form_data_items: tuple[tuple[str, str], ...] = (),
) -> str | None:
    """Fetch an AFT HTML page with Chrome TLS impersonation, or None on HTTP errors.

    'form_data_items' is a tuple of '(name, value)' pairs so '@ttl_cache' keys stay
    hashable. Empty means GET; non-empty posts those fields.
    """
    # Usage of tuple: form field pairs must be hashable for '@ttl_cache'.
    # Usage of dict: keys are HTML form field names for bond auction downloads.
    form_data: dict[str, str] | None = (
        dict(form_data_items) if form_data_items else None
    )
    for attempt in range(1, _AFT_HTTP_MAX_ATTEMPTS + 1):
        if form_data is None:
            response: curl_requests.Response = curl_requests.get(
                url=url,
                impersonate="chrome",
                timeout=_AFT_HTTP_TIMEOUT_SECONDS,
            )
        else:
            response = curl_requests.post(
                url=url,
                data=form_data,
                impersonate="chrome",
                timeout=_AFT_HTTP_TIMEOUT_SECONDS,
            )
        if response.status_code < 400:
            return response.text
        if (
            response.status_code in _AFT_RETRYABLE_STATUS_CODES
            and attempt < _AFT_HTTP_MAX_ATTEMPTS
        ):
            time.sleep(2.0 * attempt)
            continue
        logger.warning(
            "AFT page %s returned %s; skipping that fetch.",
            url,
            response.status_code,
        )
        return None
    return None


def merge_scraped_auctions_by_identity(
    # Usage of dict: keys are (auction_date, tenor) tuples; values are scraped bond auction rows.
    scraped_by_identity: dict[tuple[date, str], ScrapedBondAuction],
    scraped_auctions: list[ScrapedBondAuction],
) -> None:
    """Store scraped auctions keyed by auction date and security identifier."""
    for scraped_auction in scraped_auctions:
        scraped_by_identity[
            (scraped_auction["auction_date"], scraped_auction["security_identifier"])
        ] = scraped_auction


def get_aft_html_results_start_date(start_date: date, end_date: date) -> date:
    """Limit flaky month POSTs to the most recent months of the requested window."""
    lookback_month: int = end_date.month - _AFT_HTML_RESULTS_LOOKBACK_MONTHS
    lookback_year: int = end_date.year
    while lookback_month <= 0:
        lookback_month += 12
        lookback_year -= 1
    html_start: date = date(year=lookback_year, month=lookback_month, day=1)
    if html_start < start_date:
        return start_date
    return html_start


def get_aft_oat_history_workbook_url(key_figures_html: str) -> str | None:
    """Return the absolute hist_mlt.xlsx URL from the OAT key-figures page."""
    soup: BeautifulSoup = BeautifulSoup(markup=key_figures_html, features="html.parser")
    for anchor in soup.find_all(name="a", href=True):
        href: str = str(anchor["href"])
        if _AFT_OAT_HISTORY_XLSX_HREF_PATTERN.search(string=href) is None:
            continue
        return urljoin(base=AFT_OAT_KEY_FIGURES_URL, url=href)
    return None


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def download_aft_oat_history_workbook() -> bytes | None:
    """Download the cumulative OAT/BTAN auction-history workbook, or None on failure."""
    key_figures_html: str | None = fetch_aft_page_html(url=AFT_OAT_KEY_FIGURES_URL)
    if key_figures_html is None:
        return None
    workbook_url: str | None = get_aft_oat_history_workbook_url(
        key_figures_html=key_figures_html
    )
    if workbook_url is None:
        logger.warning(msg="AFT OAT key-figures page has no hist_mlt.xlsx link.")
        return None
    response: curl_requests.Response = curl_requests.get(
        url=workbook_url,
        impersonate="chrome",
        timeout=_AFT_HTTP_TIMEOUT_SECONDS,
    )
    if response.status_code >= 400:
        logger.warning(
            "AFT OAT history workbook %s returned %s; skipping.",
            workbook_url,
            response.status_code,
        )
        return None
    return response.content


def list_mof_calendar_month_urls(start_date: date, end_date: date) -> list[str]:
    """Build monthly English calendar URLs covering the inclusive date window."""
    urls: list[str] = []
    cursor: date = date(year=start_date.year, month=start_date.month, day=1)
    end_month: date = date(year=end_date.year, month=end_date.month, day=1)
    while cursor <= end_month:
        urls.append(
            MOF_AUCTION_CALENDAR_MONTH_URL_TEMPLATE.format(
                yy=f"{cursor.year % 100:02d}",
                mm=f"{cursor.month:02d}",
            )
        )
        cursor += relativedelta(months=1)
    return urls


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def fetch_mof_calendar_page_html(url: str) -> str | None:
    """Fetch one MOF monthly calendar HTML page, or None on HTTP errors."""
    response: requests.Response = requests.get(url=url, timeout=60)
    if response.status_code >= 400:
        logger.warning("Skipping MOF calendar page %s (%s).", url, response.status_code)
        return None
    return response.text


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def download_mof_workbook(url: str) -> xlrd.Book:
    """Download an MOF .xls workbook into memory."""
    response: requests.Response = requests.get(url=url, timeout=120)
    if response.status_code >= 400:
        raise ValueError(
            f"MOF auction workbook download failed ({response.status_code}) for {url}."
        )
    return xlrd.open_workbook(file_contents=response.content)


_US_AUCTION_PAGE_SIZE: int = 100
_US_AUCTION_FIELDS: str = (
    "cusip,security_type,security_term,auction_date,maturity_date,"
    "offering_amt,total_tendered,total_accepted,bid_to_cover_ratio,"
    "high_yield,avg_med_yield,low_yield,"
    "high_discnt_rate,avg_med_discnt_rate,low_discnt_rate,"
    "high_price,avg_med_price,low_price,"
    "inflation_index_security,floating_rate"
)


class UsTreasuryAuctionRecord(TypedDict, total=False):
    """One Fiscal Data auctions_query row after JSON validation."""

    cusip: NotRequired[str | None]
    security_type: NotRequired[str | None]
    security_term: NotRequired[str | None]
    auction_date: NotRequired[str | None]
    maturity_date: NotRequired[str | None]
    offering_amt: NotRequired[str | None]
    total_tendered: NotRequired[str | None]
    total_accepted: NotRequired[str | None]
    bid_to_cover_ratio: NotRequired[str | None]
    high_yield: NotRequired[str | None]
    avg_med_yield: NotRequired[str | None]
    low_yield: NotRequired[str | None]
    high_discnt_rate: NotRequired[str | None]
    avg_med_discnt_rate: NotRequired[str | None]
    low_discnt_rate: NotRequired[str | None]
    high_price: NotRequired[str | None]
    avg_med_price: NotRequired[str | None]
    low_price: NotRequired[str | None]
    inflation_index_security: NotRequired[str | None]
    floating_rate: NotRequired[str | None]


class _UsTreasuryAuctionsPayload(TypedDict, total=False):
    """Fiscal Data auctions_query response envelope."""

    data: NotRequired[list[UsTreasuryAuctionRecord]]


_US_TREASURY_AUCTIONS_ADAPTER: TypeAdapter[_UsTreasuryAuctionsPayload] = TypeAdapter[
    _UsTreasuryAuctionsPayload
](type=_UsTreasuryAuctionsPayload)


class UsTreasuryDirectUpcomingRecord(TypedDict, total=False):
    """One TreasuryDirect upcoming-auction row after JSON validation."""

    cusip: NotRequired[str | None]
    type: NotRequired[str | None]
    securityType: NotRequired[str | None]
    securityTerm: NotRequired[str | None]
    competitiveAuctionCloseDate: NotRequired[str | None]
    maturityDate: NotRequired[str | None]
    offeringAmount: NotRequired[str | None]
    floatingRate: NotRequired[str | None]


_US_TREASURY_DIRECT_UPCOMING_ADAPTER: TypeAdapter[
    list[UsTreasuryDirectUpcomingRecord]
] = TypeAdapter[list[UsTreasuryDirectUpcomingRecord]](
    type=list[UsTreasuryDirectUpcomingRecord]
)


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def list_us_treasury_auction_pages(
    start_date: date,
    end_date: date,
) -> list[UsTreasuryAuctionRecord]:
    """Fetch every Fiscal Data auctions_query page in the date window."""
    records: list[UsTreasuryAuctionRecord] = []
    page_number: int = 1
    while True:
        # Usage of dict: built for requests.get(params=...); keys are API query names.
        params: dict[str, str | int] = {
            "fields": _US_AUCTION_FIELDS,
            "filter": (
                f"auction_date:gte:{start_date.isoformat()},"
                f"auction_date:lte:{end_date.isoformat()}"
            ),
            "sort": "auction_date",
            "page[number]": page_number,
            "page[size]": _US_AUCTION_PAGE_SIZE,
        }
        response: requests.Response = requests.get(
            url=US_TREASURY_AUCTIONS_API_URL,
            params=params,
            timeout=60,
        )
        if response.status_code >= 400:
            raise ValueError(
                "US Treasury auctions API returned "
                f"{response.status_code}: {response.text[:300]}"
            )
        try:
            payload: _UsTreasuryAuctionsPayload = (
                _US_TREASURY_AUCTIONS_ADAPTER.validate_python(response.json())
            )
        except ValidationError as error:
            raise ValueError(
                f"US Treasury auctions API returned an unexpected JSON shape: {error}"
            ) from error
        page_records: list[UsTreasuryAuctionRecord] = payload.get("data") or []
        records.extend(page_records)
        if len(page_records) < _US_AUCTION_PAGE_SIZE:
            break
        page_number += 1
    return records


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def list_us_treasury_direct_upcoming_records() -> list[UsTreasuryDirectUpcomingRecord]:
    """Fetch raw TreasuryDirect upcoming auction JSON records."""
    response: requests.Response = requests.get(
        url=US_TREASURY_DIRECT_UPCOMING_URL,
        params={"format": "json"},
        timeout=60,
        headers={"User-Agent": "market-watch/1.0"},
    )
    if response.status_code >= 400:
        raise ValueError(
            "TreasuryDirect upcoming auctions API returned "
            f"{response.status_code}: {response.text[:300]}"
        )
    try:
        return _US_TREASURY_DIRECT_UPCOMING_ADAPTER.validate_python(response.json())
    except ValidationError as error:
        raise ValueError(
            "TreasuryDirect upcoming auctions API returned an unexpected "
            f"JSON shape: {error}"
        ) from error
