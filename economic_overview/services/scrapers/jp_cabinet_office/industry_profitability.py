"""Scrape ESRI nominal GVA by economic activity for industry profitability."""

import csv
import logging
import re
from datetime import date
from typing import Literal, NamedTuple, TypedDict

import requests
from cachetools.func import ttl_cache

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from economic_overview.services.config.industry_profitability import (
    ESRI_GVA_TEN_OKU_YEN_TO_MILLION,
    INDUSTRY_PROFITABILITY_START_YEAR,
    JP_CAO_SEISANQNA_TOP_URL,
)
from economic_overview.services.config.japan_economics import JP_CAO_SITE_ORIGIN
from economic_overview.services.scrapers.common import ScrapedIndustryProfitability

logger: logging.Logger = logging.getLogger(name=__name__)

_SEISANQNA_RELEASE_HREF_RE: re.Pattern[str] = re.compile(
    pattern=r'href="(/jp/sna/sonota/seisanqna/seisanqna_(\d{4})q([1-4])\.html)"',
    flags=re.IGNORECASE,
)
_NOMINAL_ORIGINAL_GVA_CSV_HREF_RE: re.Pattern[str] = re.compile(
    pattern=(
        r'href="(/jp/sna/data/data_list/seisanqna/files/tables/[^"]+/gaku-mgf'
        r'[^"]+\.csv)"'
    ),
    flags=re.IGNORECASE,
)
# Finest published economic-activity columns in gaku-mgf*.csv (0-based).
# Skips Manufacturing total (5) and aggregate GDP / sector totals (33+).
# Usage of tuple: fixed (column_index, industry_code) pairs for the CSV layout.
_ESRI_LEAF_INDUSTRY_COLUMNS: tuple[tuple[int, str], ...] = (
    (3, "1"),
    (4, "2"),
    (6, "3.1"),
    (7, "3.2"),
    (8, "3.3"),
    (9, "3.4"),
    (10, "3.5"),
    (11, "3.6"),
    (12, "3.7"),
    (13, "3.8"),
    (14, "3.9"),
    (15, "3.10"),
    (16, "3.11"),
    (17, "3.12"),
    (18, "3.13"),
    (19, "3.14"),
    (20, "4"),
    (21, "5"),
    (22, "6"),
    (23, "7"),
    (24, "8"),
    (25, "9"),
    (26, "10"),
    (27, "11"),
    (28, "12"),
    (29, "13"),
    (30, "14"),
    (31, "15"),
    (32, "16"),
)
# Usage of dict: quarter token on the CSV → quarter number 1–4.
_QUARTER_NUMBER_BY_TOKEN: dict[str, int] = {
    "Ⅰ": 1,
    "Ⅱ": 2,
    "Ⅲ": 3,
    "Ⅳ": 4,
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
}


class _EsriIndustryColumn(NamedTuple):
    """One leaf economic-activity column in the ESRI GVA CSV."""

    column_index: int
    industry_code: str
    industry_label: str


class _EsriQuarterAmount(TypedDict):
    """One quarter amount for a leaf industry while annualizing."""

    industry_code: str
    industry_label: str
    year: int
    quarter: int
    amount_million_yen: float


def _strip_esri_industry_label(raw_label: str) -> str:
    """Drop leading '1.' / '(1)' numbering from ESRI English industry labels."""
    cleaned_label: str = raw_label.strip()
    cleaned_label = re.sub(pattern=r"^\(\d+\)\s*", repl="", string=cleaned_label)
    cleaned_label = re.sub(pattern=r"^\d+\.\s*", repl="", string=cleaned_label)
    return cleaned_label.strip()


