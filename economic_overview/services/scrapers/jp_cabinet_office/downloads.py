"""Resolve Cabinet Office ESRI URLs and download remote workbooks/CSVs."""

import logging
import re
from datetime import date
from urllib.parse import urljoin

import requests

from core.services.calendar import get_local_today
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.japan_economics import (
    JP_CAO_COFOG_MIN_XLSX_BYTES,
    JP_CAO_COFOG_URL_LOOKBACK_YEARS,
    JP_CAO_COFOG_XLSX_URL_TEMPLATE,
    JP_CAO_DI_FILES_ORIGIN,
    JP_CAO_DI_HISTORICAL_XLSX_NAME_PATTERN,
    JP_CAO_DI_PAGE_URL,
    JP_CAO_GGO_XLSX_URL,
    JP_CAO_KAKEI_FILES_ORIGIN,
    JP_CAO_KAKEI_FILES_PAGE_URL,
    JP_CAO_MACHINERY_ORDERS_DEMAND_CODE,
    JP_CAO_MACHINERY_ORDERS_MILLION_YEN_PER_BILLION,
    JP_CAO_MACHINERY_ORDERS_SA_SERIES_CODE,
    JP_CAO_MACHINERY_ORDERS_STATS_DATA_ID,
    JP_CAO_REAL_SA_CSV_FILENAME_PREFIX,
    JP_CAO_SDDS_PLUS_PAGE_URL,
    JP_CAO_SHOUHI_SA_XLSX_URL,
    JP_CAO_SITE_ORIGIN,
    JP_CAO_YEAR_ARCHIVE_URL,
)
from economic_overview.services.scrapers.common import (
    ScrapingResult,
    filter_scraping_results_by_target_period,
)
from economic_overview.services.scrapers.jp_cabinet_office.common import (
    get_kakei_workbook_path_sort_key,
    is_japan_cabinet_office_error_result,
    parse_japan_cabinet_office_cofog_workbook,
    parse_japan_cabinet_office_di_workbook,
    parse_japan_cabinet_office_ggd_workbook,
    parse_japan_cabinet_office_ggo_workbook,
    parse_japan_cabinet_office_kakei_workbook,
    parse_japan_cabinet_office_levels_csv,
    parse_japan_cabinet_office_shouhi_workbook,
)
from economic_overview.services.scrapers.stat_of_jp import (
    EstatStatsDataPayload,
    fetch_estat_stats_data,
    parse_estat_month_time_code,
)

logger: logging.Logger = logging.getLogger(name=__name__)


def _find_japan_cabinet_office_quarterly_estimates_csv_url(
    csv_filename_prefix: str,
) -> str | None:
    """Return the download URL of one SNA quarterly-estimates CSV.

    Cabinet Office does not publish a stable direct link. This helper:

    1. Opens the year archive page (current year, then previous) and finds the
       latest quarterly-estimates English menu ('…/qe…/gdemenuea.html').
    2. Opens that menu and finds an 'href' whose filename contains
       'csv_filename_prefix' and ends in '.csv'
       (e.g. 'gaku-jk' → '…/gaku-jk2622.csv').

    Returns 'None' if any step fails or no matching link is found.
    """
    today: date = get_local_today()
    years_to_try: list[int] = [today.year, today.year - 1]
    release_menu_path: str | None = None
    for year in years_to_try:
        archive_response: requests.Response = requests.get(
            url=JP_CAO_YEAR_ARCHIVE_URL.format(year=year),
            timeout=60,
        )
        if archive_response.status_code >= 400:
            continue
        release_match: re.Match[str] | None = re.search(
            pattern=(
                rf'href="(/en/sna/data/sokuhou/files/{year}/qe[^"]+/gdemenuea\.html)"'
            ),
            string=archive_response.text,
        )
        if release_match is not None:
            release_menu_path = release_match.group(1)
            break
    if release_menu_path is None:
        return None

    menu_response: requests.Response = requests.get(
        url=urljoin(base=JP_CAO_SITE_ORIGIN, url=release_menu_path),
        timeout=60,
    )
    if menu_response.status_code >= 400:
        return None
    csv_match: re.Match[str] | None = re.search(
        pattern=rf'href="([^"]*{re.escape(csv_filename_prefix)}[^"]*\.csv)"',
        string=menu_response.text,
        flags=re.IGNORECASE,
    )
    if csv_match is None:
        return None
    return urljoin(base=JP_CAO_SITE_ORIGIN, url=csv_match.group(1))


