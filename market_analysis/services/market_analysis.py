"""End-to-end market analysis: extract → analyze → save daily recap."""

import logging
from datetime import date
from enum import StrEnum
from typing import NamedTuple, NotRequired, TypedDict

import redis.lock
from django.conf import settings

from core.models import OperationOutcomeChoices
from core.services.locks import release_redis_lock, try_acquire_redis_lock
from market_analysis.llm.config import PROMPT_VERSION
from market_analysis.models import DailyRecapModel, WeeklyRecapModel
from market_analysis.services.article_extraction import (
    ArticleData,
    ArticleExtractionResult,
    ExtractedArticles,
    extract_all_articles,
)
from market_analysis.services.llm_market_recap.article_analysis import (
    ArticleAnalysisFailure,
    ArticleBatchAnalysisResult,
    analyze_extracted_articles,
)
from market_analysis.services.llm_market_recap.daily_recap import (
    DailyRecapLlmContext,
    gather_daily_recap_llm_context,
    generate_daily_recap,
    generate_daily_recap_input_fingerprint,
)
from market_analysis.services.llm_market_recap.weekly_recap import (
    WeeklyRecapIncompleteError,
    generate_weekly_recap,
)

logger: logging.Logger = logging.getLogger(name=__name__)
PIPELINE_LOCK_KEY_PREFIX: str = "market_analysis:pipeline:"


class WeeklyRecapPipelineStatus(StrEnum):
    """Outcome of the optional Friday weekly-recap step after a daily run."""

    SUCCESS = "success"
    INCOMPLETE = "incomplete"
    FAILED = "failed"


class MarketAnalysisResult(TypedDict):
    """Outcome of the daily market-analysis pipeline for one reporting date."""

    status: str
    reporting_date: str
    reason: NotRequired[str]
    message: NotRequired[str]
    sources: NotRequired[list[ArticleExtractionResult]]
    analyzed: NotRequired[int]
    analysis_failed: NotRequired[list[ArticleAnalysisFailure]]
    cache_hits: NotRequired[int]
    cache_misses: NotRequired[int]
    recap_id: NotRequired[int]
    recap_title: NotRequired[str]
    weekly_recap_id: NotRequired[int]
    weekly_recap_title: NotRequired[str]
    weekly_recap_status: NotRequired[WeeklyRecapPipelineStatus]
    weekly_recap_message: NotRequired[str]
    weekly_recap_missing_session_dates: NotRequired[list[str]]


class _WeeklyPipelineOutcome(TypedDict):
    """Friday weekly-recap attempt result merged into the daily pipeline outcome."""

    weekly_recap_status: WeeklyRecapPipelineStatus
    weekly_recap_id: NotRequired[int]
    weekly_recap_title: NotRequired[str]
    weekly_recap_message: NotRequired[str]
    weekly_recap_missing_session_dates: NotRequired[list[str]]


def _list_extracted_article_urls(extracted_articles: ExtractedArticles) -> list[str]:
    """Collect article URLs from extraction for the recap input fingerprint."""
    return [
        article["url"]
        for article in extracted_articles["articles"]
        if article.get("url")
    ]


def _skip_daily_analysis_when_fingerprint_matches(
    reporting_date: date,
    force: bool,
    input_fingerprint: str,
) -> MarketAnalysisResult | None:
    """Return a skipped outcome when inputs match the saved recap fingerprint."""
    if force:
        return None
    existing_recap: DailyRecapModel | None = DailyRecapModel.objects.filter(
        reporting_date=reporting_date
    ).first()
    if existing_recap is None:
        return None
    if existing_recap.input_fingerprint != input_fingerprint:
        logger.info(
            "Market analysis pipeline regenerating for %s: input fingerprint changed",
            reporting_date.isoformat(),
        )
        return None
    logger.info(
        "Market analysis pipeline skipped for %s: input fingerprint unchanged",
        reporting_date.isoformat(),
    )
    return MarketAnalysisResult(
        status=OperationOutcomeChoices.SKIPPED.value,
        reason="Daily recap inputs unchanged",
        reporting_date=reporting_date.isoformat(),
    )


def _extract_articles_for_daily_pipeline(
    reporting_date: date,
) -> ExtractedArticles:
    """Run article extraction and log stage boundaries for the daily pipeline."""
    logger.info("Pipeline stage: article extraction starting for %s", reporting_date)
    extracted_articles: ExtractedArticles = extract_all_articles(
        reporting_date=reporting_date
    )
    logger.info(
        "Pipeline stage: article extraction finished for %s "
        "(%s article(s) from %s source(s))",
        reporting_date.isoformat(),
        len(extracted_articles["articles"]),
        len(extracted_articles["sources"]),
    )
    return extracted_articles


