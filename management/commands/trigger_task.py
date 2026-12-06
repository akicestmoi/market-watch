"""Django management command to manually trigger scheduled Celery tasks."""

from argparse import ArgumentParser
from typing import Protocol

from django.core.management.base import BaseCommand, CommandError

from bond_market_overview.tasks import (
    scheduled_bond_auction_calendar_ingestion,
    scheduled_bond_auction_results_ingestion,
    scheduled_bond_holders_ingest,
)
from central_banks_overview.tasks import (
    scheduled_stir_futures_price_update_logs_cleanup,
    scheduled_stir_prices_ingestion,
    scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings,
)
from economic_overview.tasks import (
    scheduled_economic_data_and_schedule_update,
    scheduled_economic_data_lookback_reingest,
    scheduled_economic_data_update_logs_cleanup,
    scheduled_economic_monthly_publication_update,
    scheduled_industry_profitability_ingest,
    scheduled_trade_ranking_ingest,
)
from llm_analysis.tasks import scheduled_economic_recap_pillar_drafts_cleanup
from management.tasks import scheduled_task_run_history_cleanup
from market_overview.tasks import (
    scheduled_earnings_watchlist_ingestion,
    scheduled_holidays_ingestion,
    scheduled_index_members_cleanup,
    scheduled_market_prices_ingestion,
    scheduled_price_update_logs_cleanup,
    scheduled_sector_analysis_ingestion,
)


class _CeleryTaskResult(Protocol):
    """Minimal Celery AsyncResult surface used by this command."""

    id: str


class _CeleryTask(Protocol):
    """Minimal Celery task surface: call sync or '.delay' for async."""

    def __call__(self, *args: object, **kwargs: object) -> object: ...

    def delay(self, *args: object, **kwargs: object) -> _CeleryTaskResult: ...


# celery-types: @shared_task objects are not structurally assignable to _CeleryTask.
# Usage of dict: keys are management command task name strings; values are Celery task callables.
TASK_MAP: dict[str, _CeleryTask] = {  # pyright: ignore[reportAssignmentType]
    "scheduled_market_prices_ingestion": scheduled_market_prices_ingestion,
    "scheduled_sector_analysis_ingestion": scheduled_sector_analysis_ingestion,
    "scheduled_stir_prices_ingestion": scheduled_stir_prices_ingestion,
    "scheduled_earnings_watchlist_ingestion": scheduled_earnings_watchlist_ingestion,
    "scheduled_bond_auction_calendar_ingestion": (
        scheduled_bond_auction_calendar_ingestion
    ),
    "scheduled_bond_auction_results_ingestion": (
        scheduled_bond_auction_results_ingestion
    ),
    "scheduled_bond_holders_ingest": scheduled_bond_holders_ingest,
    "scheduled_economic_data_and_schedule_update": (
        scheduled_economic_data_and_schedule_update
    ),
    "scheduled_economic_data_lookback_reingest": (
        scheduled_economic_data_lookback_reingest
    ),
    "scheduled_economic_monthly_publication_update": (
        scheduled_economic_monthly_publication_update
    ),
    "scheduled_industry_profitability_ingest": (
        scheduled_industry_profitability_ingest
    ),
    "scheduled_trade_ranking_ingest": scheduled_trade_ranking_ingest,
    "scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings": (
        scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings
    ),
    "scheduled_price_update_logs_cleanup": scheduled_price_update_logs_cleanup,
    "scheduled_stir_futures_price_update_logs_cleanup": (
        scheduled_stir_futures_price_update_logs_cleanup
    ),
    "scheduled_economic_data_update_logs_cleanup": (
        scheduled_economic_data_update_logs_cleanup
    ),
    "scheduled_index_members_cleanup": scheduled_index_members_cleanup,
    "scheduled_holidays_ingestion": scheduled_holidays_ingestion,
    "scheduled_task_run_history_cleanup": scheduled_task_run_history_cleanup,
    "scheduled_economic_recap_pillar_drafts_cleanup": (
        scheduled_economic_recap_pillar_drafts_cleanup
    ),
}


class Command(BaseCommand):
    """Management command to trigger scheduled Celery tasks."""

    help: str = (
        "Manually trigger a scheduled Celery task. "
        f"Available tasks: {', '.join(TASK_MAP.keys())}"
    )

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Add command arguments."""
        parser.add_argument(
            "task_name",
            type=str,
            help="Name of the task to trigger",
            choices=list(TASK_MAP.keys()),
        )
        parser.add_argument(
            "--async",
            action="store_true",
            help="Run task asynchronously via Celery (default: run synchronously)",
        )

    def handle(self, *args: object, **options: object) -> None:
        """Execute the command."""
        task_name_value: object = options["task_name"]
        if not isinstance(task_name_value, str):
            raise CommandError("task_name must be a string.")
        task_name: str = task_name_value
        run_async: bool = bool(options["async"])

        task_function: _CeleryTask = TASK_MAP[task_name]

        self.stdout.write(msg=self.style.SUCCESS(f"Triggering task: {task_name}"))

        try:
            if run_async:
                result: _CeleryTaskResult = task_function.delay()
                self.stdout.write(
                    msg=self.style.SUCCESS(
                        f"Task '{task_name}' queued successfully. Task ID: {result.id}"
                    )
                )
            else:
                self.stdout.write(
                    msg=self.style.WARNING(
                        "Running task synchronously (not via Celery)..."
                    )
                )
                sync_result: object = task_function()
                self.stdout.write(
                    msg=self.style.SUCCESS(
                        f"Task '{task_name}' completed successfully."
                    )
                )
                if sync_result:
                    self.stdout.write(msg=f"Result: {sync_result}")

        except Exception as exc:
            raise CommandError(f"Error executing task '{task_name}': {exc}") from exc
