"""Scrape Statistics Bureau / e-Stat series, getStatsData API, and release calendar."""

import io
import logging
import re
import zipfile
from datetime import date, datetime, timedelta
from typing import NamedTuple, TypedDict

import requests
from bs4 import BeautifulSoup
from cachetools.func import ttl_cache
from django.conf import settings
from django.utils import timezone
from pydantic import TypeAdapter, ValidationError
lazy import openpyxl
lazy import xlrd
lazy from openpyxl.worksheet.worksheet import Worksheet
lazy from xlrd.book import Book
lazy from xlrd.sheet import Sheet

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from core.services.calendar import convert_local_wall_time_to_utc, get_local_today
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.industry_profitability import ESTAT_API_BASE_URL
from economic_overview.services.config.japan_economics import (
    ESTAT_RELEASE_CALENDAR_LOOKAHEAD_MONTHS,
    ESTAT_RELEASE_CALENDAR_URL,
    ESTAT_SCHEDULE_MATCH_BY_TECHNICAL_NAME,
    FIES_GINI_TICKER,
    FIES_PALMA_TICKER,
    FIES_TABLE3_FIRST_YEAR,
    FIES_TABLE3_XLS_URL_TEMPLATE,
    FIES_TABLE3_XLSX_URL_TEMPLATE,
    STAT_OF_JP_DATA_URL,
    STAT_OF_JP_DEFAULT_PARAMS,
    STAT_OF_JP_SERIES_BY_TICKER,
    EstatCalendarMatch,
    StatOfJpSeriesConfig,
    StatOfJpSeriesParams,
)
from economic_overview.services.config.publication_schedules import (
    PUBLICATION_REVISION_MARKERS,
)
from economic_overview.services.scrapers.common import (
    ScrapingResult,
    calculate_equal_group_gini,
    calculate_palma_from_decile_means,
    filter_scraping_results_by_target_period,
    filter_upcoming_publication_dates,
)

logger: logging.Logger = logging.getLogger(name=__name__)
# FIES equal-decile Gini is computed on 0–1; Front stores 0–100 like Eurostat.
_FIES_GINI_TO_FRONT_SCALE: float = 100.0
_FIES_TOTAL_HOUSEHOLDS_SHEET_NAME: str = "総"
_FIES_YEARLY_INCOME_LABEL: str = "年間収入(万円)"
# Decile means sit after Average + five quintile columns (0-based xlrd index 22).
_FIES_FIRST_DECILE_COLUMN_INDEX: int = 22
_FIES_DECILE_COUNT: int = 10

# __________________________________________________________
# Values (e-Stat getStatsData API)
# __________________________________________________________

# Usage of dict: e-Stat JSON objects use dynamic '@…' / '$' keys; nested values recurse.
type EstatJsonValue = (
    str
    | int
    | float
    | bool
    | None
    | list["EstatJsonValue"]
    # Usage of dict: recursive e-Stat JSONStat value nodes keyed by dimension codes.
    | dict[str, "EstatJsonValue"]
)
# Usage of dict: one e-Stat JSON object after isinstance(dict) narrowing.
type EstatJsonObject = dict[str, EstatJsonValue]

_ESTAT_JSON_OBJECT_ADAPTER: TypeAdapter[EstatJsonObject] = TypeAdapter[EstatJsonObject](
    type=EstatJsonObject
)


class EstatStatsDataPayload(TypedDict):
    """Validated subset of one getStatsData response used by scrapers."""

    # Usage of dict: e-Stat time '@code' → CLASS '@name' label.
    time_labels_by_code: dict[str, str]
    values: list[EstatJsonObject]
    # CLASS_OBJ node (one object or a list) for callers that need non-time dims.
    class_objs: EstatJsonValue


def list_estat_dict_entries(raw_value: EstatJsonValue) -> list[EstatJsonObject]:
    """Normalize an e-Stat node that may be one object or a list of objects."""
    if isinstance(raw_value, dict):
        return [raw_value]
    if isinstance(raw_value, list):
        return [entry for entry in raw_value if isinstance(entry, dict)]
    return []


