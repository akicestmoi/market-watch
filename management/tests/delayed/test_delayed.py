"""Tests for management delayed ingest jobs."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from core.models import OperationOutcomeChoices
from management.delayed import (
    HistoricalIngestTaskResult,
    ingest_market_watch_historical_task,
)
from management.services.data_ingestion import (
    DayIngestRunResult,
    DayIngestStepName,
    DayIngestStepResult,
    EmptyDayIngestStepDetail,
    HistoricalIngestRunResult,
)


class TestIngestMarketWatchHistoricalTask(SimpleTestCase):
    """Unit tests for the historical ingest delayed job."""

    @patch(target="management.delayed.ingest_market_watch_date_range")
    def test_ingest_market_watch_historical_task_runs_date_range(
        self,
        mock_ingest_range: MagicMock,
    ) -> None:
        """
        GIVEN ISO start/end dates
        WHEN the historical delayed job runs
        THEN it parses dates, runs the range ingest, and returns a success payload
        """
        day_one: DayIngestRunResult = DayIngestRunResult(
            date="2025-12-14",
            steps=[
                DayIngestStepResult(
                    name=DayIngestStepName.MARKET_PRICES,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=EmptyDayIngestStepDetail(),
                    error=None,
                )
            ],
        )
        day_two: DayIngestRunResult = DayIngestRunResult(
            date="2025-12-15",
            steps=[
                DayIngestStepResult(
                    name=DayIngestStepName.MARKET_PRICES,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=EmptyDayIngestStepDetail(),
                    error=None,
                )
            ],
        )
        mock_ingest_range.return_value = HistoricalIngestRunResult(
            start_date="2025-12-14",
            end_date="2025-12-15",
            days=[day_one, day_two],
        )

        assert ingest_market_watch_historical_task.run(
            start_date="2025-12-14",
            end_date="2025-12-15",
        ) == HistoricalIngestTaskResult(
            status="success",
            message="Market Watch historical ingest finished (2 calendar days).",
            start_date="2025-12-14",
            end_date="2025-12-15",
            day_count=2,
        )
        mock_ingest_range.assert_called_once_with(
            start_date=date(year=2025, month=12, day=14),
            end_date=date(year=2025, month=12, day=15),
        )
