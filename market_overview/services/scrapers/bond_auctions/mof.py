"""Scrape Japanese government bond and T-bill auctions from the Ministry of Finance."""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Literal, NamedTuple

import requests
import xlrd
from bs4 import BeautifulSoup, Tag
from cachetools.func import ttl_cache
from dateutil.relativedelta import relativedelta
from xlrd import xldate_as_datetime
from xlrd.sheet import Sheet

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from market_overview.models.common import LocationChoices
from market_overview.services.config import (
    MOF_AUCTION_CALENDAR_MONTH_URL_TEMPLATE,
    MOF_JGB_AUCTION_RESULTS_XLS_URL,
    MOF_TBILL_AUCTION_RESULTS_XLS_URL,
)
from market_overview.services.scrapers.common import (
    ScrapedBondAuction,
    estimate_maturity_date_from_announced_tenor_label,
    get_bid_to_cover,
    get_yield_tail_bps,
)

# xlrd worksheet cell values we parse (not full Cell objects).
# Usage of tuple: workbook rows keep cells in column order as a fixed-position sequence.
_WorkbookCellValue = str | float | int | bool | date | datetime | None

logger = logging.getLogger(__name__)

# 億円 (100 million yen) → yen face value.
_MOF_OKU_YEN_TO_YEN = 100_000_000.0
# T-bill Excel amounts are already in billion yen.
_MOF_BILLION_YEN_TO_YEN = 1_000_000_000.0

_SKIP_JGB_SHEET_NAME_FRAGMENTS = (
    "変動",  # floating-rate
    "物価",  # inflation-indexed
    "TB",  # T-bills live in the dedicated workbook
)

_CALENDAR_DATE_PATTERN = re.compile(
    r"(?P<month>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?\s+"
    r"(?P<day>\d{1,2}),\s*(?P<year>\d{4})",
    re.IGNORECASE,
)
# Issue number is optional: late-month rows often stay as bare "2-year" until
# MOF publishes the series number closer to the auction.
_CALENDAR_ISSUE_PATTERN = re.compile(
    r"(?P<label>.+?)(?:\s*\((?P<issue>\d+)\))?\s*$",
    re.IGNORECASE,
)
_SKIP_CALENDAR_LABEL_FRAGMENTS = (
    "liquidity enhancement",
    "inflation",
    "floating",
    "price-competitive",
)


class _MofSheetTenor(NamedTuple):
    """Announced tenor label inferred from a JGB Excel sheet title."""

    announced_tenor_label: str


def _get_xlrd_datemode(workbook: xlrd.Book) -> Literal[0, 1]:
    """Normalize an xlrd workbook datemode to the 0/1 literals xlrd expects."""
    return 0 if workbook.datemode == 0 else 1


def _parse_mof_excel_date(
    raw_value: _WorkbookCellValue,
    *,
    cell_type: int,
    datemode: Literal[0, 1],
) -> date | None:
    """Parse an xlrd auction/maturity cell into a calendar date."""
    if raw_value is None or raw_value == "":
        return None
    if cell_type == xlrd.XL_CELL_DATE and isinstance(raw_value, (int, float)):
        return xldate_as_datetime(raw_value, datemode).date()
    if isinstance(raw_value, datetime):
        return raw_value.date()
    if isinstance(raw_value, date):
        return raw_value
    text = str(raw_value).strip()
    if text == "":
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _parse_mof_float(raw_value: _WorkbookCellValue) -> float | None:
    """Parse an Excel numeric cell into a float."""
    if raw_value is None:
        return None
    if isinstance(raw_value, (int, float)):
        return float(raw_value)
    text = str(raw_value).strip().replace(",", "")
    if text == "" or text == "-":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _convert_mof_amount_unit_to_yen(
    amount_in_source_unit: float | None,
    *,
    yen_per_unit: float,
) -> float | None:
    """Scale an MOF amount column into whole yen face value."""
    if amount_in_source_unit is None:
        return None
    return float(round(amount_in_source_unit * yen_per_unit))


