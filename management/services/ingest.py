"""Cross-domain orchestration: ingest Market Watch data for one or many days."""

import logging
from datetime import date, timedelta
from enum import StrEnum
from typing import Protocol, TypedDict

import central_banks_overview.services.stir_prices_ingestion as stir_prices_ingestion
import economic_overview.services.economic_data.indicators as economic_indicators
import economic_overview.services.economic_data.ingest as economic_ingest
import market_overview.services.bond_auctions as bond_auctions
import market_overview.services.earnings_watchlist.watchlist_companies_listings as earnings_listings
import market_overview.services.earnings_watchlist.watchlist_update as earnings_watchlist
import market_overview.services.price_ingestion as price_ingestion
import market_overview.services.sector_analysis as sector_analysis
from central_banks_overview.services.scrapers.common import StirFutures
from core.services.locks import ResourceLocked, acquire_redis_lock
from economic_overview.services.economic_data.ingest import (
    EconomicPublicationDayIngestResult,
)
from market_overview.services.bond_auctions import (
    BondAuctionIngestionResult,
    BondAuctionIngestionRunResult,
)
from market_overview.services.earnings_watchlist.watchlist_update import (
    EarningsWatchlistRunResult,
)
from market_overview.services.price_ingestion import (
    IngestionNotUpdatedResult,
    MarketData,
)
from market_overview.services.sector_analysis import SectorAnalysisIngestionResult

logger: logging.Logger = logging.getLogger(name=__name__)


class DayIngestStepName(StrEnum):
    """Ordered steps in the Market Watch ingest bundle."""

    MARKET_PRICES = "market_prices"
    STIR = "stir"
    SECTOR_ANALYSIS = "sector_analysis"
    EARNINGS = "earnings"
    BOND_AUCTIONS = "bond_auctions"
    ECONOMICS = "economics"


class DayIngestStepStatus(StrEnum):
    """Outcome of one day-ingest step."""

    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


class _MarketPricesStepDetail(TypedDict):
    """Metrics from the market-prices day-ingest step."""

    asset_not_updated: list[str]
    asset_not_updated_holiday: list[str]
    assets_attempted: int


class _StirStepDetail(TypedDict):
    """Metrics from the STIR day-ingest step."""

    scraped_count: int
    ingested_count: int


class _SectorAnalysisStepIndexResult(TypedDict):
    """One equity-index sector-ingest summary inside the sector step detail."""

    date: str
    equity_index: str
    subsectors_upserted: int
    names_missing_weight_count: int
    names_missing_return_count: int


class _SectorAnalysisStepDetail(TypedDict):
    """Metrics from the sector-analysis day-ingest step."""

    results: list[_SectorAnalysisStepIndexResult]


class _EarningsStepDetail(TypedDict):
    """Metrics from the earnings day-ingest step."""

    as_of: str
    earnings_results_count: int
    weight_results_count: int
    tickers_failed: list[str]


class _BondAuctionsStepDetail(TypedDict):
    """Metrics from the bond-auctions day-ingest step."""

    start_date: str
    end_date: str
    results: list[BondAuctionIngestionResult]


class _EconomicsStepDetail(TypedDict):
    """Metrics from the economics day-ingest step."""

    updated_indicators: list[str]
    indicator_not_updated: list[str]
    schedule_not_updated: list[str]


# Usage of dict: empty detail on skip/fail; otherwise one of the step TypedDicts.
type _StepDetail = (
    _MarketPricesStepDetail
    | _StirStepDetail
    | _SectorAnalysisStepDetail
    | _EarningsStepDetail
    | _BondAuctionsStepDetail
    | _EconomicsStepDetail
    | dict[str, object]
)


class DayIngestStepResult(TypedDict):
    """One step outcome inside a same-day ingest run."""

    name: DayIngestStepName
    status: DayIngestStepStatus
    detail: _StepDetail
    error: str | None


class DayIngestRunResult(TypedDict):
    """Aggregate outcome of ingesting every Market Watch day feed for one date."""

    date: str
    steps: list[DayIngestStepResult]


class HistoricalIngestRunResult(TypedDict):
    """Per-day outcomes for an inclusive calendar-day ingest window."""

    start_date: str
    end_date: str
    days: list[DayIngestRunResult]


class _StepRunner(Protocol):
    """Callable that runs one day-ingest step and returns its metrics."""

    def __call__(self) -> _StepDetail: ...