def _get_latest_seisanqna_release_path(top_html: str) -> str | None:
    """Pick the newest seisanqna_YYYYqN.html path from the top page."""
    newest_path: str | None = None
    newest_sort_key: tuple[Literal[-1], Literal[-1]] | tuple[int, int] = (-1, -1)
    for match in _SEISANQNA_RELEASE_HREF_RE.finditer(string=top_html):
        release_path: str = match.group(1)
        year: int = int(match.group(2))
        quarter: int = int(match.group(3))
        sort_key: tuple[int, int] = (year, quarter)
        if sort_key > newest_sort_key:
            newest_sort_key = sort_key
            newest_path = release_path
    return newest_path


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _get_nominal_original_gva_csv_url() -> str | None:
    """Resolve the latest 名目原系列 value-added levels CSV URL from ESRI."""
    try:
        top_response: requests.Response = requests.get(
            url=JP_CAO_SEISANQNA_TOP_URL, timeout=60
        )
        top_response.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("ESRI seisanqna top page fetch failed: %s", exc)
        return None
    release_path: str | None = _get_latest_seisanqna_release_path(
        top_html=top_response.text
    )
    if release_path is None:
        logger.warning("ESRI seisanqna release page link not found on top page.")
        return None
    release_url: str = f"{JP_CAO_SITE_ORIGIN}{release_path}"
    try:
        release_response: requests.Response = requests.get(url=release_url, timeout=60)
        release_response.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("ESRI seisanqna release page fetch failed: %s", exc)
        return None
    csv_match: re.Match[str] | None = _NOMINAL_ORIGINAL_GVA_CSV_HREF_RE.search(
        string=release_response.text
    )
    if csv_match is None:
        logger.warning(
            "ESRI nominal original GVA CSV link not found on %s", release_url
        )
        return None
    return f"{JP_CAO_SITE_ORIGIN}{csv_match.group(1)}"


