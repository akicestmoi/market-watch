"""Ingest customs trade rankings for US / FR / JP."""

import logging
from datetime import date
from enum import StrEnum
from typing import NamedTuple, TypedDict

from django.db import transaction
from django.db.models import QuerySet

from core.services.calendar import get_local_today
from core.services.concurrency import map_concurrently
from data_visualization.services.cache import bump_economic_display_cache
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
)
from economic_overview.models.trade_ranking import (
    TradeBreakdownChoices,
    TradeFlowChoices,
    TradeRankingModel,
    TradeTypeChoices,
)
from economic_overview.services.config.trade_ranking import (
    TRADE_RANKING_LOCATIONS,
    TRADE_RANKING_PROFILE_BY_TYPE,
    TRADE_RANKING_REFRESH_YEARS,
    TRADE_SOURCE_BY_LOCATION,
    TradeRankingProfile,
)
from economic_overview.services.scrapers.census_trade import (
    get_trade_rankings_from_census,
    list_trade_partners_by_product_from_census,
)
from economic_overview.services.scrapers.common import (
    ScrapedTradeProductPartnerRanking,
    ScrapedTradeRanking,
    TradeProductCodesByPeriodFlow,
)
from economic_overview.services.scrapers.eurostat_comext import (
    get_trade_rankings_from_comext,
    list_trade_partners_by_product_from_comext,
)
from economic_overview.services.scrapers.jp_customs import (
    get_trade_rankings_from_jp_customs,
    list_trade_partners_by_product_from_jp_customs,
)

logger: logging.Logger = logging.getLogger(name=__name__)

_TRADE_LABEL_MAX_LENGTH: int = 255


class _TradeRankingSetKey(NamedTuple):
    """Identity of one replaceable trade ranking set in storage."""

    period: date
    flow: TradeFlowChoices
    breakdown: TradeBreakdownChoices
    product_code_for_set: str


class _TradeRankingToUpsert(TypedDict):
    """One trade ranking ready to replace a stored ranking set."""

    period: date
    flow: TradeFlowChoices
    breakdown: TradeBreakdownChoices
    rank: int
    product_code: str
    product_label: str
    partner_code: str
    partner_label: str
    trade_value: float


def _get_trade_ranking_set_key(
    trade_ranking: _TradeRankingToUpsert,
) -> _TradeRankingSetKey:
    """Group key for ranking-set replace: product×partner or Top-N per breakdown."""
    product_code_for_set: str = (
        trade_ranking["product_code"]
        if trade_ranking["breakdown"] == TradeBreakdownChoices.PRODUCT_PARTNER
        else ""
    )
    return _TradeRankingSetKey(
        period=trade_ranking["period"],
        flow=trade_ranking["flow"],
        breakdown=trade_ranking["breakdown"],
        product_code_for_set=product_code_for_set,
    )


def _replace_trade_ranking_set(
    location: EconomicDataLocationChoices,
    ranking_set: list[_TradeRankingToUpsert],
    *,
    trade_type: TradeTypeChoices,
    source: EconomicDataSourceChoices,
    period: date,
    flow: TradeFlowChoices,
    breakdown: TradeBreakdownChoices,
    product_code_for_set: str,
) -> int:
    """Delete one ranking set, then bulk-create the scraped rankings for it."""
    ranking_set_filter: QuerySet[TradeRankingModel] = TradeRankingModel.objects.filter(
        trade_type=trade_type.value,
        location=location.value,
        period=period,
        flow=flow,
        breakdown=breakdown,
    )
    if breakdown == TradeBreakdownChoices.PRODUCT_PARTNER:
        ranking_set_filter = ranking_set_filter.filter(
            product_code=product_code_for_set
        )
    with transaction.atomic():
        ranking_set_filter.delete()
        TradeRankingModel.objects.bulk_create(
            [
                TradeRankingModel(
                    trade_type=trade_type.value,
                    location=location.value,
                    period=period,
                    flow=flow,
                    breakdown=breakdown,
                    rank=trade_ranking["rank"],
                    product_code=trade_ranking["product_code"],
                    product_label=trade_ranking["product_label"],
                    partner_code=trade_ranking["partner_code"],
                    partner_label=trade_ranking["partner_label"],
                    trade_value=trade_ranking["trade_value"],
                    source=source.value,
                )
                for trade_ranking in ranking_set
            ]
        )
    return len(ranking_set)


