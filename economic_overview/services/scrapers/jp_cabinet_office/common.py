"""Shared Cabinet Office CSV/Excel parse helpers."""

import io
import re
from datetime import date
from typing import NamedTuple

import pandas as pd
lazy import openpyxl
lazy from openpyxl.worksheet.worksheet import Worksheet

from economic_overview.services.config.japan_economics import (
    JP_CAO_COFOG_FIRST_DATA_ROW,
    JP_CAO_COFOG_FISCAL_YEAR_ROW,
    JP_CAO_COFOG_OUTLAY_COLUMNS,
    JP_CAO_GGD_QUARTER_START_MONTH_BY_END_MONTH,
    JP_CAO_KAKEI_SA_SHEET_MARKER,
)
from economic_overview.services.scrapers.common import ScrapingResult


class _ParsedCabinetOfficeQuarterLabel(NamedTuple):
    """Quarter start date and tracked year from a Cabinet Office period label."""

    period: date | None
    year: int | None


def _parse_japan_cabinet_office_quarter_label(
    period_label: str,
    current_year: int | None,
) -> _ParsedCabinetOfficeQuarterLabel:
    """Parse a Cabinet Office quarter label, tracking year across table lines."""
    with_year: re.Match[str] | None = re.fullmatch(
        pattern=r"(\d{4})/\s*(\d{1,2})\s*-\s*(\d{1,2})\.?",
        string=period_label,
    )
    if with_year is not None:
        year: int = int(with_year.group(1))
        start_month: int = int(with_year.group(2))
        return _ParsedCabinetOfficeQuarterLabel(
            period=date(year=year, month=start_month, day=1),
            year=year,
        )
    without_year: re.Match[str] | None = re.fullmatch(
        pattern=r"(\d{1,2})\s*-\s*(\d{1,2})\.?",
        string=period_label,
    )
    if without_year is not None and current_year is not None:
        start_month = int(without_year.group(1))
        return _ParsedCabinetOfficeQuarterLabel(
            period=date(year=current_year, month=start_month, day=1),
            year=current_year,
        )
    return _ParsedCabinetOfficeQuarterLabel(period=None, year=current_year)


def _is_missing_cabinet_office_csv_cell(cell_value: object) -> bool:
    """Return True when a pandas CSV cell is empty or float NaN."""
    if cell_value is None:
        return True
    return isinstance(cell_value, float) and bool(pd.isna(cell_value))


def parse_japan_cabinet_office_levels_csv(
    csv_bytes: bytes,
    column_index: int,
) -> list[ScrapingResult]:
    """Parse a Cabinet Office SNA levels CSV column into quarterly results."""
    dataframe: pd.DataFrame = pd.read_csv(
        filepath_or_buffer=io.BytesIO(initial_bytes=csv_bytes),
        encoding="cp932",
        header=None,
    )
    if column_index >= dataframe.shape[1]:
        return []
    economic_data: list[ScrapingResult] = []
    current_year: int | None = None
    for row_index in range(len(dataframe)):
        # Column 0 holds the quarter period label for every SNA levels CSV.
        period_cell: object = dataframe.iloc[row_index, 0]
        value_cell: object = dataframe.iloc[row_index, column_index]
        if _is_missing_cabinet_office_csv_cell(
            cell_value=period_cell
        ) or _is_missing_cabinet_office_csv_cell(cell_value=value_cell):
            continue
        period_label: str = str(period_cell).strip()
        parsed_label: _ParsedCabinetOfficeQuarterLabel = (
            _parse_japan_cabinet_office_quarter_label(
                period_label=period_label,
                current_year=current_year,
            )
        )
        period: date | None = parsed_label.period
        current_year = parsed_label.year
        if period is None:
            continue
        raw_value: str = str(value_cell).strip().replace(",", "")
        try:
            data_value: float = float(raw_value)
        except ValueError:
            continue
        economic_data.append(
            ScrapingResult(period=period, data_value=data_value, comment="")
        )
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


