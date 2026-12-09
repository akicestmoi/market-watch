"""LLM market recap — daily recap."""

import hashlib
import json
import logging
from datetime import date
from typing import NamedTuple, TypedDict

from django.conf import settings
from django.db.models import QuerySet
from pydantic_ai import Agent

from core.models import LocationChoices
from llm_analysis.llm.config import (
    PROMPT_VERSION,
    format_market_analysis_skills_as_prompt_block,
    is_llm_configured,
    load_instruction,
)
from llm_analysis.llm.schemas import DailyRecapOutput
from llm_analysis.models import DailyRecapModel
from llm_analysis.services.market_analysis.article_analysis import (
    AnalyzedArticle,
    ArticleAnalysisFailure,
)
from llm_analysis.services.market_analysis.article_extraction import (
    ArticleExtractionResult,
)
from llm_analysis.services.market_analysis.context.auction_context import (
    AuctionContextEntry,
    build_auction_context,
)
from llm_analysis.services.market_analysis.context.central_bank_context import (
    CentralBankContextEntry,
    ProbabilityMatrixShiftContextEntry,
    build_central_bank_context,
    build_probability_matrix_shift_context,
)
from llm_analysis.services.market_analysis.context.earnings_context import (
    EarningsContextEntry,
    build_earnings_context,
)
from llm_analysis.services.market_analysis.context.economic_context import (
    EconomicContextEntry,
    InflationContext,
    build_economic_context,
    build_inflation_context,
)
from llm_analysis.services.market_analysis.context.fx_context import (
    FxHeatmapContext,
    get_fx_heatmap_context,
)
from llm_analysis.services.market_analysis.context.market_context import (
    MarketContextEntry,
    build_market_context,
)
from llm_analysis.services.market_analysis.context.market_technical_context import (
    MarketTechnicalContextEntry,
    build_market_technical_context,
)
from llm_analysis.services.market_analysis.context.previous_recap_context import (
    PreviousRecapContextEntry,
    list_previous_recap_context,
)
from llm_analysis.services.market_analysis.context.sector_context import (
    InvestmentStrategyContextEntry,
    SectorContextEntry,
    build_investment_strategy_context,
    build_sector_context,
)
from llm_analysis.services.market_analysis.context.upcoming_calendar_context import (
    UpcomingCalendarContext,
    build_upcoming_calendar_context,
)
from llm_analysis.services.market_analysis.context.yield_curve_context import (
    YieldCurveContextEntry,
    build_yield_curve_context,
)
from llm_analysis.services.market_analysis.recap_audit import (
    RecapType,
    run_recap_agent_with_audits,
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


class DailyRecapLlmContext(TypedDict):
    """Database-backed context blocks assembled for daily recap generation."""

    market_context: list[MarketContextEntry]
    economic_context: list[EconomicContextEntry]
    inflation_context: list[InflationContext]
    central_bank_context: list[CentralBankContextEntry]
    fx_heatmap_context: FxHeatmapContext
    probability_matrix_shift_context: list[ProbabilityMatrixShiftContextEntry]
    auction_context: list[AuctionContextEntry]
    earnings_context: list[EarningsContextEntry]
    sector_context: list[SectorContextEntry]
    investment_strategy_context: list[InvestmentStrategyContextEntry]
    upcoming_calendar_context: UpcomingCalendarContext
    market_technical_context: list[MarketTechnicalContextEntry]
    yield_curve_context: list[YieldCurveContextEntry]
    previous_recap_context: list[PreviousRecapContextEntry]


def _log_daily_recap_llm_context(
    reporting_date: date,
    llm_context: DailyRecapLlmContext,
) -> None:
    """Log how many entries each daily-recap context block carried."""
    logger.info(
        "Daily recap context ready for %s "
        "(market_entries=%s, economic_entries=%s, inflation_context_entries=%s, "
        "central_bank_entries=%s, fx_heatmap_currencies=%s, "
        "probability_matrix_banks=%s, auction_entries=%s, earnings_entries=%s, "
        "sector_entries=%s, investment_strategy_entries=%s, upcoming_events=%s, "
        "market_technical_entries=%s, yield_curve_entries=%s, "
        "previous_recap_entries=%s)",
        reporting_date.isoformat(),
        len(llm_context["market_context"]),
        len(llm_context["economic_context"]),
        len(llm_context["inflation_context"]),
        len(llm_context["central_bank_context"]),
        len(llm_context["fx_heatmap_context"]["currency_analytics"]),
        len(llm_context["probability_matrix_shift_context"]),
        len(llm_context["auction_context"]),
        len(llm_context["earnings_context"]),
        len(llm_context["sector_context"]),
        len(llm_context["investment_strategy_context"]),
        len(llm_context["upcoming_calendar_context"]["events"]),
        len(llm_context["market_technical_context"]),
        len(llm_context["yield_curve_context"]),
        len(llm_context["previous_recap_context"]),
    )


def gather_daily_recap_llm_context(reporting_date: date) -> DailyRecapLlmContext:
    """Load market, economic, and central-bank context for recap generation."""
    llm_context: DailyRecapLlmContext = DailyRecapLlmContext(
        market_context=build_market_context(as_of=reporting_date),
        economic_context=build_economic_context(as_of=reporting_date),
        inflation_context=build_inflation_context(),
        central_bank_context=build_central_bank_context(as_of=reporting_date),
        fx_heatmap_context=get_fx_heatmap_context(as_of=reporting_date),
        probability_matrix_shift_context=build_probability_matrix_shift_context(
            as_of=reporting_date
        ),
        auction_context=build_auction_context(as_of=reporting_date),
        earnings_context=build_earnings_context(as_of=reporting_date),
        sector_context=build_sector_context(as_of=reporting_date),
        investment_strategy_context=build_investment_strategy_context(
            as_of=reporting_date
        ),
        upcoming_calendar_context=build_upcoming_calendar_context(as_of=reporting_date),
        market_technical_context=build_market_technical_context(as_of=reporting_date),
        yield_curve_context=build_yield_curve_context(as_of=reporting_date),
        previous_recap_context=list_previous_recap_context(before_date=reporting_date),
    )
    _log_daily_recap_llm_context(reporting_date=reporting_date, llm_context=llm_context)
    return llm_context


def generate_daily_recap_input_fingerprint(
    llm_context: DailyRecapLlmContext,
    article_urls: list[str],
    *,
    prompt_version: str,
    model_name: str,
) -> str:
    """Build a stable hash of the inputs that shape a daily recap."""
    fingerprint_payload: str = "\n".join(
        [
            json.dumps(
                obj=llm_context, ensure_ascii=False, sort_keys=True, default=str
            ),
            json.dumps(
                obj=sorted(article_urls),
                ensure_ascii=False,
                sort_keys=True,
            ),
            prompt_version,
            model_name,
        ]
    )
    return hashlib.sha256(fingerprint_payload.encode(encoding="utf-8")).hexdigest()


class RecapSourceUrl(TypedDict):
    """Article source kept on the Daily Market Recap for the UI."""

    url: str
    regions: list[LocationChoices]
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


def _format_daily_recap_market_prompt_sections(
    llm_context: DailyRecapLlmContext,
) -> str:
    """Format market, technical, economic, and central-bank prompt sections."""
    return (
        "Verified market prices from the database (authoritative). Each asset "
        "includes as-of DoD (change_dod*) plus the prior session's DoD "
        "(previous_change_dod* = move on previous_date vs "
        "previous_previous_date) for cross-market session timing / skill §3f — "
        "e.g. whether Japan on the reporting date is following the prior US "
        "session rather than contradicting day-T US/EU. Optional 'materiality' "
        "appears only when a move clears absolute or statistical thresholds "
        "(z_score and abs percentile on 15d / 60d / 252d) — use it to prioritize notable "
        "moves; do not dump every z-score in prose:\n"
        f"{json.dumps(obj=llm_context['market_context'], ensure_ascii=False)}\n\n"
        "Yield-curve context (authoritative — 2s10s, 2s5s10s butterfly, and "
        "shape_label when material; report_2s10s / report_butterfly flag "
        "call-outs; use when rates help explain the session):\n"
        f"{json.dumps(obj=llm_context['yield_curve_context'], ensure_ascii=False)}\n\n"
        "Prior daily analyses (narrative memory only — historical "
        "interpretations, not verified facts; use for continuation / "
        "reversal / theme shift; contradict when new evidence conflicts):\n"
        f"{json.dumps(obj=llm_context['previous_recap_context'], ensure_ascii=False)}\n\n"
        "Equity-index directional streaks (authoritative — consecutive same-sign "
        "DoD sessions ending on the reporting date; length >= 3 only. A multi-day "
        "bullish or bearish run can make position adjustment / partial "
        "retracement a plausible contributor if the session reverses; use "
        "probabilistically per skill §3c, never as an inevitable forecast):\n"
        f"{json.dumps(obj=llm_context['market_technical_context'], ensure_ascii=False)}\n\n"
        "Economic indicators from the database (authoritative). Each indicator "
        "includes values_by_mode for Raw, MoM, QoQ, QoQy, "
        "and YoY. The indicator's main mode is "
        "default_mode (from the seeded indicator "
        "default_mode); the matching values_by_mode entry has is_default=true. "
        "Use that main mode when stating the DB value unless the article "
        "clearly uses another convention — then match that mode before "
        "comparing:\n"
        f"{json.dumps(obj=llm_context['economic_context'], ensure_ascii=False)}\n\n"
        "Inflation context (authoritative — latest headline/core consumer "
        "inflation for US / EU / FR / JP in each series' default_mode, usually "
        "YoY; background for release narrative / observed prints; if the same "
        "print also appears in economic_context above, prefer that release-day "
        "block for article matching):\n"
        f"{json.dumps(obj=llm_context['inflation_context'], ensure_ascii=False)}\n\n"
        "Central bank context from the database / Central Banks page "
        "(authoritative — figures: effective rates, CB macro values, next "
        "meeting; on a decision day, is_decision_day=true and decision_rates "
        "holds that day's key rates with previous/change — use those "
        "to state the decision and compare vs prior pricing; otherwise use "
        "figures only when they materially help the policy outlook):\n"
        f"{json.dumps(obj=llm_context['central_bank_context'], ensure_ascii=False)}"
    )


def _format_daily_recap_session_prompt_sections(
    llm_context: DailyRecapLlmContext,
) -> str:
    """Format FX, probability, auction, earnings, and sector prompt sections."""
    return (
        "FX heatmap: pairwise ordinary DoD % matrix for display direction; "
        "currency_analytics adds log-return signed_strength, rms_log, "
        "dispersion, and directional_coherence (null when the bilateral "
        "basket is incomplete — missing prices are not zero). "
        "Use when FX helps explain the session:\n"
        f"{json.dumps(obj=llm_context['fx_heatmap_context'], ensure_ascii=False)}\n\n"
        "Central-bank probability matrices and DoD probability shifts "
        "(what the market is pricing — use only when policy-path repricing "
        "helps explain the session):\n"
        f"{json.dumps(obj=llm_context['probability_matrix_shift_context'], ensure_ascii=False)}\n\n"
        "Bond auction results on the reporting date (authoritative — bid-to-cover "
        "and spread vs the prior 10 completed auctions for the same tenor; "
        "strong demand can support lower yields at that point, weak demand the "
        "opposite; on auction day the tenor may soften from increased supply "
        "even before the result — use only when auctions help explain the "
        "curve):\n"
        f"{json.dumps(obj=llm_context['auction_context'], ensure_ascii=False)}\n\n"
        "Earnings announcements on the reporting date (authoritative — EPS "
        "actual vs expected, surprise_assessment, index weight_pct, and "
        "equity_day_return_pct when known; heavier weight means larger "
        "potential index impact; use only when earnings help explain equity "
        "moves):\n"
        f"{json.dumps(obj=llm_context['earnings_context'], ensure_ascii=False)}\n\n"
        "Sector analysis on the reporting date (authoritative — sector, "
        "weight, daily_return, contribution, top_equities, and materiality when "
        "statistically/absolutely notable; use to cross-check article sector "
        "claims):\n"
        f"{json.dumps(obj=llm_context['sector_context'], ensure_ascii=False)}\n\n"
        "Investment-strategy day moves on the reporting date (authoritative — "
        "Cyclical / Sensitive / Defensive / Other series with weight, "
        "daily_return, contribution, newest-first daily_returns, and materiality "
        "when notable; use for §3g strategy reads separately from sector "
        "names):\n"
        f"{json.dumps(obj=llm_context['investment_strategy_context'], ensure_ascii=False)}"
    )


def _format_daily_recap_closing_prompt_sections(
    *,
    upcoming_calendar_context: UpcomingCalendarContext,
    analyses: list[AnalyzedArticle],
    pipeline_issues: _PipelineIssues,
) -> str:
    """Format upcoming calendar, analyses, pipeline issues, and output instructions."""
    return (
        "Upcoming calendar for the next 7 days after the reporting date "
        "(authoritative — economic releases, CB decisions, earnings, auctions, "
        "and holidays; markets often anticipate. positioning_notes and "
        "holiday_closure_stretches flag weekend / long-holiday de-risking "
        "windows such as Thanksgiving, Christmas, Golden Week, or summer "
        "breaks — use probabilistically per skill §3c when timing fits; do "
        "not invent catalysts not listed):\n"
        f"{json.dumps(obj=upcoming_calendar_context, ensure_ascii=False)}\n\n"
        "In-memory analyzed news for this run:\n"
        # Cap prompt size; the first 40 analyses are the newest ones in this run.
        f"{json.dumps(obj=analyses[:40], ensure_ascii=False)}\n\n"
        "Pipeline issues (authoritative — must be reported if has_issues is true):\n"
        f"{json.dumps(obj=pipeline_issues, ensure_ascii=False)}\n\n"
        "Produce the structured daily recap per the market-analysis skill: "
        "title (Day Month Year: one-liner), main_summary (concise prose), "
        "us_summary, eur_summary, jp_summary, additional_summary. "
        "For us_summary, eur_summary, jp_summary, and additional_summary "
        "both parts are mandatory: (1) one-sentence opener, then "
        "(2) detailed thematic markdown bullets '- Subtitle: content'. "
        "Do not leave a zone as opener-only, bullets-only, prose-only, or empty. "
        "Do not withhold the recap because of gaps. Put pipeline gaps and "
        "unresolved DB-vs-article discrepancies under Uncertainties in the "
        "relevant zone (or additional_summary); omit Uncertainties when a "
        "zone has none material."
    )


def _build_daily_recap_generation_prompt(
    reporting_date: date,
    analyses: list[AnalyzedArticle],
    pipeline_issues: _PipelineIssues,
    llm_context: DailyRecapLlmContext,
) -> str:
    """Assemble the daily recap LLM prompt from authoritative DB context."""
    return (
        f"Reporting date (T-1 session): {reporting_date.isoformat()}\n\n"
        f"{format_market_analysis_skills_as_prompt_block()}\n\n"
        f"{_format_daily_recap_market_prompt_sections(llm_context=llm_context)}\n\n"
        f"{_format_daily_recap_session_prompt_sections(llm_context=llm_context)}\n\n"
        f"{
            _format_daily_recap_closing_prompt_sections(
                upcoming_calendar_context=llm_context['upcoming_calendar_context'],
                analyses=analyses,
                pipeline_issues=pipeline_issues,
            )
        }"
    )