def upsert_trade_rankings(
    location: EconomicDataLocationChoices,
    trade_rankings: list[_TradeRankingToUpsert],
    *,
    trade_type: TradeTypeChoices,
) -> int:
    """Replace stored rankings for each touched ranking set with the scraped list.

    Each scrape is a full Top-N (or full partner list for one product), so the
    ranking set is deleted first; otherwise dropped ranks would linger.
    """
    if not trade_rankings:
        return 0
    try:
        source: EconomicDataSourceChoices = TRADE_SOURCE_BY_LOCATION[location]
    except KeyError as exc:
        raise ValueError(f"Unsupported trade ranking location: {location}") from exc
    # Usage of dict: group rankings by replace set (period, flow, breakdown[, product]).
    rankings_by_set: dict[_TradeRankingSetKey, list[_TradeRankingToUpsert]] = {}
    trade_ranking: _TradeRankingToUpsert
    ranking_set_key: _TradeRankingSetKey
    ranking_set: list[_TradeRankingToUpsert]
    for trade_ranking in trade_rankings:
        rankings_by_set.setdefault(
            _get_trade_ranking_set_key(trade_ranking), []
        ).append(trade_ranking)

    upserted_count: int = 0
    for ranking_set_key, ranking_set in rankings_by_set.items():
        upserted_count += _replace_trade_ranking_set(
            location,
            ranking_set,
            trade_type=trade_type,
            source=source,
            period=ranking_set_key.period,
            flow=ranking_set_key.flow,
            breakdown=ranking_set_key.breakdown,
            product_code_for_set=ranking_set_key.product_code_for_set,
        )
    return upserted_count


class TradeRankingIngestStatus(StrEnum):
    """Per-location outcome for one trade-ranking ingest run."""

    SUCCESS = "success"
    UNCHANGED = "unchanged"
    FAILED = "failed"
    SKIPPED = "skipped"


class TradeRankingLocationResult(TypedDict):
    """Ingest result for one charts location and trade type."""

    location: EconomicDataLocationChoices
    trade_type: TradeTypeChoices
    status: TradeRankingIngestStatus
    upserted_count: int
    message: str


class TradeRankingIngestReport(TypedDict):
    """Summary returned by the trade ranking Celery task."""

    as_of: str
    status: TradeRankingIngestStatus
    message: str
    results: list[TradeRankingLocationResult]


def _truncate_trade_label(label: str) -> str:
    """Keep trade labels within the model CharField max length."""
    if len(label) <= _TRADE_LABEL_MAX_LENGTH:
        return label
    return label[: _TRADE_LABEL_MAX_LENGTH - 1] + "…"


def _format_trade_partner_label(partner_label: str) -> str:
    """Drop trailing notes such as '(incl. Hong Kong)' from partner names."""
    cleaned_label: str = partner_label.strip()
    if cleaned_label.endswith(")"):
        open_paren: int = cleaned_label.rfind(" (")
        if open_paren > 0:
            cleaned_label = cleaned_label[:open_paren].strip()
    return _truncate_trade_label(label=cleaned_label)


def _list_completed_calendar_years(history_years: int, *, as_of: date) -> list[int]:
    """Return the last 'history_years' completed calendar years before 'as_of'."""
    last_completed_year: int = as_of.year - 1
    return list(range(last_completed_year - history_years + 1, last_completed_year + 1))


def _list_years_to_scrape(
    history_years: int,
    *,
    as_of: date,
    full_history: bool,
) -> list[int]:
    """Choose full history years or only the recent revision window."""
    completed_years: list[int] = _list_completed_calendar_years(
        history_years=history_years, as_of=as_of
    )
    if full_history:
        return completed_years
    return completed_years[-TRADE_RANKING_REFRESH_YEARS:]