def parse_japan_cabinet_office_ggd_workbook(
    workbook_bytes: bytes,
) -> list[ScrapingResult]:
    """Parse SDDS Plus General Government Gross Debt (Total gross debt) levels."""
    workbook: openpyxl.Workbook = openpyxl.load_workbook(
        filename=io.BytesIO(initial_bytes=workbook_bytes),
        data_only=True,
    )
    worksheet: Worksheet | None = workbook.active
    if worksheet is None:
        return []
    # Row 4 holds the calendar-year headers above each quarterly debt column.
    year_row: list[object] = [cell.value for cell in worksheet[4]]
    # Row 5 holds the quarter end-month headers paired with those years.
    month_row: list[object] = [cell.value for cell in worksheet[5]]
    total_row: list[object] | None = None
    for worksheet_cells in worksheet.iter_rows(
        min_row=6,
        max_row=worksheet.max_row,
        values_only=True,
    ):
        # Column A is the transaction / debt-line label.
        label: object = worksheet_cells[0]
        if isinstance(label, str) and label.strip() == "Total gross debt":
            total_row = list(worksheet_cells)
            break
    if total_row is None:
        return []

    economic_data: list[ScrapingResult] = []
    for column_index in range(1, len(total_row)):
        year_value: object = (
            year_row[column_index] if column_index < len(year_row) else None
        )
        month_value: object = (
            month_row[column_index] if column_index < len(month_row) else None
        )
        debt_value: object = total_row[column_index]
        if not isinstance(year_value, int) or not isinstance(month_value, int):
            continue
        quarter_start_month: int | None = (
            JP_CAO_GGD_QUARTER_START_MONTH_BY_END_MONTH.get(month_value)
        )
        if quarter_start_month is None:
            continue
        if isinstance(debt_value, bool) or not isinstance(debt_value, (int, float)):
            continue
        economic_data.append(
            ScrapingResult(
                period=date(year=year_value, month=quarter_start_month, day=1),
                data_value=float(debt_value),
                comment="",
            )
        )
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


def _parse_japan_cabinet_office_ggo_period_label(period_label: str) -> date | None:
    """Parse an SDDS Plus GGO header like '2015Q1' into the quarter-start date."""
    quarter_match: re.Match[str] | None = re.fullmatch(
        pattern=r"(\d{4})Q([1-4])",
        string=period_label.strip(),
    )
    if quarter_match is None:
        return None
    year: int = int(quarter_match.group(1))
    quarter: int = int(quarter_match.group(2))
    return date(year=year, month=(quarter - 1) * 3 + 1, day=1)


def parse_japan_cabinet_office_ggo_workbook(
    workbook_bytes: bytes,
    row_label: str,
) -> list[ScrapingResult]:
    """Parse one General Government Operations row, skipping 'NA' cells.

    Period headers sit on row 4; the matching transaction label is in column A.
    Non-financial operations can lag the workbook's newest financial quarters.
    """
    workbook: openpyxl.Workbook = openpyxl.load_workbook(
        filename=io.BytesIO(initial_bytes=workbook_bytes),
        data_only=True,
    )
    # First sheet is the SDDS Plus General Government Operations table.
    worksheet: Worksheet = workbook[workbook.sheetnames[0]]
    period_headers: list[object] = list(
        next(worksheet.iter_rows(min_row=4, max_row=4, values_only=True))
    )
    value_row: list[object] | None = None
    for worksheet_cells in worksheet.iter_rows(
        min_row=5,
        max_row=worksheet.max_row,
        values_only=True,
    ):
        # Column A is the GGO transaction label.
        label: object = worksheet_cells[0]
        if isinstance(label, str) and label.strip() == row_label:
            value_row = list(worksheet_cells)
            break
    if value_row is None:
        return []

    economic_data: list[ScrapingResult] = []
    for column_index in range(1, len(value_row)):
        period_label: object = (
            period_headers[column_index] if column_index < len(period_headers) else None
        )
        if not isinstance(period_label, str):
            continue
        period: date | None = _parse_japan_cabinet_office_ggo_period_label(
            period_label=period_label
        )
        flow_value: object = value_row[column_index]
        if period is None:
            continue
        if isinstance(flow_value, bool) or not isinstance(flow_value, (int, float)):
            continue
        economic_data.append(
            ScrapingResult(
                period=period,
                data_value=float(flow_value),
                comment="",
            )
        )
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


def is_japan_cabinet_office_error_result(
    economic_data: list[ScrapingResult],
) -> bool:
    """Return True when 'economic_data' is a single unresolved error result."""
    # A failed scrape returns exactly one empty error result at index 0.
    return (
        len(economic_data) == 1
        and economic_data[0]["period"] is None
        and economic_data[0]["data_value"] is None
    )