def _run_step(
    *,
    name: DayIngestStepName,
    lock_key: str,
    locked_detail: str,
    run: _StepRunner,
) -> DayIngestStepResult:
    """Acquire the step lock, run 'run()', and capture success / lock / failure."""
    try:
        with acquire_redis_lock(key=lock_key, locked_detail=locked_detail):
            detail: _StepDetail = run()
    except ResourceLocked as exc:
        logger.warning("Day ingest step %s skipped: %s", name.value, exc.detail)
        return DayIngestStepResult(
            name=name,
            status=DayIngestStepStatus.SKIPPED,
            detail={},
            error=str(exc.detail),
        )
    except Exception as exc:
        logger.exception("Day ingest step %s failed: %s", name.value, exc)
        return DayIngestStepResult(
            name=name,
            status=DayIngestStepStatus.FAILED,
            detail={},
            error=str(exc),
        )
    return DayIngestStepResult(
        name=name,
        status=DayIngestStepStatus.SUCCESS,
        detail=detail,
        error=None,
    )


def _ingest_market_prices_step(target_date: date) -> _MarketPricesStepDetail:
    """Scrape and upsert market prices for 'target_date'."""
    prices_to_ingest: list[MarketData] = price_ingestion.get_market_data(
        target_date=target_date
    )
    ingestion_result: IngestionNotUpdatedResult = price_ingestion.ingest_market_data(
        market_data=prices_to_ingest
    )
    return _MarketPricesStepDetail(
        asset_not_updated=ingestion_result["asset_not_updated"],
        asset_not_updated_holiday=ingestion_result["asset_not_updated_holiday"],
        assets_attempted=len(prices_to_ingest),
    )


def _ingest_stir_step(target_date: date) -> _StirStepDetail:
    """Scrape and upsert STIR futures prices for 'target_date'."""
    scraped: list[StirFutures] = stir_prices_ingestion.extract_all_stir_futures_prices(
        price_date=target_date
    )
    ingested: list[StirFutures] = stir_prices_ingestion.ingest_stir_futures_prices(
        stir_futures_prices=scraped
    )
    return _StirStepDetail(
        scraped_count=len(scraped),
        ingested_count=len(ingested),
    )


def _ingest_sector_analysis_step(target_date: date) -> _SectorAnalysisStepDetail:
    """Ingest sector / subsector day moves for every equity index on 'target_date'."""
    results: list[SectorAnalysisIngestionResult] = (
        sector_analysis.ingest_all_equity_index_subsector_daily_moves(
            target_date=target_date
        )
    )
    index_results: list[_SectorAnalysisStepIndexResult] = [
        _SectorAnalysisStepIndexResult(
            date=result["date"],
            equity_index=str(result["equity_index"]),
            subsectors_upserted=result["subsectors_upserted"],
            names_missing_weight_count=len(result["names_missing_weight"]),
            names_missing_return_count=len(result["names_missing_return"]),
        )
        for result in results
    ]
    return _SectorAnalysisStepDetail(results=index_results)


def _ingest_earnings_step(target_date: date) -> _EarningsStepDetail:
    """Roll / refresh the earnings watchlist as of 'target_date'."""
    result: EarningsWatchlistRunResult = earnings_watchlist.ingest_earnings_watchlist(
        as_of=target_date
    )
    return _EarningsStepDetail(
        as_of=result["as_of"],
        earnings_results_count=len(result["earnings_results"]),
        weight_results_count=len(result["weight_results"]),
        tickers_failed=result["tickers_failed"],
    )


def _ingest_bond_auctions_step(target_date: date) -> _BondAuctionsStepDetail:
    """Scrape and upsert bond auctions for the single-day window at 'target_date'."""
    result: BondAuctionIngestionRunResult = bond_auctions.ingest_bond_auctions(
        start_date=target_date,
        end_date=target_date,
    )
    return _BondAuctionsStepDetail(
        start_date=result["start_date"],
        end_date=result["end_date"],
        results=result["results"],
    )


def _ingest_economics_step(target_date: date) -> _EconomicsStepDetail:
    """Ingest indicators scheduled to publish on 'target_date'."""
    result: EconomicPublicationDayIngestResult = (
        economic_ingest.ingest_economic_data_for_publication_day(
            publication_day=target_date,
            update_schedule=True,
        )
    )
    return _EconomicsStepDetail(
        updated_indicators=result["updated_indicators"],
        indicator_not_updated=result["indicator_not_updated"],
        schedule_not_updated=result["schedule_not_updated"],
    )


