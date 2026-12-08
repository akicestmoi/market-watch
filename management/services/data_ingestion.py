"""Cross-domain orchestration: ingest Market Watch data for one or many days."""

import logging
from datetime import date, timedelta
from typing import NamedTuple, Protocol, TypedDict

from bond_market_overview.services.bond_auctions import (
    BondAuctionIngestionResult,
    BondAuctionIngestionRunResult,
    get_lock_key_for_bond_auction_results_ingestion,
    get_lookback_start_for_bond_auction_results,
    ingest_bond_auctions,
)
from central_banks_overview.services.scrapers.common import StirFutures
from central_banks_overview.services.stir_prices_ingestion import (
    extract_all_stir_futures_prices,
    get_lock_key_for_stir_price_ingestion,
    ingest_stir_futures_prices,
)
from core.models import OperationOutcomeChoices
from core.services.locks import ResourceLocked, acquire_redis_lock
from economic_overview.services.economic_data.indicators import (
    get_lock_key_for_economic_data_ingestion,
)
from economic_overview.services.economic_data.ingest import (
    EconomicPublicationDayIngestResult,
    ingest_economic_data_for_publication_day,
)
from management.services.celery_tasks.config import DayIngestStepName
from management.services.celery_tasks.scheduled_tasks import (
    record_day_ingest_scheduled_task_runs_and_queue_dependents,
)
from market_overview.services.earnings_watchlist.watchlist_companies_listings import (
    get_lock_key_for_earnings_watchlist_ingestion,
)
from market_overview.services.earnings_watchlist.watchlist_update import (
    EarningsWatchlistRunResult,
    ingest_earnings_watchlist,
)
from market_overview.services.price_ingestion import (
    IngestionNotUpdatedResult,
    MarketData,
    get_lock_key_for_market_price_ingestion,
    get_market_data,
    ingest_market_data,
)
from market_overview.services.sector_analysis import (
    SectorAnalysisIngestionResult,
    get_lock_key_for_sector_analysis_ingestion,
    ingest_all_equity_index_subsector_daily_moves,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class MarketPricesStepDetail(TypedDict):
    """Metrics from the market-prices day-ingest step."""

    asset_not_updated: list[str]
    asset_not_updated_holiday: list[str]
    assets_attempted: int


class StirStepDetail(TypedDict):
    """Metrics from the STIR day-ingest step."""

    scraped_count: int
    ingested_count: int


class SectorAnalysisStepIndexResult(TypedDict):
    """One equity-index sector-ingest summary inside the sector step detail."""

    date: str
    equity_index: str
    subsectors_upserted: int
    names_missing_weight_count: int
    names_missing_return_count: int


class SectorAnalysisStepDetail(TypedDict):
    """Metrics from the sector-analysis day-ingest step."""

    results: list[SectorAnalysisStepIndexResult]


class EarningsStepDetail(TypedDict):
    """Metrics from the earnings day-ingest step."""

    as_of: str
    earnings_results_count: int
    weight_results_count: int
    tickers_failed: list[str]


class BondAuctionsStepDetail(TypedDict):
    """Metrics from the bond-auctions day-ingest step."""

    start_date: str
    end_date: str
    results: list[BondAuctionIngestionResult]
    missing_bond_labels: list[str]


class EconomicsStepDetail(TypedDict):
    """Metrics from the economics day-ingest step."""

    updated_indicators: list[str]
    indicator_not_updated: list[str]
    schedule_not_updated: list[str]


class EmptyDayIngestStepDetail(TypedDict):
    """Empty detail when a day-ingest step did not produce metrics."""


type _StepDetail = (
    MarketPricesStepDetail
    | StirStepDetail
    | SectorAnalysisStepDetail
    | EarningsStepDetail
    | BondAuctionsStepDetail
    | EconomicsStepDetail
    | EmptyDayIngestStepDetail
)


class DayIngestStepResult(TypedDict):
    """One step outcome inside a same-day ingest run."""

    name: DayIngestStepName
    status: OperationOutcomeChoices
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


class _StepRunOutcome(NamedTuple):
    """Status and metrics produced by one day-ingest step runner."""

    status: OperationOutcomeChoices
    detail: _StepDetail


class _StepRunner(Protocol):
    """Callable that runs one day-ingest step and returns status plus metrics."""

    def __call__(self) -> _StepRunOutcome: ...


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
            step_run_outcome: _StepRunOutcome = run()
    except ResourceLocked as exc:
        logger.warning("Day ingest step %s skipped: %s", name.value, exc.detail)
        return DayIngestStepResult(
            name=name,
            status=OperationOutcomeChoices.SKIPPED,
            detail=EmptyDayIngestStepDetail(),
            error=str(exc.detail),
        )
    except Exception as exc:
        logger.exception("Day ingest step %s failed: %s", name.value, exc)
        return DayIngestStepResult(
            name=name,
            status=OperationOutcomeChoices.ERROR,
            detail=EmptyDayIngestStepDetail(),
            error=str(exc),
        )
    return DayIngestStepResult(
        name=name,
        status=step_run_outcome.status,
        detail=step_run_outcome.detail,
        error=None,
    )


def ingest_market_prices_step(target_date: date) -> _StepRunOutcome:
    """Scrape and upsert market prices for 'target_date'."""
    prices_to_ingest: list[MarketData] = get_market_data(target_date=target_date)
    ingestion_result: IngestionNotUpdatedResult = ingest_market_data(
        market_data=prices_to_ingest
    )
    asset_not_updated: list[str] = ingestion_result["asset_not_updated"]
    asset_not_updated_holiday: list[str] = ingestion_result["asset_not_updated_holiday"]
    return _StepRunOutcome(
        status=(
            OperationOutcomeChoices.PARTIAL
            if asset_not_updated or asset_not_updated_holiday
            else OperationOutcomeChoices.SUCCESS
        ),
        detail=MarketPricesStepDetail(
            asset_not_updated=asset_not_updated,
            asset_not_updated_holiday=asset_not_updated_holiday,
            assets_attempted=len(prices_to_ingest),
        ),
    )


def ingest_stir_step(target_date: date) -> _StepRunOutcome:
    """Scrape and upsert STIR futures prices for 'target_date'."""
    scraped: list[StirFutures] = extract_all_stir_futures_prices(price_date=target_date)
    ingested: list[StirFutures] = ingest_stir_futures_prices(
        stir_futures_prices=scraped
    )
    scraped_count: int = len(scraped)
    ingested_count: int = len(ingested)
    return _StepRunOutcome(
        status=(
            OperationOutcomeChoices.PARTIAL
            if scraped_count > ingested_count
            else OperationOutcomeChoices.SUCCESS
        ),
        detail=StirStepDetail(
            scraped_count=scraped_count,
            ingested_count=ingested_count,
        ),
    )


def ingest_sector_analysis_step(target_date: date) -> _StepRunOutcome:
    """Ingest sector / subsector day moves for every equity index on 'target_date'."""
    results: list[SectorAnalysisIngestionResult] = (
        ingest_all_equity_index_subsector_daily_moves(target_date=target_date)
    )
    index_results: list[SectorAnalysisStepIndexResult] = [
        SectorAnalysisStepIndexResult(
            date=result["date"],
            equity_index=str(result["equity_index"]),
            subsectors_upserted=result["subsectors_upserted"],
            names_missing_weight_count=len(result["names_missing_weight"]),
            names_missing_return_count=len(result["names_missing_return"]),
        )
        for result in results
    ]
    return _StepRunOutcome(
        status=(
            OperationOutcomeChoices.PARTIAL
            if any(
                index_result["names_missing_weight_count"] > 0
                or index_result["names_missing_return_count"] > 0
                for index_result in index_results
            )
            else OperationOutcomeChoices.SUCCESS
        ),
        detail=SectorAnalysisStepDetail(results=index_results),
    )


def ingest_earnings_step(target_date: date) -> _StepRunOutcome:
    """Roll / refresh the earnings watchlist as of 'target_date'."""
    result: EarningsWatchlistRunResult = ingest_earnings_watchlist(as_of=target_date)
    tickers_failed: list[str] = result["tickers_failed"]
    return _StepRunOutcome(
        status=(
            OperationOutcomeChoices.PARTIAL
            if tickers_failed
            else OperationOutcomeChoices.SUCCESS
        ),
        detail=EarningsStepDetail(
            as_of=result["as_of"],
            earnings_results_count=len(result["earnings_results"]),
            weight_results_count=len(result["weight_results"]),
            tickers_failed=tickers_failed,
        ),
    )


def ingest_bond_auctions_step(target_date: date) -> _StepRunOutcome:
    """Scrape and upsert bond auctions with the scheduled results lookback."""
    start_date: date = get_lookback_start_for_bond_auction_results(as_of=target_date)
    result: BondAuctionIngestionRunResult = ingest_bond_auctions(
        start_date=start_date,
        end_date=target_date,
    )
    missing_bond_labels: list[str] = [
        missing_label
        for location_result in result["results"]
        for missing_label in location_result["missing_bond_labels"]
    ]
    return _StepRunOutcome(
        status=(
            OperationOutcomeChoices.PARTIAL
            if missing_bond_labels
            else OperationOutcomeChoices.SUCCESS
        ),
        detail=BondAuctionsStepDetail(
            start_date=result["start_date"],
            end_date=result["end_date"],
            results=result["results"],
            missing_bond_labels=missing_bond_labels,
        ),
    )


def ingest_economics_step(target_date: date) -> _StepRunOutcome:
    """Ingest indicators scheduled to publish on 'target_date'."""
    result: EconomicPublicationDayIngestResult = (
        ingest_economic_data_for_publication_day(
            publication_day=target_date,
            update_schedule=True,
        )
    )
    indicator_not_updated: list[str] = result["indicator_not_updated"]
    schedule_not_updated: list[str] = result["schedule_not_updated"]
    return _StepRunOutcome(
        status=(
            OperationOutcomeChoices.PARTIAL
            if indicator_not_updated or schedule_not_updated
            else OperationOutcomeChoices.SUCCESS
        ),
        detail=EconomicsStepDetail(
            updated_indicators=result["updated_indicators"],
            indicator_not_updated=indicator_not_updated,
            schedule_not_updated=schedule_not_updated,
        ),
    )


class _DayIngestStepSpec(NamedTuple):
    """One day-ingest step's lock key, busy message, and runner."""

    name: DayIngestStepName
    lock_key: str
    locked_detail: str
    run: _StepRunner


def _build_day_ingest_step_locked_detail(*, label: str, target_date: date) -> str:
    """Build the lock-busy message for a date-scoped day-ingest step."""
    return f"{label} is already in progress for {target_date.isoformat()}."


def _build_day_ingest_step_spec(
    *,
    name: DayIngestStepName,
    lock_key: str,
    label: str,
    target_date: date,
    run: _StepRunner,
) -> _DayIngestStepSpec:
    """Build one date-scoped day-ingest step spec."""
    return _DayIngestStepSpec(
        name=name,
        lock_key=lock_key,
        locked_detail=_build_day_ingest_step_locked_detail(
            label=label, target_date=target_date
        ),
        run=run,
    )


def _list_day_ingest_step_specs(target_date: date) -> list[_DayIngestStepSpec]:
    """Build lock keys, busy messages, and runners for every day-ingest step."""
    return [
        _build_day_ingest_step_spec(
            name=DayIngestStepName.MARKET_PRICES,
            lock_key=get_lock_key_for_market_price_ingestion(price_date=target_date),
            label="Market price ingestion",
            target_date=target_date,
            run=lambda: ingest_market_prices_step(target_date=target_date),
        ),
        _build_day_ingest_step_spec(
            name=DayIngestStepName.STIR,
            lock_key=get_lock_key_for_stir_price_ingestion(price_date=target_date),
            label="STIR price ingestion",
            target_date=target_date,
            run=lambda: ingest_stir_step(target_date=target_date),
        ),
        _build_day_ingest_step_spec(
            name=DayIngestStepName.SECTOR_ANALYSIS,
            lock_key=get_lock_key_for_sector_analysis_ingestion(
                start_date=target_date,
                end_date=target_date,
            ),
            label="Sector analysis ingestion",
            target_date=target_date,
            run=lambda: ingest_sector_analysis_step(target_date=target_date),
        ),
        _build_day_ingest_step_spec(
            name=DayIngestStepName.EARNINGS,
            lock_key=get_lock_key_for_earnings_watchlist_ingestion(as_of=target_date),
            label="Earnings watchlist ingestion",
            target_date=target_date,
            run=lambda: ingest_earnings_step(target_date=target_date),
        ),
        _build_day_ingest_step_spec(
            name=DayIngestStepName.BOND_AUCTIONS,
            lock_key=get_lock_key_for_bond_auction_results_ingestion(as_of=target_date),
            label="Bond auction results ingestion",
            target_date=target_date,
            run=lambda: ingest_bond_auctions_step(target_date=target_date),
        ),
        _DayIngestStepSpec(
            name=DayIngestStepName.ECONOMICS,
            lock_key=get_lock_key_for_economic_data_ingestion(),
            locked_detail="Economic data ingestion is already in progress.",
            run=lambda: ingest_economics_step(target_date=target_date),
        ),
    ]


def _list_day_ingest_step_results(target_date: date) -> list[DayIngestStepResult]:
    """Run every day-ingest step for 'target_date' with per-step locks."""
    return [
        _run_step(
            name=step_spec.name,
            lock_key=step_spec.lock_key,
            locked_detail=step_spec.locked_detail,
            run=step_spec.run,
        )
        for step_spec in _list_day_ingest_step_specs(target_date=target_date)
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
    for step in steps:
        # Usage of dict: step detail keys vary by ingest step for the run details column.
        step_details: dict[str, object] = {
            "detail": step["detail"],
            "error": step["error"],
        }
        record_day_ingest_scheduled_task_runs_and_queue_dependents(
            as_of_date=target_date,
            step_name=step["name"],
            outcome=step["status"],
            details=step_details,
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