def _parse_japan_cabinet_office_cofog_row_key(row_label: str) -> str | None:
    """Return 'Total' or the one-digit COFOG code for a top-level Table 7 label.

    Sub-function labels ('1.  1 Executive ...') keep a second code after the
    first dot, so only labels like '1.  General public services' match.
    """
    label: str = row_label.strip()
    if label == "Total":
        return label
    function_match: re.Match[str] | None = re.match(
        pattern=r"(\d{1,2})\.\s+[A-Za-z]",
        string=label,
    )
    if function_match is None:
        return None
    return function_match.group(1)


def _get_cofog_outlay_from_sheet(
    worksheet: Worksheet,
    row_key: str,
) -> ScrapingResult | None:
    """Return one function's total outlays from a single fiscal-year COFOG sheet."""
    fiscal_year: object = worksheet.cell(
        row=JP_CAO_COFOG_FISCAL_YEAR_ROW,
        column=2,
    ).value
    if isinstance(fiscal_year, bool) or not isinstance(fiscal_year, int):
        return None
    for worksheet_cells in worksheet.iter_rows(
        min_row=JP_CAO_COFOG_FIRST_DATA_ROW,
        max_row=worksheet.max_row,
        values_only=True,
    ):
        # Column A is the COFOG function / sub-function label.
        row_label: object = worksheet_cells[0]
        if not isinstance(row_label, str):
            continue
        if _parse_japan_cabinet_office_cofog_row_key(row_label=row_label) != row_key:
            continue
        outlay_values: list[object] = [
            worksheet_cells[column_index]
            for column_index in JP_CAO_COFOG_OUTLAY_COLUMNS
            if column_index < len(worksheet_cells)
        ]
        numeric_outlay_values: list[float] = [
            float(outlay_value)
            for outlay_value in outlay_values
            if isinstance(outlay_value, (int, float))
            and not isinstance(outlay_value, bool)
        ]
        if not numeric_outlay_values:
            return None
        return ScrapingResult(
            period=date(year=fiscal_year, month=1, day=1),
            data_value=sum(numeric_outlay_values),
            comment="",
        )
    return None


def parse_japan_cabinet_office_cofog_workbook(
    workbook_bytes: bytes,
    row_key: str,
) -> list[ScrapingResult]:
    """Parse one COFOG function's total outlays across every fiscal-year sheet.

    Total outlays sum final consumption, subsidies, social benefits, other
    current transfers, GFCF, changes in inventories, and capital transfers;
    the individual / collective consumption split is not added again. Fiscal
    years are stored on January 1 of the fiscal year's starting calendar year.
    """
    workbook: openpyxl.Workbook = openpyxl.load_workbook(
        filename=io.BytesIO(initial_bytes=workbook_bytes),
        data_only=True,
    )
    economic_data: list[ScrapingResult] = []
    for worksheet in workbook.worksheets:
        outlay_result: ScrapingResult | None = _get_cofog_outlay_from_sheet(
            worksheet=worksheet,
            row_key=row_key,
        )
        if outlay_result is not None:
            economic_data.append(outlay_result)
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


def get_kakei_workbook_path_sort_key(workbook_path: str) -> tuple[int, int, int]:
    """Return release-folder year, workbook year, and quarter for newest-first order."""
    match: re.Match[str] | None = re.fullmatch(
        pattern=r"(\d+)/tables/kakei_(\d+)q([1-4])\.xlsx",
        string=workbook_path,
        flags=re.IGNORECASE,
    )
    if match is None:
        raise ValueError(
            f"Unexpected Japan Cabinet Office kakei workbook path: {workbook_path!r}."
        )
    # Usage of tuple: fixed (release-folder year, workbook year, quarter) sort key.
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def parse_japan_cabinet_office_kakei_workbook(
    workbook_bytes: bytes,
    column_index: int,
) -> list[ScrapingResult]:
    """Parse one SA column from the household disposable-income workbook."""
    workbook: openpyxl.Workbook = openpyxl.load_workbook(
        filename=io.BytesIO(initial_bytes=workbook_bytes),
        data_only=True,
    )
    worksheet: Worksheet | None = next(
        (
            workbook[sheet_name]
            for sheet_name in workbook.sheetnames
            if JP_CAO_KAKEI_SA_SHEET_MARKER in sheet_name
        ),
        None,
    )
    if worksheet is None:
        return []

    economic_data: list[ScrapingResult] = []
    current_year: int | None = None
    for worksheet_cells in worksheet.iter_rows(
        min_row=9,
        max_row=worksheet.max_row,
        values_only=True,
    ):
        # Column A is the household-accounts quarter period label.
        period_label: object = worksheet_cells[0]
        if period_label is None:
            continue
        parsed_label: _ParsedCabinetOfficeQuarterLabel = (
            _parse_japan_cabinet_office_quarter_label(
                period_label=str(period_label).strip(),
                current_year=current_year,
            )
        )
        period: date | None = parsed_label.period
        current_year = parsed_label.year
        if period is None:
            continue
        # openpyxl rows are 0-based; config columns are 1-based Excel indexes.
        value_offset: int = column_index - 1
        if value_offset >= len(worksheet_cells):
            continue
        raw_value: object = worksheet_cells[value_offset]
        if not isinstance(raw_value, (int, float)):
            continue
        economic_data.append(
            ScrapingResult(
                period=period,
                data_value=float(raw_value),
                comment="",
            )
        )
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