def _find_japan_cabinet_office_gross_debt_xlsx_url() -> str | None:
    """Return the download URL of the General Government Gross Debt workbook.

    Opens the SDDS Plus top page and finds the 'tables/ggd.xlsx' link
    (outstanding debt by quarter). Returns 'None' if the page or link is
    missing.
    """
    response: requests.Response = requests.get(
        url=JP_CAO_SDDS_PLUS_PAGE_URL,
        timeout=60,
    )
    if response.status_code >= 400:
        return None
    match: re.Match[str] | None = re.search(
        pattern=r'href="(tables/ggd\.xlsx)"',
        string=response.text,
        flags=re.IGNORECASE,
    )
    if match is None:
        return None
    return urljoin(base=JP_CAO_SDDS_PLUS_PAGE_URL, url=match.group(1))


def download_japan_cabinet_office_csv(
    csv_filename_prefix: str,
) -> list[ScrapingResult]:
    """Download a quarterly-estimates CSV and parse column 1 (levels)."""
    csv_url: str | None = _find_japan_cabinet_office_quarterly_estimates_csv_url(
        csv_filename_prefix=csv_filename_prefix
    )
    if csv_url is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "Could not find Japan Cabinet Office quarterly-estimates CSV "
                    f"URL for filename prefix {csv_filename_prefix}."
                ),
            )
        ]
    response: requests.Response = requests.get(url=csv_url, timeout=60)
    if response.status_code >= 400:
        logger.warning(
            "Error scraping Japan Cabinet Office CSV: %s",
            response.text,
        )
        return [ScrapingResult(period=None, data_value=None, comment=response.text)]
    try:
        return parse_japan_cabinet_office_levels_csv(
            csv_bytes=response.content,
            column_index=1,
        )
    except Exception as exc:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "Error parsing Japan Cabinet Office CSV "
                    f"({csv_filename_prefix}): {exc}"
                ),
            )
        ]


def download_japan_cabinet_office_real_sa_column(
    column_index: int,
) -> list[ScrapingResult]:
    """Download real SA expenditure CSV and parse one component column."""
    csv_url: str | None = _find_japan_cabinet_office_quarterly_estimates_csv_url(
        csv_filename_prefix=JP_CAO_REAL_SA_CSV_FILENAME_PREFIX
    )
    if csv_url is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "Could not find Japan Cabinet Office real SA expenditure CSV URL."
                ),
            )
        ]
    response: requests.Response = requests.get(url=csv_url, timeout=60)
    if response.status_code >= 400:
        logger.warning(
            "Error scraping Japan Cabinet Office GDP: %s",
            response.text,
        )
        return [ScrapingResult(period=None, data_value=None, comment=response.text)]
    try:
        return parse_japan_cabinet_office_levels_csv(
            csv_bytes=response.content,
            column_index=column_index,
        )
    except Exception as exc:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Error parsing Japan Cabinet Office GDP CSV: {exc}",
            )
        ]


def download_japan_cabinet_office_ggd_outstanding() -> list[ScrapingResult]:
    """Download SDDS Plus gross-debt Excel and parse Total gross debt."""
    xlsx_url: str | None = _find_japan_cabinet_office_gross_debt_xlsx_url()
    if xlsx_url is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "Could not find Japan Cabinet Office General Government "
                    "Gross Debt Excel URL."
                ),
            )
        ]
    response: requests.Response = requests.get(url=xlsx_url, timeout=60)
    if response.status_code >= 400:
        logger.warning(
            "Error scraping Japan Cabinet Office GGD: %s",
            response.text,
        )
        return [ScrapingResult(period=None, data_value=None, comment=response.text)]
    try:
        return parse_japan_cabinet_office_ggd_workbook(workbook_bytes=response.content)
    except Exception as exc:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Error parsing Japan Cabinet Office GGD Excel: {exc}",
            )
        ]


def download_japan_cabinet_office_ggo_row(row_label: str) -> list[ScrapingResult]:
    """Download the SDDS Plus GGO workbook and parse one transaction row."""
    response: requests.Response = requests.get(url=JP_CAO_GGO_XLSX_URL, timeout=60)
    if response.status_code >= 400:
        logger.warning(
            "Error scraping Japan Cabinet Office GGO: %s",
            response.text,
        )
        return [ScrapingResult(period=None, data_value=None, comment=response.text)]
    try:
        return parse_japan_cabinet_office_ggo_workbook(
            workbook_bytes=response.content,
            row_label=row_label,
        )
    except Exception as exc:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Error parsing Japan Cabinet Office GGO Excel: {exc}",
            )
        ]