def _get_mof_sheet_tenor(sheet_title: str) -> _MofSheetTenor | None:
    """Read the English tenor label from the JGB sheet title row when present."""
    # MOF titles use ASCII or fullwidth parentheses, e.g. '１０年債（10-year）'.
    match = re.search(r"[\(（]([^)）]+)[\)）]", sheet_title)
    if match is None:
        return None
    label = match.group(1).strip()
    if "floating" in label.lower() or "inflation" in label.lower():
        return None
    return _MofSheetTenor(announced_tenor_label=label)


def _should_skip_jgb_sheet(sheet_name: str) -> bool:
    """Skip floating-rate, inflation-linked, and T-bill sheets in the JGB workbook."""
    return any(fragment in sheet_name for fragment in _SKIP_JGB_SHEET_NAME_FRAGMENTS)


def _get_header_row_index(rows: list[tuple[_WorkbookCellValue, ...]]) -> int | None:
    """Find the English header row that contains 'Auction Date'."""
    for row_index, row in enumerate(rows):
        normalized = [
            str(cell).strip().lower() if cell is not None else "" for cell in row
        ]
        if any(cell == "auction date" for cell in normalized):
            return row_index
    return None


def _get_column_index_by_header(
    header_row: tuple[_WorkbookCellValue, ...],
    *header_names: str,
    skip_headers_containing: tuple[str, ...] = (),
) -> int | None:
    """Return the first matching header column index (case-insensitive contains)."""
    normalized_headers = [
        str(cell).strip().lower() if cell is not None else "" for cell in header_row
    ]
    skip_needles = tuple(fragment.lower() for fragment in skip_headers_containing)
    for header_name in header_names:
        needle = header_name.lower()
        for column_index, header in enumerate(normalized_headers):
            if skip_needles and any(skip in header for skip in skip_needles):
                continue
            if needle in header:
                return column_index
    return None


def _get_optional_float_at_column(
    row: tuple[_WorkbookCellValue, ...],
    column_index: int | None,
) -> float | None:
    """Parse a float from a row when the column index is known."""
    if column_index is None:
        return None
    return _parse_mof_float(row[column_index])


