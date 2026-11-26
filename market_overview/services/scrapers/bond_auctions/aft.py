"""Scrape French OAT and BTF auctions from Agence France Trésor pages."""

from __future__ import annotations

import logging
import re
import time
from datetime import date, datetime
from io import BytesIO
from typing import TYPE_CHECKING, NamedTuple
from urllib.parse import urljoin

import openpyxl
from bs4 import BeautifulSoup, Tag
from cachetools.func import ttl_cache
from curl_cffi import requests as curl_requests

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from core.services.calculations.fixed_income import (
    get_act_360_bill_clean_price_pct_from_rate,
    get_annual_bond_yield_pct_from_clean_price,
)
from market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from market_overview.models.common import LocationChoices
from market_overview.services.config import (
    AFT_AUCTION_CALENDAR_URL,
    AFT_LATEST_AUCTIONS_URL,
    AFT_OAT_KEY_FIGURES_URL,
)
from market_overview.services.scrapers.common import (
    ScrapedBondAuction,
    estimate_maturity_date_from_announced_tenor_label,
    get_bid_to_cover,
    get_yield_tail_bps,
)

if TYPE_CHECKING:
    from openpyxl.cell import _CellGetValue

# Openpyxl / workbook cell values we parse (not full Cell objects).
# Usage of tuple: workbook rows keep cells in column order as a fixed-position sequence.
_WorkbookCellValue = str | float | int | bool | date | datetime | None

logger = logging.getLogger(__name__)

_AFT_MILLION_EUR_TO_EUR = 1_000_000.0
_AFT_DATE_PATTERN = re.compile(r"(\d{2})/(\d{2})/(\d{4})")
_AFT_ISIN_PATTERN = re.compile(r"\bFR[A-Z0-9]{10}\b")
_AFT_INFLATION_LABEL_FRAGMENTS = ("oati", "oat€i", "oat€ i", "inflation")
_AFT_VOLUME_RANGE_PATTERN = re.compile(
    r"(?P<low>[\d\s.,]+)\s*(?:--|–|-|to)\s*(?P<high>[\d\s.,]+)",
    re.IGNORECASE,
)
_AFT_HTTP_TIMEOUT_SECONDS = 60
_AFT_HTTP_MAX_ATTEMPTS = 3
# Only back off on explicit rate limits; other 5xx usually mean AFT is down.
_AFT_RETRYABLE_STATUS_CODES = frozenset({429})
_AFT_MONTH_FETCH_PAUSE_SECONDS = 1.5
_AFT_OAT_COUPON_PATTERN = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
_AFT_OAT_HISTORY_XLSX_HREF_PATTERN = re.compile(r"hist_mlt\.xlsx", re.IGNORECASE)
_AFT_FRENCH_MONTH_NUMBER_BY_NAME: dict[str, int] = {
    "janvier": 1,
    "fevrier": 2,
    "février": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "aout": 8,
    "août": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "decembre": 12,
    "décembre": 12,
}
_AFT_OAT_LINE_MATURITY_PATTERN = re.compile(
    r"(?P<day>\d{1,2})\s+"
    r"(?P<month>janvier|f[eé]vrier|mars|avril|mai|juin|juillet|"
    r"ao[uû]t|septembre|octobre|novembre|d[eé]cembre)\s+"
    r"(?P<year>\d{4})",
    re.IGNORECASE,
)
# Cumulative workbook covers history; month HTML POSTs only fill recent gaps.
_AFT_HTML_RESULTS_LOOKBACK_MONTHS = 2
_AFT_CONVENTIONAL_AUCTION_TYPES = frozenset({"adju_lt", "adju_mt"})


class _AftTableColumn(NamedTuple):
    """One security column extracted from an AFT results HTML table."""

    header: str
    # Usage of dict: row label → cell text for that security column.
    values_by_label: dict[str, str]


def _parse_aft_date(raw_text: str) -> date | None:
    """Parse an AFT day/month/year cell such as '05/11/2026'."""
    match = _AFT_DATE_PATTERN.search(raw_text)
    if match is None:
        return None
    day, month, year = match.groups()
    return date(int(year), int(month), int(day))