def _find_japan_cabinet_office_cofog_xlsx_url() -> str | None:
    """Return the newest Supporting Table 7 (COFOG) workbook URL that downloads.

    ESRI files each annual-estimates release under its release year, so this
    tries the current calendar year first and walks back through the lookback
    window. A GET is used because the server does not answer HEAD reliably.
    """
    current_year: int = get_local_today().year
    for release_year in range(
        current_year,
        current_year - JP_CAO_COFOG_URL_LOOKBACK_YEARS - 1,
        -1,
    ):
        cofog_xlsx_url: str = JP_CAO_COFOG_XLSX_URL_TEMPLATE.format(year=release_year)
        try:
            response: requests.Response = requests.get(url=cofog_xlsx_url, timeout=60)
        except requests.RequestException as exc:
            logger.warning(
                "Error probing Japan Cabinet Office COFOG URL: %s",
                exc,
            )
            continue
        if response.status_code != 200:
            continue
        content_type: str = response.headers.get("Content-Type", "")
        if (
            "spreadsheet" in content_type
            or len(response.content) >= JP_CAO_COFOG_MIN_XLSX_BYTES
        ):
            return cofog_xlsx_url
    return None


def download_japan_cabinet_office_cofog(row_key: str) -> list[ScrapingResult]:
    """Download Supporting Table 7 (COFOG) and parse one function's outlays."""
    cofog_xlsx_url: str | None = _find_japan_cabinet_office_cofog_xlsx_url()
    if cofog_xlsx_url is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "No Japan Cabinet Office COFOG workbook found in the last "
                    f"{JP_CAO_COFOG_URL_LOOKBACK_YEARS} annual-estimates releases."
                ),
            )
        ]
    response: requests.Response = requests.get(url=cofog_xlsx_url, timeout=60)
    if response.status_code >= 400:
        logger.warning(
            "Error scraping Japan Cabinet Office COFOG: %s",
            response.text,
        )
        return [ScrapingResult(period=None, data_value=None, comment=response.text)]
    try:
        return parse_japan_cabinet_office_cofog_workbook(
            workbook_bytes=response.content,
            row_key=row_key,
        )
    except Exception as exc:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Error parsing Japan Cabinet Office COFOG Excel: {exc}",
            )
        ]


def _find_japan_cabinet_office_kakei_xlsx_url() -> str | None:
    """Return the download URL of the latest household disposable-income workbook.

    Lists 'kakei_YYqN.xlsx' links on the Japanese files index and picks the
    newest year/quarter. Returns 'None' when the page or links are missing.
    """
    response: requests.Response = requests.get(
        url=JP_CAO_KAKEI_FILES_PAGE_URL,
        timeout=60,
    )
    if response.status_code >= 400:
        return None
    workbook_paths: list[str] = re.findall(
        pattern=r'href="(\d+/tables/kakei_\d+q[1-4]\.xlsx)"',
        string=response.text,
        flags=re.IGNORECASE,
    )
    if not workbook_paths:
        return None
    newest_path: str = max(workbook_paths, key=get_kakei_workbook_path_sort_key)
    return urljoin(base=JP_CAO_KAKEI_FILES_ORIGIN, url=newest_path)


def download_japan_cabinet_office_kakei_column(
    column_index: int,
) -> list[ScrapingResult]:
    """Download the latest kakei workbook and parse one SA column."""
    xlsx_url: str | None = _find_japan_cabinet_office_kakei_xlsx_url()
    if xlsx_url is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "Could not find Japan Cabinet Office household disposable "
                    "income Excel URL."
                ),
            )
        ]
    response: requests.Response = requests.get(url=xlsx_url, timeout=60)
    if response.status_code >= 400:
        logger.warning(
            "Error scraping Japan Cabinet Office kakei: %s",
            response.text,
        )
        return [ScrapingResult(period=None, data_value=None, comment=response.text)]
    try:
        return parse_japan_cabinet_office_kakei_workbook(
            workbook_bytes=response.content,
            column_index=column_index,
        )
    except Exception as exc:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "Error parsing Japan Cabinet Office household disposable "
                    f"income Excel: {exc}"
                ),
            )
        ]