def _scrape_trade_rankings_for_location(
    location: EconomicDataLocationChoices,
    years: list[int],
    *,
    profile: TradeRankingProfile,
) -> list[ScrapedTradeRanking]:
    """Dispatch Top-N product/partner scrape to the location's customs source."""
    # Usage of dict: keys are provider classification '@code' values; values are human labels.
    product_label_by_code: dict[str, str] | None = profile.product_label_by_code or None
    match location:
        case EconomicDataLocationChoices.FR:
            return get_trade_rankings_from_comext(
                years,
                top_n=profile.ingest_top_n,
                product_codes=profile.product_codes,
                product_label_by_code=product_label_by_code,
            )
        case EconomicDataLocationChoices.US:
            return get_trade_rankings_from_census(
                years,
                top_n=profile.ingest_top_n,
                product_codes=profile.product_codes,
                product_label_by_code=product_label_by_code,
            )
        case EconomicDataLocationChoices.JP:
            return get_trade_rankings_from_jp_customs(
                years,
                top_n=profile.ingest_top_n,
                product_codes=profile.product_codes,
                product_label_by_code=product_label_by_code,
            )
        case _:
            return []


def _list_trade_rankings_from_topn_scrape(
    scraped_rankings: list[ScrapedTradeRanking],
) -> list[_TradeRankingToUpsert]:
    """Map Top-N scrapes onto the shared upsert ranking shape."""
    trade_rankings: list[_TradeRankingToUpsert] = []
    scraped_ranking: ScrapedTradeRanking
    product_code: str
    product_label: str
    partner_code: str
    partner_label: str
    for scraped_ranking in scraped_rankings:
        item_code: str = scraped_ranking["item_code"]
        if scraped_ranking["breakdown"] == TradeBreakdownChoices.PRODUCT:
            product_code, product_label, partner_code, partner_label = (
                item_code,
                _truncate_trade_label(label=scraped_ranking["item_label"]),
                "",
                "",
            )
        else:
            product_code, product_label, partner_code, partner_label = (
                "",
                "",
                item_code,
                _format_trade_partner_label(
                    partner_label=scraped_ranking["item_label"]
                ),
            )
        trade_rankings.append(
            _TradeRankingToUpsert(
                period=scraped_ranking["period"],
                flow=scraped_ranking["flow"],
                breakdown=scraped_ranking["breakdown"],
                rank=scraped_ranking["rank"],
                product_code=product_code,
                product_label=product_label,
                partner_code=partner_code,
                partner_label=partner_label,
                trade_value=scraped_ranking["trade_value"],
            )
        )
    return trade_rankings


def _list_trade_product_codes_by_period_flow(
    scraped_rankings: list[ScrapedTradeRanking],
) -> list[TradeProductCodesByPeriodFlow]:
    """Collect Top-N product codes per year/flow for the partner-by-product scrape."""
    trade_product_codes_by_period_flow: list[TradeProductCodesByPeriodFlow] = []
    scraped_ranking: ScrapedTradeRanking
    for scraped_ranking in scraped_rankings:
        if scraped_ranking["breakdown"] != TradeBreakdownChoices.PRODUCT:
            continue
        matching_entry: TradeProductCodesByPeriodFlow | None = next(
            (
                entry
                for entry in trade_product_codes_by_period_flow
                if entry["period"] == scraped_ranking["period"]
                and entry["flow"] == scraped_ranking["flow"]
            ),
            None,
        )
        if matching_entry is None:
            trade_product_codes_by_period_flow.append(
                TradeProductCodesByPeriodFlow(
                    period=scraped_ranking["period"],
                    flow=scraped_ranking["flow"],
                    product_codes=[scraped_ranking["item_code"]],
                )
            )
        else:
            matching_entry["product_codes"].append(scraped_ranking["item_code"])
    return trade_product_codes_by_period_flow