def _parse_aft_number(raw_text: str | None) -> float | None:
    """Parse an AFT numeric cell that may use spaces or commas as separators."""
    if raw_text is None:
        return None
    cleaned = (
        raw_text.strip()
        .replace("\xa0", "")
        .replace(" ", "")
        .replace("%", "")
        .replace("*", "")
    )
    if cleaned == "" or cleaned == "-":
        return None
    # Volumes use comma thousands ('6,578'); rates use a dot decimal ('2.788').
    # A lone French decimal comma is only used when the fractional part is not 3 digits.
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(",", "")
    elif re.fullmatch(r"-?\d{1,3}(,\d{3})+", cleaned):
        cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_aft_announced_amount(raw_text: str | None) -> float | None:
    """Parse AFT announced volume ranges; store the midpoint in euros."""
    if raw_text is None:
        return None
    range_match = _AFT_VOLUME_RANGE_PATTERN.search(raw_text)
    if range_match is not None:
        low = _parse_aft_number(range_match.group("low"))
        high = _parse_aft_number(range_match.group("high"))
        if low is None or high is None:
            return None
        return ((low + high) / 2.0) * _AFT_MILLION_EUR_TO_EUR
    amount = _parse_aft_number(raw_text)
    if amount is None:
        return None
    return amount * _AFT_MILLION_EUR_TO_EUR


def _is_inflation_linked_header(header: str) -> bool:
    """Return True for OATi / OAT€i inflation-linked auction columns."""
    normalized = header.lower().replace(" ", "")
    return any(
        fragment.replace(" ", "") in normalized
        for fragment in _AFT_INFLATION_LABEL_FRAGMENTS
    )


def _get_aft_tenor_label(header: str, issue_text: str | None) -> str | None:
    """Prefer the BTF issue tenor; otherwise keep a cleaned OAT header."""
    if issue_text:
        cleaned_issue = issue_text.strip()
        if cleaned_issue:
            return cleaned_issue
    cleaned_header = re.sub(r"\s+", " ", header).strip()
    return cleaned_header or None


def _estimate_maturity_from_oat_header(header: str, auction_date: date) -> date | None:
    """Read an OAT maturity embedded in headers like 'OAT 25/11/2036 3.70%'."""
    maturity = _parse_aft_date(header)
    if maturity is not None:
        return maturity
    return estimate_maturity_date_from_announced_tenor_label(auction_date, header)


def _get_coupon_rate_pct_from_oat_header(header: str) -> float | None:
    """Read the coupon percent from an OAT header such as 'OAT 25/11/2036 3.70%'."""
    match = _AFT_OAT_COUPON_PATTERN.search(header)
    if match is None:
        return None
    return _parse_aft_number(match.group(1))


def _get_aft_bond_type(
    header: str, issue_text: str | None
) -> BondAuctionBondTypeChoices:
    """Classify AFT columns as zero-coupon BTF bills versus coupon OATs."""
    haystack = f"{header} {issue_text or ''}".lower()
    if "btf" in haystack or "week" in haystack:
        return BondAuctionBondTypeChoices("ZERO_COUPON")
    return BondAuctionBondTypeChoices("BOND")


def _get_aft_rate_from_clean_price(
    *,
    clean_price: float | None,
    coupon_rate_pct: float | None,
    settlement_date: date | None,
    maturity_date: date,
) -> float | None:
    """Derive an annual Act/Act ICMA yield from a clean price when inputs exist."""
    if clean_price is None or coupon_rate_pct is None or settlement_date is None:
        return None
    try:
        return get_annual_bond_yield_pct_from_clean_price(
            clean_price=clean_price,
            coupon_rate_pct=coupon_rate_pct,
            settlement_date=settlement_date,
            maturity_date=maturity_date,
        )
    except ValueError as error:
        logger.warning("Could not derive AFT yield from clean price: %s", error)
        return None


def _list_aft_table_columns(table: Tag) -> list[_AftTableColumn]:
    """Pivot an AFT results table into one column object per security."""
    rows = table.find_all("tr")
    if not rows:
        return []
    header_cells = rows[0].find_all(["th", "td"])
    if len(header_cells) < 2:
        return []
    headers = [cell.get_text(" ", strip=True) for cell in header_cells[1:]]
    columns: list[_AftTableColumn] = [
        _AftTableColumn(header=header, values_by_label={}) for header in headers
    ]
    for row in rows[1:]:
        cells = row.find_all(["th", "td"])
        if len(cells) < 2:
            continue
        label = cells[0].get_text(" ", strip=True).lower()
        for column_index, cell in enumerate(cells[1:]):
            if column_index >= len(columns):
                break
            columns[column_index].values_by_label[label] = cell.get_text(
                " ", strip=True
            )
    return columns