def download_japan_cabinet_office_shouhi_column(
    column_index: int,
) -> list[ScrapingResult]:
    """Download the SA Consumer Confidence Survey Excel and parse one column."""
    response: requests.Response = requests.get(
        url=JP_CAO_SHOUHI_SA_XLSX_URL,
        timeout=60,
    )
    if response.status_code >= 400:
        logger.warning(
            "Error scraping Japan Cabinet Office shouhi survey: %s",
            response.text,
        )
        return [ScrapingResult(period=None, data_value=None, comment=response.text)]
    try:
        return parse_japan_cabinet_office_shouhi_workbook(
            workbook_bytes=response.content,
            column_index=column_index,
        )
    except Exception as exc:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    f"Error parsing Japan Cabinet Office shouhi survey Excel: {exc}"
                ),
            )
        ]


def _find_japan_cabinet_office_di_historical_xlsx_url() -> str | None:
    """Return the latest Indexes of Business Conditions historical workbook URL.

    The ESRI DI page lists a dated 'MMddci.xlsx' historical file each release.
    Individual-series files ('ci1' / 'ci2' / 'ci3') and contribution workbooks
    are ignored.
    """
    response: requests.Response = requests.get(url=JP_CAO_DI_PAGE_URL, timeout=60)
    if response.status_code >= 400:
        logger.warning(
            "Error scraping Japan Cabinet Office DI page: %s",
            response.text,
        )
        return None
    matched_names: list[str] = re.findall(
        pattern=JP_CAO_DI_HISTORICAL_XLSX_NAME_PATTERN,
        string=response.text,
    )
    historical_names: list[str] = [
        workbook_name
        for workbook_name in matched_names
        if re.fullmatch(pattern=r"\d{4}ci\.xlsx", string=workbook_name) is not None
    ]
    if not historical_names:
        return None
    # The release page lists the current historical workbook; take the first hit.
    return urljoin(base=JP_CAO_DI_FILES_ORIGIN, url=historical_names[0])


def download_japan_cabinet_office_di_column(
    column_index: int,
) -> list[ScrapingResult]:
    """Download the DI historical Excel and parse one Composite Index column."""
    di_xlsx_url: str | None = _find_japan_cabinet_office_di_historical_xlsx_url()
    if di_xlsx_url is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "No Japan Cabinet Office Indexes of Business Conditions "
                    "historical workbook found on the release page."
                ),
            )
        ]
    response: requests.Response = requests.get(url=di_xlsx_url, timeout=60)
    if response.status_code >= 400:
        logger.warning(
            "Error scraping Japan Cabinet Office DI historical workbook: %s",
            response.text,
        )
        return [ScrapingResult(period=None, data_value=None, comment=response.text)]
    try:
        return parse_japan_cabinet_office_di_workbook(
            workbook_bytes=response.content,
            column_index=column_index,
        )
    except Exception as exc:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "Error parsing Japan Cabinet Office Indexes of Business "
                    f"Conditions Excel: {exc}"
                ),
            )
        ]


def scrape_japan_cabinet_office_machinery_orders_from_estat() -> list[ScrapingResult]:
    """Scrape private excl. volatile machinery orders (billion yen SA) from e-Stat."""
    payload: EstatStatsDataPayload | None = fetch_estat_stats_data(
        stats_data_id=JP_CAO_MACHINERY_ORDERS_STATS_DATA_ID,
        query_params={
            "cdCat01": JP_CAO_MACHINERY_ORDERS_DEMAND_CODE,
            "cdCat02": JP_CAO_MACHINERY_ORDERS_SA_SERIES_CODE,
        },
        log_label="CAO machinery orders",
    )
    if payload is None:
        return []
    economic_data: list[ScrapingResult] = []
    for raw_value in payload["values"]:
        time_code: str = str(raw_value.get("@time") or "").strip()
        amount_text: str = str(raw_value.get("$") or "").strip().replace(",", "")
        if not time_code or not amount_text:
            continue
        period: date | None = parse_estat_month_time_code(time_code=time_code)
        if period is None:
            continue
        try:
            million_yen: float = float(amount_text)
        except ValueError:
            continue
        economic_data.append(
            ScrapingResult(
                period=period,
                data_value=(
                    million_yen / JP_CAO_MACHINERY_ORDERS_MILLION_YEN_PER_BILLION
                ),
                comment="",
            )
        )
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


def filter_japan_cabinet_office_download_results(
    parsed: list[ScrapingResult],
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    empty_comment: str,
) -> list[ScrapingResult]:
    """Return filtered download scrape results or one error/empty result."""
    if is_japan_cabinet_office_error_result(economic_data=parsed):
        return parsed
    if not parsed:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=empty_comment,
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=parsed,
        target_period=target_period,
        frequency=frequency,
    )
