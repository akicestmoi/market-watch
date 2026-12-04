"""Scrape Japan MOF JGB and T-bill auction results."""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Literal, NamedTuple

import xlrd
from xlrd import xldate_as_datetime
from xlrd.sheet import Sheet

from bond_market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from bond_market_overview.services.config import (
    MOF_JGB_AUCTION_RESULTS_XLS_URL,
    MOF_TBILL_AUCTION_RESULTS_XLS_URL,
)
from bond_market_overview.services.scrapers.bond_auctions.common import (
    ScrapedBondAuction,
    get_bid_to_cover,
    get_yield_tail_bps,
)
from bond_market_overview.services.scrapers.bond_auctions.downloads import (
    download_mof_workbook,
)
from bond_market_overview.services.scrapers.bond_auctions.schedules import (
    list_mof_calendar_auctions,
)
from market_overview.models.common import LocationChoices

type _WorkbookCellValue = float | str | None

logger: logging.Logger = logging.getLogger(name=__name__)

# 億円 (100 million yen) → yen face value.
_MOF_OKU_YEN_TO_YEN: float = 100_000_000.0
# T-bill Excel amounts are already in billion yen.
_MOF_BILLION_YEN_TO_YEN: float = 1_000_000_000.0

_SKIP_JGB_SHEET_NAME_FRAGMENTS: tuple[str, ...] = (
    "変動",  # floating-rate
    "物価",  # inflation-indexed
    "TB",  # T-bills live in the dedicated workbook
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
        return xldate_as_datetime(xldate=raw_value, datemode=datemode).date()
    if isinstance(raw_value, datetime):
        return raw_value.date()
    if isinstance(raw_value, date):
        return raw_value
    text: str = str(raw_value).strip()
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
    text: str = str(raw_value).strip().replace(",", "")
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
    return float(round(number=amount_in_source_unit * yen_per_unit))


def _get_mof_sheet_tenor(sheet_title: str) -> _MofSheetTenor | None:
    """Read the English tenor label from the JGB sheet title row when present."""
    # MOF titles use ASCII or fullwidth parentheses, e.g. '１０年債（10-year）'.
    match: re.Match[str] | None = re.search(
        pattern=r"[\(（]([^)）]+)[\)）]", string=sheet_title
    )
    if match is None:
        return None
    label: str = match.group(1).strip()
    if "floating" in label.lower() or "inflation" in label.lower():
        return None
    return _MofSheetTenor(announced_tenor_label=label)


def _should_skip_jgb_sheet(sheet_name: str) -> bool:
    """Skip floating-rate, inflation-linked, and T-bill sheets in the JGB workbook."""
    return any(fragment in sheet_name for fragment in _SKIP_JGB_SHEET_NAME_FRAGMENTS)


def _get_header_row_index(rows: list[tuple[_WorkbookCellValue, ...]]) -> int | None:
    """Find the English header row that contains 'Auction Date'."""
    for row_index, row in enumerate(rows):
        normalized: list[str] = [
            str(cell).strip().lower() if cell is not None else "" for cell in row
        ]
        if any(cell == "auction date" for cell in normalized):
            return row_index
    return None


def _get_column_index_by_header(
    *,
    header_row: tuple[_WorkbookCellValue, ...],
    header_names: tuple[str, ...],
    skip_headers_containing: tuple[str, ...] = (),
) -> int | None:
    """Return the first matching header column index (case-insensitive contains)."""
    normalized_headers: list[str] = [
        str(cell).strip().lower() if cell is not None else "" for cell in header_row
    ]
    skip_needles: tuple[str, ...] = tuple(
        fragment.lower() for fragment in skip_headers_containing
    )
    for header_name in header_names:
        needle: str = header_name.lower()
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
    return _parse_mof_float(raw_value=row[column_index])


def _list_sheet_rows(sheet: Sheet) -> list[tuple[_WorkbookCellValue, ...]]:
    """Return every row of an xlrd sheet as value tuples."""
    return [
        tuple(
            sheet.cell_value(rowx=row_index, colx=column_index)
            for column_index in range(sheet.ncols)
        )
        for row_index in range(sheet.nrows)
    ]


def _get_sheet_cell_type(sheet: Sheet, row_index: int, column_index: int) -> int:
    """Return the xlrd cell type for one sheet coordinate."""
    return sheet.cell_type(rowx=row_index, colx=column_index)


class _MofOptionalResultSheetColumns(NamedTuple):
    """Optional yield, price, and maturity-label column indexes on MOF result sheets."""

    high_yield_index: int | None
    average_yield_index: int | None
    stop_price_index: int | None
    average_price_index: int | None
    maturity_label_index: int | None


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


def _get_mof_optional_result_sheet_columns(
    header_row: tuple[_WorkbookCellValue, ...],
) -> _MofOptionalResultSheetColumns:
    """Resolve optional yield, price, and maturity-label columns from a header row."""
    return _MofOptionalResultSheetColumns(
        high_yield_index=_get_column_index_by_header(
            header_row=header_row,
            header_names=(
                "yield at the lowest accepted price",
                "highest accepted yield",
            ),
            # Avoid 'Price at the Highest Accepted Yield' on uniform-price sheets.
            skip_headers_containing=("price at",),
        ),
        average_yield_index=_get_column_index_by_header(
            header_row=header_row,
            header_names=("yield at the average price",),
        ),
        stop_price_index=_get_column_index_by_header(
            header_row=header_row,
            header_names=(
                "price at the highest accepted yield",
                "lowest accepted price",
            ),
            # Avoid 'Yield at the Lowest Accepted Price' on multiple-price sheets.
            skip_headers_containing=("yield at",),
        ),
        average_price_index=_get_column_index_by_header(
            header_row=header_row,
            header_names=("weighted average price", "average price"),
            skip_headers_containing=("yield",),
        ),
        maturity_label_index=_get_column_index_by_header(
            header_row=header_row,
            header_names=("maturity",),
        ),
    )


class _MofRequiredResultSheetColumns(NamedTuple):
    """Required column indexes shared by MOF JGB and T-bill result sheets."""

    issue_index: int
    auction_date_index: int
    maturity_date_index: int
    bids_index: int
    accepted_index: int
    offering_index: int | None


def _get_mof_required_result_sheet_columns(
    header_row: tuple[_WorkbookCellValue, ...],
    *,
    require_offering: bool,
) -> _MofRequiredResultSheetColumns | None:
    """Resolve required MOF result-sheet columns from the English header row."""
    issue_index: int | None = _get_column_index_by_header(
        header_row=header_row, header_names=("issue number",)
    )
    auction_date_index: int | None = _get_column_index_by_header(
        header_row=header_row, header_names=("auction date",)
    )
    maturity_date_index: int | None = _get_column_index_by_header(
        header_row=header_row, header_names=("maturity date",)
    )
    bids_index: int | None = _get_column_index_by_header(
        header_row=header_row,
        header_names=("amounts of competitive bids",),
    )
    accepted_index: int | None = _get_column_index_by_header(
        header_row=header_row,
        header_names=("amounts of bids accepted",),
    )
    offering_index: int | None = _get_column_index_by_header(
        header_row=header_row,
        header_names=("offering amount", "[a+b]", "offering"),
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
    return _MofRequiredResultSheetColumns(
        issue_index=issue_index,
        auction_date_index=auction_date_index,
        maturity_date_index=maturity_date_index,
        bids_index=bids_index,
        accepted_index=accepted_index,
        offering_index=offering_index,
    )


def _get_mof_result_sheet_columns(
    header_row: tuple[_WorkbookCellValue, ...],
    *,
    require_offering: bool,
) -> _MofResultSheetColumns | None:
    """Resolve required and optional MOF result-sheet columns from the header row."""
    required: _MofRequiredResultSheetColumns | None = (
        _get_mof_required_result_sheet_columns(
            header_row=header_row, require_offering=require_offering
        )
    )
    if required is None:
        return None
    optional: _MofOptionalResultSheetColumns = _get_mof_optional_result_sheet_columns(
        header_row=header_row
    )
    return _MofResultSheetColumns(
        issue_index=required.issue_index,
        auction_date_index=required.auction_date_index,
        maturity_date_index=required.maturity_date_index,
        bids_index=required.bids_index,
        accepted_index=required.accepted_index,
        offering_index=required.offering_index,
        high_yield_index=optional.high_yield_index,
        average_yield_index=optional.average_yield_index,
        stop_price_index=optional.stop_price_index,
        average_price_index=optional.average_price_index,
        maturity_label_index=optional.maturity_label_index,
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
                amount_in_source_unit=_parse_mof_float(
                    raw_value=row[columns.offering_index]
                ),
                yen_per_unit=yen_per_unit,
            )
            if columns.offering_index is not None
            else None
        ),
        amount_bid=_convert_mof_amount_unit_to_yen(
            amount_in_source_unit=_parse_mof_float(raw_value=row[columns.bids_index]),
            yen_per_unit=yen_per_unit,
        ),
        amount_allotted=_convert_mof_amount_unit_to_yen(
            amount_in_source_unit=_parse_mof_float(
                raw_value=row[columns.accepted_index]
            ),
            yen_per_unit=yen_per_unit,
        ),
        stop_price=_get_optional_float_at_column(
            row=row, column_index=columns.stop_price_index
        ),
        average_price=_get_optional_float_at_column(
            row=row, column_index=columns.average_price_index
        ),
        stop_out_rate_pct=_get_optional_float_at_column(
            row=row, column_index=columns.high_yield_index
        ),
        realized_rate_pct=_get_optional_float_at_column(
            row=row,
            column_index=columns.average_yield_index,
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
    auction_date: date | None = _parse_mof_excel_date(
        raw_value=row[columns.auction_date_index],
        cell_type=_get_sheet_cell_type(
            sheet=sheet, row_index=row_offset, column_index=columns.auction_date_index
        ),
        datemode=datemode,
    )
    maturity_date: date | None = _parse_mof_excel_date(
        raw_value=row[columns.maturity_date_index],
        cell_type=_get_sheet_cell_type(
            sheet=sheet, row_index=row_offset, column_index=columns.maturity_date_index
        ),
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
        location=LocationChoices(value="JP"),
        auction_date=row_dates.auction_date,
        maturity_date=row_dates.maturity_date,
        security_identifier=security_identifier,
        announced_tenor_label=announced_tenor_label,
        bond_type=bond_type,
        status=BondAuctionStatusChoices(value="COMPLETED"),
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
    row_dates: _MofResultRowDates | None = _get_mof_result_row_dates(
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
            amounts_and_rates=_get_mof_result_row_amounts_and_rates(
                row=row,
                columns=columns,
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
    title: str = str(sheet.cell_value(0, 1) or sheet.name)
    sheet_tenor: _MofSheetTenor | None = _get_mof_sheet_tenor(sheet_title=title)
    if sheet_tenor is None and _should_skip_jgb_sheet(sheet_name=sheet.name):
        return []
    if sheet_tenor is None:
        sheet_tenor = _MofSheetTenor(announced_tenor_label=sheet.name.strip())

    rows: list[tuple[_WorkbookCellValue, ...]] = _list_sheet_rows(sheet=sheet)
    header_row_index: int | None = _get_header_row_index(rows=rows)
    if header_row_index is None:
        return []
    columns: _MofResultSheetColumns | None = _get_mof_result_sheet_columns(
        header_row=rows[header_row_index],
        require_offering=True,
    )
    if columns is None:
        return []

    scraped_auctions: list[ScrapedBondAuction] = []
    for row_offset, row in enumerate(
        rows[header_row_index + 1 :], start=header_row_index + 1
    ):
        issue_number: float | None = _parse_mof_float(
            raw_value=row[columns.issue_index]
        )
        if issue_number is None:
            continue
        scraped_auction: ScrapedBondAuction | None = (
            _get_scraped_auction_from_mof_result_row(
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
                bond_type=BondAuctionBondTypeChoices(value="BOND"),
            )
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
    rows: list[tuple[_WorkbookCellValue, ...]] = _list_sheet_rows(sheet=sheet)
    header_row_index: int | None = _get_header_row_index(rows=rows)
    if header_row_index is None:
        return []
    columns: _MofResultSheetColumns | None = _get_mof_result_sheet_columns(
        header_row=rows[header_row_index],
        require_offering=False,
    )
    if columns is None:
        return []

    scraped_auctions: list[ScrapedBondAuction] = []
    for row_offset, row in enumerate(
        rows[header_row_index + 1 :], start=header_row_index + 1
    ):
        issue_number: float | None = _parse_mof_float(
            raw_value=row[columns.issue_index]
        )
        if issue_number is None:
            continue
        maturity_label: str | None = (
            str(row[columns.maturity_label_index]).strip()
            if columns.maturity_label_index is not None
            and row[columns.maturity_label_index] not in ("", None)
            else None
        )
        scraped_auction: ScrapedBondAuction | None = (
            _get_scraped_auction_from_mof_result_row(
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
                bond_type=BondAuctionBondTypeChoices(value="ZERO_COUPON"),
            )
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
    jgb_workbook: xlrd.Book = download_mof_workbook(url=MOF_JGB_AUCTION_RESULTS_XLS_URL)
    for sheet_name in jgb_workbook.sheet_names():
        if _should_skip_jgb_sheet(sheet_name=sheet_name):
            continue
        scraped_auctions.extend(
            _list_auctions_from_jgb_sheet(
                sheet=jgb_workbook.sheet_by_name(sheet_name),
                datemode=_get_xlrd_datemode(workbook=jgb_workbook),
                start_date=start_date,
                end_date=end_date,
            )
        )
    tbill_workbook: xlrd.Book = download_mof_workbook(
        url=MOF_TBILL_AUCTION_RESULTS_XLS_URL
    )
    for sheet_name in tbill_workbook.sheet_names():
        scraped_auctions.extend(
            _list_auctions_from_tbill_sheet(
                sheet=tbill_workbook.sheet_by_name(sheet_name),
                datemode=_get_xlrd_datemode(workbook=tbill_workbook),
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
    # Usage of dict: keys are (auction_date, tenor) tuples; values are scraped bond auction rows.
    scraped_by_identity: dict[tuple[date, str], ScrapedBondAuction] = {}
    for scraped_auction in list_mof_calendar_auctions(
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