def _upsert_daily_recap_from_llm_output(
    reporting_date: date,
    output: DailyRecapOutput,
    model_name: str,
    source_urls: list[RecapSourceUrl],
    input_fingerprint: str,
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
            "input_fingerprint": input_fingerprint,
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


class _DailyRecapGenerationInputs(NamedTuple):
    """Prompt, model, sources, and fingerprint ready for the daily-recap LLM call."""

    prompt: str
    model_name: str
    source_urls: list[RecapSourceUrl]
    input_fingerprint: str


def _build_daily_recap_generation_inputs(
    *,
    reporting_date: date,
    analyses: list[AnalyzedArticle],
    extraction_sources: list[ArticleExtractionResult] | None,
    analysis_failures: list[ArticleAnalysisFailure] | None,
    llm_context: DailyRecapLlmContext | None,
    input_fingerprint: str | None,
) -> _DailyRecapGenerationInputs:
    """Build the daily-recap prompt and fingerprint inputs before the LLM runs."""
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
    gathered_llm_context: DailyRecapLlmContext = (
        llm_context
        if llm_context is not None
        else gather_daily_recap_llm_context(reporting_date=reporting_date)
    )
    source_urls: list[RecapSourceUrl] = _list_recap_source_urls(analyses=analyses)
    fingerprint: str = (
        input_fingerprint
        if input_fingerprint is not None
        else generate_daily_recap_input_fingerprint(
            llm_context=gathered_llm_context,
            article_urls=[source_url["url"] for source_url in source_urls],
            prompt_version=PROMPT_VERSION,
            model_name=model_name,
        )
    )
    prompt: str = _build_daily_recap_generation_prompt(
        reporting_date=reporting_date,
        analyses=analyses,
        pipeline_issues=pipeline_issues,
        llm_context=gathered_llm_context,
    )
    return _DailyRecapGenerationInputs(
        prompt=prompt,
        model_name=model_name,
        source_urls=source_urls,
        input_fingerprint=fingerprint,
    )


def generate_daily_recap(
    reporting_date: date,
    analyses: list[AnalyzedArticle] | None = None,
    extraction_sources: list[ArticleExtractionResult] | None = None,
    analysis_failures: list[ArticleAnalysisFailure] | None = None,
    llm_context: DailyRecapLlmContext | None = None,
    input_fingerprint: str | None = None,
) -> DailyRecapModel:
    """Generate and upsert a DailyRecap from analyses plus market/econ data."""
    if not is_llm_configured():
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    generation_inputs: _DailyRecapGenerationInputs = (
        _build_daily_recap_generation_inputs(
            reporting_date=reporting_date,
            analyses=analyses or [],
            extraction_sources=extraction_sources,
            analysis_failures=analysis_failures,
            llm_context=llm_context,
            input_fingerprint=input_fingerprint,
        )
    )
    logger.info(
        "LLM daily recap generation starting for %s (model=%s)",
        reporting_date.isoformat(),
        generation_inputs.model_name,
    )
    agent: Agent[None, DailyRecapOutput] = Agent(
        model=settings.LLM_MODEL_NAME,
        output_type=DailyRecapOutput,
        instructions=load_instruction(name="recap_system.md"),
    )
    output: DailyRecapOutput = run_recap_agent_with_audits(
        base_prompt=generation_inputs.prompt,
        agent=agent,
        recap_type=RecapType.DAILY,
    )
    return _upsert_daily_recap_from_llm_output(
        reporting_date=reporting_date,
        output=output,
        model_name=generation_inputs.model_name,
        source_urls=generation_inputs.source_urls,
        input_fingerprint=generation_inputs.input_fingerprint,
    )
