"""Tests for market_analysis (pipeline skip / run)."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings

from core.models import OperationOutcomeChoices
from market_analysis.llm.config import PROMPT_VERSION
from market_analysis.models import DailyRecapModel
from market_analysis.services.article_extraction import ExtractedArticles
from market_analysis.services.llm_market_recap.article_analysis import (
    ArticleBatchAnalysisResult,
)
from market_analysis.services.llm_market_recap.daily_recap import (
    DailyRecapLlmContext,
    generate_daily_recap_input_fingerprint,
)
from market_analysis.services.llm_market_recap.fx_context import FxHeatmapContext
from market_analysis.services.llm_market_recap.upcoming_calendar_context import (
    UpcomingCalendarContext,
)
from market_analysis.services.market_analysis import (
    MarketAnalysisResult,
    WeeklyRecapPipelineStatus,
    run_daily_analysis_pipeline,
    run_daily_analysis_pipeline_with_lock,
)


def _empty_llm_context() -> DailyRecapLlmContext:
    """Return an empty daily-recap LLM context for fingerprint tests."""
    return DailyRecapLlmContext(
        market_context=[],
        economic_context=[],
        inflation_context=[],
        central_bank_context=[],
        fx_heatmap_context=FxHeatmapContext(
            as_of="",
            previous_date="",
            currencies=[],
            matrix=[],
            currency_analytics=[],
        ),
        probability_matrix_shift_context=[],
        auction_context=[],
        earnings_context=[],
        sector_context=[],
        upcoming_calendar_context=UpcomingCalendarContext(
            as_of="",
            window_start="",
            window_end="",
            lookahead_days=7,
            weekday="Friday",
            is_friday=True,
            days_until_weekend=0,
            events=[],
            holiday_closure_stretches=[],
            positioning_notes=[],
        ),
        market_technical_context=[],
        yield_curve_context=[],
        previous_recap_context=[],
    )


def _make_recap(day: date, *, input_fingerprint: str = "") -> DailyRecapModel:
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
        input_fingerprint=input_fingerprint,
    )


class BuildDailyRecapInputFingerprintTests(TestCase):
    """Tests for daily recap input fingerprint stability."""

    def test_generate_daily_recap_input_fingerprint_is_stable(self) -> None:
        """
        GIVEN the same LLM context, article URLs, prompt version, and model
        WHEN building the fingerprint twice
        THEN both fingerprints match
        """
        llm_context: DailyRecapLlmContext = _empty_llm_context()
        first_fingerprint: str = generate_daily_recap_input_fingerprint(
            llm_context=llm_context,
            article_urls=["https://example.com/a", "https://example.com/b"],
            prompt_version="market_analysis.v1",
            model_name="gpt-test",
        )
        second_fingerprint: str = generate_daily_recap_input_fingerprint(
            llm_context=llm_context,
            article_urls=["https://example.com/a", "https://example.com/b"],
            prompt_version="market_analysis.v1",
            model_name="gpt-test",
        )
        assert first_fingerprint == second_fingerprint
        assert len(first_fingerprint) == 64

    def test_generate_daily_recap_input_fingerprint_changes_with_urls(self) -> None:
        """
        GIVEN two different article URL sets
        WHEN building fingerprints
        THEN the hashes differ
        """
        llm_context: DailyRecapLlmContext = _empty_llm_context()
        first_fingerprint: str = generate_daily_recap_input_fingerprint(
            llm_context=llm_context,
            article_urls=["https://example.com/a"],
            prompt_version="market_analysis.v1",
            model_name="gpt-test",
        )
        second_fingerprint: str = generate_daily_recap_input_fingerprint(
            llm_context=llm_context,
            article_urls=["https://example.com/b"],
            prompt_version="market_analysis.v1",
            model_name="gpt-test",
        )
        assert first_fingerprint != second_fingerprint


class RunDailyAnalysisPipelineTests(TestCase):
    """Tests for run_daily_analysis_pipeline skip and lock behavior."""

    @override_settings(LLM_MODEL_NAME="gpt-test")
    @patch(
        target="market_analysis.services.market_analysis.gather_daily_recap_llm_context"
    )
    @patch(target="market_analysis.services.market_analysis.extract_all_articles")
    def test_skips_when_input_fingerprint_matches(
        self, mock_extract: MagicMock, mock_gather: MagicMock
    ) -> None:
        """
        GIVEN a DailyRecap whose fingerprint matches current inputs
        WHEN run_daily_analysis_pipeline is called without force
        THEN the pipeline is skipped after extraction and context gather
        """
        day: date = date(year=2025, month=12, day=12)
        llm_context: DailyRecapLlmContext = _empty_llm_context()
        mock_gather.return_value = llm_context
        mock_extract.return_value = ExtractedArticles(
            reporting_date=day,
            source=None,
            region=None,
            articles=[],
            sources=[],
        )
        matching_fingerprint: str = generate_daily_recap_input_fingerprint(
            llm_context=llm_context,
            article_urls=[],
            prompt_version=PROMPT_VERSION,
            model_name="gpt-test",
        )
        _make_recap(day=day, input_fingerprint=matching_fingerprint)
        result: MarketAnalysisResult = run_daily_analysis_pipeline(
            reporting_date=day, force=False
        )
        assert result == MarketAnalysisResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            reason="Daily recap inputs unchanged",
            reporting_date=day.isoformat(),
        )
        mock_extract.assert_called_once()
        mock_gather.assert_called_once()

    @override_settings(LLM_MODEL_NAME="gpt-test")
    @patch(target="market_analysis.services.market_analysis.generate_daily_recap")
    @patch(target="market_analysis.services.market_analysis.analyze_extracted_articles")
    @patch(
        target="market_analysis.services.market_analysis.gather_daily_recap_llm_context"
    )
    @patch(target="market_analysis.services.market_analysis.extract_all_articles")
    def test_regenerates_when_input_fingerprint_differs(
        self,
        mock_extract: MagicMock,
        mock_gather: MagicMock,
        mock_analyze: MagicMock,
        mock_generate: MagicMock,
    ) -> None:
        """
        GIVEN a DailyRecap with a stale fingerprint
        WHEN run_daily_analysis_pipeline is called without force
        THEN the pipeline regenerates the recap
        """
        day: date = date(year=2025, month=12, day=11)
        _make_recap(day=day, input_fingerprint="stale-fingerprint")
        mock_gather.return_value = _empty_llm_context()
        mock_extract.return_value = ExtractedArticles(
            reporting_date=day,
            source=None,
            region=None,
            articles=[],
            sources=[],
        )
        mock_analyze.return_value = ArticleBatchAnalysisResult(
            analyses=[],
            analyzed_count=0,
            failed=[],
            cache_hits=0,
            cache_misses=0,
        )
        daily_recap: DailyRecapModel = DailyRecapModel.objects.get(reporting_date=day)
        mock_generate.return_value = daily_recap
        result: MarketAnalysisResult = run_daily_analysis_pipeline(
            reporting_date=day, force=False
        )
        assert result == MarketAnalysisResult(
            status=OperationOutcomeChoices.SUCCESS.value,
            reporting_date=day.isoformat(),
            sources=[],
            analyzed=0,
            analysis_failed=[],
            cache_hits=0,
            cache_misses=0,
            recap_id=daily_recap.pk,
            recap_title=daily_recap.title,
        )
        mock_extract.assert_called_once()
        mock_analyze.assert_called_once()
        mock_generate.assert_called_once()

    @override_settings(LLM_MODEL_NAME="gpt-test")
    @patch(target="market_analysis.services.market_analysis.generate_daily_recap")
    @patch(target="market_analysis.services.market_analysis.analyze_extracted_articles")
    @patch(
        target="market_analysis.services.market_analysis.gather_daily_recap_llm_context"
    )
    @patch(target="market_analysis.services.market_analysis.extract_all_articles")
    def test_force_runs_when_recap_exists(
        self,
        mock_extract: MagicMock,
        mock_gather: MagicMock,
        mock_analyze: MagicMock,
        mock_generate: MagicMock,
    ) -> None:
        """
        GIVEN a DailyRecap already exists for the reporting date
        WHEN run_daily_analysis_pipeline is called with force=True
        THEN the pipeline runs and extraction is called
        """
        day: date = date(year=2025, month=12, day=12)
        llm_context: DailyRecapLlmContext = _empty_llm_context()
        matching_fingerprint: str = generate_daily_recap_input_fingerprint(
            llm_context=llm_context,
            article_urls=[],
            prompt_version="market_analysis.v1",
            model_name="gpt-test",
        )
        _make_recap(day=day, input_fingerprint=matching_fingerprint)
        mock_gather.return_value = llm_context
        mock_extract.return_value = ExtractedArticles(
            reporting_date=day,
            source=None,
            region=None,
            articles=[],
            sources=[],
        )
        mock_analyze.return_value = ArticleBatchAnalysisResult(
            analyses=[],
            analyzed_count=0,
            failed=[],
            cache_hits=0,
            cache_misses=0,
        )
        daily_recap: DailyRecapModel = DailyRecapModel.objects.get(reporting_date=day)
        mock_generate.return_value = daily_recap
        result: MarketAnalysisResult = run_daily_analysis_pipeline(
            reporting_date=day, force=True
        )
        assert result == MarketAnalysisResult(
            status=OperationOutcomeChoices.SUCCESS.value,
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
            status=OperationOutcomeChoices.SKIPPED.value,
            reason="Market analysis pipeline already in progress",
            message="Market analysis pipeline already in progress",
            reporting_date=day.isoformat(),
        )
        mock_pipeline.assert_not_called()
