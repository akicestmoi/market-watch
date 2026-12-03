"""Tests for management delayed ingest jobs."""

from datetime import date
from unittest.mock import MagicMock, call, patch

from django.test import SimpleTestCase

from management.delayed import (
    HistoricalIngestTaskResult,
    ingest_market_watch_historical_task,
)
from management.services.ingest import (
    DayIngestRunResult,
    DayIngestStepName,
    DayIngestStepResult,
    DayIngestStepStatus,
    EmptyDayIngestStepDetail,
    HistoricalIngestRunResult,
)


class TestIngestMarketWatchHistoricalTask(SimpleTestCase):
    """Unit tests for the historical ingest delayed job."""

    @patch(target=("management.delayed.schedule_market_analysis_after_ingestion"))
    @patch(target="management.delayed.ingest_market_watch_date_range")
    def test_ingest_market_watch_historical_task_runs_date_range(
        self,
        mock_ingest_range: MagicMock,
        mock_schedule_analysis: MagicMock,
    ) -> None:
        """
        GIVEN ISO start/end dates
        WHEN the historical delayed job runs
        THEN it parses dates, runs the range ingest, queues analysis for each
        day date, and returns a success payload
        """
        day_one: DayIngestRunResult = DayIngestRunResult(
            date="2025-12-14",
            steps=[
                DayIngestStepResult(
                    name=DayIngestStepName.MARKET_PRICES,
                    status=DayIngestStepStatus.SUCCESS,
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
                    status=DayIngestStepStatus.SUCCESS,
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

        result: HistoricalIngestTaskResult = ingest_market_watch_historical_task(
            start_date="2025-12-14",
            end_date="2025-12-15",
        )

        assert result == HistoricalIngestTaskResult(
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
        assert mock_schedule_analysis.call_args_list == [
            call(price_date=date(year=2025, month=12, day=14)),
            call(price_date=date(year=2025, month=12, day=15)),
        ]
