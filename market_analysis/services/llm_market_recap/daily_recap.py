"""LLM market recap — daily recap."""

import json
import logging
from datetime import date
from typing import TypedDict

from django.conf import settings
from django.db.models import QuerySet
from pydantic_ai import Agent

from market_analysis.llm.config import (
    PROMPT_VERSION,
    format_skills_as_prompt_block,
    is_llm_configured,
    load_instruction,
)
from market_analysis.llm.schemas import DailyRecapOutput
from market_analysis.models import ArticleRegionChoices, DailyRecapModel
from market_analysis.services.article_extraction import ArticleExtractionResult

from .article_analysis import AnalyzedArticle, ArticleAnalysisFailure
from .central_bank_context import (
    CentralBankContextEntry,
    ProbabilityMatrixShiftContextEntry,
    build_central_bank_context,
    build_probability_matrix_shift_context,
)
from .economic_context import EconomicContextEntry, build_economic_context
from .market_context import (
    FxHeatmapContext,
    MarketContextEntry,
    build_market_context,
    get_fx_heatmap_context,
)

logger: logging.Logger = logging.getLogger(name=__name__)


def get_latest_recap(
    reporting_date: date | None = None,
) -> DailyRecapModel | None:
    """Return the latest daily recap, optionally filtered to 'reporting_date'."""
    daily_recaps: QuerySet[DailyRecapModel] = DailyRecapModel.objects.all()
    if reporting_date:
        daily_recaps = daily_recaps.filter(reporting_date=reporting_date)
    return daily_recaps.order_by("-reporting_date", "-date_added").first()


class _ExtractionGap(TypedDict):
    """Source that yielded no article during extraction."""

    source_id: str
    name: str
    comment: str | None


class _PipelineIssues(TypedDict):
    """Extraction/analysis gaps summarized for the recap prompt."""

    extraction_gaps: list[_ExtractionGap]
    analysis_failures: list[ArticleAnalysisFailure]
    has_issues: bool


def _build_pipeline_issues(
    extraction_sources: list[ArticleExtractionResult] | None,
    analysis_failures: list[ArticleAnalysisFailure] | None,
) -> _PipelineIssues:
    """Summarize missing extractions and failed analyses for the recap prompt."""
    extraction_gaps: list[_ExtractionGap] = [
        _ExtractionGap(
            source_id=source["source_id"],
            name=source["name"],
            comment=source.get("comment"),
        )
        for source in (extraction_sources or [])
        if not source.get("articles")
    ]
    failures: list[ArticleAnalysisFailure] = list(analysis_failures or [])
    return _PipelineIssues(
        extraction_gaps=extraction_gaps,
        analysis_failures=failures,
        has_issues=bool(extraction_gaps or failures),
    )


class _DailyRecapLlmContext(TypedDict):
    """Database-backed context blocks assembled for daily recap generation."""

    market_context: list[MarketContextEntry]
    economic_context: list[EconomicContextEntry]
    central_bank_context: list[CentralBankContextEntry]
    fx_heatmap_context: FxHeatmapContext
    probability_matrix_shift_context: list[ProbabilityMatrixShiftContextEntry]


def _gather_daily_recap_llm_context(reporting_date: date) -> _DailyRecapLlmContext:
    """Load market, economic, and central-bank context for recap generation."""
    market_context: list[MarketContextEntry] = build_market_context(
        as_of=reporting_date
    )
    economic_context: list[EconomicContextEntry] = build_economic_context(
        as_of=reporting_date
    )
    central_bank_context: list[CentralBankContextEntry] = build_central_bank_context(
        as_of=reporting_date
    )
    fx_heatmap_context: FxHeatmapContext = get_fx_heatmap_context(as_of=reporting_date)
    probability_matrix_shift_context: list[ProbabilityMatrixShiftContextEntry] = (
        build_probability_matrix_shift_context(as_of=reporting_date)
    )
    logger.info(
        "Daily recap context ready for %s "
        "(market_entries=%s, economic_entries=%s, central_bank_entries=%s, "
        "fx_heatmap_currencies=%s, probability_matrix_banks=%s)",
        reporting_date.isoformat(),
        len(market_context),
        len(economic_context),
        len(central_bank_context),
        len(fx_heatmap_context["currency_strength"]),
        len(probability_matrix_shift_context),
    )
    return _DailyRecapLlmContext(
        market_context=market_context,
        economic_context=economic_context,
        central_bank_context=central_bank_context,
        fx_heatmap_context=fx_heatmap_context,
        probability_matrix_shift_context=probability_matrix_shift_context,
    )


