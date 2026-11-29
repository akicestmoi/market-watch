"""Ingest industry profitability tables for US / FR / JP charts."""

import logging
from datetime import date
from enum import StrEnum
from typing import NamedTuple, TypedDict

from core.services.calendar import get_local_today
from core.services.concurrency import map_concurrently
from data_visualization.services.cache import bump_economic_display_cache
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
    IndicatorBaseCurrencyChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.industry_profitability import (
    IndustryClassificationChoices,
    IndustryProfitabilityModel,
)
from economic_overview.services.config.industry_profitability import (
    INDUSTRY_CLASSIFICATION_BY_LOCATION,
    INDUSTRY_PROFITABILITY_CURRENCY_BY_LOCATION,
    INDUSTRY_PROFITABILITY_LOCATIONS,
    INDUSTRY_PROFITABILITY_START_YEAR,
    INDUSTRY_PROFITABILITY_UNIT_BY_LOCATION,
)
from economic_overview.services.scrapers.bea import get_industry_profitability_from_bea
from economic_overview.services.scrapers.common import ScrapedIndustryProfitability
from economic_overview.services.scrapers.eurostat.sbs import (
    get_industry_profitability_from_eurostat_sbs,
)
from economic_overview.services.scrapers.jp_cabinet_office.industry_profitability import (
    get_industry_profitability_from_japan_cabinet_office,
)
from economic_overview.services.scrapers.mof import get_industry_profitability_from_mof

logger: logging.Logger = logging.getLogger(name=__name__)


def upsert_industry_profitabilities(
    location: EconomicDataLocationChoices,
    scraped_industry_profitabilities: list[ScrapedIndustryProfitability],
    *,
    classification: IndustryClassificationChoices,
    source: EconomicDataSourceChoices,
) -> int:
    """
    Upsert scraped industry-year profitabilities for one location ×
    classification.
    """
    if not scraped_industry_profitabilities:
        return 0
    base_unit: IndicatorBaseUnitChoices = INDUSTRY_PROFITABILITY_UNIT_BY_LOCATION[
        location
    ]
    base_currency: IndicatorBaseCurrencyChoices = (
        INDUSTRY_PROFITABILITY_CURRENCY_BY_LOCATION[location]
    )
    upserted_count: int = 0
    for scraped_industry_profitability in scraped_industry_profitabilities:
        period: date = scraped_industry_profitability["period"]
        if period.year < INDUSTRY_PROFITABILITY_START_YEAR:
            continue
        IndustryProfitabilityModel.objects.update_or_create(
            location=location.value,
            classification=classification.value,
            industry_code=scraped_industry_profitability["industry_code"],
            period=period,
            defaults={
                "industry_label": scraped_industry_profitability["industry_label"],
                "turnover": scraped_industry_profitability["turnover"],
                "operating_profit": scraped_industry_profitability["operating_profit"],
                "gva": scraped_industry_profitability["gva"],
                "base_unit": base_unit.value,
                "base_currency": base_currency.value,
                "source": source.value,
            },
        )
        upserted_count += 1
    IndustryProfitabilityModel.objects.filter(
        location=location.value,
        classification=classification.value,
        period__year__lt=INDUSTRY_PROFITABILITY_START_YEAR,
    ).delete()
    return upserted_count


class _IndustryProfitabilityScrapeTarget(NamedTuple):
    """One survey scrape job (location × classification/source)."""

    location: EconomicDataLocationChoices
    classification: IndustryClassificationChoices
    source: EconomicDataSourceChoices


class _IndustryProfitabilityScrapeBatch(TypedDict):
    """One classification/source scrape batch ready for upsert."""

    location: EconomicDataLocationChoices
    classification: IndustryClassificationChoices
    source: EconomicDataSourceChoices
    scraped_industry_profitabilities: list[ScrapedIndustryProfitability]