# Usage of dict: keys are provider classification '@code' values; values are human labels.
def _build_estat_time_labels_by_code(class_objs: EstatJsonValue) -> dict[str, str]:
    """Map time-axis codes → CLASS labels from CLASS_INF."""
    # Usage of dict: e-Stat time '@code' → CLASS '@name' label.
    labels_by_code: dict[str, str] = {}
    for class_obj in list_estat_dict_entries(raw_value=class_objs):
        if class_obj.get("@id") != "time":
            continue
        for class_entry in list_estat_dict_entries(raw_value=class_obj.get("CLASS")):
            time_code: str = str(class_entry.get("@code") or "").strip()
            time_label: str = str(class_entry.get("@name") or "").strip()
            if time_code and time_label:
                labels_by_code[time_code] = time_label
    return labels_by_code


def parse_estat_month_time_code(time_code: str) -> date | None:
    """Parse codes such as '2026000808' into month-start dates."""
    if len(time_code) != 10 or not time_code.isdigit():
        return None
    year: int = int(time_code[:4])
    month: int = int(time_code[6:8])
    if time_code[4:6] != "00" or time_code[8:10] != time_code[6:8]:
        return None
    if not 1 <= month <= 12:
        return None
    return date(year=year, month=month, day=1)


class _EstatStatisticalDataValues(NamedTuple):
    """CLASS_OBJ metadata and VALUE rows from one getStatsData JSON object."""

    class_objs: EstatJsonValue
    values: list[EstatJsonObject]