def _scrape_trade_partners_by_product(
    location: EconomicDataLocationChoices,
    years: list[int],
    trade_product_codes_by_period_flow: list[TradeProductCodesByPeriodFlow],
    *,
    profile: TradeRankingProfile,
) -> list[ScrapedTradeProductPartnerRanking]:
    """Scrape Top-N partners per product for the charts product filter."""
    if not trade_product_codes_by_period_flow:
        return []
    # Usage of dict: keys are provider classification '@code' values; values are human labels.
    product_label_by_code: dict[str, str] | None = profile.product_label_by_code or None
    match location:
        case EconomicDataLocationChoices.FR:
            return list_trade_partners_by_product_from_comext(
                years=years,
                trade_product_codes_by_period_flow=trade_product_codes_by_period_flow,
                top_n=profile.ingest_top_n,
                product_label_by_code=product_label_by_code,
            )
        case EconomicDataLocationChoices.US:
            return list_trade_partners_by_product_from_census(
                years=years,
                trade_product_codes_by_period_flow=trade_product_codes_by_period_flow,
                top_n=profile.ingest_top_n,
                product_label_by_code=product_label_by_code,
            )
        case EconomicDataLocationChoices.JP:
            return list_trade_partners_by_product_from_jp_customs(
                years=years,
                trade_product_codes_by_period_flow=trade_product_codes_by_period_flow,
                top_n=profile.ingest_top_n,
                product_label_by_code=product_label_by_code,
            )
        case _:
            return []


def _list_trade_rankings_from_product_partner_scrape(
    scraped_rankings: list[ScrapedTradeProductPartnerRanking],
) -> list[_TradeRankingToUpsert]:
    """Map product×partner scrapes onto the shared upsert ranking shape."""
    return [
        _TradeRankingToUpsert(
            period=scraped_ranking["period"],
            flow=scraped_ranking["flow"],
            breakdown=TradeBreakdownChoices.PRODUCT_PARTNER,
            rank=scraped_ranking["rank"],
            product_code=scraped_ranking["product_code"],
            product_label=_truncate_trade_label(label=scraped_ranking["product_label"]),
            partner_code=scraped_ranking["partner_code"],
            partner_label=_format_trade_partner_label(
                partner_label=scraped_ranking["partner_label"]
            ),
            trade_value=scraped_ranking["trade_value"],
        )
        for scraped_ranking in scraped_rankings
    ]


def _replace_trade_ranking_product_partner_sets(
    location: EconomicDataLocationChoices,
    trade_product_codes_by_period_flow: list[TradeProductCodesByPeriodFlow],
    trade_rankings: list[_TradeRankingToUpsert],
    *,
    trade_type: TradeTypeChoices,
) -> int:
    """Replace every expected product×partner set; empty scrape clears the set."""
    if not trade_product_codes_by_period_flow:
        return 0
    try:
        source: EconomicDataSourceChoices = TRADE_SOURCE_BY_LOCATION[location]
    except KeyError as exc:
        raise ValueError(f"Unsupported trade ranking location: {location}") from exc
    # Usage of dict: group rankings by replace set (period, flow, breakdown, product).
    rankings_by_set: dict[_TradeRankingSetKey, list[_TradeRankingToUpsert]] = {}
    trade_ranking: _TradeRankingToUpsert
    for trade_ranking in trade_rankings:
        rankings_by_set.setdefault(
            _get_trade_ranking_set_key(trade_ranking), []
        ).append(trade_ranking)

    upserted_count: int = 0
    trade_product_codes: TradeProductCodesByPeriodFlow
    product_code: str
    for trade_product_codes in trade_product_codes_by_period_flow:
        for product_code in trade_product_codes["product_codes"]:
            ranking_set_key: _TradeRankingSetKey = _TradeRankingSetKey(
                period=trade_product_codes["period"],
                flow=trade_product_codes["flow"],
                breakdown=TradeBreakdownChoices.PRODUCT_PARTNER,
                product_code_for_set=product_code,
            )
            upserted_count += _replace_trade_ranking_set(
                location,
                rankings_by_set.get(ranking_set_key, []),
                trade_type=trade_type,
                source=source,
                period=trade_product_codes["period"],
                flow=trade_product_codes["flow"],
                breakdown=TradeBreakdownChoices.PRODUCT_PARTNER,
                product_code_for_set=product_code,
            )
    return upserted_count


class _TradeRankingLocationScrapeRequest(NamedTuple):
    """One location × trade-type scrape job for concurrent trade ranking ingest."""

    location: EconomicDataLocationChoices
    trade_type: TradeTypeChoices
    as_of: date
    full_history: bool