def _estimate_maturity_date_from_tenor_label(
    auction_date: date,
    announced_tenor_label: str,
) -> date:
    """Estimate maturity for calendar-only rows that do not publish a maturity date."""
    return estimate_maturity_date_from_announced_tenor_label(
        auction_date,
        announced_tenor_label,
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _download_workbook(url: str) -> xlrd.Book:
    """Download an MOF .xls workbook into memory."""
    response = requests.get(url, timeout=120)
    if response.status_code >= 400:
        raise ValueError(
            f"MOF auction workbook download failed ({response.status_code}) for {url}."
        )
    return xlrd.open_workbook(file_contents=response.content)


def _list_sheet_rows(sheet: Sheet) -> list[tuple[_WorkbookCellValue, ...]]:
    """Return every row of an xlrd sheet as value tuples."""
    return [
        tuple(
            sheet.cell_value(row_index, column_index)
            for column_index in range(sheet.ncols)
        )
        for row_index in range(sheet.nrows)
    ]


def _get_sheet_cell_type(sheet: Sheet, row_index: int, column_index: int) -> int:
    """Return the xlrd cell type for one sheet coordinate."""
    return sheet.cell_type(row_index, column_index)


class _MofResultSheetColumns(NamedTuple):
    """Column indexes shared by MOF JGB and T-bill result sheets."""

    issue_index: int
    auction_date_index: int
    maturity_date_index: int
    bids_index: int
    accepted_index: int
    offering_index: int | None
    high_yield_index: int | None
    average_yield_index: int | None
    stop_price_index: int | None
    average_price_index: int | None
    maturity_label_index: int | None


def _get_mof_result_sheet_columns(
    header_row: tuple[_WorkbookCellValue, ...],
    *,
    require_offering: bool,
) -> _MofResultSheetColumns | None:
    """Resolve required MOF result-sheet columns from the English header row."""
    issue_index = _get_column_index_by_header(header_row, "issue number")
    auction_date_index = _get_column_index_by_header(header_row, "auction date")
    maturity_date_index = _get_column_index_by_header(header_row, "maturity date")
    bids_index = _get_column_index_by_header(header_row, "amounts of competitive bids")
    accepted_index = _get_column_index_by_header(header_row, "amounts of bids accepted")
    offering_index = _get_column_index_by_header(
        header_row,
        "offering amount",
        "[a+b]",
        "offering",
    )
    if (
        issue_index is None
        or auction_date_index is None
        or maturity_date_index is None
        or bids_index is None
        or accepted_index is None
        or (require_offering and offering_index is None)
    ):
        return None
    return _MofResultSheetColumns(
        issue_index=issue_index,
        auction_date_index=auction_date_index,
        maturity_date_index=maturity_date_index,
        bids_index=bids_index,
        accepted_index=accepted_index,
        offering_index=offering_index,
        high_yield_index=_get_column_index_by_header(
            header_row,
            "yield at the lowest accepted price",
            "highest accepted yield",
            # Avoid 'Price at the Highest Accepted Yield' on uniform-price sheets.
            skip_headers_containing=("price at",),
        ),
        average_yield_index=_get_column_index_by_header(
            header_row,
            "yield at the average price",
        ),
        stop_price_index=_get_column_index_by_header(
            header_row,
            "price at the highest accepted yield",
            "lowest accepted price",
            # Avoid 'Yield at the Lowest Accepted Price' on multiple-price sheets.
            skip_headers_containing=("yield at",),
        ),
        average_price_index=_get_column_index_by_header(
            header_row,
            "weighted average price",
            "average price",
            skip_headers_containing=("yield",),
        ),
        maturity_label_index=_get_column_index_by_header(header_row, "maturity"),
    )


class _MofResultRowAmountsAndRates(NamedTuple):
    """Yen amounts and published rates/prices read from one MOF result row."""

    announced_amount: float | None
    amount_bid: float | None
    amount_allotted: float | None
    stop_price: float | None
    average_price: float | None
    stop_out_rate_pct: float | None
    realized_rate_pct: float | None


def _get_mof_result_row_amounts_and_rates(
    row: tuple[_WorkbookCellValue, ...],
    columns: _MofResultSheetColumns,
    *,
    yen_per_unit: float,
) -> _MofResultRowAmountsAndRates:
    """Scale MOF amount columns to yen and read price/yield cells."""
    return _MofResultRowAmountsAndRates(
        announced_amount=(
            _convert_mof_amount_unit_to_yen(
                _parse_mof_float(row[columns.offering_index]),
                yen_per_unit=yen_per_unit,
            )
            if columns.offering_index is not None
            else None
        ),
        amount_bid=_convert_mof_amount_unit_to_yen(
            _parse_mof_float(row[columns.bids_index]),
            yen_per_unit=yen_per_unit,
        ),
        amount_allotted=_convert_mof_amount_unit_to_yen(
            _parse_mof_float(row[columns.accepted_index]),
            yen_per_unit=yen_per_unit,
        ),
        stop_price=_get_optional_float_at_column(row, columns.stop_price_index),
        average_price=_get_optional_float_at_column(row, columns.average_price_index),
        stop_out_rate_pct=_get_optional_float_at_column(row, columns.high_yield_index),
        realized_rate_pct=_get_optional_float_at_column(
            row,
            columns.average_yield_index,
        ),
    )


class _MofResultRowDates(NamedTuple):
    """Auction and maturity dates for one in-window MOF result row."""

    auction_date: date
    maturity_date: date


def _fill_mof_uniform_price_averages(
    amounts_and_rates: _MofResultRowAmountsAndRates,
) -> _MofResultRowAmountsAndRates:
    """Copy clearing price/yield into average fields when the sheet is uniform-price."""
    # Uniform-price sheets (e.g. 40-year) publish only the clearing price/yield.
    return _MofResultRowAmountsAndRates(
        announced_amount=amounts_and_rates.announced_amount,
        amount_bid=amounts_and_rates.amount_bid,
        amount_allotted=amounts_and_rates.amount_allotted,
        stop_price=amounts_and_rates.stop_price,
        average_price=(
            amounts_and_rates.average_price
            if amounts_and_rates.average_price is not None
            else amounts_and_rates.stop_price
        ),
        stop_out_rate_pct=amounts_and_rates.stop_out_rate_pct,
        realized_rate_pct=(
            amounts_and_rates.realized_rate_pct
            if amounts_and_rates.realized_rate_pct is not None
            else amounts_and_rates.stop_out_rate_pct
        ),
    )


def _get_mof_result_row_dates(
    *,
    sheet: Sheet,
    row: tuple[_WorkbookCellValue, ...],
    row_offset: int,
    columns: _MofResultSheetColumns,
    datemode: Literal[0, 1],
    start_date: date,
    end_date: date,
) -> _MofResultRowDates | None:
    """Parse auction/maturity dates when the row falls inside the date window."""
    auction_date = _parse_mof_excel_date(
        row[columns.auction_date_index],
        cell_type=_get_sheet_cell_type(sheet, row_offset, columns.auction_date_index),
        datemode=datemode,
    )
    maturity_date = _parse_mof_excel_date(
        row[columns.maturity_date_index],
        cell_type=_get_sheet_cell_type(sheet, row_offset, columns.maturity_date_index),
        datemode=datemode,
    )
    if auction_date is None or maturity_date is None:
        return None
    if auction_date < start_date or auction_date > end_date:
        return None
    return _MofResultRowDates(
        auction_date=auction_date,
        maturity_date=maturity_date,
    )


def _get_completed_mof_scraped_auction(
    *,
    row_dates: _MofResultRowDates,
    amounts_and_rates: _MofResultRowAmountsAndRates,
    security_identifier: str,
    announced_tenor_label: str | None,
    bond_type: BondAuctionBondTypeChoices,
) -> ScrapedBondAuction:
    """Build a completed MOF scraped auction from parsed dates and metrics."""
    return ScrapedBondAuction(
        location=LocationChoices("JP"),
        auction_date=row_dates.auction_date,
        maturity_date=row_dates.maturity_date,
        security_identifier=security_identifier,
        announced_tenor_label=announced_tenor_label,
        bond_type=bond_type,
        status=BondAuctionStatusChoices("COMPLETED"),
        announced_amount=amounts_and_rates.announced_amount,
        amount_bid=amounts_and_rates.amount_bid,
        amount_allotted=amounts_and_rates.amount_allotted,
        stop_price=amounts_and_rates.stop_price,
        average_price=amounts_and_rates.average_price,
        low_price=None,
        stop_out_rate_pct=amounts_and_rates.stop_out_rate_pct,
        realized_rate_pct=amounts_and_rates.realized_rate_pct,
        low_rate_pct=None,
        bid_to_cover=get_bid_to_cover(
            published_bid_to_cover=None,
            amount_bid=amounts_and_rates.amount_bid,
            amount_allotted=amounts_and_rates.amount_allotted,
        ),
        yield_tail_bps=get_yield_tail_bps(
            stop_out_rate_pct=amounts_and_rates.stop_out_rate_pct,
            realized_rate_pct=amounts_and_rates.realized_rate_pct,
        ),
    )


def _get_scraped_auction_from_mof_result_row(
    *,
    sheet: Sheet,
    row: tuple[_WorkbookCellValue, ...],
    row_offset: int,
    columns: _MofResultSheetColumns,
    datemode: Literal[0, 1],
    start_date: date,
    end_date: date,
    yen_per_unit: float,
    security_identifier: str,
    announced_tenor_label: str | None,
    bond_type: BondAuctionBondTypeChoices,
) -> ScrapedBondAuction | None:
    """Map one MOF result row into a scraped auction when it falls in range."""
    row_dates = _get_mof_result_row_dates(
        sheet=sheet,
        row=row,
        row_offset=row_offset,
        columns=columns,
        datemode=datemode,
        start_date=start_date,
        end_date=end_date,
    )
    if row_dates is None:
        return None
    return _get_completed_mof_scraped_auction(
        row_dates=row_dates,
        amounts_and_rates=_fill_mof_uniform_price_averages(
            _get_mof_result_row_amounts_and_rates(
                row,
                columns,
                yen_per_unit=yen_per_unit,
            )
        ),
        security_identifier=security_identifier,
        announced_tenor_label=announced_tenor_label,
        bond_type=bond_type,
    )


def _list_auctions_from_jgb_sheet(
    sheet: Sheet,
    *,
    datemode: Literal[0, 1],
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse one conventional JGB sheet into scraped auctions inside the window."""
    title = str(sheet.cell_value(0, 1) or sheet.name)
    sheet_tenor = _get_mof_sheet_tenor(title)
    if sheet_tenor is None and _should_skip_jgb_sheet(sheet.name):
        return []
    if sheet_tenor is None:
        sheet_tenor = _MofSheetTenor(announced_tenor_label=sheet.name.strip())

    rows = _list_sheet_rows(sheet)
    header_row_index = _get_header_row_index(rows)
    if header_row_index is None:
        return []
    columns = _get_mof_result_sheet_columns(
        rows[header_row_index],
        require_offering=True,
    )
    if columns is None:
        return []

    scraped_auctions: list[ScrapedBondAuction] = []
    for row_offset, row in enumerate(
        rows[header_row_index + 1 :], start=header_row_index + 1
    ):
        issue_number = _parse_mof_float(row[columns.issue_index])
        if issue_number is None:
            continue
        scraped_auction = _get_scraped_auction_from_mof_result_row(
            sheet=sheet,
            row=row,
            row_offset=row_offset,
            columns=columns,
            datemode=datemode,
            start_date=start_date,
            end_date=end_date,
            yen_per_unit=_MOF_OKU_YEN_TO_YEN,
            security_identifier=(
                f"JGB-{sheet_tenor.announced_tenor_label}-{int(issue_number)}"
            ),
            announced_tenor_label=sheet_tenor.announced_tenor_label,
            bond_type=BondAuctionBondTypeChoices("BOND"),
        )
        if scraped_auction is not None:
            scraped_auctions.append(scraped_auction)
    return scraped_auctions


def _list_auctions_from_tbill_sheet(
    sheet: Sheet,
    *,
    datemode: Literal[0, 1],
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse one T-bill fiscal-year sheet into scraped auctions inside the window."""
    rows = _list_sheet_rows(sheet)
    header_row_index = _get_header_row_index(rows)
    if header_row_index is None:
        return []
    columns = _get_mof_result_sheet_columns(
        rows[header_row_index],
        require_offering=False,
    )
    if columns is None:
        return []

    scraped_auctions: list[ScrapedBondAuction] = []
    for row_offset, row in enumerate(
        rows[header_row_index + 1 :], start=header_row_index + 1
    ):
        issue_number = _parse_mof_float(row[columns.issue_index])
        if issue_number is None:
            continue
        maturity_label = (
            str(row[columns.maturity_label_index]).strip()
            if columns.maturity_label_index is not None
            and row[columns.maturity_label_index] not in ("", None)
            else None
        )
        scraped_auction = _get_scraped_auction_from_mof_result_row(
            sheet=sheet,
            row=row,
            row_offset=row_offset,
            columns=columns,
            datemode=datemode,
            start_date=start_date,
            end_date=end_date,
            yen_per_unit=_MOF_BILLION_YEN_TO_YEN,
            security_identifier=f"TBILL-{int(issue_number)}",
            announced_tenor_label=maturity_label,
            bond_type=BondAuctionBondTypeChoices("ZERO_COUPON"),
        )
        if scraped_auction is not None:
            scraped_auctions.append(scraped_auction)
    return scraped_auctions


def _list_mof_result_auctions(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse JGB and T-bill historical result workbooks for the date window."""
    scraped_auctions: list[ScrapedBondAuction] = []
    jgb_workbook = _download_workbook(MOF_JGB_AUCTION_RESULTS_XLS_URL)
    for sheet_name in jgb_workbook.sheet_names():
        if _should_skip_jgb_sheet(sheet_name):
            continue
        scraped_auctions.extend(
            _list_auctions_from_jgb_sheet(
                jgb_workbook.sheet_by_name(sheet_name),
                datemode=_get_xlrd_datemode(jgb_workbook),
                start_date=start_date,
                end_date=end_date,
            )
        )
    tbill_workbook = _download_workbook(MOF_TBILL_AUCTION_RESULTS_XLS_URL)
    for sheet_name in tbill_workbook.sheet_names():
        scraped_auctions.extend(
            _list_auctions_from_tbill_sheet(
                tbill_workbook.sheet_by_name(sheet_name),
                datemode=_get_xlrd_datemode(tbill_workbook),
                start_date=start_date,
                end_date=end_date,
            )
        )
    return scraped_auctions


def _parse_mof_calendar_date(raw_text: str) -> date | None:
    """Parse MOF calendar cells like 'Apr. 2, 2026'."""
    match = _CALENDAR_DATE_PATTERN.search(raw_text)
    if match is None:
        return None
    return datetime.strptime(
        f"{match.group('month')} {match.group('day')} {match.group('year')}",
        "%b %d %Y",
    ).date()


def _should_skip_mof_calendar_label(label: str) -> bool:
    """Skip liquidity-enhancement, inflation-linked, and floating calendar lines."""
    normalized = label.lower()
    return any(fragment in normalized for fragment in _SKIP_CALENDAR_LABEL_FRAGMENTS)


def _list_mof_calendar_month_urls(start_date: date, end_date: date) -> list[str]:
    """Build monthly English calendar URLs covering the inclusive date window."""
    urls: list[str] = []
    cursor = date(start_date.year, start_date.month, 1)
    end_month = date(end_date.year, end_date.month, 1)
    while cursor <= end_month:
        urls.append(
            MOF_AUCTION_CALENDAR_MONTH_URL_TEMPLATE.format(
                yy=f"{cursor.year % 100:02d}",
                mm=f"{cursor.month:02d}",
            )
        )
        cursor += relativedelta(months=1)
    return urls


class _MofCalendarIssueIdentity(NamedTuple):
    """Security identity parsed from one MOF calendar issue cell."""

    security_identifier: str
    announced_tenor_label: str
    bond_type: BondAuctionBondTypeChoices


def _get_mof_calendar_issue_identity(
    issue_cell: str,
) -> _MofCalendarIssueIdentity | None:
    """Parse the security id, tenor label, and bond type from a calendar issue cell."""
    if _should_skip_mof_calendar_label(issue_cell):
        return None
    # Borrowing-section rows put another calendar date in the issue column.
    if _parse_mof_calendar_date(issue_cell) is not None:
        return None
    issue_match = _CALENDAR_ISSUE_PATTERN.search(issue_cell)
    if issue_match is None:
        return None
    announced_tenor_label = issue_match.group("label").strip()
    if not announced_tenor_label:
        return None
    issue_number = (issue_match.group("issue") or "").strip() or None
    is_treasury_bill = "treasury discount bills" in announced_tenor_label.lower()
    if is_treasury_bill:
        tenor_part = announced_tenor_label.split("(")[0].strip()
        # Keep the maturity fragment inside parentheses when present, e.g. 3-month.
        maturity_match = re.search(
            r"\(([^)]+)\)", announced_tenor_label, flags=re.IGNORECASE
        )
        announced_tenor_label = (
            maturity_match.group(1).strip()
            if maturity_match is not None
            else tenor_part
        )
        if issue_number is not None:
            security_identifier = f"TBILL-{issue_number}"
        else:
            security_identifier = f"TBILL-{announced_tenor_label}"
        bond_type = BondAuctionBondTypeChoices("ZERO_COUPON")
    else:
        if issue_number is not None:
            security_identifier = f"JGB-{announced_tenor_label}-{issue_number}"
        else:
            security_identifier = f"JGB-{announced_tenor_label}"
        bond_type = BondAuctionBondTypeChoices("BOND")
    return _MofCalendarIssueIdentity(
        security_identifier=security_identifier,
        announced_tenor_label=announced_tenor_label,
        bond_type=bond_type,
    )


def _get_scheduled_auction_from_mof_calendar_cells(
    cells: list[str],
    *,
    start_date: date,
    end_date: date,
) -> ScrapedBondAuction | None:
    """Map one MOF calendar table row into a scheduled auction when in range."""
    if len(cells) < 2:
        return None
    auction_date = _parse_mof_calendar_date(cells[0])
    if auction_date is None:
        return None
    if auction_date < start_date or auction_date > end_date:
        return None
    issue_identity = _get_mof_calendar_issue_identity(cells[1])
    if issue_identity is None:
        return None
    return ScrapedBondAuction(
        location=LocationChoices("JP"),
        auction_date=auction_date,
        maturity_date=_estimate_maturity_date_from_tenor_label(
            auction_date,
            issue_identity.announced_tenor_label,
        ),
        security_identifier=issue_identity.security_identifier,
        announced_tenor_label=issue_identity.announced_tenor_label,
        bond_type=issue_identity.bond_type,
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


def _list_mof_calendar_auctions_from_html(
    html: str,
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse one MOF monthly calendar HTML page into scheduled auctions."""
    soup = BeautifulSoup(html, "html.parser")
    scraped_auctions: list[ScrapedBondAuction] = []
    for row in soup.find_all("tr"):
        if not isinstance(row, Tag):
            continue
        scraped_auction = _get_scheduled_auction_from_mof_calendar_cells(
            [cell.get_text(" ", strip=True) for cell in row.find_all(["td", "th"])],
            start_date=start_date,
            end_date=end_date,
        )
        if scraped_auction is not None:
            scraped_auctions.append(scraped_auction)
    return scraped_auctions


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _fetch_mof_calendar_page_html(url: str) -> str | None:
    """Fetch one MOF monthly calendar HTML page, or None on HTTP errors."""
    response = requests.get(url, timeout=60)
    if response.status_code >= 400:
        logger.warning("Skipping MOF calendar page %s (%s).", url, response.status_code)
        return None
    return response.text


def _list_mof_calendar_auctions(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Fetch MOF monthly calendars that overlap the inclusive date window."""
    scraped_auctions: list[ScrapedBondAuction] = []
    for url in _list_mof_calendar_month_urls(start_date, end_date):
        calendar_html = _fetch_mof_calendar_page_html(url)
        if calendar_html is None:
            continue
        scraped_auctions.extend(
            _list_mof_calendar_auctions_from_html(
                calendar_html,
                start_date=start_date,
                end_date=end_date,
            )
        )
    return scraped_auctions


def list_mof_bond_auctions(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """List Japan MOF conventional JGB and T-bill auctions in the date window."""
    if end_date < start_date:
        raise ValueError(
            f"end_date {end_date.isoformat()} is before start_date "
            f"{start_date.isoformat()}."
        )
    # Results first so completed fields win when the same identity also appears
    # on a calendar scrape in the same run (service upsert merges carefully).
    scraped_by_identity: dict[tuple[date, str], ScrapedBondAuction] = {}
    for scraped_auction in _list_mof_calendar_auctions(
        start_date=start_date,
        end_date=end_date,
    ):
        scraped_by_identity[
            (scraped_auction["auction_date"], scraped_auction["security_identifier"])
        ] = scraped_auction
    for scraped_auction in _list_mof_result_auctions(
        start_date=start_date,
        end_date=end_date,
    ):
        scraped_by_identity[
            (scraped_auction["auction_date"], scraped_auction["security_identifier"])
        ] = scraped_auction
    return list(scraped_by_identity.values())
