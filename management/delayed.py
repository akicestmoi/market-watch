"""Celery-backed delayed work for cross-domain Market Watch operator ingest."""

import logging
from datetime import date
from typing import Required, TypedDict

from celery import shared_task

from management.services.ingest import (
    HistoricalIngestRunResult,
    ingest_market_watch_date_range,
)
from market_analysis.tasks import schedule_market_analysis_after_ingestion

logger: logging.Logger = logging.getLogger(name=__name__)


class HistoricalIngestTaskResult(TypedDict, total=False):
    """Status payload returned by the historical ingest delayed job."""

    status: Required[str]
    message: Required[str]
    start_date: str
    end_date: str
    day_count: int


@shared_task
def ingest_market_watch_historical_task(
    start_date: str,
    end_date: str,
) -> HistoricalIngestTaskResult:
    """Run the full Market Watch day-ingest bundle across an inclusive window.

    Queued by POST /management/ingest-historical so wide backfills do not block
    the HTTP worker. After each day, queues market analysis for that day.
    """
    parsed_start: date = date.fromisoformat(start_date)
    parsed_end: date = date.fromisoformat(end_date)
    logger.info(
        "Starting queued Market Watch historical ingest from %s to %s",
        parsed_start.isoformat(),
        parsed_end.isoformat(),
    )
    run_result: HistoricalIngestRunResult = ingest_market_watch_date_range(
        start_date=parsed_start,
        end_date=parsed_end,
    )
    for day_result in run_result["days"]:
        schedule_market_analysis_after_ingestion(
            price_date=date.fromisoformat(day_result["date"])
        )
    day_count: int = len(run_result["days"])
    logger.info(
        "Finished queued Market Watch historical ingest from %s to %s (%s days)",
        run_result["start_date"],
        run_result["end_date"],
        day_count,
    )
    return HistoricalIngestTaskResult(
        status="success",
        message=(
            f"Market Watch historical ingest finished ({day_count} calendar days)."
        ),
        start_date=run_result["start_date"],
        end_date=run_result["end_date"],
        day_count=day_count,
    )
