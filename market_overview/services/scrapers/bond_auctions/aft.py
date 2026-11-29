"""Scrape French OAT and BTF auction results from Agence France Trésor."""

from __future__ import annotations

import logging
import re
import time
from datetime import date, datetime
from io import BytesIO
from typing import NamedTuple

import openpyxl
from bs4 import BeautifulSoup, Tag
from openpyxl.worksheet.worksheet import Worksheet

from core.services.calculations.fixed_income import (
    get_act_360_bill_clean_price_pct_from_rate,
    get_annual_bond_yield_pct_from_clean_price,
)
from market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from market_overview.models.common import LocationChoices
from market_overview.services.config import AFT_LATEST_AUCTIONS_URL
from market_overview.services.scrapers.bond_auctions.common import (
    estimate_maturity_from_oat_header,
    get_aft_bond_type,
    is_inflation_linked_aft_header,
    parse_aft_date,
)
from market_overview.services.scrapers.bond_auctions.downloads import (
    AFT_MONTH_FETCH_PAUSE_SECONDS,
    download_aft_oat_history_workbook,
    fetch_aft_page_html,
    get_aft_html_results_start_date,
    list_year_months_in_date_window,
    merge_scraped_auctions_by_identity,
)
from market_overview.services.scrapers.bond_auctions.schedules import (
    list_aft_scheduled_auctions,
)
from market_overview.services.scrapers.common import (
    ScrapedBondAuction,
    estimate_maturity_date_from_announced_tenor_label,
    get_bid_to_cover,
    get_yield_tail_bps,
)

logger: logging.Logger = logging.getLogger(name=__name__)

type _WorkbookCellValue = str | int | float | bool | date | datetime | None

_AFT_MILLION_EUR_TO_EUR: float = 1_000_000.0
_AFT_ISIN_PATTERN: re.Pattern[str] = re.compile(pattern=r"\bFR[A-Z0-9]{10}\b")
_AFT_VOLUME_RANGE_PATTERN: re.Pattern[str] = re.compile(
    pattern=r"(?P<low>[\d\s.,]+)\s*(?:--|–|-|to)\s*(?P<high>[\d\s.,]+)",
    flags=re.IGNORECASE,
)
_AFT_OAT_COUPON_PATTERN: re.Pattern[str] = re.compile(pattern=r"(\d+(?:[.,]\d+)?)\s*%")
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
_AFT_OAT_LINE_MATURITY_PATTERN: re.Pattern[str] = re.compile(
    pattern=r"(?P<day>\d{1,2})\s+"
    r"(?P<month>janvier|f[eé]vrier|mars|avril|mai|juin|juillet|"
    r"ao[uû]t|septembre|octobre|novembre|d[eé]cembre)\s+"
    r"(?P<year>\d{4})",
    flags=re.IGNORECASE,
)
_AFT_CONVENTIONAL_AUCTION_TYPES: frozenset[str] = frozenset({"adju_lt", "adju_mt"})


class _AftTableColumn(NamedTuple):
    """One security column extracted from an AFT results HTML table."""

    header: str
    # Usage of dict: row label → cell text for that security column.
    values_by_label: dict[str, str]