def _list_day_ingest_step_results(target_date: date) -> list[DayIngestStepResult]:
    """Run every day-ingest step for 'target_date' with per-step locks."""
    return [
        _run_step(
            name=DayIngestStepName.MARKET_PRICES,
            lock_key=price_ingestion.get_lock_key_for_market_price_ingestion(
                price_date=target_date
            ),
            locked_detail=(
                "Market price ingestion is already in progress for "
                f"{target_date.isoformat()}."
            ),
            run=lambda: _ingest_market_prices_step(target_date=target_date),
        ),
        _run_step(
            name=DayIngestStepName.STIR,
            lock_key=stir_prices_ingestion.get_lock_key_for_stir_price_ingestion(
                price_date=target_date
            ),
            locked_detail=(
                "STIR price ingestion is already in progress for "
                f"{target_date.isoformat()}."
            ),
            run=lambda: _ingest_stir_step(target_date=target_date),
        ),
        _run_step(
            name=DayIngestStepName.SECTOR_ANALYSIS,
            lock_key=sector_analysis.get_lock_key_for_sector_analysis_ingestion(
                start_date=target_date,
                end_date=target_date,
            ),
            locked_detail=(
                "Sector analysis ingestion is already in progress for "
                f"{target_date.isoformat()}."
            ),
            run=lambda: _ingest_sector_analysis_step(target_date=target_date),
        ),
        _run_step(
            name=DayIngestStepName.EARNINGS,
            lock_key=earnings_listings.get_lock_key_for_earnings_watchlist_ingestion(),
            locked_detail="Earnings watchlist ingestion is already in progress.",
            run=lambda: _ingest_earnings_step(target_date=target_date),
        ),
        _run_step(
            name=DayIngestStepName.BOND_AUCTIONS,
            lock_key=bond_auctions.get_lock_key_for_bond_auction_ingestion(),
            locked_detail="Bond auction ingestion is already in progress.",
            run=lambda: _ingest_bond_auctions_step(target_date=target_date),
        ),
        _run_step(
            name=DayIngestStepName.ECONOMICS,
            lock_key=economic_indicators.get_lock_key_for_economic_data_ingestion(),
            locked_detail="Economic data ingestion is already in progress.",
            run=lambda: _ingest_economics_step(target_date=target_date),
        ),
    ]


def ingest_market_watch_day(target_date: date) -> DayIngestRunResult:
    """Run the full Market Watch same-day ingest bundle for 'target_date'.

    Order: market prices → STIR → sector analysis → earnings → bond auctions →
    economics due that publication day. Each step uses its own Redis lock; a
    locked or failing step is recorded and the remaining steps still run.
    """
    logger.info("Starting Market Watch day ingest for %s", target_date.isoformat())
    steps: list[DayIngestStepResult] = _list_day_ingest_step_results(
        target_date=target_date
    )
    logger.info(
        "Finished Market Watch day ingest for %s (steps=%s)",
        target_date.isoformat(),
        [(step["name"], step["status"]) for step in steps],
    )
    return DayIngestRunResult(date=target_date.isoformat(), steps=steps)


def ingest_market_watch_date_range(
    *,
    start_date: date,
    end_date: date,
) -> HistoricalIngestRunResult:
    """Run the day-ingest bundle for every calendar day in an inclusive window.

    Uses the same per-step Redis locks as the single-day path. Returns one
    'DayIngestRunResult' per calendar day, including weekends.
    """
    if end_date < start_date:
        raise ValueError(
            f"end_date {end_date.isoformat()} is before start_date "
            f"{start_date.isoformat()}."
        )
    logger.info(
        "Starting Market Watch historical ingest from %s to %s",
        start_date.isoformat(),
        end_date.isoformat(),
    )
    days: list[DayIngestRunResult] = []
    current_date: date = start_date
    while current_date <= end_date:
        days.append(ingest_market_watch_day(target_date=current_date))
        current_date += timedelta(days=1)
    logger.info(
        "Finished Market Watch historical ingest from %s to %s (%s days)",
        start_date.isoformat(),
        end_date.isoformat(),
        len(days),
    )
    return HistoricalIngestRunResult(
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
        days=days,
    )