def _does_aft_row_label_match_fragment(label: str, fragment: str) -> bool:
    """Return True when 'fragment' is a whole-token match inside an AFT row label."""
    normalized_label = label.rstrip("*").strip()
    if normalized_label == fragment:
        return True
    fragment_start = normalized_label.find(fragment)
    if fragment_start < 0:
        return False
    before_is_boundary = (
        fragment_start == 0 or normalized_label[fragment_start - 1] == " "
    )
    fragment_end = fragment_start + len(fragment)
    after_is_boundary = (
        fragment_end == len(normalized_label) or normalized_label[fragment_end] == " "
    )
    return before_is_boundary and after_is_boundary


def _get_column_value(column: _AftTableColumn, *label_fragments: str) -> str | None:
    """Return the first cell matching fragments in caller order (whole tokens only)."""
    for fragment in label_fragments:
        for label, value in column.values_by_label.items():
            if _does_aft_row_label_match_fragment(label, fragment):
                return value
    return None


class _AftResultRatesAndPrices(NamedTuple):
    """Stop/average prices and derived or published rates for one AFT column."""

    stop_price: float | None
    average_price: float | None
    stop_out_rate_pct: float | None
    realized_rate_pct: float | None


class _AftResultAmounts(NamedTuple):
    """Euro face amounts used for allotment and bid-to-cover on one AFT column."""

    amount_bid: float | None
    amount_allotted: float | None
    amount_served: float | None


def _get_aft_security_identifier(
    column: _AftTableColumn,
    *,
    auction_date: date,
    maturity_date: date,
) -> str:
    """Prefer the published ISIN; otherwise build a stable synthetic FR identity."""
    isin_text = _get_column_value(column, "isin")
    isin_match = _AFT_ISIN_PATTERN.search(isin_text or "")
    if isin_match is not None:
        return isin_match.group(0)
    return (
        f"FR-{auction_date.isoformat()}-"
        f"{column.header.strip().replace(' ', '_')}-"
        f"{maturity_date.isoformat()}"
    )


def _get_aft_btf_price_from_rate(
    *,
    rate_pct: float | None,
    settlement_date: date | None,
    maturity_date: date,
) -> float | None:
    """Derive a BTF clean price from an ACT/360 prepaid money-market rate."""
    if rate_pct is None or settlement_date is None:
        return None
    try:
        return get_act_360_bill_clean_price_pct_from_rate(
            rate_pct=rate_pct,
            settlement_date=settlement_date,
            maturity_date=maturity_date,
        )
    except ValueError as error:
        logger.warning("Could not derive AFT BTF price from rate: %s", error)
        return None


def _fill_aft_missing_rates_or_prices(
    *,
    bond_type: BondAuctionBondTypeChoices,
    settlement_date: date | None,
    maturity_date: date,
    coupon_rate_pct: float | None,
    stop_price: float | None,
    average_price: float | None,
    stop_out_rate_pct: float | None,
    realized_rate_pct: float | None,
) -> _AftResultRatesAndPrices:
    """Derive BTF prices from rates, or OAT rates from prices, when missing."""
    if bond_type == BondAuctionBondTypeChoices.ZERO_COUPON:
        # BTFs publish rates only; convert each rate into a clean price.
        if stop_price is None:
            stop_price = _get_aft_btf_price_from_rate(
                rate_pct=stop_out_rate_pct,
                settlement_date=settlement_date,
                maturity_date=maturity_date,
            )
        if average_price is None:
            average_price = _get_aft_btf_price_from_rate(
                rate_pct=realized_rate_pct,
                settlement_date=settlement_date,
                maturity_date=maturity_date,
            )
        return _AftResultRatesAndPrices(
            stop_price=stop_price,
            average_price=average_price,
            stop_out_rate_pct=stop_out_rate_pct,
            realized_rate_pct=realized_rate_pct,
        )
    # OATs publish prices; fill missing rates from Act/Act ICMA yield-from-price.
    if stop_out_rate_pct is None:
        stop_out_rate_pct = _get_aft_rate_from_clean_price(
            clean_price=stop_price,
            coupon_rate_pct=coupon_rate_pct,
            settlement_date=settlement_date,
            maturity_date=maturity_date,
        )
    if realized_rate_pct is None:
        realized_rate_pct = _get_aft_rate_from_clean_price(
            clean_price=average_price,
            coupon_rate_pct=coupon_rate_pct,
            settlement_date=settlement_date,
            maturity_date=maturity_date,
        )
    return _AftResultRatesAndPrices(
        stop_price=stop_price,
        average_price=average_price,
        stop_out_rate_pct=stop_out_rate_pct,
        realized_rate_pct=realized_rate_pct,
    )