class RecapSourceUrl(TypedDict):
    """Article source kept on the Daily Market Recap for the UI."""

    url: str
    regions: list[ArticleRegionChoices]
    label: str


def _list_recap_source_urls(analyses: list[AnalyzedArticle]) -> list[RecapSourceUrl]:
    """Collect source URLs from in-memory article analyses for the DailyRecap."""
    return [
        RecapSourceUrl(
            url=analyse["source_url"],
            regions=list(analyse["regions"]),
            label=analyse["source_name"],
        )
        for analyse in analyses
        if analyse.get("source_url")
    ]


def _build_daily_recap_generation_prompt(
    reporting_date: date,
    analyses: list[AnalyzedArticle],
    pipeline_issues: _PipelineIssues,
    llm_context: _DailyRecapLlmContext,
) -> str:
    """Assemble the daily recap LLM prompt from authoritative DB context."""
    market_context: list[MarketContextEntry] = llm_context["market_context"]
    economic_context: list[EconomicContextEntry] = llm_context["economic_context"]
    central_bank_context: list[CentralBankContextEntry] = llm_context[
        "central_bank_context"
    ]
    fx_heatmap_context: FxHeatmapContext = llm_context["fx_heatmap_context"]
    probability_matrix_shift_context: list[ProbabilityMatrixShiftContextEntry] = (
        llm_context["probability_matrix_shift_context"]
    )
    return (
        f"Reporting date (T-1 session): {reporting_date.isoformat()}\n\n"
        f"{format_skills_as_prompt_block()}\n\n"
        "Verified market prices from the database (authoritative):\n"
        f"{json.dumps(obj=market_context, ensure_ascii=False)}\n\n"
        "Economic indicators from the database (authoritative). Each indicator "
        "includes values_by_mode for Raw, MoM, QoQ, QoQy, "
        "and YoY. The indicator's main mode is "
        "default_mode (from the seeded indicator "
        "default_mode); the matching values_by_mode entry has is_default=true. "
        "Use that main mode when stating the DB value unless the article "
        "clearly uses another convention — then match that mode before "
        "comparing:\n"
        f"{json.dumps(obj=economic_context, ensure_ascii=False)}\n\n"
        "Central bank context from the database / Central Banks page "
        "(authoritative — figures: effective rates, CB macro values, next "
        "meeting; on a decision day, is_decision_day=true and decision_rates "
        "holds that day's key rates with previous/change — use those "
        "to state the decision and compare vs prior pricing; otherwise use "
        "figures only when they materially help the policy outlook):\n"
        f"{json.dumps(obj=central_bank_context, ensure_ascii=False)}\n\n"
        "FX heatmap DoD % changes and per-currency RMS move magnitude "
        "(quadratic mean of pairwise % changes; always >= 0 — use pairwise "
        "cells for direction; use only when FX strength/weakness helps "
        "explain the session):\n"
        f"{json.dumps(obj=fx_heatmap_context, ensure_ascii=False)}\n\n"
        "Central-bank probability matrices and DoD probability shifts "
        "(what the market is pricing — use only when policy-path repricing "
        "helps explain the session):\n"
        f"{json.dumps(obj=probability_matrix_shift_context, ensure_ascii=False)}\n\n"
        "In-memory analyzed news for this run:\n"
        # Cap prompt size; the first 40 analyses are the newest ones in this run.
        f"{json.dumps(obj=analyses[:40], ensure_ascii=False)}\n\n"
        "Pipeline issues (authoritative — must be reported if has_issues is true):\n"
        f"{json.dumps(obj=pipeline_issues, ensure_ascii=False)}\n\n"
        "Produce the structured daily recap per the market-analysis skill: "
        "title (Day Month Year: one-liner), main_summary, us_summary, "
        "eur_summary, jp_summary, additional_summary. "
        "Do not withhold the recap because of gaps. Put pipeline gaps and "
        "unresolved DB-vs-article discrepancies under Uncertainties in the "
        "relevant zone (or additional_summary); omit Uncertainties when a "
        "zone has none material."
    )