class _TradeRankingLocationScrape(TypedDict):
    """HTTP scrape payload for one location × trade type (no ORM writes)."""

    location: EconomicDataLocationChoices
    trade_type: TradeTypeChoices
    error: str | None
    topn_rankings: list[_TradeRankingToUpsert]
    trade_product_codes_by_period_flow: list[TradeProductCodesByPeriodFlow]
    product_partner_rankings: list[_TradeRankingToUpsert]


def _scrape_trade_rankings_location_payload(
    *,
    request: _TradeRankingLocationScrapeRequest,
    profile: TradeRankingProfile,
    years: list[int],
) -> _TradeRankingLocationScrape:
    """Run Top-N and product×partner HTTP scrapes for one location."""
    scraped_rankings: list[ScrapedTradeRanking] = _scrape_trade_rankings_for_location(
        location=request.location, years=years, profile=profile
    )
    trade_product_codes_by_period_flow: list[TradeProductCodesByPeriodFlow] = (
        _list_trade_product_codes_by_period_flow(scraped_rankings=scraped_rankings)
    )
    partner_by_product_rankings: list[ScrapedTradeProductPartnerRanking] = (
        _scrape_trade_partners_by_product(
            location=request.location,
            years=years,
            trade_product_codes_by_period_flow=trade_product_codes_by_period_flow,
            profile=profile,
        )
    )
    return _TradeRankingLocationScrape(
        location=request.location,
        trade_type=request.trade_type,
        error=None,
        topn_rankings=_list_trade_rankings_from_topn_scrape(
            scraped_rankings=scraped_rankings
        ),
        trade_product_codes_by_period_flow=trade_product_codes_by_period_flow,
        product_partner_rankings=_list_trade_rankings_from_product_partner_scrape(
            scraped_rankings=partner_by_product_rankings
        ),
    )


def _scrape_trade_rankings_location(
    request: _TradeRankingLocationScrapeRequest,
) -> _TradeRankingLocationScrape:
    """Scrape Top-N and product×partner cells for one location (HTTP only)."""
    try:
        profile: TradeRankingProfile = TRADE_RANKING_PROFILE_BY_TYPE[request.trade_type]
    except KeyError:
        return _TradeRankingLocationScrape(
            location=request.location,
            trade_type=request.trade_type,
            error=f"Unsupported trade type: {request.trade_type}",
            topn_rankings=[],
            trade_product_codes_by_period_flow=[],
            product_partner_rankings=[],
        )
    years: list[int] = _list_years_to_scrape(
        history_years=profile.history_years,
        as_of=request.as_of,
        full_history=request.full_history,
    )
    try:
        return _scrape_trade_rankings_location_payload(
            request=request, profile=profile, years=years
        )
    except Exception as exc:
        logger.exception(
            "%s trade scrape failed for %s: %s",
            request.trade_type.value,
            request.location.value,
            exc,
        )
        return _TradeRankingLocationScrape(
            location=request.location,
            trade_type=request.trade_type,
            error=str(exc),
            topn_rankings=[],
            trade_product_codes_by_period_flow=[],
            product_partner_rankings=[],
        )


def _get_upsert_trade_ranking_location_result(
    location: EconomicDataLocationChoices,
    *,
    trade_type: TradeTypeChoices,
    upserted_count: int,
) -> TradeRankingLocationResult:
    """Build the per-location ingest result from an upsert count."""
    if upserted_count == 0:
        return TradeRankingLocationResult(
            location=location,
            trade_type=trade_type,
            status=TradeRankingIngestStatus.UNCHANGED,
            upserted_count=0,
            message=f"No {trade_type.label} trade rankings scraped.",
        )
    return TradeRankingLocationResult(
        location=location,
        trade_type=trade_type,
        status=TradeRankingIngestStatus.SUCCESS,
        upserted_count=upserted_count,
        message=f"Upserted {upserted_count} {trade_type.label} trade ranking(s).",
    )