def _get_aft_result_rates_and_prices(
    column: _AftTableColumn,
    *,
    bond_type: BondAuctionBondTypeChoices,
    maturity_date: date,
) -> _AftResultRatesAndPrices:
    """Read prices and rates; derive the missing side for OAT yields or BTF prices."""
    settlement_date = _parse_aft_date(
        _get_column_value(column, "settlement date", "date de règlement") or ""
    )
    return _fill_aft_missing_rates_or_prices(
        bond_type=bond_type,
        settlement_date=settlement_date,
        maturity_date=maturity_date,
        coupon_rate_pct=_get_coupon_rate_pct_from_oat_header(column.header),
        stop_price=_parse_aft_number(
            _get_column_value(column, "stop price", "prix limite", "prix d'arrêt")
        ),
        average_price=_parse_aft_number(
            _get_column_value(
                column,
                "weighted average price",
                "prix moyen pondéré",
            )
        ),
        stop_out_rate_pct=_parse_aft_number(
            _get_column_value(column, "marginal rate", "taux marginal")
        ),
        realized_rate_pct=_parse_aft_number(
            _get_column_value(column, "weighted average rate", "taux moyen pondéré")
        ),
    )


def _get_aft_result_amounts(column: _AftTableColumn) -> _AftResultAmounts:
    """Scale AFT million-euro amount cells into euro face values."""
    amount_bid_millions = _parse_aft_number(
        _get_column_value(column, "amount bid", "volume demandé")
    )
    amount_served_millions = _parse_aft_number(
        _get_column_value(column, "amount served", "volume adjugé")
    )
    amount_allotted_millions = _parse_aft_number(
        _get_column_value(
            column,
            "total amount issued",
            "amount served",
            "volume total émis",
            "volume adjugé",
        )
    )
    return _AftResultAmounts(
        amount_bid=(
            None
            if amount_bid_millions is None
            else amount_bid_millions * _AFT_MILLION_EUR_TO_EUR
        ),
        amount_allotted=(
            None
            if amount_allotted_millions is None
            else amount_allotted_millions * _AFT_MILLION_EUR_TO_EUR
        ),
        amount_served=(
            None
            if amount_served_millions is None
            else amount_served_millions * _AFT_MILLION_EUR_TO_EUR
        ),
    )


class _AftResultAuctionDates(NamedTuple):
    """Auction and maturity dates for one in-window AFT result column."""

    auction_date: date
    maturity_date: date


def _get_aft_result_auction_dates(
    column: _AftTableColumn,
    *,
    start_date: date,
    end_date: date,
) -> _AftResultAuctionDates | None:
    """Return auction and maturity dates when the column falls in the window."""
    auction_date_text = _get_column_value(column, "auction date")
    if auction_date_text is None:
        return None
    auction_date = _parse_aft_date(auction_date_text)
    if auction_date is None:
        return None
    if auction_date < start_date or auction_date > end_date:
        return None
    maturity_text = _get_column_value(column, "maturity", "échéance")
    maturity_date = (
        _parse_aft_date(maturity_text)
        if maturity_text is not None
        else _estimate_maturity_from_oat_header(column.header, auction_date)
    )
    if maturity_date is None:
        return None
    return _AftResultAuctionDates(
        auction_date=auction_date,
        maturity_date=maturity_date,
    )