def _parse_japan_cabinet_office_shouhi_period(
    period_code: int | float,
) -> date | None:
    """Parse a Consumer Confidence Survey Excel period code into a month start."""
    period_digits: str = str(int(period_code))
    if len(period_digits) < 6:
        return None
    try:
        year: int = int(period_digits[:4])
        # Codes look like '2026101010' / '1982000606'; month is the last two digits.
        month: int = int(period_digits[-2:])
    except ValueError:
        return None
    if month < 1 or month > 12:
        return None
    return date(year=year, month=month, day=1)


def parse_japan_cabinet_office_shouhi_workbook(
    workbook_bytes: bytes,
    column_index: int,
) -> list[ScrapingResult]:
    """Parse one nationwide SA Consumer Confidence Survey column from shouhi2."""
    workbook: openpyxl.Workbook = openpyxl.load_workbook(
        filename=io.BytesIO(initial_bytes=workbook_bytes),
        data_only=True,
        read_only=True,
    )
    # First sheet is the seasonally adjusted Consumer Confidence Survey table.
    worksheet: Worksheet = workbook[workbook.sheetnames[0]]
    economic_data: list[ScrapingResult] = []
    for worksheet_cells in worksheet.iter_rows(
        min_row=7,
        max_col=column_index,
        values_only=True,
    ):
        # Column A is the Consumer Confidence Survey period code.
        period_code: object = worksheet_cells[0]
        if isinstance(period_code, bool) or not isinstance(period_code, (int, float)):
            continue
        period: date | None = _parse_japan_cabinet_office_shouhi_period(
            period_code=period_code
        )
        # Config columns are 1-based Excel indexes; openpyxl tuples are 0-based.
        value_cell: object = worksheet_cells[column_index - 1]
        if period is None or value_cell is None:
            continue
        if isinstance(value_cell, bool) or not isinstance(value_cell, (int, float)):
            continue
        economic_data.append(
            ScrapingResult(period=period, data_value=float(value_cell), comment="")
        )
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


def parse_japan_cabinet_office_di_workbook(
    workbook_bytes: bytes,
    column_index: int,
) -> list[ScrapingResult]:
    """Parse one Composite Index column from the Indexes of Business Conditions file."""
    workbook: openpyxl.Workbook = openpyxl.load_workbook(
        filename=io.BytesIO(initial_bytes=workbook_bytes),
        data_only=True,
        read_only=True,
    )
    # First sheet is '指数 Indexes' with Leading / Coincident / Lagging CI columns.
    worksheet: Worksheet = workbook[workbook.sheetnames[0]]
    economic_data: list[ScrapingResult] = []
    for worksheet_cells in worksheet.iter_rows(
        min_row=7,
        max_col=column_index,
        values_only=True,
    ):
        # Column B is calendar year; column C is month (1–12).
        year_cell: object = worksheet_cells[1] if len(worksheet_cells) > 1 else None
        month_cell: object = worksheet_cells[2] if len(worksheet_cells) > 2 else None
        if isinstance(year_cell, bool) or not isinstance(year_cell, (int, float)):
            continue
        if isinstance(month_cell, bool) or not isinstance(month_cell, (int, float)):
            continue
        year: int = int(year_cell)
        month: int = int(month_cell)
        if month < 1 or month > 12:
            continue
        # Config columns are 1-based Excel indexes; openpyxl tuples are 0-based.
        value_cell: object = worksheet_cells[column_index - 1]
        if value_cell is None:
            continue
        if isinstance(value_cell, bool) or not isinstance(value_cell, (int, float)):
            continue
        economic_data.append(
            ScrapingResult(
                period=date(year=year, month=month, day=1),
                data_value=float(value_cell),
                comment="",
            )
        )
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data
