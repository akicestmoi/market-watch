"""Scrape interest rates from GlobalRates."""

import logging
import re
from datetime import date, datetime

from bs4 import BeautifulSoup, NavigableString, Tag
from bs4.element import ResultSet
from cachetools.func import ttl_cache

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from core.services.scraping import fetch_html
from market_overview.services.config import GLOBAL_RATES_URL
from market_overview.services.scrapers.common import ScrapingResult

logger: logging.Logger = logging.getLogger(name=__name__)


def _parse_euribor_rate_from_table(
    table: Tag, target_date: date | None
) -> ScrapingResult:
    """Parse EURIBOR rate from table for a specific date."""
    if target_date is None:
        return ScrapingResult(
            price=None, comment="Target date is required for EURIBOR rates"
        )

    for tr in table.find_all(name="tr"):
        if not isinstance(tr, Tag):
            continue
        cells: ResultSet[Tag] = tr.find_all(name="td")
        if len(cells) != 2:
            continue

        # Two-column Euribor table: column 0 is the date, column 1 is the rate.
        raw_date: str = cells[0].get_text(strip=True)
        raw_rate: str = cells[1].get_text(strip=True)

        try:
            parsed_date: date = datetime.strptime(raw_date, "%m-%d-%Y").date()
        except ValueError:
            logger.debug(msg=f"Could not parse date format: {raw_date}")
            continue

        if parsed_date == target_date:
            rate_str: str = raw_rate.replace("%", "").replace(",", ".").strip()
            try:
                return ScrapingResult(price=float(rate_str), comment="")
            except ValueError:
                return ScrapingResult(
                    price=None,
                    comment=f"Could not parse Euribor rate: {raw_rate}",
                )
    return ScrapingResult(price=None, comment="Euribor rate not found.")


def _parse_central_bank_rate_from_table(table: Tag) -> ScrapingResult:
    """Parse central bank rate from table (first row, second column)."""
    found_tbody: Tag | NavigableString | None = table.find(name="tbody")
    if not isinstance(found_tbody, Tag):
        return ScrapingResult(price=None, comment="Table has no <tbody>")
    tbody: Tag = found_tbody

    found_first_row: Tag | NavigableString | None = tbody.find(name="tr")
    if not isinstance(found_first_row, Tag):
        return ScrapingResult(price=None, comment="Table contains no rows")
    first_row: Tag = found_first_row

    cells: ResultSet[Tag] = first_row.find_all(name="td")
    if len(cells) < 2:
        return ScrapingResult(price=None, comment="Row has insufficient columns")

    # Central-bank rate table: column 1 on the first body row is the rate cell.
    rate_text: str = cells[1].get_text(strip=True)
    if not rate_text:
        return ScrapingResult(price=None, comment="Rate cell is empty")

    match: re.Match[str] | None = re.search(
        pattern=r"([-+]?\d+(?:\.\d+)?)", string=rate_text
    )
    if not match:
        return ScrapingResult(
            price=None, comment=f"Could not extract rate from: {rate_text}"
        )

    try:
        return ScrapingResult(price=float(match.group(1)), comment="")
    except ValueError:
        return ScrapingResult(
            price=None, comment=f"Could not convert rate to float: {match.group(1)}"
        )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def scrap_from_global_rates(target_date: date | None, ticker: str) -> ScrapingResult:
    """Scrap rates from GlobalRates.

    Source: https://www.global-rates.com/en/
    """
    soup: BeautifulSoup | None = fetch_html(url=f"{GLOBAL_RATES_URL}/{ticker}")
    if not soup:
        return ScrapingResult(
            price=None, comment=f"Failed to fetch HTML from {GLOBAL_RATES_URL}"
        )

    found_table: Tag | NavigableString | None = soup.find(name="table")
    if not isinstance(found_table, Tag):
        return ScrapingResult(
            price=None, comment="Could not find interest rates table on page"
        )
    table: Tag = found_table

    rate_type: str = ticker.split(sep="/")[0] if "/" in ticker else ticker
    result: ScrapingResult
    match rate_type:
        case "euribor":
            result = _parse_euribor_rate_from_table(
                table=table, target_date=target_date
            )
        case "central-banks":
            result = _parse_central_bank_rate_from_table(table=table)
        case _:
            result = ScrapingResult(
                price=None, comment=f"Unsupported rate type: {rate_type}"
            )
    return result