def _get_scraped_aft_result_auction(
    column: _AftTableColumn,
    *,
    auction_dates: _AftResultAuctionDates,
) -> ScrapedBondAuction:
    """Build the completed scraped auction payload for one AFT result column."""
    issue_text = _get_column_value(column, "issue", "ligne")
    bond_type = _get_aft_bond_type(column.header, issue_text)
    rates_and_prices = _get_aft_result_rates_and_prices(
        column,
        bond_type=bond_type,
        maturity_date=auction_dates.maturity_date,
    )
    amounts = _get_aft_result_amounts(column)
    # AFT's published ratio uses amount bid / amount served (before NCT2).
    bid_to_cover_allotted = (
        amounts.amount_served
        if amounts.amount_served is not None
        else amounts.amount_allotted
    )
    return ScrapedBondAuction(
        location=LocationChoices("FR"),
        auction_date=auction_dates.auction_date,
        maturity_date=auction_dates.maturity_date,
        security_identifier=_get_aft_security_identifier(
            column,
            auction_date=auction_dates.auction_date,
            maturity_date=auction_dates.maturity_date,
        ),
        announced_tenor_label=_get_aft_tenor_label(column.header, issue_text),
        bond_type=bond_type,
        status=BondAuctionStatusChoices("COMPLETED"),
        announced_amount=_parse_aft_announced_amount(
            _get_column_value(column, "volume announced", "volume annoncé")
        ),
        amount_bid=amounts.amount_bid,
        amount_allotted=amounts.amount_allotted,
        stop_price=rates_and_prices.stop_price,
        average_price=rates_and_prices.average_price,
        low_price=None,
        stop_out_rate_pct=rates_and_prices.stop_out_rate_pct,
        realized_rate_pct=rates_and_prices.realized_rate_pct,
        low_rate_pct=None,
        bid_to_cover=get_bid_to_cover(
            published_bid_to_cover=_parse_aft_number(
                _get_column_value(column, "bid to cover", "taux de couverture")
            ),
            amount_bid=amounts.amount_bid,
            amount_allotted=bid_to_cover_allotted,
        ),
        yield_tail_bps=get_yield_tail_bps(
            stop_out_rate_pct=rates_and_prices.stop_out_rate_pct,
            realized_rate_pct=rates_and_prices.realized_rate_pct,
        ),
    )


def _map_aft_result_column(
    column: _AftTableColumn,
    *,
    start_date: date,
    end_date: date,
) -> ScrapedBondAuction | None:
    """Map one AFT security column into a scraped auction when in range."""
    if _is_inflation_linked_header(column.header):
        return None
    auction_dates = _get_aft_result_auction_dates(
        column,
        start_date=start_date,
        end_date=end_date,
    )
    if auction_dates is None:
        return None
    return _get_scraped_aft_result_auction(column, auction_dates=auction_dates)