def _decode_esri_csv_text(raw_bytes: bytes) -> str:
    """Decode ESRI CSV bytes, preferring Shift_JIS then UTF-8."""
    for encoding in ("cp932", "utf-8-sig", "utf-8"):
        try:
            return raw_bytes.decode(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode(encoding="latin-1")


def _build_esri_industry_columns(rows: list[list[str]]) -> list[_EsriIndustryColumn]:
    """Build leaf industry columns from the English label header rows."""
    if len(rows) < 10:
        return []
    # Row 7 holds top-level English labels; row 9 holds manufacturing sub-labels.
    # Data body columns sit to the right of those label cells (year/quarter stubs),
    # so label lookup uses a smaller index than the amount column.
    top_level_labels: list[str] = rows[7]
    manufacturing_labels: list[str] = rows[9]
    industry_columns: list[_EsriIndustryColumn] = []
    for column_index, industry_code in _ESRI_LEAF_INDUSTRY_COLUMNS:
        raw_label: str = ""
        if industry_code.startswith("3."):
            label_column_index: int = column_index - 2
            if 0 <= label_column_index < len(manufacturing_labels):
                raw_label = manufacturing_labels[label_column_index]
        else:
            label_column_index = column_index - 1
            if 0 <= label_column_index < len(top_level_labels):
                raw_label = top_level_labels[label_column_index]
        industry_label: str = _strip_esri_industry_label(raw_label=raw_label) or (
            industry_code
        )
        industry_columns.append(
            _EsriIndustryColumn(
                column_index=column_index,
                industry_code=industry_code,
                industry_label=industry_label,
            )
        )
    return industry_columns


def _parse_quarter_number(quarter_token: str) -> int | None:
    """Parse quarter markers such as '2023Q1', 'Ⅰ', or '1' into 1–4."""
    cleaned: str = quarter_token.strip().upper()
    match: re.Match[str] | None = re.search(pattern=r"Q([1-4])$", string=cleaned)
    if match is not None:
        return int(match.group(1))
    mapped_quarter: int | None = _QUARTER_NUMBER_BY_TOKEN.get(cleaned)
    if mapped_quarter is not None:
        return mapped_quarter
    if cleaned.isdigit() and 1 <= int(cleaned) <= 4:
        return int(cleaned)
    return None


def _parse_quarter_amounts(
    rows: list[list[str]],
    industry_columns: list[_EsriIndustryColumn],
) -> list[_EsriQuarterAmount]:
    """Parse quarterly leaf-industry amounts from the ESRI GVA CSV body."""
    quarter_amounts: list[_EsriQuarterAmount] = []
    # Data body starts at row index 10 after the English header label rows.
    for row in rows[10:]:
        if len(row) < 3:
            continue
        # Column 0 is the calendar year for the quarter amount.
        year_token: str = row[0].strip()
        if not year_token.isdigit():
            continue
        year: int = int(year_token)
        if year < INDUSTRY_PROFITABILITY_START_YEAR:
            continue
        # Column 2 is the quarter token; column 1 is the fallback when blank.
        quarter: int | None = _parse_quarter_number(
            quarter_token=row[2]
        ) or _parse_quarter_number(quarter_token=row[1])
        if quarter is None:
            continue
        for industry_column in industry_columns:
            if industry_column.column_index >= len(row):
                continue
            raw_amount: str = row[industry_column.column_index].strip().replace(",", "")
            if not raw_amount or raw_amount in {"***", "-"}:
                continue
            try:
                amount_ten_oku_yen: float = float(raw_amount)
            except ValueError:
                continue
            quarter_amounts.append(
                _EsriQuarterAmount(
                    industry_code=industry_column.industry_code,
                    industry_label=industry_column.industry_label,
                    year=year,
                    quarter=quarter,
                    amount_million_yen=(
                        amount_ten_oku_yen * ESRI_GVA_TEN_OKU_YEN_TO_MILLION
                    ),
                )
            )
    return quarter_amounts


def _annualize_quarter_amounts(
    quarter_amounts: list[_EsriQuarterAmount],
) -> list[ScrapedIndustryProfitability]:
    """Sum four complete calendar quarters into annual GVA figures."""
    # Usage of dict: industry|year → quarter → million-yen amount.
    amounts_by_industry_year: dict[str, dict[int, float]] = {}
    # Usage of dict: industry|year → display label.
    labels_by_industry_year: dict[str, str] = {}
    for quarter_amount in quarter_amounts:
        merge_key: str = f"{quarter_amount['industry_code']}|{quarter_amount['year']}"
        quarter_map: dict[int, float] = amounts_by_industry_year.setdefault(
            merge_key, {}
        )
        quarter_map[quarter_amount["quarter"]] = quarter_amount["amount_million_yen"]
        labels_by_industry_year[merge_key] = quarter_amount["industry_label"]

    scraped_industry_profitabilities: list[ScrapedIndustryProfitability] = []
    for merge_key, quarter_map in amounts_by_industry_year.items():
        if set(quarter_map) != {1, 2, 3, 4}:
            continue
        industry_code: str
        year_label: str
        industry_code, year_label = merge_key.split(sep="|", maxsplit=1)
        annual_gva: float = sum(quarter_map[quarter] for quarter in (1, 2, 3, 4))
        scraped_industry_profitabilities.append(
            ScrapedIndustryProfitability(
                industry_code=industry_code,
                industry_label=labels_by_industry_year[merge_key],
                period=date(year=int(year_label), month=1, day=1),
                turnover=None,
                operating_profit=None,
                gva=annual_gva,
            )
        )
    return scraped_industry_profitabilities


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_industry_profitability_from_japan_cabinet_office() -> list[
    ScrapedIndustryProfitability
]:
    """Scrape JP ESRI calendar-year nominal GVA by economic activity (million yen)."""
    csv_url: str | None = _get_nominal_original_gva_csv_url()
    if csv_url is None:
        return []
    try:
        response: requests.Response = requests.get(url=csv_url, timeout=120)
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("ESRI GVA CSV fetch failed url=%s: %s", csv_url, exc)
        return []
    csv_text: str = _decode_esri_csv_text(raw_bytes=response.content)
    # csv.reader's first argument is positional-only.
    rows: list[list[str]] = list(csv.reader(csv_text.splitlines()))
    industry_columns: list[_EsriIndustryColumn] = _build_esri_industry_columns(
        rows=rows
    )
    if not industry_columns:
        logger.warning("ESRI GVA CSV industry header rows were not parsed.")
        return []
    return _annualize_quarter_amounts(
        quarter_amounts=_parse_quarter_amounts(
            rows=rows, industry_columns=industry_columns
        )
    )
