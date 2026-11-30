"""Tests for POST /management/ingest and /management/ingest-historical."""

from datetime import date
from unittest.mock import MagicMock, patch

from rest_framework.response import Response
from rest_framework.test import APITestCase

from management.services.ingest import (
    DayIngestRunResult,
    DayIngestStepName,
    DayIngestStepResult,
    DayIngestStepStatus,
    HistoricalIngestRunResult,
)
from management.views.ingest import (
    _IngestHistoricalResponseBody,
    _IngestResponseBody,
)


class TestIngestView(APITestCase):
    """Test cases for the same-day Market Watch ingest endpoint."""

    def setUp(self) -> None:
        """Configure the path under test."""
        self.base_url: str = "/management/ingest"

    @patch(target="management.views.ingest.ingest_market_watch_day")
    def test_ingest_success(self, mock_ingest_market_watch_day: MagicMock) -> None:
        """
        GIVEN a target date
        WHEN POST /management/ingest is called
        THEN the orchestrator runs and returns per-step results
        """
        mock_ingest_market_watch_day.return_value = DayIngestRunResult(
            date="2025-12-15",
            steps=[
                DayIngestStepResult(
                    name=DayIngestStepName.MARKET_PRICES,
                    status=DayIngestStepStatus.SUCCESS,
                    detail={"assets_attempted": 1},
                    error=None,
                ),
                DayIngestStepResult(
                    name=DayIngestStepName.ECONOMICS,
                    status=DayIngestStepStatus.SUCCESS,
                    detail={"updated_indicators": []},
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
                    status=DayIngestStepStatus.SUCCESS,
                    detail={"assets_attempted": 1},
                    error=None,
                ),
                DayIngestStepResult(
                    name=DayIngestStepName.ECONOMICS,
                    status=DayIngestStepStatus.SUCCESS,
                    detail={"updated_indicators": []},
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

    @patch(target="management.views.ingest.ingest_market_watch_date_range")
    def test_ingest_historical_success(self, mock_ingest_range: MagicMock) -> None:
        """
        GIVEN a date window
        WHEN POST /management/ingest-historical is called
        THEN per-day results are returned
        """
        mock_ingest_range.return_value = HistoricalIngestRunResult(
            start_date="2025-12-14",
            end_date="2025-12-15",
            days=[
                DayIngestRunResult(
                    date="2025-12-14",
                    steps=[
                        DayIngestStepResult(
                            name=DayIngestStepName.MARKET_PRICES,
                            status=DayIngestStepStatus.SUCCESS,
                            detail={},
                            error=None,
                        )
                    ],
                ),
                DayIngestRunResult(
                    date="2025-12-15",
                    steps=[
                        DayIngestStepResult(
                            name=DayIngestStepName.MARKET_PRICES,
                            status=DayIngestStepStatus.SUCCESS,
                            detail={},
                            error=None,
                        )
                    ],
                ),
            ],
        )

        response: Response = self.client.post(
            path=self.base_url,
            data={"start_date": "2025-12-14", "end_date": "2025-12-15"},
            format="json",
        )

        assert response.status_code == 201
        assert response.json() == _IngestHistoricalResponseBody(
            message="Market Watch historical ingest finished",
            start_date="2025-12-14",
            end_date="2025-12-15",
            days=[
                DayIngestRunResult(
                    date="2025-12-14",
                    steps=[
                        DayIngestStepResult(
                            name=DayIngestStepName.MARKET_PRICES,
                            status=DayIngestStepStatus.SUCCESS,
                            detail={},
                            error=None,
                        )
                    ],
                ),
                DayIngestRunResult(
                    date="2025-12-15",
                    steps=[
                        DayIngestStepResult(
                            name=DayIngestStepName.MARKET_PRICES,
                            status=DayIngestStepStatus.SUCCESS,
                            detail={},
                            error=None,
                        )
                    ],
                ),
            ],
        )
        mock_ingest_range.assert_called_once_with(
            start_date=date(year=2025, month=12, day=14),
            end_date=date(year=2025, month=12, day=15),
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
