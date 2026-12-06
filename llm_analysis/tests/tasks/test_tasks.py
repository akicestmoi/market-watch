"""Tests for market_analysis Celery tasks."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

from django.test import TestCase
from freezegun import freeze_time

from core.models import OperationOutcomeChoices
from llm_analysis.services.market_analysis.pipeline_orchestration import (
    MarketAnalysisResult,
)
from llm_analysis.services.market_analysis.weekly_recap import WeeklyRecapAttemptResult
from llm_analysis.tasks import (
    EconomicRecapPillarDraftCleanupResult,
    EconomicRecapTaskResult,
    scheduled_daily_market_analysis_pipeline,
    scheduled_economic_recap_pillar_drafts_cleanup,
    scheduled_quarterly_economic_recap,
    scheduled_weekly_market_recap,
    scheduled_yearly_economic_recap,
)


class ScheduledAnalysisPipelineTests(TestCase):
    """Tests for scheduled_daily_market_analysis_pipeline Celery task."""

    @patch(target="llm_analysis.tasks.run_daily_analysis_pipeline_with_lock")
    def test_logs_force_without_typeerror(self, mock_pipeline: MagicMock) -> None:
        """
        GIVEN a Celery market-analysis task
        WHEN scheduled_daily_market_analysis_pipeline runs with force=True
        THEN logging includes force and the locked pipeline is called
        """
        mock_pipeline.return_value = MarketAnalysisResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            reporting_date="2025-12-12",
        )
        result: MarketAnalysisResult = scheduled_daily_market_analysis_pipeline(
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


class ScheduledWeeklyMarketRecapTests(TestCase):
    """Tests for scheduled_weekly_market_recap Celery task."""

    @patch(target="llm_analysis.tasks.try_generate_weekly_recap_for_reporting_date")
    def test_scheduled_weekly_market_recap_forwards_reporting_date(
        self, mock_try_generate: MagicMock
    ) -> None:
        """
        GIVEN a Celery weekly market-recap task
        WHEN scheduled_weekly_market_recap runs
        THEN it forwards the reporting date to the weekly attempt helper
        """
        mock_try_generate.return_value = WeeklyRecapAttemptResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message="Not a Friday session, so no weekly recap was written.",
            reporting_date="2025-12-11",
            week_friday="",
        )
        result: WeeklyRecapAttemptResult = scheduled_weekly_market_recap(
            reporting_date="2025-12-11"
        )
        assert result == WeeklyRecapAttemptResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message="Not a Friday session, so no weekly recap was written.",
            reporting_date="2025-12-11",
            week_friday="",
        )
        mock_try_generate.assert_called_once_with(
            reporting_date=date(year=2025, month=12, day=11)
        )


class ScheduledEconomicRecapTests(TestCase):
    """Tests for the quarter-start economic recap tasks."""

    @patch(target="llm_analysis.tasks.generate_economic_recap_with_lock")
    def test_quarter_start_writes_three_countries(
        self, mock_generate: MagicMock
    ) -> None:
        """
        GIVEN 1 January 2026
        WHEN the quarterly and yearly tasks run
        THEN each writes the United States, France, and Japan
        """
        quarterly: EconomicRecapTaskResult = scheduled_quarterly_economic_recap(
            reporting_date="2026-01-01"
        )
        yearly: EconomicRecapTaskResult = scheduled_yearly_economic_recap(
            reporting_date="2026-01-01"
        )
        assert quarterly == EconomicRecapTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            message="Economic recap written for 2025 Q3.",
            date="2026-01-01",
            period="2025 Q3",
            failed_locations=[],
        )
        assert yearly == EconomicRecapTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            message="Economic recap written for 2024.",
            date="2026-01-01",
            period="2024",
            failed_locations=[],
        )
        assert mock_generate.call_count == 6

    @patch(target="llm_analysis.tasks.generate_economic_recap_with_lock")
    def test_other_first_of_month_skips(self, mock_generate: MagicMock) -> None:
        """
        GIVEN 1 February 2026
        WHEN both economic recap tasks run
        THEN both return skipped and write nothing
        """
        quarterly: EconomicRecapTaskResult = scheduled_quarterly_economic_recap(
            reporting_date="2026-02-01"
        )
        yearly: EconomicRecapTaskResult = scheduled_yearly_economic_recap(
            reporting_date="2026-02-01"
        )
        skipped: EconomicRecapTaskResult = EconomicRecapTaskResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message="Not a quarter-start morning, so no economic recap was written.",
            date="2026-02-01",
            period="",
            failed_locations=[],
        )
        assert quarterly == skipped
        assert yearly == skipped
        mock_generate.assert_not_called()

    @patch(target="llm_analysis.tasks.generate_economic_recap_with_lock")
    def test_april_first_writes_the_previous_year(
        self, mock_generate: MagicMock
    ) -> None:
        """
        GIVEN 1 April 2026
        WHEN the yearly task runs
        THEN it writes 2025 for three countries
        """
        result: EconomicRecapTaskResult = scheduled_yearly_economic_recap(
            reporting_date="2026-04-01"
        )
        assert result == EconomicRecapTaskResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            message="Economic recap written for 2025.",
            date="2026-04-01",
            period="2025",
            failed_locations=[],
        )
        assert mock_generate.call_count == 3


class ScheduledEconomicRecapPillarDraftsCleanupTests(TestCase):
    """Tests for the monthly economic-recap draft retention cleanup."""

    @freeze_time(time_to_freeze="2026-03-01 08:30:00")
    @patch(target="llm_analysis.tasks.delete_economic_recap_pillar_drafts_older_than")
    def test_scheduled_economic_recap_pillar_drafts_cleanup(
        self, mock_delete: MagicMock
    ) -> None:
        """
        GIVEN the first of the month in Paris
        WHEN scheduled_economic_recap_pillar_drafts_cleanup runs
        THEN drafts older than one year are deleted
        """
        mock_delete.return_value = 5
        result: EconomicRecapPillarDraftCleanupResult = (
            scheduled_economic_recap_pillar_drafts_cleanup()
        )
        assert result == EconomicRecapPillarDraftCleanupResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            message="Deleted 5 economic-recap drafts older than 2025-03-01.",
            date="2026-03-01",
            drafts_deleted=5,
        )
        mock_delete.assert_called_once_with(
            cutoff=datetime(year=2025, month=2, day=28, hour=23, minute=0, tzinfo=UTC)
        )
