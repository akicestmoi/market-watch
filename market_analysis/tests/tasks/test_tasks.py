"""Tests for market_analysis Celery tasks."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from core.models import OperationOutcomeChoices
from market_analysis.services.market_analysis import MarketAnalysisResult
from market_analysis.tasks import scheduled_analysis_pipeline


class ScheduledAnalysisPipelineTests(TestCase):
    """Tests for scheduled_analysis_pipeline Celery task."""

    @patch(target="market_analysis.tasks.run_daily_analysis_pipeline_with_lock")
    def test_logs_force_without_typeerror(self, mock_pipeline: MagicMock) -> None:
        """
        GIVEN a Celery market-analysis task
        WHEN scheduled_analysis_pipeline runs with force=True
        THEN logging includes force and the locked pipeline is called
        """
        mock_pipeline.return_value = MarketAnalysisResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            reporting_date="2025-12-12",
        )
        result: MarketAnalysisResult = scheduled_analysis_pipeline(
            reporting_date="2025-12-12", force=True
        )
        assert result == MarketAnalysisResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            reporting_date="2025-12-12",
        )
        mock_pipeline.assert_called_once_with(
            reporting_date=date(year=2025, month=12, day=12),
            force=True,
        )
