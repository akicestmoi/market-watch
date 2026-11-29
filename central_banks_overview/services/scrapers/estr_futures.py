"""Parse ESTR 3M futures prices from the ICE settlement PDF."""

from datetime import date, timedelta
from io import BytesIO
from typing import NamedTuple

from dateutil.relativedelta import relativedelta
from pandas.tseries.offsets import BDay
lazy import pdfplumber

from central_banks_overview.models import (
    CentralBankChoices,
    StirFuturesNameChoices,
    StirFuturesSourceChoices,
)
from central_banks_overview.services.config import MONTH_NUMBER_BY_ABBREVIATION
from central_banks_overview.services.scrapers.common import StirFutures
from core.services.calendar import get_local_today


def _parse_maturity_from_estr_pdf(maturity: str) -> str:
    """Parse maturity from ESTR PDF."""
    if len(maturity) < 5:
        raise ValueError(f"Invalid maturity: {maturity}")
    # ICE prints month as a three-letter abbrev then a two-digit year (e.g. 'Mar25').
    month_str: str = maturity[:3].lower()
    year_str: str = maturity[3:]

    month_number: int | None = MONTH_NUMBER_BY_ABBREVIATION.get(month_str)
    if month_number is None or not year_str.isdigit():
        raise ValueError(f"Invalid maturity: {maturity}")

    return f"{year_str}.{month_number:02d}"


def _get_third_wednesday_of_month(year: int, month: int) -> date:
    """Get the third Wednesday of a given month."""
    first_day: date = date(year=year, month=month, day=1)

    # weekday() returns 0=Monday, 1=Tuesday, 2=Wednesday, etc.
    first_day_weekday: int = first_day.weekday()

    # Calculate days to add to get to the first Wednesday
    # (2 - weekday) % 7 correctly handles all cases:
    # - If weekday <= 2: gives days to add within the week
    # - If weekday > 2: gives days to add to reach next week's Wednesday
    days_to_first_wednesday: int = (2 - first_day_weekday) % 7
    first_wednesday: date = first_day + timedelta(days=days_to_first_wednesday)
    # Third Wednesday is 14 days after the first Wednesday
    third_wednesday: date = first_wednesday + timedelta(days=14)
    return third_wednesday


class _EstrReferenceDates(NamedTuple):
    """ESTR futures accrual window derived from maturity."""

    start: date
    end: date


def calculate_estr_reference_dates(maturity: str) -> _EstrReferenceDates:
    """Calculate ESTR reference start and end dates from maturity.

    Source: https://www.ice.com/products/82908552/Three-Month-ESTR-Indexed-Future
    """
    try:
        # Parse maturity string "YY.MM" to year and month
        parts: list[str] = maturity.split(".")
        if len(parts) != 2:
            raise ValueError(f"Invalid maturity format: {maturity}")

        year_str: str
        month_str: str
        year_str, month_str = parts
        year: int = 2000 + int(year_str)
        month: int = int(month_str)

        if month < 1 or month > 12:
            raise ValueError(f"Invalid month in maturity: {maturity}")

        # Calculate First Accrual Date: Third Wednesday of the delivery month
        first_accrual_date: date = _get_third_wednesday_of_month(year=year, month=month)

        # Calculate Last Accrual Date:
        # Business day prior to the third Wednesday of the third calendar month
        # after the First Accrual Date
        third_month_after: date = first_accrual_date + relativedelta(months=3)
        third_wednesday_third_month: date = _get_third_wednesday_of_month(
            year=third_month_after.year,
            month=third_month_after.month,
        )
        last_accrual_timestamp: date = (third_wednesday_third_month - BDay(n=1)).date()

        return _EstrReferenceDates(
            start=first_accrual_date,
            end=last_accrual_timestamp,
        )

    except (ValueError, IndexError) as parse_error:
        raise ValueError(
            f"Failed to calculate reference dates from maturity {maturity}: "
            f"{parse_error}"
        ) from parse_error


def _list_tables_from_estr_pdf(pdf_file: bytes) -> list[list[list[str | None]]]:
    """Open the settlement PDF and return every extracted table."""
    tables: list[list[list[str | None]]] = []
    try:
        with pdfplumber.open(path_or_fp=BytesIO(initial_bytes=pdf_file)) as pdf_reader:
            for page in pdf_reader.pages:
                extracted_tables: list[list[list[str | None]]] = page.extract_tables()
                if not extracted_tables:
                    continue
                tables.extend(extracted_tables)
    except Exception as parse_error:
        raise ValueError(f"Failed to parse PDF file: {parse_error}") from parse_error
    return tables


def _get_estr_price_from_table_cells(
    table_cells: list[str | None], price_date: date
) -> StirFutures | None:
    """Build one ESTR futures price from an ICE settlement table row, if eligible."""
    # ICE ESTR rows start with product code 'ER3' in the first cell.
    if len(table_cells) < 6 or table_cells[0] != "ER3":
        return None
    # Maturity abbrev sits in the second cell of an ER3 settlement row.
    maturity: str | None = table_cells[1]
    if maturity is None:
        return None
    parsed_maturity: str = _parse_maturity_from_estr_pdf(maturity=maturity)
    # Settlement close is column 6 (0-based index 5) on the ICE table.
    closing_price: str | None = table_cells[5]
    # Volume is column 9 when present; thinner rows are skipped.
    volume_cell: str | None = table_cells[8] if len(table_cells) > 8 else None
    if volume_cell is None:
        return None
    volume: int = int(volume_cell.replace(",", ""))
    first_accrual_date: date
    last_accrual_date: date
    first_accrual_date, last_accrual_date = calculate_estr_reference_dates(
        maturity=parsed_maturity
    )

    if not (
        parsed_maturity
        and closing_price
        and volume > 1000
        and last_accrual_date > get_local_today()
    ):
        return None

    return StirFutures(
        central_bank=CentralBankChoices.ECB,
        short_name=StirFuturesNameChoices.ESTR3M,
        full_name=str(StirFuturesNameChoices.ESTR3M.label),
        maturity=parsed_maturity,
        first_accrual_date=first_accrual_date,
        last_accrual_date=last_accrual_date,
        date=price_date,
        price=float(closing_price),
        source=StirFuturesSourceChoices.PDF,
        comment="Prices extracted from PDF file.",
    )


def extract_estr_prices_from_pdf(
    pdf_file: bytes, price_date: date
) -> list[StirFutures]:
    """Extract ESTR Prices from PDF."""
    tables: list[list[list[str | None]]] = _list_tables_from_estr_pdf(pdf_file=pdf_file)
    stir_futures_prices: list[StirFutures] = []
    for table in tables:
        for table_cells in table:
            estr_price: StirFutures | None = _get_estr_price_from_table_cells(
                table_cells=table_cells, price_date=price_date
            )
            if estr_price is not None:
                stir_futures_prices.append(estr_price)
    return stir_futures_prices