def _upsert_daily_recap_from_llm_output(
    reporting_date: date,
    output: DailyRecapOutput,
    model_name: str,
    source_urls: list[RecapSourceUrl],
) -> DailyRecapModel:
    """Upsert the DailyRecap from structured LLM recap output."""
    logger.info(
        "LLM daily recap generation finished for %s; upserting DailyRecap",
        reporting_date.isoformat(),
    )
    recap, created = DailyRecapModel.objects.update_or_create(
        reporting_date=reporting_date,
        defaults={
            "title": output.title[:300],
            "main_summary": output.main_summary,
            "us_summary": output.us_summary,
            "eur_summary": output.eur_summary,
            "jp_summary": output.jp_summary,
            "additional_summary": output.additional_summary,
            "source_urls": source_urls,
            "model_name": model_name,
            "prompt_version": PROMPT_VERSION,
        },
    )
    logger.info(
        "DailyRecap %s for %s (id=%s, title=%r)",
        "created" if created else "updated",
        reporting_date.isoformat(),
        recap.pk,
        recap.title,
    )
    return recap


def generate_daily_recap(
    reporting_date: date,
    analyses: list[AnalyzedArticle] | None = None,
    extraction_sources: list[ArticleExtractionResult] | None = None,
    analysis_failures: list[ArticleAnalysisFailure] | None = None,
) -> DailyRecapModel:
    """Generate and upsert a DailyRecap from analyses plus market/econ data."""
    if not is_llm_configured():
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    analyses = analyses or []
    pipeline_issues: _PipelineIssues = _build_pipeline_issues(
        extraction_sources=extraction_sources, analysis_failures=analysis_failures
    )
    logger.info(
        "Building daily recap context for %s (analyses=%s, pipeline_has_issues=%s)",
        reporting_date.isoformat(),
        len(analyses),
        pipeline_issues.get("has_issues"),
    )

    model_name: str = settings.LLM_MODEL_NAME
    llm_context: _DailyRecapLlmContext = _gather_daily_recap_llm_context(
        reporting_date=reporting_date
    )
    source_urls: list[RecapSourceUrl] = _list_recap_source_urls(analyses=analyses)
    prompt: str = _build_daily_recap_generation_prompt(
        reporting_date=reporting_date,
        analyses=analyses,
        pipeline_issues=pipeline_issues,
        llm_context=llm_context,
    )

    agent: Agent[None, DailyRecapOutput] = Agent(
        model=settings.LLM_MODEL_NAME,
        output_type=DailyRecapOutput,
        instructions=load_instruction(name="recap_system.md"),
    )

    try:
        logger.info(
            "LLM daily recap generation starting for %s (model=%s)",
            reporting_date.isoformat(),
            model_name,
        )
        output: DailyRecapOutput = agent.run_sync(user_prompt=prompt).output
        return _upsert_daily_recap_from_llm_output(
            reporting_date=reporting_date,
            output=output,
            model_name=model_name,
            source_urls=source_urls,
        )
    except Exception as exc:
        logger.error("Daily analysis failed for %s: %s", reporting_date, exc)
        raise