def _upsert_scraped_trade_ranking(
    scrape: _TradeRankingLocationScrape,
) -> TradeRankingLocationResult:
    """Upsert one location scrape on the calling thread."""
    if scrape["error"] is not None:
        return TradeRankingLocationResult(
            location=scrape["location"],
            trade_type=scrape["trade_type"],
            status=TradeRankingIngestStatus.FAILED,
            upserted_count=0,
            message=scrape["error"],
        )
    try:
        upserted_count: int = upsert_trade_rankings(
            location=scrape["location"],
            trade_rankings=scrape["topn_rankings"],
            trade_type=scrape["trade_type"],
        )
        upserted_count += _replace_trade_ranking_product_partner_sets(
            location=scrape["location"],
            trade_product_codes_by_period_flow=scrape[
                "trade_product_codes_by_period_flow"
            ],
            trade_rankings=scrape["product_partner_rankings"],
            trade_type=scrape["trade_type"],
        )
        return _get_upsert_trade_ranking_location_result(
            location=scrape["location"],
            trade_type=scrape["trade_type"],
            upserted_count=upserted_count,
        )
    except Exception as exc:
        logger.exception(
            "%s trade upsert failed for %s: %s",
            scrape["trade_type"].value,
            scrape["location"].value,
            exc,
        )
        return TradeRankingLocationResult(
            location=scrape["location"],
            trade_type=scrape["trade_type"],
            status=TradeRankingIngestStatus.FAILED,
            upserted_count=0,
            message=str(exc),
        )


def _build_trade_ranking_ingest_report(
    *,
    as_of: date,
    results: list[TradeRankingLocationResult],
    subject: str,
) -> TradeRankingIngestReport:
    """Assemble a multi-location trade ranking ingest report."""
    failed: list[str] = [
        result["location"].value
        for result in results
        if result["status"] == TradeRankingIngestStatus.FAILED
    ]
    succeeded: list[str] = [
        result["location"].value
        for result in results
        if result["status"] == TradeRankingIngestStatus.SUCCESS
    ]
    message: str = (
        f"{subject}: {len(succeeded)} location(s) updated, {len(failed)} failed."
    )
    logger.info(message)
    return TradeRankingIngestReport(
        as_of=as_of.isoformat(),
        status=(
            TradeRankingIngestStatus.FAILED
            if failed
            else TradeRankingIngestStatus.SUCCESS
        ),
        message=message,
        results=results,
    )


def ingest_trade_rankings(
    *,
    trade_type: TradeTypeChoices | None = None,
    as_of: date | None = None,
    force: bool = False,
    full_history: bool = False,
) -> TradeRankingIngestReport:
    """Ingest US / FR / JP trade rankings for one or both trade types.

    Scrapes location × trade-type jobs concurrently, then upserts on this thread.
    Normally only runs on calendar day 1. Pass 'force=True' to run on any day.
    When 'trade_type' is omitted, both 'TradeTypeChoices' values are ingested.
    """
    reference_date: date = as_of if as_of is not None else get_local_today()
    if not force and reference_date.day != 1:
        message: str = (
            f"Skipped: {reference_date.isoformat()} is not the first calendar day "
            f"of the month."
        )
        logger.info(message)
        return TradeRankingIngestReport(
            as_of=reference_date.isoformat(),
            status=TradeRankingIngestStatus.SKIPPED,
            message=message,
            results=[],
        )

    trade_types: list[TradeTypeChoices] = (
        [trade_type] if trade_type is not None else list(TradeTypeChoices)
    )
    scrape_requests: list[_TradeRankingLocationScrapeRequest] = [
        _TradeRankingLocationScrapeRequest(
            location=location,
            trade_type=active_trade_type,
            as_of=reference_date,
            full_history=full_history,
        )
        for active_trade_type in trade_types
        for location in TRADE_RANKING_LOCATIONS
    ]
    scraped_locations: list[_TradeRankingLocationScrape] = map_concurrently(
        function=_scrape_trade_rankings_location,
        items=scrape_requests,
    )
    results: list[TradeRankingLocationResult] = [
        _upsert_scraped_trade_ranking(scrape=scrape) for scrape in scraped_locations
    ]

    subject: str = (
        f"{trade_types[0].label} trade ranking ingest"
        if len(trade_types) == 1
        else "Trade ranking ingest"
    )
    bump_economic_display_cache()
    return _build_trade_ranking_ingest_report(
        as_of=reference_date,
        results=results,
        subject=subject,
    )
