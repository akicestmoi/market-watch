"""Eurostat SBS industry profitability scraping."""

import logging
from datetime import date
from typing import NamedTuple

import requests
from cachetools.func import ttl_cache
from pydantic import ValidationError

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from core.services.calendar import get_local_today
from economic_overview.services.config.eurostat import (
    EUROSTAT_API_DEFAULT_PARAMS,
    EUROSTAT_STATISTICS_API_BASE_URL,
)
from economic_overview.services.config.industry_profitability import (
    EUROSTAT_SBS_HISTORICAL_DATASETS,
    EUROSTAT_SBS_HISTORICAL_END_YEAR,
    EUROSTAT_SBS_HISTORICAL_GOS_INDICATOR,
    EUROSTAT_SBS_HISTORICAL_GVA_INDICATOR,
    EUROSTAT_SBS_HISTORICAL_START_YEAR,
    EUROSTAT_SBS_HISTORICAL_TURNOVER_INDICATOR,
    EUROSTAT_SBS_OVERVIEW_DATASET,
    EUROSTAT_SBS_OVERVIEW_GOS_INDICATOR,
    EUROSTAT_SBS_OVERVIEW_GVA_INDICATOR,
    EUROSTAT_SBS_OVERVIEW_START_YEAR,
    EUROSTAT_SBS_OVERVIEW_TURNOVER_INDICATOR,
)
from economic_overview.services.scrapers.common import ScrapedIndustryProfitability
from economic_overview.services.scrapers.eurostat.common import (
    EUROSTAT_JSONSTAT_ADAPTER,
    EurostatJsonStatCategory,
    EurostatJsonStatDimension,
    EurostatJsonStatPayload,
    decode_eurostat_flat_index,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class _SbsMetricIndicators(NamedTuple):
    """Turnover / GOS / GVA indicator codes for one SBS dataset family."""

    turnover: str
    gos: str
    gva: str


class _NaceDivisionMetricValue(NamedTuple):
    """One NACE division's display label and printed indicator value."""

    label: str
    value: float


_OVERVIEW_INDICATORS: _SbsMetricIndicators = _SbsMetricIndicators(
    turnover=EUROSTAT_SBS_OVERVIEW_TURNOVER_INDICATOR,
    gos=EUROSTAT_SBS_OVERVIEW_GOS_INDICATOR,
    gva=EUROSTAT_SBS_OVERVIEW_GVA_INDICATOR,
)
_HISTORICAL_INDICATORS: _SbsMetricIndicators = _SbsMetricIndicators(
    turnover=EUROSTAT_SBS_HISTORICAL_TURNOVER_INDICATOR,
    gos=EUROSTAT_SBS_HISTORICAL_GOS_INDICATOR,
    gva=EUROSTAT_SBS_HISTORICAL_GVA_INDICATOR,
)


def _is_nace_rev2_division_code(nace_code: str) -> bool:
    """True for NACE Rev. 2 division codes such as 'C10' or 'B08'."""
    return len(nace_code) == 3 and nace_code[0].isalpha() and nace_code[1:].isdigit()


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _fetch_eurostat_sbs_payload(
    *,
    dataset: str,
    geo: str,
    year: int,
    indicator_dimension: str,
    indicator: str,
) -> EurostatJsonStatPayload | None:
    """GET one FR year × indicator slice from a Eurostat SBS dataset."""
    # Usage of dict: built for requests.get(params=...); keys are API query names.
    query_params: dict[str, str] = {
        "format": EUROSTAT_API_DEFAULT_PARAMS["format"],
        "lang": EUROSTAT_API_DEFAULT_PARAMS["lang"],
        "geo": geo,
        "time": str(year),
        indicator_dimension: indicator,
    }
    url: str = f"{EUROSTAT_STATISTICS_API_BASE_URL}{dataset}"
    try:
        response: requests.Response = requests.get(
            url=url, params=query_params, timeout=120
        )
        response.raise_for_status()
        return EUROSTAT_JSONSTAT_ADAPTER.validate_python(response.json())
    except (requests.RequestException, ValidationError, ValueError) as exc:
        logger.warning(
            "Eurostat SBS fetch failed dataset=%s geo=%s year=%s indicator=%s: %s",
            dataset,
            geo,
            year,
            indicator,
            exc,
        )
        return None


def _extract_division_values_by_code(
    payload: EurostatJsonStatPayload,
) -> dict[str, _NaceDivisionMetricValue]:
    """Map each NACE Rev. 2 division code to its label and printed value."""
    # Usage of dict: NACE division code → label + printed indicator value.
    values_by_code: dict[str, _NaceDivisionMetricValue] = {}
    dimension_ids: list[str] = payload["id"]
    sizes: list[int] = payload["size"]
    if "nace_r2" not in dimension_ids:
        return {}
    nace_offset: int = dimension_ids.index("nace_r2")
    nace_dimension: EurostatJsonStatDimension = payload["dimension"].get(
        "nace_r2", EurostatJsonStatDimension()
    )
    nace_category: EurostatJsonStatCategory = nace_dimension.get(
        "category", EurostatJsonStatCategory()
    )
    nace_index: dict[str, int] = nace_category.get("index") or {}
    nace_labels: dict[str, str] = nace_category.get("label") or {}
    # Usage of dict: JSON-stat position → NACE division code.
    position_to_nace: dict[int, str] = {
        position: nace_code for nace_code, position in nace_index.items()
    }
    for flat_index_str, raw_value in payload["value"].items():
        if raw_value is None:
            continue
        try:
            coordinates: list[int] = decode_eurostat_flat_index(
                flat_index=int(flat_index_str),
                sizes=sizes,
            )
            nace_code: str = position_to_nace[coordinates[nace_offset]]
        except (
            KeyError,
            TypeError,
            ValueError,
        ):
            continue
        if not _is_nace_rev2_division_code(nace_code=nace_code):
            continue
        values_by_code[nace_code] = _NaceDivisionMetricValue(
            label=nace_labels.get(nace_code, nace_code),
            value=float(raw_value),
        )
    return values_by_code


def _fetch_division_metric_map(
    *,
    dataset: str,
    year: int,
    indicator_dimension: str,
    indicator: str,
) -> dict[str, _NaceDivisionMetricValue]:
    """Fetch one SBS indicator; return NACE division code → label/value."""
    payload: EurostatJsonStatPayload | None = _fetch_eurostat_sbs_payload(
        dataset=dataset,
        geo="FR",
        year=year,
        indicator_dimension=indicator_dimension,
        indicator=indicator,
    )
    if payload is None:
        return {}
    return _extract_division_values_by_code(payload=payload)


def _merge_metric_maps_into_scraped_industry_profitabilities(
    *,
    period: date,
    turnover_by_code: dict[str, _NaceDivisionMetricValue],
    gos_by_code: dict[str, _NaceDivisionMetricValue],
    gva_by_code: dict[str, _NaceDivisionMetricValue],
) -> list[ScrapedIndustryProfitability]:
    """Build scraped industry profitabilities for every NACE code in any metric map."""
    industry_codes: set[str] = (
        set(turnover_by_code) | set(gos_by_code) | set(gva_by_code)
    )
    scraped_industry_profitabilities: list[ScrapedIndustryProfitability] = []
    for industry_code in sorted(industry_codes):
        turnover_entry: _NaceDivisionMetricValue | None = turnover_by_code.get(
            industry_code
        )
        gos_entry: _NaceDivisionMetricValue | None = gos_by_code.get(industry_code)
        gva_entry: _NaceDivisionMetricValue | None = gva_by_code.get(industry_code)
        fallback_metric: _NaceDivisionMetricValue = _NaceDivisionMetricValue(
            label=industry_code, value=0.0
        )
        industry_label: str = (
            turnover_entry or gos_entry or gva_entry or fallback_metric
        ).label
        scraped_industry_profitabilities.append(
            ScrapedIndustryProfitability(
                industry_code=industry_code,
                industry_label=industry_label,
                period=period,
                turnover=None if turnover_entry is None else turnover_entry.value,
                operating_profit=None if gos_entry is None else gos_entry.value,
                gva=None if gva_entry is None else gva_entry.value,
            )
        )
    return scraped_industry_profitabilities


def _scrape_historical_sbs_year(year: int) -> list[ScrapedIndustryProfitability]:
    """Scrape NACE-division turnover / GOS / GVA for one historical SBS year."""
    # Usage of dict: NACE code → metric; later annexes do not overwrite earlier.
    turnover_by_code: dict[str, _NaceDivisionMetricValue] = {}
    gos_by_code: dict[str, _NaceDivisionMetricValue] = {}
    gva_by_code: dict[str, _NaceDivisionMetricValue] = {}
    for dataset in EUROSTAT_SBS_HISTORICAL_DATASETS:
        for target_map, indicator in (
            (turnover_by_code, _HISTORICAL_INDICATORS.turnover),
            (gos_by_code, _HISTORICAL_INDICATORS.gos),
            (gva_by_code, _HISTORICAL_INDICATORS.gva),
        ):
            for industry_code, entry in _fetch_division_metric_map(
                dataset=dataset,
                year=year,
                indicator_dimension="indic_sb",
                indicator=indicator,
            ).items():
                if industry_code not in target_map:
                    target_map[industry_code] = entry
    return _merge_metric_maps_into_scraped_industry_profitabilities(
        period=date(year=year, month=1, day=1),
        turnover_by_code=turnover_by_code,
        gos_by_code=gos_by_code,
        gva_by_code=gva_by_code,
    )


def _scrape_overview_sbs_year(year: int) -> list[ScrapedIndustryProfitability]:
    """Scrape NACE-division turnover / GOS / GVA for one SBS overview year."""
    # Usage of dict: NACE division code → label + printed indicator value.
    turnover_by_code: dict[str, _NaceDivisionMetricValue] = _fetch_division_metric_map(
        dataset=EUROSTAT_SBS_OVERVIEW_DATASET,
        year=year,
        indicator_dimension="indic_sbs",
        indicator=_OVERVIEW_INDICATORS.turnover,
    )
    # Usage of dict: NACE division code → label + printed indicator value.
    gos_by_code: dict[str, _NaceDivisionMetricValue] = _fetch_division_metric_map(
        dataset=EUROSTAT_SBS_OVERVIEW_DATASET,
        year=year,
        indicator_dimension="indic_sbs",
        indicator=_OVERVIEW_INDICATORS.gos,
    )
    # Usage of dict: NACE division code → label + printed indicator value.
    gva_by_code: dict[str, _NaceDivisionMetricValue] = _fetch_division_metric_map(
        dataset=EUROSTAT_SBS_OVERVIEW_DATASET,
        year=year,
        indicator_dimension="indic_sbs",
        indicator=_OVERVIEW_INDICATORS.gva,
    )
    return _merge_metric_maps_into_scraped_industry_profitabilities(
        period=date(year=year, month=1, day=1),
        turnover_by_code=turnover_by_code,
        gos_by_code=gos_by_code,
        gva_by_code=gva_by_code,
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_industry_profitability_from_eurostat_sbs() -> list[
    ScrapedIndustryProfitability
]:
    """Scrape FR NACE Rev. 2 division turnover, GOS, and GVA from SBS."""
    scraped_industry_profitabilities: list[ScrapedIndustryProfitability] = []
    for year in range(
        EUROSTAT_SBS_HISTORICAL_START_YEAR,
        EUROSTAT_SBS_HISTORICAL_END_YEAR + 1,
    ):
        scraped_industry_profitabilities.extend(_scrape_historical_sbs_year(year=year))
    latest_year: int = get_local_today().year
    for year in range(EUROSTAT_SBS_OVERVIEW_START_YEAR, latest_year + 1):
        scraped_industry_profitabilities.extend(_scrape_overview_sbs_year(year=year))
    return scraped_industry_profitabilities
