"""Celery entry points that queue or run the daily market-analysis pipeline."""

import logging
from datetime import date

from management.services.celery_tasks.decorators import scheduled_task
from market_analysis.services.market_analysis import (
    MarketAnalysisResult,
    run_daily_analysis_pipeline_with_lock,
)

logger: logging.Logger = logging.getLogger(name=__name__)


@scheduled_task()
def scheduled_analysis_pipeline(
    reporting_date: str, force: bool = False
) -> MarketAnalysisResult:
    """Collect news into memory, analyze, and save daily market recap.

    Articles are not stored. Skips when inputs match the saved fingerprint (unless force).
    Queued by the scheduled-task dependency barrier after morning or afternoon ingest slots finish.
    """
    logger.info(
        "Celery market analysis task received for %s (force=%s)",
        reporting_date,
        force,
    )
    try:
        result: MarketAnalysisResult = run_daily_analysis_pipeline_with_lock(
            reporting_date=date.fromisoformat(reporting_date),
            force=force,
        )
        logger.info(
            "Celery market analysis task finished for %s: %s",
            reporting_date,
            result.get("status"),
        )
        return result
    except Exception as exc:
        logger.error("Market analysis pipeline failed for %s: %s", reporting_date, exc)
        raise