def _list_aft_result_auctions_from_html(
    html: str,
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse AFT latest-auctions HTML tables into scraped result auctions."""
    soup = BeautifulSoup(html, "html.parser")
    scraped_auctions: list[ScrapedBondAuction] = []
    for table in soup.find_all("table"):
        if not isinstance(table, Tag):
            continue
        for column in _list_aft_table_columns(table):
            scraped_auction = _map_aft_result_column(
                column,
                start_date=start_date,
                end_date=end_date,
            )
            if scraped_auction is not None:
                scraped_auctions.append(scraped_auction)
    return scraped_auctions


def _list_aft_calendar_auctions_from_html(
    html: str,
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse AFT indicative calendar HTML for scheduled OAT/BTF auction days."""
    soup = BeautifulSoup(html, "html.parser")
    scraped_auctions: list[ScrapedBondAuction] = []
    for row in soup.find_all("tr"):
        if not isinstance(row, Tag):
            continue
        cells = [cell.get_text(" ", strip=True) for cell in row.find_all(["td", "th"])]
        if len(cells) < 2:
            continue
        auction_date = _parse_aft_date(cells[0])
        if auction_date is None:
            continue
        if auction_date < start_date or auction_date > end_date:
            continue
        label = cells[1].strip()
        if label == "" or _is_inflation_linked_header(label):
            continue
        maturity_date = _estimate_maturity_from_oat_header(label, auction_date)
        if maturity_date is None:
            continue
        scraped_auctions.append(
            ScrapedBondAuction(
                location=LocationChoices("FR"),
                auction_date=auction_date,
                maturity_date=maturity_date,
                security_identifier=(
                    f"FR-{auction_date.isoformat()}-"
                    f"{label.replace(' ', '_')}-"
                    f"{maturity_date.isoformat()}"
                ),
                announced_tenor_label=label,
                bond_type=_get_aft_bond_type(label, None),
                status=BondAuctionStatusChoices("SCHEDULED"),
                announced_amount=None,
                amount_bid=None,
                amount_allotted=None,
                stop_price=None,
                average_price=None,
                low_price=None,
                stop_out_rate_pct=None,
                realized_rate_pct=None,
                low_rate_pct=None,
                bid_to_cover=None,
                yield_tail_bps=None,
            )
        )
    return scraped_auctions


def _list_year_months_in_date_window(
    start_date: date,
    end_date: date,
) -> list[tuple[int, int]]:
    """List (year, month) pairs that overlap an inclusive date window."""
    year_months: list[tuple[int, int]] = []
    year = start_date.year
    month = start_date.month
    while (year, month) <= (end_date.year, end_date.month):
        year_months.append((year, month))
        if month == 12:
            year += 1
            month = 1
        else:
            month += 1
    return year_months


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _fetch_aft_page_html(
    url: str,
    form_data_items: tuple[tuple[str, str], ...] = (),
) -> str | None:
    """Fetch an AFT HTML page with Chrome TLS impersonation, or None on HTTP errors.

    'form_data_items' is a tuple of '(name, value)' pairs so '@ttl_cache' keys stay
    hashable. Empty means GET; non-empty posts those fields.
    """
    # Usage of tuple: form field pairs must be hashable for '@ttl_cache'.
    form_data = dict(form_data_items) if form_data_items else None
    for attempt in range(1, _AFT_HTTP_MAX_ATTEMPTS + 1):
        if form_data is None:
            response = curl_requests.get(
                url,
                impersonate="chrome",
                timeout=_AFT_HTTP_TIMEOUT_SECONDS,
            )
        else:
            response = curl_requests.post(
                url,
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


def _merge_scraped_auctions_by_identity(
    scraped_by_identity: dict[tuple[date, str], ScrapedBondAuction],
    scraped_auctions: list[ScrapedBondAuction],
) -> None:
    """Store scraped auctions keyed by auction date and security identifier."""
    for scraped_auction in scraped_auctions:
        scraped_by_identity[
            (scraped_auction["auction_date"], scraped_auction["security_identifier"])
        ] = scraped_auction


def _parse_maturity_date_from_aft_oat_line(line_label: str) -> date | None:
    """Parse maturities such as 'OAT 2% 25 mai 2048' from the history workbook."""
    match = _AFT_OAT_LINE_MATURITY_PATTERN.search(line_label)
    if match is None:
        return None
    month_number = _AFT_FRENCH_MONTH_NUMBER_BY_NAME.get(match.group("month").lower())
    if month_number is None:
        return None
    return date(int(match.group("year")), month_number, int(match.group("day")))


def _get_aft_oat_history_workbook_url(key_figures_html: str) -> str | None:
    """Return the absolute hist_mlt.xlsx URL from the OAT key-figures page."""
    soup = BeautifulSoup(key_figures_html, "html.parser")
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"])
        if _AFT_OAT_HISTORY_XLSX_HREF_PATTERN.search(href) is None:
            continue
        return urljoin(AFT_OAT_KEY_FIGURES_URL, href)
    return None


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _download_aft_oat_history_workbook() -> bytes | None:
    """Download the cumulative OAT/BTAN auction-history workbook, or None on failure."""
    key_figures_html = _fetch_aft_page_html(AFT_OAT_KEY_FIGURES_URL)
    if key_figures_html is None:
        return None
    workbook_url = _get_aft_oat_history_workbook_url(key_figures_html)
    if workbook_url is None:
        logger.warning("AFT OAT key-figures page has no hist_mlt.xlsx link.")
        return None
    response = curl_requests.get(
        workbook_url,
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


def _get_aft_million_eur_as_face_amount(value: _WorkbookCellValue) -> float | None:
    """Convert an AFT workbook volume in millions of euros into face value."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) * _AFT_MILLION_EUR_TO_EUR
    if isinstance(value, str):
        parsed = _parse_aft_number(value)
        if parsed is None:
            return None
        return parsed * _AFT_MILLION_EUR_TO_EUR
    return None


def _get_aft_fraction_as_percent(value: _WorkbookCellValue) -> float | None:
    """Convert workbook fractions (0.0416 rate, 0.9568 price) into percent units."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) * 100.0
    if isinstance(value, str):
        parsed = _parse_aft_number(value)
        if parsed is None:
            return None
        return parsed * 100.0
    return None


def _get_aft_workbook_auction_date(value: _WorkbookCellValue) -> date | None:
    """Read an auction date cell from the OAT history workbook."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _get_aft_announced_amount_from_offer_range(
    offered_min: float | None,
    offered_max: float | None,
) -> float | None:
    """Return the midpoint of the offered range when either bound exists."""
    if offered_min is not None and offered_max is not None:
        return (offered_min + offered_max) / 2.0
    if offered_min is not None:
        return offered_min
    return offered_max


def _get_aft_workbook_bid_to_cover(value: _WorkbookCellValue) -> float | None:
    """Read the published bid-to-cover ratio from the history workbook."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        return _parse_aft_number(value)
    return None


def _map_aft_oat_history_row(
    row: tuple[_WorkbookCellValue, ...],
    *,
    start_date: date,
    end_date: date,
) -> ScrapedBondAuction | None:
    """Map one conventional OAT/BTAN history row into a scraped auction."""
    if len(row) < 14:
        return None
    auction_type = str(row[0] or "").strip().lower()
    if auction_type not in _AFT_CONVENTIONAL_AUCTION_TYPES:
        return None
    auction_date = _get_aft_workbook_auction_date(row[1])
    if auction_date is None or auction_date < start_date or auction_date > end_date:
        return None
    isin = str(row[5] or "").strip().upper()
    if not isin:
        return None
    line_label = str(row[6] or "").strip() or None
    maturity_date = _parse_maturity_date_from_aft_oat_line(line_label or "")
    if maturity_date is None:
        maturity_date = estimate_maturity_date_from_announced_tenor_label(
            auction_date, line_label or "10-Year"
        )
    amount_bid = _get_aft_million_eur_as_face_amount(row[7])
    amount_served = _get_aft_million_eur_as_face_amount(row[8])
    amount_allotted = _get_aft_million_eur_as_face_amount(row[11])
    return ScrapedBondAuction(
        location=LocationChoices("FR"),
        auction_date=auction_date,
        maturity_date=maturity_date,
        security_identifier=isin,
        announced_tenor_label=line_label,
        bond_type=BondAuctionBondTypeChoices.BOND,
        status=BondAuctionStatusChoices("COMPLETED"),
        announced_amount=_get_aft_announced_amount_from_offer_range(
            _get_aft_million_eur_as_face_amount(row[3]),
            _get_aft_million_eur_as_face_amount(row[4]),
        ),
        amount_bid=amount_bid,
        amount_allotted=(
            amount_allotted if amount_allotted is not None else amount_served
        ),
        stop_price=None,
        average_price=_get_aft_fraction_as_percent(row[13]),
        low_price=None,
        # History workbook publishes WA rate/price only — no stop-out / prix limite.
        stop_out_rate_pct=None,
        realized_rate_pct=_get_aft_fraction_as_percent(row[12]),
        low_rate_pct=None,
        bid_to_cover=get_bid_to_cover(
            published_bid_to_cover=_get_aft_workbook_bid_to_cover(row[9]),
            amount_bid=amount_bid,
            amount_allotted=(
                amount_served if amount_served is not None else amount_allotted
            ),
        ),
        yield_tail_bps=None,
    )


def _list_aft_history_workbook_row_values(
    row: tuple[_CellGetValue, ...],
) -> tuple[_WorkbookCellValue, ...]:
    """Keep only scalar cell values from an openpyxl 'values_only' row.

    Openpyxl types those rows as '_CellGetValue', which is wider than
    '_WorkbookCellValue'. Drop anything outside that set so the history mapper
    sees a typed cell tuple.
    """
    return tuple(
        (
            cell_value
            if isinstance(cell_value, (str, int, float, bool, date, datetime))
            or cell_value is None
            else None
        )
        for cell_value in row
    )


def _list_aft_oat_history_auctions_from_workbook(
    workbook_bytes: bytes,
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse conventional OAT/BTAN auctions from the cumulative history workbook."""
    workbook = openpyxl.load_workbook(
        BytesIO(workbook_bytes),
        read_only=True,
        data_only=True,
    )
    try:
        sheet = workbook[workbook.sheetnames[0]]
        scraped_auctions: list[ScrapedBondAuction] = []
        for index, row in enumerate(sheet.iter_rows(values_only=True)):
            if index == 0:
                continue
            scraped_auction = _map_aft_oat_history_row(
                _list_aft_history_workbook_row_values(row),
                start_date=start_date,
                end_date=end_date,
            )
            if scraped_auction is not None:
                scraped_auctions.append(scraped_auction)
        return scraped_auctions
    finally:
        workbook.close()


def _list_aft_oat_history_auctions(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Download and parse the cumulative OAT/BTAN history workbook."""
    workbook_bytes = _download_aft_oat_history_workbook()
    if workbook_bytes is None:
        return []
    return _list_aft_oat_history_auctions_from_workbook(
        workbook_bytes,
        start_date=start_date,
        end_date=end_date,
    )


def _get_aft_html_results_start_date(start_date: date, end_date: date) -> date:
    """Limit flaky month POSTs to the most recent months of the requested window."""
    lookback_month = end_date.month - _AFT_HTML_RESULTS_LOOKBACK_MONTHS
    lookback_year = end_date.year
    while lookback_month <= 0:
        lookback_month += 12
        lookback_year -= 1
    html_start = date(lookback_year, lookback_month, 1)
    if html_start < start_date:
        return start_date
    return html_start


def _merge_aft_html_month_result_auctions(
    scraped_by_identity: dict[tuple[date, str], ScrapedBondAuction],
    *,
    start_date: date,
    end_date: date,
) -> None:
    """Merge recent month-POST result tables into the scraped identity map."""
    html_results_start = _get_aft_html_results_start_date(start_date, end_date)
    for year, month in _list_year_months_in_date_window(html_results_start, end_date):
        results_html = _fetch_aft_page_html(
            AFT_LATEST_AUCTIONS_URL,
            (
                ("period_textfield[month]", str(month)),
                ("period_textfield[year]", str(year)),
                ("op", "ok"),
            ),
        )
        if results_html is not None:
            _merge_scraped_auctions_by_identity(
                scraped_by_identity,
                _list_aft_result_auctions_from_html(
                    results_html,
                    start_date=start_date,
                    end_date=end_date,
                ),
            )
        time.sleep(_AFT_MONTH_FETCH_PAUSE_SECONDS)


def list_aft_bond_auctions(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """List French AFT OAT/BTF auctions in the inclusive date window."""
    if end_date < start_date:
        raise ValueError(
            f"end_date {end_date.isoformat()} is before start_date "
            f"{start_date.isoformat()}."
        )
    scraped_by_identity: dict[tuple[date, str], ScrapedBondAuction] = {}

    # Workbook first (long history, WA fields only); HTML later overwrites with
    # stop-out / prix limite when the month pages are available.
    _merge_scraped_auctions_by_identity(
        scraped_by_identity,
        _list_aft_oat_history_auctions(start_date=start_date, end_date=end_date),
    )

    calendar_html = _fetch_aft_page_html(AFT_AUCTION_CALENDAR_URL)
    if calendar_html is not None:
        _merge_scraped_auctions_by_identity(
            scraped_by_identity,
            _list_aft_calendar_auctions_from_html(
                calendar_html,
                start_date=start_date,
                end_date=end_date,
            ),
        )

    _merge_aft_html_month_result_auctions(
        scraped_by_identity,
        start_date=start_date,
        end_date=end_date,
    )

    # Month POSTs often 503 when AFT is flaky; the default GET page still carries
    # the most recent result tables, so merge those when the window reaches them.
    latest_results_html = _fetch_aft_page_html(AFT_LATEST_AUCTIONS_URL)
    if latest_results_html is not None:
        _merge_scraped_auctions_by_identity(
            scraped_by_identity,
            _list_aft_result_auctions_from_html(
                latest_results_html,
                start_date=start_date,
                end_date=end_date,
            ),
        )

    return list(scraped_by_identity.values())