def _read_estat_statistical_data_values(
    payload: EstatJsonObject,
    log_label: str,
) -> _EstatStatisticalDataValues | None:
    """Return CLASS_OBJ and VALUE rows from a validated getStatsData JSON object."""
    stats_root: object | None = payload.get("GET_STATS_DATA")
    if not isinstance(stats_root, dict):
        logger.warning(msg=f"e-Stat {log_label} response missing GET_STATS_DATA.")
        return None
    result: object | None = stats_root.get("RESULT")
    if not isinstance(result, dict) or result.get("STATUS") not in (0, "0"):
        error_message: object | None = (
            result.get("ERROR_MSG") if isinstance(result, dict) else "unknown error"
        )
        logger.warning(msg=f"e-Stat {log_label} API error: {error_message}")
        return None
    statistical_data: object | None = stats_root.get("STATISTICAL_DATA")
    if not isinstance(statistical_data, dict):
        logger.warning(msg=f"e-Stat {log_label} response missing STATISTICAL_DATA.")
        return None
    class_inf: object | None = statistical_data.get("CLASS_INF")
    data_inf: object | None = statistical_data.get("DATA_INF")
    class_objs: object = (
        class_inf.get("CLASS_OBJ") if isinstance(class_inf, dict) else None
    )
    raw_values: object | None = (
        data_inf.get("VALUE") if isinstance(data_inf, dict) else None
    )
    return _EstatStatisticalDataValues(
        class_objs=class_objs if class_objs is not None else [],
        values=list_estat_dict_entries(raw_value=raw_values),
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _fetch_estat_stats_data_cached(
    stats_data_id: str,
    # Usage of tuple: sorted query pairs so @ttl_cache keys stay hashable.
    query_params_items: tuple[tuple[str, str], ...],
    log_label: str,
) -> EstatStatsDataPayload | None:
    """GET one e-Stat getStatsData table; return values plus time labels."""
    app_id: str = (getattr(settings, "ESTAT_APP_ID", None) or "").strip()
    if not app_id:
        logger.warning(msg=f"ESTAT_APP_ID is empty; skipping {log_label} scrape.")
        return None
    # Usage of dict: built for requests.get(params=...); keys are API query names.
    request_params: dict[str, str] = {
        "appId": app_id,
        "statsDataId": stats_data_id,
        "lang": "J",
        "metaGetFlg": "Y",
        "cntGetFlg": "N",
        "sectionHeaderFlg": "1",
    }
    request_params.update(query_params_items)
    try:
        response: requests.Response = requests.get(
            url=f"{ESTAT_API_BASE_URL}/getStatsData",
            params=request_params,
            timeout=180,
        )
        response.raise_for_status()
        estat_payload: EstatJsonObject = _ESTAT_JSON_OBJECT_ADAPTER.validate_python(
            response.json(),
        )
    except (requests.RequestException, ValueError, ValidationError) as exc:
        logger.warning(msg=f"e-Stat {log_label} fetch failed: {exc}")
        return None

    statistical_blocks: _EstatStatisticalDataValues | None = (
        _read_estat_statistical_data_values(payload=estat_payload, log_label=log_label)
    )
    if statistical_blocks is None:
        return None
    return EstatStatsDataPayload(
        time_labels_by_code=_build_estat_time_labels_by_code(
            class_objs=statistical_blocks.class_objs
        ),
        values=statistical_blocks.values,
        class_objs=statistical_blocks.class_objs,
    )


def fetch_estat_stats_data(
    *,
    stats_data_id: str,
    # Usage of dict: extra getStatsData query keys (cdCat01, cdTimeFrom, …).
    query_params: dict[str, str] | None = None,
    log_label: str,
) -> EstatStatsDataPayload | None:
    """GET one e-Stat getStatsData table; return values plus time labels."""
    # Usage of tuple: sorted query pairs so the cached helper stays hashable.
    query_params_items: tuple[tuple[str, str], ...] = tuple(
        sorted((query_params or {}).items())
    )
    return _fetch_estat_stats_data_cached(
        stats_data_id=stats_data_id,
        query_params_items=query_params_items,
        log_label=log_label,
    )


# __________________________________________________________
# Values (e-Stat Dashboard and FIES)
# __________________________________________________________


class _StatOfJpDataObj(TypedDict, total=False):
    """Wrapper around a single VALUE object ('@time' / '$' keys)."""

    # Open-key map of already-typed attribute / value strings from the API.
    # Usage of dict: e-Stat VALUE block keyed by observation index strings.
    VALUE: dict[str, str]


class _StatOfJpDataInf(TypedDict, total=False):
    """DATA_INF block."""

    DATA_OBJ: list[_StatOfJpDataObj]


class _StatOfJpStatisticalData(TypedDict, total=False):
    """STATISTICAL_DATA block."""

    DATA_INF: _StatOfJpDataInf


class _StatOfJpGetStats(TypedDict, total=False):
    """GET_STATS block."""

    STATISTICAL_DATA: _StatOfJpStatisticalData


class _StatOfJpPayload(TypedDict, total=False):
    """e-Stat Dashboard getData JSON root (fields we read)."""

    GET_STATS: _StatOfJpGetStats


_STAT_OF_JP_PAYLOAD_ADAPTER: TypeAdapter[_StatOfJpPayload] = TypeAdapter[
    _StatOfJpPayload
](type=_StatOfJpPayload)


def _parse_stat_of_jp_time_label(time_label: str) -> date | None:
    """Parse e-Stat Dashboard time codes ('YYYYMM00' / 'YYYY nQ00')."""
    monthly_match: re.Match[str] | None = re.fullmatch(
        pattern=r"(\d{4})(\d{2})00", string=time_label
    )
    if monthly_match:
        year: int = int(monthly_match.group(1))
        month: int = int(monthly_match.group(2))
        if 1 <= month <= 12:
            return date(year=year, month=month, day=1)
        return None
    quarterly_match: re.Match[str] | None = re.fullmatch(
        pattern=r"(\d{4})(\d)Q00", string=time_label
    )
    if quarterly_match:
        year = int(quarterly_match.group(1))
        quarter: int = int(quarterly_match.group(2))
        if 1 <= quarter <= 4:
            return date(year=year, month=(quarter - 1) * 3 + 1, day=1)
    return None


def _parse_stat_of_jp_values(
    payload: _StatOfJpPayload,
    *,
    value_scale: float = 1.0,
) -> list[ScrapingResult]:
    """Parse e-Stat Dashboard 'DATA_OBJ' values into scraping results."""
    get_stats: _StatOfJpGetStats = payload.get("GET_STATS") or {}
    statistical_data: _StatOfJpStatisticalData = get_stats.get("STATISTICAL_DATA") or {}
    data_inf: _StatOfJpDataInf = statistical_data.get("DATA_INF") or {}
    data_objects: list[_StatOfJpDataObj] = data_inf.get("DATA_OBJ") or []
    economic_data: list[ScrapingResult] = []
    for data_object in data_objects:
        # Usage of dict: e-Stat VALUE block keyed by observation index strings.
        value_block: dict[str, str] | None = data_object.get("VALUE")
        if value_block is None:
            continue
        time_label_raw: str | None = value_block.get("@time")
        raw_value: str | None = value_block.get("$")
        if not time_label_raw or raw_value is None or raw_value == "":
            continue
        period: date | None = _parse_stat_of_jp_time_label(time_label=time_label_raw)
        if period is None:
            continue
        try:
            data_value: float = float(raw_value) * value_scale
        except (
            TypeError,
            ValueError,
        ):
            continue
        economic_data.append(
            ScrapingResult(period=period, data_value=data_value, comment="")
        )
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


def _build_fies_table3_url(year: int) -> str:
    """Return the Statistics Bureau Table 3 URL for one FIES calendar year."""
    if year >= 2025:
        return FIES_TABLE3_XLSX_URL_TEMPLATE.format(year=year)
    return FIES_TABLE3_XLS_URL_TEMPLATE.format(year=year)


def _extract_fies_decile_means_from_xls(workbook_bytes: bytes) -> list[float] | None:
    """Read equal-decile yearly-income means from a legacy FIES '.xls' Table 3."""
    workbook: Book = xlrd.open_workbook(file_contents=workbook_bytes)
    worksheet: Sheet = workbook.sheet_by_name(_FIES_TOTAL_HOUSEHOLDS_SHEET_NAME)
    for row_index in range(worksheet.nrows):
        row_label: str = str(worksheet.cell_value(row_index, 7))
        if _FIES_YEARLY_INCOME_LABEL not in row_label:
            continue
        decile_means: list[float] = []
        for column_offset in range(_FIES_DECILE_COUNT):
            cell_value: object = worksheet.cell_value(
                row_index, _FIES_FIRST_DECILE_COLUMN_INDEX + column_offset
            )
            if not isinstance(cell_value, (int, float)):
                return None
            decile_means.append(float(cell_value))
        return decile_means
    return None


def _extract_fies_decile_means_from_xlsx(workbook_bytes: bytes) -> list[float] | None:
    """Read equal-decile yearly-income means from an FIES '.xlsx' Table 3."""
    workbook: openpyxl.Workbook = openpyxl.load_workbook(
        filename=io.BytesIO(initial_bytes=workbook_bytes),
        data_only=True,
    )
    worksheet: Worksheet = workbook[_FIES_TOTAL_HOUSEHOLDS_SHEET_NAME]
    for row_cells in worksheet.iter_rows(min_col=8, max_col=8):
        # iter_rows is scoped to column 8, so index 0 is the Japanese item label cell.
        row_label_cell: object = row_cells[0]
        row_label: str = str(row_label_cell.value or "")
        if _FIES_YEARLY_INCOME_LABEL not in row_label:
            continue
        row_index: int | None = row_label_cell.row
        if row_index is None:
            continue
        decile_means: list[float] = []
        for column_offset in range(_FIES_DECILE_COUNT):
            # Excel columns are 1-based; deciles start at column 23.
            cell_value: object = worksheet.cell(
                row=row_index,
                column=_FIES_FIRST_DECILE_COLUMN_INDEX + 1 + column_offset,
            ).value
            if isinstance(cell_value, bool) or not isinstance(cell_value, (int, float)):
                return None
            decile_means.append(float(cell_value))
        return decile_means
    return None


def _extract_fies_decile_means(
    workbook_bytes: bytes, *, year: int
) -> list[float] | None:
    """Dispatch FIES Table 3 parse by workbook format for the given year."""
    if year >= 2025:
        return _extract_fies_decile_means_from_xlsx(workbook_bytes=workbook_bytes)
    return _extract_fies_decile_means_from_xls(workbook_bytes=workbook_bytes)


def _fetch_fies_decile_means_for_year(year: int) -> list[float] | None:
    """Download one FIES Table 3 workbook and return its decile yearly-income means."""
    table_url: str = _build_fies_table3_url(year=year)
    response: requests.Response = requests.get(url=table_url, timeout=60)
    if response.status_code >= 400:
        logger.warning(
            msg=f"FIES Table 3 HTTP {response.status_code} for year={year}: {table_url}",
        )
        return None
    try:
        return _extract_fies_decile_means(workbook_bytes=response.content, year=year)
    except (KeyError, TypeError, ValueError, zipfile.BadZipFile) as exc:
        logger.warning(msg=f"Failed to parse FIES Table 3 for year={year}: {exc}")
        return None


def _list_fies_derived_series(ticker: str) -> list[ScrapingResult]:
    """Build annual FIES-derived Gini (×100) or Palma from Table 3 decile means."""
    economic_data: list[ScrapingResult] = []
    latest_year: int = get_local_today().year
    for year in range(FIES_TABLE3_FIRST_YEAR, latest_year + 1):
        decile_means: list[float] | None = _fetch_fies_decile_means_for_year(year=year)
        if decile_means is None:
            continue
        try:
            if ticker == FIES_GINI_TICKER:
                data_value: float = (
                    calculate_equal_group_gini(group_means=decile_means)
                    * _FIES_GINI_TO_FRONT_SCALE
                )
            else:
                data_value = calculate_palma_from_decile_means(
                    decile_means=decile_means
                )
        except ValueError:
            continue
        economic_data.append(
            ScrapingResult(
                period=date(year=year, month=1, day=1),
                data_value=data_value,
                comment="",
            )
        )
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


class _StatOfJpDashboardFetchResult(NamedTuple):
    """Dashboard IndicatorCode JSON payload or an error comment from the fetch."""

    payload: _StatOfJpPayload | None
    error_comment: str | None


def _fetch_stat_of_jp_dashboard_payload(
    series_config: StatOfJpSeriesConfig,
) -> _StatOfJpDashboardFetchResult:
    """GET one Dashboard IndicatorCode series and return JSON or an error comment."""
    series_params: StatOfJpSeriesParams = series_config["params"]
    # Usage of dict: built for requests.get(params=...); keys are API query names.
    stat_of_jp_request_params: dict[str, str] = {
        "Lang": STAT_OF_JP_DEFAULT_PARAMS["Lang"],
        "RegionCode": STAT_OF_JP_DEFAULT_PARAMS["RegionCode"],
        "TimeFrom": STAT_OF_JP_DEFAULT_PARAMS["TimeFrom"],
        "Cycle": series_params["Cycle"],
        "IsSeasonalAdjustment": series_params["IsSeasonalAdjustment"],
        "IndicatorCode": series_config["indicator_code"],
        "TimeTo": f"{get_local_today().year}1200",
    }
    response: requests.Response = requests.get(
        url=STAT_OF_JP_DATA_URL,
        params=stat_of_jp_request_params,
        timeout=60,
    )
    if response.status_code >= 400:
        logger.warning(msg=f"Error scraping JP e-Stat data: {response.text}")
        return _StatOfJpDashboardFetchResult(payload=None, error_comment=response.text)
    try:
        payload: _StatOfJpPayload = _STAT_OF_JP_PAYLOAD_ADAPTER.validate_python(
            response.json(),
        )
        return _StatOfJpDashboardFetchResult(payload=payload, error_comment=None)
    except (ValueError, ValidationError) as exc:
        return _StatOfJpDashboardFetchResult(
            payload=None, error_comment=f"Invalid JP e-Stat JSON: {exc}"
        )


def _get_dashboard_series(
    ticker: str,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[ScrapingResult]:
    """Scrape one e-Stat Dashboard IndicatorCode series."""
    series_config: StatOfJpSeriesConfig | None = STAT_OF_JP_SERIES_BY_TICKER.get(ticker)
    if series_config is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Unsupported STAT_OF_JP ticker: {ticker}",
            )
        ]

    dashboard_fetch: _StatOfJpDashboardFetchResult = (
        _fetch_stat_of_jp_dashboard_payload(series_config=series_config)
    )
    if dashboard_fetch.error_comment is not None or dashboard_fetch.payload is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=dashboard_fetch.error_comment or "No JP e-Stat JSON payload.",
            )
        ]
    payload: _StatOfJpPayload = dashboard_fetch.payload

    economic_data: list[ScrapingResult] = _parse_stat_of_jp_values(
        payload=payload,
        value_scale=series_config.get("value_scale", 1.0),
    )
    if not economic_data:
        return [
            ScrapingResult(
                period=None, data_value=None, comment="No JP e-Stat values found."
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=economic_data, target_period=target_period, frequency=frequency
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_data_from_stat_of_jp(
    ticker: str,
    target_period: str | None = None,
    frequency: EconomicPublicationFrequencyChoices = (
        EconomicPublicationFrequencyChoices.MONTHLY
    ),
) -> list[ScrapingResult]:
    """Get Japan series from e-Stat Dashboard or FIES Table 3.

    Dashboard tickers use IndicatorCode maps in 'STAT_OF_JP_SERIES_BY_TICKER'.
    FIES tickers derive annual Gini / Palma from Table 3 yearly-income deciles
    (total households).

    Sources: https://dashboard.e-stat.go.jp/en/static/api ,
    https://www.stat.go.jp/english/data/sousetai/
    """
    if ticker in {FIES_GINI_TICKER, FIES_PALMA_TICKER}:
        if frequency != EconomicPublicationFrequencyChoices.ANNUAL:
            return [
                ScrapingResult(
                    period=None,
                    data_value=None,
                    comment=f"Unsupported frequency for FIES scrape: {frequency}",
                )
            ]
        economic_data: list[ScrapingResult] = _list_fies_derived_series(ticker=ticker)
        if not economic_data:
            return [
                ScrapingResult(
                    period=None,
                    data_value=None,
                    comment="No FIES-derived inequality values found.",
                )
            ]
        return filter_scraping_results_by_target_period(
            economic_data=economic_data,
            target_period=target_period,
            frequency=frequency,
        )
    return _get_dashboard_series(
        ticker=ticker, target_period=target_period, frequency=frequency
    )


# __________________________________________________________
# Publication dates (e-Stat release calendar)
# __________________________________________________________


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _list_estat_release_calendar_events() -> list[tuple[datetime, str]]:
    """Fetch upcoming e-Stat release slots as (Asia/Tokyo local naive → kept local).

    Returns naive datetimes in Japan civil time; callers convert with a known clock
    when the stamp hour/minute is 00:00 (day-only) or keep the stamped clock.
    """
    today: date = timezone.now().date()
    end_date: date = today + timedelta(
        days=31 * ESTAT_RELEASE_CALENDAR_LOOKAHEAD_MONTHS
    )
    response: requests.Response = requests.get(
        url=ESTAT_RELEASE_CALENDAR_URL,
        params={
            "startYear": str(today.year),
            "startMonth": str(today.month),
            "startDay": str(today.day),
            "endYear": str(end_date.year),
            "endMonth": str(end_date.month),
            "endDay": str(end_date.day),
        },
        timeout=120,
    )
    if response.status_code >= 400:
        logger.warning(msg=f"Error scraping e-Stat release calendar: {response.text}")
        return []

    soup: BeautifulSoup = BeautifulSoup(markup=response.text, features="html.parser")
    events: list[tuple[datetime, str]] = []
    for anchor in soup.find_all(name="a", href=True):
        match: re.Match[str] | None = re.search(
            pattern=r"/release-calendar/detail/\d+/(\d{12})",
            string=anchor["href"],
        )
        if match is None:
            continue
        stamp: str = match.group(1)
        try:
            release_local: datetime = datetime.strptime(stamp, "%Y%m%d%H%M")
        except ValueError:
            continue
        title: str = anchor.get_text(separator=" ", strip=True)
        if not title:
            continue
        events.append((release_local, title))
    events.sort(key=lambda event: event[0])
    return events


def _does_estat_title_include_revision_marker(title: str) -> bool:
    """Return True when an e-Stat calendar title looks like a revised print."""
    title_lower: str = title.casefold()
    return any(
        marker.casefold() in title_lower for marker in PUBLICATION_REVISION_MARKERS
    )


def _get_publication_dates_from_estat_title_keywords(
    title_keywords: list[str],
    *,
    prefer_keywords: list[str] | None = None,
    exclude_keywords: list[str] | None = None,
) -> list[datetime]:
    """Return upcoming UTC datetimes for e-Stat titles matching keywords.

    Stamped hour/minute from the detail URL are Japan local wall times.
    When prefer keywords are set, preferred titles are kept and revision-marked
    titles (e.g. 改訂) are unioned back in so both release days stay scheduled.
    """
    preferred: list[str] = prefer_keywords or []
    excluded: list[str] = exclude_keywords or []
    matched: list[datetime] = []
    preferred_matched: list[datetime] = []
    revision_matched: list[datetime] = []
    for release_local, title in _list_estat_release_calendar_events():
        if not any(keyword in title for keyword in title_keywords):
            continue
        if any(keyword in title for keyword in excluded):
            continue
        utc_datetime: datetime = convert_local_wall_time_to_utc(
            year=release_local.year,
            month=release_local.month,
            day=release_local.day,
            hour=release_local.hour,
            minute=release_local.minute,
            source_timezone="Asia/Tokyo",
        )
        if preferred and any(keyword in title for keyword in preferred):
            preferred_matched.append(utc_datetime)
        elif _does_estat_title_include_revision_marker(title=title):
            revision_matched.append(utc_datetime)
        else:
            matched.append(utc_datetime)
    upcoming_source: list[datetime]
    if preferred_matched:
        upcoming_source = preferred_matched + revision_matched
    else:
        upcoming_source = matched + revision_matched
    upcoming_source = sorted(set(upcoming_source))
    return filter_upcoming_publication_dates(publication_datetimes=upcoming_source)


def get_publication_dates_from_estat_for_technical_name(
    name: str,
) -> list[datetime]:
    """Resolve a seeded 'technical_name' against the e-Stat keyword map."""
    calendar_match: EstatCalendarMatch | None = (
        ESTAT_SCHEDULE_MATCH_BY_TECHNICAL_NAME.get(name)
    )
    if calendar_match is None:
        logger.warning(
            msg=f"No e-Stat release-calendar keyword map for technical_name={name}.",
        )
        return []
    return _get_publication_dates_from_estat_title_keywords(
        title_keywords=list(calendar_match.title_keywords),
        prefer_keywords=list(calendar_match.prefer_keywords),
        exclude_keywords=list(calendar_match.exclude_keywords),
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_publication_dates_from_stat_of_jp(name: str) -> list[datetime]:
    """Get upcoming Statistics Bureau dates from the e-Stat release calendar.

    CPI, LFS, and IIP have dated slots. FIES inequality tables are irregular
    annual products and stay empty when no keyword map matches.
    """
    return get_publication_dates_from_estat_for_technical_name(name=name)