def _parse_aft_number(raw_text: str | None) -> float | None:
    """Parse an AFT numeric cell that may use spaces or commas as separators."""
    if raw_text is None:
        return None
    cleaned: str = (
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
    elif re.fullmatch(pattern=r"-?\d{1,3}(,\d{3})+", string=cleaned):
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
    range_match: re.Match[str] | None = _AFT_VOLUME_RANGE_PATTERN.search(
        string=raw_text
    )
    if range_match is not None:
        low: float | None = _parse_aft_number(raw_text=range_match.group("low"))
        high: float | None = _parse_aft_number(raw_text=range_match.group("high"))
        if low is None or high is None:
            return None
        return ((low + high) / 2.0) * _AFT_MILLION_EUR_TO_EUR
    amount: float | None = _parse_aft_number(raw_text=raw_text)
    if amount is None:
        return None
    return amount * _AFT_MILLION_EUR_TO_EUR


def _get_aft_tenor_label(header: str, issue_text: str | None) -> str | None:
    """Prefer the BTF issue tenor; otherwise keep a cleaned OAT header."""
    if issue_text:
        cleaned_issue: str = issue_text.strip()
        if cleaned_issue:
            return cleaned_issue
    cleaned_header: str = re.sub(pattern=r"\s+", repl=" ", string=header).strip()
    return cleaned_header or None


def _get_coupon_rate_pct_from_oat_header(header: str) -> float | None:
    """Read the coupon percent from an OAT header such as 'OAT 25/11/2036 3.70%'."""
    match: re.Match[str] | None = _AFT_OAT_COUPON_PATTERN.search(string=header)
    if match is None:
        return None
    return _parse_aft_number(raw_text=match.group(1))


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
    rows: list[Tag] = table.find_all(name="tr")
    if not rows:
        return []
    header_cells: list[Tag] = rows[0].find_all(name=["th", "td"])
    if len(header_cells) < 2:
        return []
    headers: list[str] = [
        cell.get_text(separator=" ", strip=True) for cell in header_cells[1:]
    ]
    columns: list[_AftTableColumn] = [
        _AftTableColumn(header=header, values_by_label={}) for header in headers
    ]
    for row in rows[1:]:
        cells: list[Tag] = row.find_all(name=["th", "td"])
        if len(cells) < 2:
            continue
        label: str = cells[0].get_text(separator=" ", strip=True).lower()
        for column_index, cell in enumerate(cells[1:]):
            if column_index >= len(columns):
                break
            columns[column_index].values_by_label[label] = cell.get_text(
                separator=" ",
                strip=True,
            )
    return columns


def _does_aft_row_label_match_fragment(label: str, fragment: str) -> bool:
    """Return True when 'fragment' is a whole-token match inside an AFT row label."""
    normalized_label: str = label.rstrip("*").strip()
    if normalized_label == fragment:
        return True
    fragment_start: int = normalized_label.find(fragment)
    if fragment_start < 0:
        return False
    before_is_boundary: bool = (
        fragment_start == 0 or normalized_label[fragment_start - 1] == " "
    )
    fragment_end: int = fragment_start + len(fragment)
    after_is_boundary: bool = (
        fragment_end == len(normalized_label) or normalized_label[fragment_end] == " "
    )
    return before_is_boundary and after_is_boundary


def _get_column_value(column: _AftTableColumn, *label_fragments: str) -> str | None:
    """Return the first cell matching fragments in caller order (whole tokens only)."""
    for fragment in label_fragments:
        for label, value in column.values_by_label.items():
            if _does_aft_row_label_match_fragment(label=label, fragment=fragment):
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
    isin_text: str | None = _get_column_value(column, "isin")
    isin_match: re.Match[str] | None = _AFT_ISIN_PATTERN.search(string=isin_text or "")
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
    settlement_date: date | None = parse_aft_date(
        raw_text=_get_column_value(column, "settlement date", "date de règlement") or ""
    )
    return _fill_aft_missing_rates_or_prices(
        bond_type=bond_type,
        settlement_date=settlement_date,
        maturity_date=maturity_date,
        coupon_rate_pct=_get_coupon_rate_pct_from_oat_header(header=column.header),
        stop_price=_parse_aft_number(
            raw_text=_get_column_value(
                column, "stop price", "prix limite", "prix d'arrêt"
            )
        ),
        average_price=_parse_aft_number(
            raw_text=_get_column_value(
                column,
                "weighted average price",
                "prix moyen pondéré",
            )
        ),
        stop_out_rate_pct=_parse_aft_number(
            raw_text=_get_column_value(column, "marginal rate", "taux marginal")
        ),
        realized_rate_pct=_parse_aft_number(
            raw_text=_get_column_value(
                column, "weighted average rate", "taux moyen pondéré"
            )
        ),
    )


def _get_aft_result_amounts(column: _AftTableColumn) -> _AftResultAmounts:
    """Scale AFT million-euro amount cells into euro face values."""
    amount_bid_millions: float | None = _parse_aft_number(
        raw_text=_get_column_value(column, "amount bid", "volume demandé")
    )
    amount_served_millions: float | None = _parse_aft_number(
        raw_text=_get_column_value(column, "amount served", "volume adjugé")
    )
    amount_allotted_millions: float | None = _parse_aft_number(
        raw_text=_get_column_value(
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
    auction_date_text: str | None = _get_column_value(column, "auction date")
    if auction_date_text is None:
        return None
    auction_date: date | None = parse_aft_date(raw_text=auction_date_text)
    if auction_date is None:
        return None
    if auction_date < start_date or auction_date > end_date:
        return None
    maturity_text: str | None = _get_column_value(column, "maturity", "échéance")
    maturity_date: date | None = (
        parse_aft_date(raw_text=maturity_text)
        if maturity_text is not None
        else estimate_maturity_from_oat_header(
            header=column.header, auction_date=auction_date
        )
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
    issue_text: str | None = _get_column_value(column, "issue", "ligne")
    bond_type: BondAuctionBondTypeChoices = get_aft_bond_type(
        header=column.header, issue_text=issue_text
    )
    rates_and_prices: _AftResultRatesAndPrices = _get_aft_result_rates_and_prices(
        column=column,
        bond_type=bond_type,
        maturity_date=auction_dates.maturity_date,
    )
    amounts: _AftResultAmounts = _get_aft_result_amounts(column=column)
    # AFT's published ratio uses amount bid / amount served (before NCT2).
    bid_to_cover_allotted: float | None = (
        amounts.amount_served
        if amounts.amount_served is not None
        else amounts.amount_allotted
    )
    return ScrapedBondAuction(
        location=LocationChoices(value="FR"),
        auction_date=auction_dates.auction_date,
        maturity_date=auction_dates.maturity_date,
        security_identifier=_get_aft_security_identifier(
            column=column,
            auction_date=auction_dates.auction_date,
            maturity_date=auction_dates.maturity_date,
        ),
        announced_tenor_label=_get_aft_tenor_label(
            header=column.header, issue_text=issue_text
        ),
        bond_type=bond_type,
        status=BondAuctionStatusChoices(value="COMPLETED"),
        announced_amount=_parse_aft_announced_amount(
            raw_text=_get_column_value(column, "volume announced", "volume annoncé")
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
                raw_text=_get_column_value(column, "bid to cover", "taux de couverture")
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
    if is_inflation_linked_aft_header(header=column.header):
        return None
    auction_dates: _AftResultAuctionDates | None = _get_aft_result_auction_dates(
        column=column,
        start_date=start_date,
        end_date=end_date,
    )
    if auction_dates is None:
        return None
    return _get_scraped_aft_result_auction(column=column, auction_dates=auction_dates)


def _list_aft_result_auctions_from_html(
    html: str,
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse AFT latest-auctions HTML tables into scraped result auctions."""
    soup: BeautifulSoup = BeautifulSoup(markup=html, features="html.parser")
    scraped_auctions: list[ScrapedBondAuction] = []
    for table in soup.find_all(name="table"):
        if not isinstance(table, Tag):
            continue
        for column in _list_aft_table_columns(table=table):
            scraped_auction: ScrapedBondAuction | None = _map_aft_result_column(
                column=column,
                start_date=start_date,
                end_date=end_date,
            )
            if scraped_auction is not None:
                scraped_auctions.append(scraped_auction)
    return scraped_auctions


def _parse_maturity_date_from_aft_oat_line(line_label: str) -> date | None:
    """Parse maturities such as 'OAT 2% 25 mai 2048' from the history workbook."""
    match: re.Match[str] | None = _AFT_OAT_LINE_MATURITY_PATTERN.search(
        string=line_label
    )
    if match is None:
        return None
    month_number: int | None = _AFT_FRENCH_MONTH_NUMBER_BY_NAME.get(
        match.group("month").lower()
    )
    if month_number is None:
        return None
    return date(
        year=int(match.group("year")), month=month_number, day=int(match.group("day"))
    )


def _get_aft_million_eur_as_face_amount(value: _WorkbookCellValue) -> float | None:
    """Convert an AFT workbook volume in millions of euros into face value."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) * _AFT_MILLION_EUR_TO_EUR
    if isinstance(value, str):
        parsed: float | None = _parse_aft_number(raw_text=value)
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
        parsed: float | None = _parse_aft_number(raw_text=value)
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
        return _parse_aft_number(raw_text=value)
    return None


class _AftHistoryRowAmounts(NamedTuple):
    """Announced / bid / allotted face amounts from one OAT history workbook row."""

    announced_amount: float | None
    amount_bid: float | None
    amount_allotted: float | None
    amount_served: float | None


def _get_aft_history_row_maturity_date(
    *,
    auction_date: date,
    line_label: str | None,
) -> date:
    """Parse maturity from the OAT line label, falling back to a tenor estimate."""
    maturity_date: date | None = _parse_maturity_date_from_aft_oat_line(
        line_label=line_label or ""
    )
    if maturity_date is not None:
        return maturity_date
    return estimate_maturity_date_from_announced_tenor_label(
        auction_date=auction_date, announced_tenor_label=line_label or "10-Year"
    )


def _get_aft_history_row_amounts(
    row: list[_WorkbookCellValue],
) -> _AftHistoryRowAmounts:
    """Read million-euro volume columns from one conventional history workbook row."""
    # Columns 3–4 are the announced offer range in millions of euros.
    offered_min: float | None = _get_aft_million_eur_as_face_amount(value=row[3])
    offered_max: float | None = _get_aft_million_eur_as_face_amount(value=row[4])
    # Columns 7–8 / 11 are competitive bids, amount served, and amount allotted.
    amount_bid: float | None = _get_aft_million_eur_as_face_amount(value=row[7])
    amount_served: float | None = _get_aft_million_eur_as_face_amount(value=row[8])
    amount_allotted: float | None = _get_aft_million_eur_as_face_amount(value=row[11])
    return _AftHistoryRowAmounts(
        announced_amount=_get_aft_announced_amount_from_offer_range(
            offered_min=offered_min,
            offered_max=offered_max,
        ),
        amount_bid=amount_bid,
        amount_allotted=(
            amount_allotted if amount_allotted is not None else amount_served
        ),
        amount_served=amount_served,
    )


def _map_aft_oat_history_row(
    row: list[_WorkbookCellValue],
    *,
    start_date: date,
    end_date: date,
) -> ScrapedBondAuction | None:
    """Map one conventional OAT/BTAN history row into a scraped auction."""
    if len(row) < 14:
        return None
    # Column 0 is the auction-type code used to filter conventional OAT/BTAN rows.
    auction_type: str = str(row[0] or "").strip().lower()
    if auction_type not in _AFT_CONVENTIONAL_AUCTION_TYPES:
        return None
    # Column 1 is the auction date for the history workbook row.
    auction_date: date | None = _get_aft_workbook_auction_date(value=row[1])
    if auction_date is None or auction_date < start_date or auction_date > end_date:
        return None
    # Column 5 is the ISIN that uniquely identifies the security.
    isin: str = str(row[5] or "").strip().upper()
    if not isin:
        return None
    # Column 6 is the OAT line label that embeds maturity and coupon text.
    line_label: str | None = str(row[6] or "").strip() or None
    maturity_date: date = _get_aft_history_row_maturity_date(
        auction_date=auction_date, line_label=line_label
    )
    amounts: _AftHistoryRowAmounts = _get_aft_history_row_amounts(row=row)
    return ScrapedBondAuction(
        location=LocationChoices(value="FR"),
        auction_date=auction_date,
        maturity_date=maturity_date,
        security_identifier=isin,
        announced_tenor_label=line_label,
        bond_type=BondAuctionBondTypeChoices.BOND,
        status=BondAuctionStatusChoices(value="COMPLETED"),
        announced_amount=amounts.announced_amount,
        amount_bid=amounts.amount_bid,
        amount_allotted=amounts.amount_allotted,
        stop_price=None,
        # Column 13 is the weighted-average clean price as a fraction of par.
        average_price=_get_aft_fraction_as_percent(value=row[13]),
        low_price=None,
        # History workbook publishes WA rate/price only — no stop-out / prix limite.
        stop_out_rate_pct=None,
        # Column 12 is the weighted-average rate as a fraction.
        realized_rate_pct=_get_aft_fraction_as_percent(value=row[12]),
        low_rate_pct=None,
        bid_to_cover=get_bid_to_cover(
            # Column 9 is the published bid-to-cover ratio when present.
            published_bid_to_cover=_get_aft_workbook_bid_to_cover(value=row[9]),
            amount_bid=amounts.amount_bid,
            amount_allotted=(
                amounts.amount_served
                if amounts.amount_served is not None
                else amounts.amount_allotted
            ),
        ),
        yield_tail_bps=None,
    )


def _list_aft_history_workbook_row_values(
    row: tuple[object, ...],
) -> list[_WorkbookCellValue]:
    """Keep only scalar cell values from an openpyxl 'values_only' row.

    Openpyxl 'values_only' rows may include types outside '_WorkbookCellValue'.
    Drop anything outside that set so the history mapper sees a typed cell list.
    """
    return [
        (
            cell_value
            if isinstance(cell_value, (str, int, float, bool, date, datetime))
            or cell_value is None
            else None
        )
        for cell_value in row
    ]


def _list_aft_oat_history_auctions_from_workbook(
    workbook_bytes: bytes,
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse conventional OAT/BTAN auctions from the cumulative history workbook."""
    workbook: openpyxl.Workbook = openpyxl.load_workbook(
        filename=BytesIO(initial_bytes=workbook_bytes),
        read_only=True,
        data_only=True,
    )
    try:
        # AFT cumulative history workbooks expose the data sheet as the first tab.
        sheet: Worksheet = workbook[workbook.sheetnames[0]]
        scraped_auctions: list[ScrapedBondAuction] = []
        for index, row in enumerate(sheet.iter_rows(values_only=True)):
            if index == 0:
                continue
            scraped_auction: ScrapedBondAuction | None = _map_aft_oat_history_row(
                row=_list_aft_history_workbook_row_values(row=row),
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
    workbook_bytes: bytes | None = download_aft_oat_history_workbook()
    if workbook_bytes is None:
        return []
    return _list_aft_oat_history_auctions_from_workbook(
        workbook_bytes=workbook_bytes,
        start_date=start_date,
        end_date=end_date,
    )


def _merge_aft_html_month_result_auctions(
    # Usage of dict: keys are (auction_date, tenor) tuples; values are scraped bond auction rows.
    scraped_by_identity: dict[tuple[date, str], ScrapedBondAuction],
    *,
    start_date: date,
    end_date: date,
) -> None:
    """Merge recent month-POST result tables into the scraped identity map."""
    html_results_start: date = get_aft_html_results_start_date(
        start_date=start_date, end_date=end_date
    )
    for year, month in list_year_months_in_date_window(
        start_date=html_results_start, end_date=end_date
    ):
        results_html: str | None = fetch_aft_page_html(
            url=AFT_LATEST_AUCTIONS_URL,
            form_data_items=(
                ("period_textfield[month]", str(month)),
                ("period_textfield[year]", str(year)),
                ("op", "ok"),
            ),
        )
        if results_html is not None:
            merge_scraped_auctions_by_identity(
                scraped_by_identity=scraped_by_identity,
                scraped_auctions=_list_aft_result_auctions_from_html(
                    html=results_html,
                    start_date=start_date,
                    end_date=end_date,
                ),
            )
        time.sleep(AFT_MONTH_FETCH_PAUSE_SECONDS)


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
    # Usage of dict: keys are (auction_date, tenor) tuples; values are scraped bond auction rows.
    scraped_by_identity: dict[tuple[date, str], ScrapedBondAuction] = {}

    # Workbook first (long history, WA fields only); HTML later overwrites with
    # stop-out / prix limite when the month pages are available.
    merge_scraped_auctions_by_identity(
        scraped_by_identity=scraped_by_identity,
        scraped_auctions=_list_aft_oat_history_auctions(
            start_date=start_date, end_date=end_date
        ),
    )

    merge_scraped_auctions_by_identity(
        scraped_by_identity=scraped_by_identity,
        scraped_auctions=list_aft_scheduled_auctions(
            start_date=start_date, end_date=end_date
        ),
    )

    _merge_aft_html_month_result_auctions(
        scraped_by_identity=scraped_by_identity,
        start_date=start_date,
        end_date=end_date,
    )

    latest_results_html: str | None = fetch_aft_page_html(url=AFT_LATEST_AUCTIONS_URL)
    if latest_results_html is not None:
        merge_scraped_auctions_by_identity(
            scraped_by_identity=scraped_by_identity,
            scraped_auctions=_list_aft_result_auctions_from_html(
                html=latest_results_html,
                start_date=start_date,
                end_date=end_date,
            ),
        )

    return list(scraped_by_identity.values())