def _analyze_articles_for_daily_pipeline(
    reporting_date: date,
    articles: list[ArticleData],
) -> ArticleBatchAnalysisResult:
    """Run batch article analysis and log stage boundaries."""
    logger.info(
        "Pipeline stage: article analysis starting for %s (%s article(s))",
        reporting_date.isoformat(),
        len(articles),
    )
    analyzed: ArticleBatchAnalysisResult = analyze_extracted_articles(
        articles=articles,
        reporting_date=reporting_date,
    )
    logger.info(
        "Pipeline stage: article analysis finished for %s "
        "(analyzed=%s, failed=%s, cache_hits=%s, cache_misses=%s)",
        reporting_date.isoformat(),
        analyzed["analyzed_count"],
        len(analyzed["failed"]),
        analyzed.get("cache_hits", 0),
        analyzed.get("cache_misses", 0),
    )
    return analyzed


def _generate_daily_recap_for_pipeline(
    reporting_date: date,
    extracted_articles: ExtractedArticles,
    analyzed: ArticleBatchAnalysisResult,
    llm_context: DailyRecapLlmContext,
    input_fingerprint: str,
) -> DailyRecapModel:
    """Run daily recap generation and log stage boundaries."""
    logger.info(
        "Pipeline stage: daily recap generation starting for %s",
        reporting_date.isoformat(),
    )
    daily_recap_model: DailyRecapModel = generate_daily_recap(
        reporting_date=reporting_date,
        analyses=analyzed["analyses"],
        extraction_sources=extracted_articles["sources"],
        analysis_failures=analyzed["failed"],
        llm_context=llm_context,
        input_fingerprint=input_fingerprint,
    )
    logger.info(
        "Pipeline stage: daily recap generation finished for %s "
        "(recap_id=%s, title=%r)",
        reporting_date.isoformat(),
        daily_recap_model.pk,
        daily_recap_model.title,
    )
    return daily_recap_model


def _try_generate_weekly_recap_after_friday_daily(
    reporting_date: date,
) -> _WeeklyPipelineOutcome | None:
    """Best-effort weekly generate after a Friday daily; never fails the daily.

    Returns None on non-Friday sessions so weekday pipelines stay daily-only.
    """
    if reporting_date.weekday() != 4:
        return None
    try:
        weekly_recap: WeeklyRecapModel = generate_weekly_recap(
            week_friday=reporting_date
        )
        return _WeeklyPipelineOutcome(
            weekly_recap_status=WeeklyRecapPipelineStatus.SUCCESS,
            weekly_recap_id=weekly_recap.pk,
            weekly_recap_title=weekly_recap.title,
        )
    except WeeklyRecapIncompleteError as exc:
        logger.warning("%s", exc)
        return _WeeklyPipelineOutcome(
            weekly_recap_status=WeeklyRecapPipelineStatus.INCOMPLETE,
            weekly_recap_message=str(exc),
            weekly_recap_missing_session_dates=[
                missing_date.isoformat() for missing_date in exc.missing_session_dates
            ],
        )
    except Exception as exc:
        logger.exception(
            "Weekly recap generation failed after Friday daily for %s: %s",
            reporting_date.isoformat(),
            exc,
        )
        return _WeeklyPipelineOutcome(
            weekly_recap_status=WeeklyRecapPipelineStatus.FAILED,
            weekly_recap_message=str(exc),
        )


def _build_pipeline_success_result(
    reporting_date: date,
    extracted_articles: ExtractedArticles,
    analyzed_count: int,
    analysis_failed: list[ArticleAnalysisFailure],
    cache_hits: int,
    cache_misses: int,
    daily_recap: DailyRecapModel,
    weekly_result: _WeeklyPipelineOutcome | None = None,
) -> MarketAnalysisResult:
    """Format the successful daily pipeline outcome for API and task callers."""
    result: MarketAnalysisResult = MarketAnalysisResult(
        status=OperationOutcomeChoices.SUCCESS.value,
        reporting_date=reporting_date.isoformat(),
        sources=extracted_articles["sources"],
        analyzed=analyzed_count,
        analysis_failed=analysis_failed,
        cache_hits=cache_hits,
        cache_misses=cache_misses,
        recap_id=daily_recap.pk,
        recap_title=daily_recap.title,
    )
    if weekly_result is None:
        return result
    result["weekly_recap_status"] = weekly_result["weekly_recap_status"]
    if "weekly_recap_message" in weekly_result:
        result["weekly_recap_message"] = weekly_result["weekly_recap_message"]
    if "weekly_recap_id" in weekly_result:
        result["weekly_recap_id"] = weekly_result["weekly_recap_id"]
    if "weekly_recap_title" in weekly_result:
        result["weekly_recap_title"] = weekly_result["weekly_recap_title"]
    if "weekly_recap_missing_session_dates" in weekly_result:
        result["weekly_recap_missing_session_dates"] = weekly_result[
            "weekly_recap_missing_session_dates"
        ]
    return result