def _list_industry_profitability_scrape_targets(
    locations: list[EconomicDataLocationChoices],
) -> list[_IndustryProfitabilityScrapeTarget]:
    """Build scrape targets for the given locations (JP yields MOF + ESRI)."""
    scrape_targets: list[_IndustryProfitabilityScrapeTarget] = []
    location: EconomicDataLocationChoices
    for location in locations:
        match location:
            case EconomicDataLocationChoices.FR:
                scrape_targets.append(
                    _IndustryProfitabilityScrapeTarget(
                        location=location,
                        classification=INDUSTRY_CLASSIFICATION_BY_LOCATION[location],
                        source=EconomicDataSourceChoices.EUROSTAT,
                    )
                )
            case EconomicDataLocationChoices.US:
                scrape_targets.append(
                    _IndustryProfitabilityScrapeTarget(
                        location=location,
                        classification=INDUSTRY_CLASSIFICATION_BY_LOCATION[location],
                        source=EconomicDataSourceChoices.BEA,
                    )
                )
            case EconomicDataLocationChoices.JP:
                scrape_targets.append(
                    _IndustryProfitabilityScrapeTarget(
                        location=location,
                        classification=(
                            IndustryClassificationChoices.MOF_CORPORATE_INDUSTRY
                        ),
                        source=EconomicDataSourceChoices.MOF,
                    )
                )
                scrape_targets.append(
                    _IndustryProfitabilityScrapeTarget(
                        location=location,
                        classification=(
                            IndustryClassificationChoices.ESRI_ECONOMIC_ACTIVITY
                        ),
                        source=EconomicDataSourceChoices.JP_CABINET_OFFICE,
                    )
                )
            case _:
                continue
    return scrape_targets


def _scrape_industry_profitability_target(
    scrape_target: _IndustryProfitabilityScrapeTarget,
) -> _IndustryProfitabilityScrapeBatch | None:
    """Scrape one survey target. Returns None when the scrape raises."""
    try:
        scraped_industry_profitabilities: list[ScrapedIndustryProfitability]
        match (scrape_target.location, scrape_target.source):
            case (
                EconomicDataLocationChoices.FR,
                EconomicDataSourceChoices.EUROSTAT,
            ):
                scraped_industry_profitabilities = (
                    get_industry_profitability_from_eurostat_sbs()
                )
            case (EconomicDataLocationChoices.US, EconomicDataSourceChoices.BEA):
                scraped_industry_profitabilities = get_industry_profitability_from_bea()
            case (EconomicDataLocationChoices.JP, EconomicDataSourceChoices.MOF):
                scraped_industry_profitabilities = get_industry_profitability_from_mof()
            case (
                EconomicDataLocationChoices.JP,
                EconomicDataSourceChoices.JP_CABINET_OFFICE,
            ):
                scraped_industry_profitabilities = (
                    get_industry_profitability_from_japan_cabinet_office()
                )
            case _:
                scraped_industry_profitabilities = []
        return _IndustryProfitabilityScrapeBatch(
            location=scrape_target.location,
            classification=scrape_target.classification,
            source=scrape_target.source,
            scraped_industry_profitabilities=scraped_industry_profitabilities,
        )
    except Exception:
        logger.exception(
            "Industry profitability scrape failed for %s (%s)",
            scrape_target.location.value,
            scrape_target.source.value,
        )
        return None


class IndustryProfitabilityIngestStatus(StrEnum):
    """Per-location outcome for one industry profitability ingest run."""

    SUCCESS = "success"
    UNCHANGED = "unchanged"
    FAILED = "failed"
    SKIPPED = "skipped"


class IndustryProfitabilityLocationResult(TypedDict):
    """Ingest result for one charts location."""

    location: str
    status: str
    upserted_count: int
    message: str


class IndustryProfitabilityIngestReport(TypedDict):
    """Summary returned by the industry profitability Celery task."""

    as_of: str
    status: str
    message: str
    results: list[IndustryProfitabilityLocationResult]


def _get_upsert_industry_profitability_location_result(
    location: EconomicDataLocationChoices,
    *,
    upserted_count: int,
    error: str | None,
) -> IndustryProfitabilityLocationResult:
    """Build the per-location ingest result from upsert totals or a scrape error."""
    if error is not None:
        return IndustryProfitabilityLocationResult(
            location=location.value,
            status=IndustryProfitabilityIngestStatus.FAILED.value,
            upserted_count=0,
            message=error,
        )
    if upserted_count == 0:
        return IndustryProfitabilityLocationResult(
            location=location.value,
            status=IndustryProfitabilityIngestStatus.UNCHANGED.value,
            upserted_count=0,
            message="No industry profitability scraped.",
        )
    return IndustryProfitabilityLocationResult(
        location=location.value,
        status=IndustryProfitabilityIngestStatus.SUCCESS.value,
        upserted_count=upserted_count,
        message=f"Upserted {upserted_count} industry-year profitability figure(s).",
    )


