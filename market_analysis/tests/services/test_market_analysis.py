"""Tests for market_analysis (pipeline skip / run)."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from market_analysis.models import DailyRecapModel
from market_analysis.services.market_analysis import (
    MarketAnalysisResult,
    WeeklyRecapPipelineStatus,
    run_daily_analysis_pipeline,
    run_daily_analysis_pipeline_with_lock,
)


def _make_recap(day: date) -> DailyRecapModel:
    """Create a DailyRecapModel for the given reporting date."""
    return DailyRecapModel.objects.create(
        reporting_date=day,
        title="t",
        main_summary="main",
        us_summary="us",
        eur_summary="eur",
        jp_summary="jp",
        additional_summary="extra",
        source_urls=[],
        model_name="gpt-6-luna",
        prompt_version="market_analysis.v1",
    )


class RunDailyAnalysisPipelineTests(TestCase):
    """Tests for run_daily_analysis_pipeline skip and lock behavior."""

    @patch(
        target="market_analysis.services.market_analysis.article_extraction.extract_all_articles"
    )
    def test_skips_without_extracting_when_recap_exists(
        self, mock_extract: MagicMock
    ) -> None:
        """
        GIVEN a DailyRecap already exists for the reporting date
        WHEN run_daily_analysis_pipeline is called without force
        THEN the pipeline is skipped and extraction is not called
        """
        day: date = date(year=2025, month=12, day=12)
        _make_recap(day=day)
        result: MarketAnalysisResult = run_daily_analysis_pipeline(
            reporting_date=day, force=False
        )
        assert result == MarketAnalysisResult(
            status="skipped",
            reason="Daily recap already exists",
            reporting_date=day.isoformat(),
        )
        mock_extract.assert_not_called()

    @patch(
        target="market_analysis.services.market_analysis.daily_recap.generate_daily_recap"
    )
    @patch(
        target="market_analysis.services.market_analysis.article_analysis.analyze_extracted_articles"
    )
    @patch(
        target="market_analysis.services.market_analysis.article_extraction.extract_all_articles"
    )
    def test_force_runs_when_recap_exists(
        self, mock_extract: MagicMock, mock_analyze: MagicMock, mock_generate: MagicMock
    ) -> None:
        """
        GIVEN a DailyRecap already exists for the reporting date
        WHEN run_daily_analysis_pipeline is called with force=True
        THEN the pipeline runs and extraction is called
        """
        day: date = date(year=2025, month=12, day=12)
        _make_recap(day=day)
        mock_extract.return_value = {
            "articles": [],
            "sources": [],
            "reporting_date": day.isoformat(),
        }
        mock_analyze.return_value = {
            "analyses": [],
            "analyzed_count": 0,
            "failed": [],
            "cache_hits": 0,
            "cache_misses": 0,
        }
        daily_recap: DailyRecapModel = DailyRecapModel.objects.get(reporting_date=day)
        mock_generate.return_value = daily_recap
        result: MarketAnalysisResult = run_daily_analysis_pipeline(
            reporting_date=day, force=True
        )
        assert result == MarketAnalysisResult(
            status="success",
            reporting_date=day.isoformat(),
            sources=[],
            analyzed=0,
            analysis_failed=[],
            cache_hits=0,
            cache_misses=0,
            recap_id=daily_recap.pk,
            recap_title=daily_recap.title,
            weekly_recap_status=WeeklyRecapPipelineStatus.INCOMPLETE,
            weekly_recap_message=(
                "Weekly recap for week ending 2025-12-12 is missing daily "
                "recaps for: 2025-12-08, 2025-12-09, 2025-12-10, 2025-12-11."
            ),
            weekly_recap_missing_session_dates=[
                "2025-12-08",
                "2025-12-09",
                "2025-12-10",
                "2025-12-11",
            ],
        )
        mock_extract.assert_called_once()

    @patch(target="market_analysis.services.market_analysis.try_acquire_redis_lock")
    @patch(
        target="market_analysis.services.market_analysis.run_daily_analysis_pipeline"
    )
    def test_with_lock_skips_when_lock_held(
        self, mock_pipeline: MagicMock, mock_lock: MagicMock
    ) -> None:
        """
        GIVEN the per-date Redis pipeline lock is already held
        WHEN run_daily_analysis_pipeline_with_lock is called
        THEN the pipeline is not run and status is skipped
        """
        mock_lock.return_value = None
        day: date = date(year=2025, month=12, day=12)
        result: MarketAnalysisResult = run_daily_analysis_pipeline_with_lock(
            reporting_date=day, force=True
        )
        assert result == MarketAnalysisResult(
            status="skipped",
            reason="Market analysis pipeline already in progress",
            message="Market analysis pipeline already in progress",
            reporting_date=day.isoformat(),
        )
        mock_pipeline.assert_not_called()