class _DailyPipelineFingerprintContext(NamedTuple):
    """Gathered LLM context and input fingerprint for one daily pipeline run."""

    llm_context: DailyRecapLlmContext
    input_fingerprint: str


def _gather_daily_pipeline_fingerprint_context(
    *,
    reporting_date: date,
    extracted_articles: ExtractedArticles,
) -> _DailyPipelineFingerprintContext:
    """Gather market/econ LLM context and the recap input fingerprint."""
    llm_context: DailyRecapLlmContext = gather_daily_recap_llm_context(
        reporting_date=reporting_date
    )
    input_fingerprint: str = generate_daily_recap_input_fingerprint(
        llm_context=llm_context,
        article_urls=_list_extracted_article_urls(
            extracted_articles=extracted_articles
        ),
        prompt_version=PROMPT_VERSION,
        model_name=settings.LLM_MODEL_NAME,
    )
    return _DailyPipelineFingerprintContext(
        llm_context=llm_context,
        input_fingerprint=input_fingerprint,
    )


def _finish_daily_analysis_pipeline_success(
    *,
    reporting_date: date,
    extracted_articles: ExtractedArticles,
    analyzed: ArticleBatchAnalysisResult,
    daily_recap_model: DailyRecapModel,
) -> MarketAnalysisResult:
    """Attempt Friday weekly recap and format the successful daily outcome."""
    weekly_result: _WeeklyPipelineOutcome | None = (
        _try_generate_weekly_recap_after_friday_daily(reporting_date=reporting_date)
    )
    logger.info(
        "Market analysis pipeline finished successfully for %s",
        reporting_date.isoformat(),
    )
    return _build_pipeline_success_result(
        reporting_date=reporting_date,
        extracted_articles=extracted_articles,
        analyzed_count=analyzed["analyzed_count"],
        analysis_failed=analyzed["failed"],
        cache_hits=analyzed.get("cache_hits", 0),
        cache_misses=analyzed.get("cache_misses", 0),
        daily_recap=daily_recap_model,
        weekly_result=weekly_result,
    )


def run_daily_analysis_pipeline(
    reporting_date: date,
    force: bool = False,
) -> MarketAnalysisResult:
    """Extract news → analyze in memory → save recap with DB market context.

    Skips when a saved recap's input fingerprint still matches (unless `force`
    is True). On Friday, also attempts a weekly recap after the daily succeeds
    (weekly failure is logged and does not fail the daily).
    """
    logger.info(
        "Market analysis pipeline starting for %s (force=%s)",
        reporting_date.isoformat(),
        force,
    )
    extracted_articles: ExtractedArticles = _extract_articles_for_daily_pipeline(
        reporting_date=reporting_date
    )
    fingerprint_context: _DailyPipelineFingerprintContext = (
        _gather_daily_pipeline_fingerprint_context(
            reporting_date=reporting_date,
            extracted_articles=extracted_articles,
        )
    )
    skipped: MarketAnalysisResult | None = (
        _skip_daily_analysis_when_fingerprint_matches(
            reporting_date=reporting_date,
            force=force,
            input_fingerprint=fingerprint_context.input_fingerprint,
        )
    )
    if skipped is not None:
        return skipped
    analyzed: ArticleBatchAnalysisResult = _analyze_articles_for_daily_pipeline(
        reporting_date=reporting_date, articles=extracted_articles["articles"]
    )
    daily_recap_model: DailyRecapModel = _generate_daily_recap_for_pipeline(
        reporting_date=reporting_date,
        extracted_articles=extracted_articles,
        analyzed=analyzed,
        llm_context=fingerprint_context.llm_context,
        input_fingerprint=fingerprint_context.input_fingerprint,
    )
    return _finish_daily_analysis_pipeline_success(
        reporting_date=reporting_date,
        extracted_articles=extracted_articles,
        analyzed=analyzed,
        daily_recap_model=daily_recap_model,
    )


def run_daily_analysis_pipeline_with_lock(
    reporting_date: date,
    force: bool = False,
) -> MarketAnalysisResult:
    """Run the pipeline under a per-date Redis lock (HTTP and Celery share this)."""
    lock_key: str = f"{PIPELINE_LOCK_KEY_PREFIX}{reporting_date.isoformat()}"
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        logger.info(
            "Market analysis pipeline skipped for %s: already in progress",
            reporting_date.isoformat(),
        )
        return MarketAnalysisResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            reason="Market analysis pipeline already in progress",
            message="Market analysis pipeline already in progress",
            reporting_date=reporting_date.isoformat(),
        )
    try:
        return run_daily_analysis_pipeline(reporting_date=reporting_date, force=force)
    finally:
        release_redis_lock(lock=lock, key=lock_key)