def _upsert_industry_profitability_scrape_batches(
    locations: list[EconomicDataLocationChoices],
    scrape_targets: list[_IndustryProfitabilityScrapeTarget],
    scrape_batches: list[_IndustryProfitabilityScrapeBatch | None],
) -> list[IndustryProfitabilityLocationResult]:
    """Upsert scrape batches on this thread and assemble per-location results."""
    # Usage of dict: accumulate upsert counts / first error per charts location.
    upserted_count_by_location: dict[EconomicDataLocationChoices, int] = {
        location: 0 for location in locations
    }
    error_by_location: dict[EconomicDataLocationChoices, str | None] = {
        location: None for location in locations
    }
    scrape_target: _IndustryProfitabilityScrapeTarget
    scrape_batch: _IndustryProfitabilityScrapeBatch | None
    for scrape_target, scrape_batch in zip(scrape_targets, scrape_batches, strict=True):
        if scrape_batch is None:
            if error_by_location[scrape_target.location] is None:
                error_by_location[scrape_target.location] = (
                    f"Scrape failed for {scrape_target.source.value}."
                )
            continue
        if error_by_location[scrape_target.location] is not None:
            continue
        try:
            upserted_count_by_location[scrape_target.location] += (
                upsert_industry_profitabilities(
                    location=scrape_batch["location"],
                    scraped_industry_profitabilities=scrape_batch[
                        "scraped_industry_profitabilities"
                    ],
                    classification=scrape_batch["classification"],
                    source=scrape_batch["source"],
                )
            )
        except Exception as exc:
            logger.exception(
                "Industry profitability upsert failed for %s: %s",
                scrape_target.location.value,
                exc,
            )
            error_by_location[scrape_target.location] = str(exc)
            upserted_count_by_location[scrape_target.location] = 0
    return [
        _get_upsert_industry_profitability_location_result(
            location=location,
            upserted_count=upserted_count_by_location[location],
            error=error_by_location[location],
        )
        for location in locations
    ]


def _build_industry_profitability_ingest_report(
    *,
    reference_date: date,
    results: list[IndustryProfitabilityLocationResult],
) -> IndustryProfitabilityIngestReport:
    """Turn per-location upsert results into the ingest report payload."""
    failed: list[str] = [
        result["location"]
        for result in results
        if result["status"] == IndustryProfitabilityIngestStatus.FAILED.value
    ]
    succeeded: list[str] = [
        result["location"]
        for result in results
        if result["status"] == IndustryProfitabilityIngestStatus.SUCCESS.value
    ]
    message: str = (
        f"Industry profitability ingest: {len(succeeded)} location(s) updated, "
        f"{len(failed)} failed."
    )
    logger.info(msg=message)
    bump_economic_display_cache()
    return IndustryProfitabilityIngestReport(
        as_of=reference_date.isoformat(),
        status=(
            IndustryProfitabilityIngestStatus.FAILED.value
            if failed and not succeeded
            else IndustryProfitabilityIngestStatus.SUCCESS.value
        ),
        message=message,
        results=results,
    )


def ingest_industry_profitability(
    *,
    as_of: date | None = None,
    force: bool = False,
) -> IndustryProfitabilityIngestReport:
    """Ingest US / FR / JP industry profitability tables.

    Scrapes survey targets concurrently (including JP MOF + ESRI in parallel),
    then upserts on this thread. Normally only runs on calendar day 1. Pass
    'force=True' to run on any day (manual runs and tests).
    """
    reference_date: date = as_of if as_of is not None else get_local_today()
    if not force and reference_date.day != 1:
        message: str = (
            f"Skipped: {reference_date.isoformat()} is not the first calendar day "
            f"of the month."
        )
        logger.info(msg=message)
        return IndustryProfitabilityIngestReport(
            as_of=reference_date.isoformat(),
            status=IndustryProfitabilityIngestStatus.SKIPPED.value,
            message=message,
            results=[],
        )

    locations: list[EconomicDataLocationChoices] = list(
        INDUSTRY_PROFITABILITY_LOCATIONS
    )
    scrape_targets: list[_IndustryProfitabilityScrapeTarget] = (
        _list_industry_profitability_scrape_targets(locations=locations)
    )
    scrape_batches: list[_IndustryProfitabilityScrapeBatch | None] = map_concurrently(
        function=_scrape_industry_profitability_target,
        items=scrape_targets,
    )
    results: list[IndustryProfitabilityLocationResult] = (
        _upsert_industry_profitability_scrape_batches(
            locations=locations,
            scrape_targets=scrape_targets,
            scrape_batches=scrape_batches,
        )
    )
    return _build_industry_profitability_ingest_report(
        reference_date=reference_date,
        results=results,
    )
