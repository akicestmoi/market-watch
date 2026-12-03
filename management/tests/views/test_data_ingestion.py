"""Tests for POST /management/ingest and /management/ingest-historical."""

from datetime import date
from unittest.mock import MagicMock, patch
from uuid import UUID

from rest_framework.response import Response
from rest_framework.test import APITestCase

from core.models import OperationOutcomeChoices
from management.services.data_ingestion import (
    DayIngestRunResult,
    DayIngestStepName,
    DayIngestStepResult,
    EconomicsStepDetail,
    MarketPricesStepDetail,
)
from management.views.data_ingestion import (
    _IngestHistoricalQueuedResponseBody,
    _IngestResponseBody,
)


class TestIngestView(APITestCase):
    """Test cases for the same-day Market Watch ingest endpoint."""

    def setUp(self) -> None:
        """Configure the path under test."""
        self.base_url: str = "/management/ingest"

    @patch(target="management.views.data_ingestion.ingest_market_watch_day")
    def test_ingest_success(
        self,
        mock_ingest_market_watch_day: MagicMock,
    ) -> None:
        """
        GIVEN a target date
        WHEN POST /management/ingest is called
        THEN the orchestrator runs and per-step results are returned
        """
        market_prices_detail: MarketPricesStepDetail = MarketPricesStepDetail(
            asset_not_updated=[],
            asset_not_updated_holiday=[],
            assets_attempted=1,
        )
        economics_detail: EconomicsStepDetail = EconomicsStepDetail(
            updated_indicators=[],
            indicator_not_updated=[],
            schedule_not_updated=[],
        )
        mock_ingest_market_watch_day.return_value = DayIngestRunResult(
            date="2025-12-15",
            steps=[
                DayIngestStepResult(
                    name=DayIngestStepName.MARKET_PRICES,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=market_prices_detail,
                    error=None,
                ),
                DayIngestStepResult(
                    name=DayIngestStepName.ECONOMICS,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=economics_detail,
                    error=None,
                ),
            ],
        )

        response: Response = self.client.post(
            path=self.base_url,
            data={"date": "2025-12-15"},
            format="json",
        )

        assert response.status_code == 201
        assert response.json() == _IngestResponseBody(
            message="Market Watch day ingest finished",
            date="2025-12-15",
            steps=[
                DayIngestStepResult(
                    name=DayIngestStepName.MARKET_PRICES,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=market_prices_detail,
                    error=None,
                ),
                DayIngestStepResult(
                    name=DayIngestStepName.ECONOMICS,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=economics_detail,
                    error=None,
                ),
            ],
        )
        mock_ingest_market_watch_day.assert_called_once_with(
            target_date=date(year=2025, month=12, day=15)
        )


class TestIngestHistoricalView(APITestCase):
    """Test cases for the historical Market Watch ingest endpoint."""

    def setUp(self) -> None:
        """Configure the path under test."""
        self.base_url: str = "/management/ingest-historical"

    @patch(target="management.views.data_ingestion.ingest_market_watch_historical_task")
    def test_ingest_historical_queues_celery_task(
        self, mock_historical_task: MagicMock
    ) -> None:
        """
        GIVEN a date window
        WHEN POST /management/ingest-historical is called
        THEN the Celery task is queued and 202 + request_id and task_id are returned
        """
        mock_async_result: MagicMock = MagicMock()
        mock_async_result.id = "task-abc-123"
        mock_async_result.delayed_job_request_id = UUID(
            hex="12345678123456781234567812345678"
        )
        mock_historical_task.delay.return_value = mock_async_result

        response: Response = self.client.post(
            path=self.base_url,
            data={"start_date": "2025-12-14", "end_date": "2025-12-15"},
            format="json",
        )

        assert response.status_code == 202
        assert response.json() == _IngestHistoricalQueuedResponseBody(
            message="Market Watch historical ingest queued",
            request_id="12345678-1234-5678-1234-567812345678",
            task_id="task-abc-123",
            start_date="2025-12-14",
            end_date="2025-12-15",
        )
        mock_historical_task.delay.assert_called_once_with(
            start_date="2025-12-14",
            end_date="2025-12-15",
        )

    def test_ingest_historical_rejects_inverted_window(self) -> None:
        """
        GIVEN end_date before start_date
        WHEN POST /management/ingest-historical is called
        THEN a 400 response is returned
        """
        response: Response = self.client.post(
            path=self.base_url,
            data={"start_date": "2025-12-15", "end_date": "2025-12-14"},
            format="json",
        )

        assert response.status_code == 400
