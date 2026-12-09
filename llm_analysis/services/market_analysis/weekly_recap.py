"""LLM market recap — weekly Mon–Fri generation and lookups."""

import json
import logging
from datetime import date
from typing import NotRequired, Required, TypedDict

from django.conf import settings
from django.db.models import QuerySet
from pydantic_ai import Agent

from core.models import OperationOutcomeChoices
from core.services.calendar import format_iso_week_label, list_iso_week_session_dates
from llm_analysis.llm.config import (
    PROMPT_VERSION,
    format_market_analysis_skills_as_prompt_block,
    is_llm_configured,
    load_instruction,
)
from llm_analysis.llm.schemas import WeeklyRecapOutput
from llm_analysis.models import DailyRecapModel, WeeklyRecapModel
from llm_analysis.services.cache import (
    CachedAnalysesListResult,
    list_cached_analyses,
)
from llm_analysis.services.market_analysis.article_analysis import AnalyzedArticle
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
from llm_analysis.services.market_analysis.context.sector_context import (
    InvestmentStrategyContextEntry,
    SectorContextEntry,
    build_investment_strategy_context,
    build_sector_context,
)
from llm_analysis.services.market_analysis.context.yield_curve_context import (
    YieldCurveContextEntry,
    build_yield_curve_context,
)
from llm_analysis.services.market_analysis.daily_recap import RecapSourceUrl
from llm_analysis.services.market_analysis.recap_audit import (
    RecapType,
    run_recap_agent_with_audits,
)
from market_overview.services.holidays import are_us_fr_jp_all_on_holiday

logger: logging.Logger = logging.getLogger(name=__name__)


class WeeklyRecapIncompleteError(ValueError):
    """Raised when required daily session recaps are missing for a week."""

    def __init__(self, *, week_friday: date, missing_session_dates: list[date]) -> None:
        self.week_friday: date = week_friday
        self.missing_session_dates: list[date] = missing_session_dates
        missing_iso: str = ", ".join(
            session_date.isoformat() for session_date in missing_session_dates
        )
        super().__init__(
            f"Weekly recap for week ending {week_friday.isoformat()} is missing "
            f"daily recaps for: {missing_iso}."
        )


class WeeklyRecapReadiness(TypedDict):
    """Whether a week can generate a weekly recap, and which days are missing."""

    week_friday: str
    week_label: str
    session_dates: list[str]
    full_holiday_dates: list[str]
    missing_session_dates: list[str]
    is_complete: bool


class _WeeklySessionDayContext(TypedDict):
    """DB-backed context for one Mon–Fri session inside the weekly prompt."""

    date: str
    market_context: list[MarketContextEntry]
    economic_context: list[EconomicContextEntry]
    auction_context: list[AuctionContextEntry]
    earnings_context: list[EarningsContextEntry]
    sector_context: list[SectorContextEntry]
    investment_strategy_context: list[InvestmentStrategyContextEntry]
    yield_curve_context: list[YieldCurveContextEntry]


class _WeeklyRecapLlmContext(TypedDict):
    """Database-backed context assembled for weekly recap generation."""

    week_friday: str
    week_label: str
    session_dates: list[str]
    full_holiday_dates: list[str]
    session_day_contexts: list[_WeeklySessionDayContext]
    friday_central_bank_context: list[CentralBankContextEntry]
    friday_fx_heatmap_context: FxHeatmapContext
    friday_probability_matrix_shift_context: list[ProbabilityMatrixShiftContextEntry]
    friday_market_technical_context: list[MarketTechnicalContextEntry]
    inflation_context: list[InflationContext]


def get_weekly_recap(week_friday: date) -> WeeklyRecapModel | None:
    """Return the weekly recap for 'week_friday', if one exists."""
    weekly_recaps: QuerySet[WeeklyRecapModel] = WeeklyRecapModel.objects.filter(
        week_friday=week_friday
    )
    return weekly_recaps.first()


def get_weekly_recap_readiness(week_friday: date) -> WeeklyRecapReadiness:
    """Return which Mon–Fri sessions still need a daily recap for this week."""
    session_dates: list[date] = list_iso_week_session_dates(week_friday=week_friday)
    full_holiday_dates: list[date] = [
        session_date
        for session_date in session_dates
        if are_us_fr_jp_all_on_holiday(target_date=session_date)
    ]
    existing_recap_dates: set[date] = set(
        DailyRecapModel.objects.filter(reporting_date__in=session_dates).values_list(
            "reporting_date", flat=True
        )
    )
    missing_session_dates: list[date] = [
        session_date
        for session_date in session_dates
        if session_date not in existing_recap_dates
        and session_date not in full_holiday_dates
    ]
    return WeeklyRecapReadiness(
        week_friday=week_friday.isoformat(),
        week_label=format_iso_week_label(week_friday=week_friday),
        session_dates=[session_date.isoformat() for session_date in session_dates],
        full_holiday_dates=[
            holiday_date.isoformat() for holiday_date in full_holiday_dates
        ],
        missing_session_dates=[
            missing_date.isoformat() for missing_date in missing_session_dates
        ],
        is_complete=len(missing_session_dates) == 0,
    )


def _list_cached_analyses_for_week(
    session_dates: list[date],
) -> list[AnalyzedArticle]:
    """Load cached article analyses for every session day in the week."""
    analyses: list[AnalyzedArticle] = []
    for session_date in session_dates:
        cached_list: CachedAnalysesListResult = list_cached_analyses(
            reporting_date=session_date
        )
        for item in cached_list["items"]:
            analyses.append(item["analysis"])
    return analyses


def _list_weekly_recap_source_urls(
    analyses: list[AnalyzedArticle],
) -> list[RecapSourceUrl]:
    """Collect unique source URLs from week article analyses."""
    # Usage of dict: source_url -> RecapSourceUrl so week-day cache hits de-dupe.
    source_url_by_url: dict[str, RecapSourceUrl] = {}
    for analyse in analyses:
        source_url: str | None = analyse.get("source_url")
        if not source_url:
            continue
        source_url_by_url[source_url] = RecapSourceUrl(
            url=source_url,
            regions=list(analyse["regions"]),
            label=analyse["source_name"],
        )
    return list(source_url_by_url.values())


def _gather_weekly_session_day_context(
    session_date: date,
) -> _WeeklySessionDayContext:
    """Load per-session market / econ / auction / earnings / sector context."""
    return _WeeklySessionDayContext(
        date=session_date.isoformat(),
        market_context=build_market_context(as_of=session_date),
        economic_context=build_economic_context(as_of=session_date),
        auction_context=build_auction_context(as_of=session_date),
        earnings_context=build_earnings_context(as_of=session_date),
        sector_context=build_sector_context(as_of=session_date),
        investment_strategy_context=build_investment_strategy_context(
            as_of=session_date
        ),
        yield_curve_context=build_yield_curve_context(as_of=session_date),
    )


def _gather_weekly_recap_llm_context(
    week_friday: date,
    *,
    session_dates: list[date],
    full_holiday_dates: list[date],
) -> _WeeklyRecapLlmContext:
    """Assemble week-scoped DB context for weekly recap generation."""
    session_day_contexts: list[_WeeklySessionDayContext] = [
        _gather_weekly_session_day_context(session_date=session_date)
        for session_date in session_dates
        if session_date not in full_holiday_dates
    ]
    return _WeeklyRecapLlmContext(
        week_friday=week_friday.isoformat(),
        week_label=format_iso_week_label(week_friday=week_friday),
        session_dates=[session_date.isoformat() for session_date in session_dates],
        full_holiday_dates=[
            holiday_date.isoformat() for holiday_date in full_holiday_dates
        ],
        session_day_contexts=session_day_contexts,
        friday_central_bank_context=build_central_bank_context(as_of=week_friday),
        friday_fx_heatmap_context=get_fx_heatmap_context(as_of=week_friday),
        friday_probability_matrix_shift_context=build_probability_matrix_shift_context(
            as_of=week_friday
        ),
        friday_market_technical_context=build_market_technical_context(
            as_of=week_friday
        ),
        inflation_context=build_inflation_context(),
    )


class _WeeklyFridayPolicyPromptBundle(TypedDict):
    """Friday-only CB / FX / probability / technical payload embedded in the prompt."""

    central_bank_context: list[CentralBankContextEntry]
    fx_heatmap_context: FxHeatmapContext
    probability_matrix_shift_context: list[ProbabilityMatrixShiftContextEntry]
    market_technical_context: list[MarketTechnicalContextEntry]


def _format_weekly_recap_prompt(
    *,
    llm_context: _WeeklyRecapLlmContext,
    analyses: list[AnalyzedArticle],
) -> str:
    """Assemble the weekly recap LLM prompt from week-scoped DB context."""
    friday_policy_context: _WeeklyFridayPolicyPromptBundle = (
        _WeeklyFridayPolicyPromptBundle(
            central_bank_context=llm_context["friday_central_bank_context"],
            fx_heatmap_context=llm_context["friday_fx_heatmap_context"],
            probability_matrix_shift_context=llm_context[
                "friday_probability_matrix_shift_context"
            ],
            market_technical_context=llm_context["friday_market_technical_context"],
        )
    )
    return (
        f"Week ending (Friday): {llm_context['week_friday']}\n"
        f"Week label: {llm_context['week_label']}\n"
        f"Session dates: {json.dumps(obj=llm_context['session_dates'])}\n"
        "Full US+FR+JP holiday dates (no daily recap required):\n"
        f"{json.dumps(obj=llm_context['full_holiday_dates'])}\n\n"
        f"{format_market_analysis_skills_as_prompt_block()}\n\n"
        "Per-session DB context across the week (authoritative; write a weekly "
        "narrative, not a day-by-day paste):\n"
        f"{json.dumps(obj=llm_context['session_day_contexts'], ensure_ascii=False)}\n\n"
        "Friday central-bank / FX / probability / market technical context "
        "(authoritative — use when it helps explain the week):\n"
        f"{json.dumps(obj=friday_policy_context, ensure_ascii=False)}\n\n"
        "Inflation context (authoritative — latest headline/core consumer "
        "inflation for US / EU / FR / JP; observed-print background for "
        "release narrative):\n"
        f"{json.dumps(obj=llm_context['inflation_context'], ensure_ascii=False)}\n\n"
        "In-memory / cached analyzed news across the week:\n"
        # Cap prompt size; keep the newest analyses first when the cache is large.
        f"{json.dumps(obj=analyses[:80], ensure_ascii=False)}\n\n"
        "Produce the structured weekly recap. Title must be two lines: "
        f"first line exactly the week label '{llm_context['week_label']}', "
        "then a newline, then the one-liner headline (no 'Week ending' prefix). "
        "Also fill main_summary (concise prose), us_summary, eur_summary, "
        "jp_summary, and additional_summary. "
        "For us_summary, eur_summary, jp_summary, and additional_summary "
        "both parts are mandatory: (1) one-sentence opener, then "
        "(2) detailed thematic markdown bullets '- Subtitle: content'. "
        "Do not leave a zone as opener-only, bullets-only, prose-only, or empty. "
        "Do not include Uncertainties bullets."
    )


def _upsert_weekly_recap_from_llm_output(
    week_friday: date,
    output: WeeklyRecapOutput,
    model_name: str,
    source_urls: list[RecapSourceUrl],
) -> WeeklyRecapModel:
    """Upsert the WeeklyRecap from structured LLM output."""
    # CharField max_length=300; truncate so a long model title cannot break the save.
    truncated_title: str = output.title[:300]
    recap, created = WeeklyRecapModel.objects.update_or_create(
        week_friday=week_friday,
        defaults={
            "title": truncated_title,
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
        "WeeklyRecap %s for week ending %s (id=%s, title=%r)",
        "created" if created else "updated",
        week_friday.isoformat(),
        recap.pk,
        recap.title,
    )
    return recap


def generate_weekly_recap(week_friday: date) -> WeeklyRecapModel:
    """Generate and upsert a WeeklyRecap when all required daily sessions exist."""
    if not is_llm_configured():
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    readiness: WeeklyRecapReadiness = get_weekly_recap_readiness(
        week_friday=week_friday
    )
    if not readiness["is_complete"]:
        raise WeeklyRecapIncompleteError(
            week_friday=week_friday,
            missing_session_dates=[
                date.fromisoformat(missing_date)
                for missing_date in readiness["missing_session_dates"]
            ],
        )

    session_dates: list[date] = list_iso_week_session_dates(week_friday=week_friday)
    full_holiday_dates: list[date] = [
        date.fromisoformat(holiday_date)
        for holiday_date in readiness["full_holiday_dates"]
    ]
    analyses: list[AnalyzedArticle] = _list_cached_analyses_for_week(
        session_dates=session_dates
    )
    llm_context: _WeeklyRecapLlmContext = _gather_weekly_recap_llm_context(
        week_friday=week_friday,
        session_dates=session_dates,
        full_holiday_dates=full_holiday_dates,
    )
    prompt: str = _format_weekly_recap_prompt(
        llm_context=llm_context, analyses=analyses
    )
    model_name: str = settings.LLM_MODEL_NAME
    logger.info(
        "LLM weekly recap generation starting for week ending %s (model=%s)",
        week_friday.isoformat(),
        model_name,
    )
    agent: Agent[None, WeeklyRecapOutput] = Agent(
        model=settings.LLM_MODEL_NAME,
        output_type=WeeklyRecapOutput,
        instructions=load_instruction(name="weekly_recap_system.md"),
    )
    output: WeeklyRecapOutput = run_recap_agent_with_audits(
        base_prompt=prompt,
        agent=agent,
        recap_type=RecapType.WEEKLY,
    )
    return _upsert_weekly_recap_from_llm_output(
        week_friday=week_friday,
        output=output,
        model_name=model_name,
        source_urls=_list_weekly_recap_source_urls(analyses=analyses),
    )


class WeeklyRecapAttemptResult(TypedDict):
    """Outcome of a best-effort weekly generate for one reporting date."""

    status: Required[str]
    message: Required[str]
    reporting_date: Required[str]
    week_friday: Required[str]
    weekly_recap_id: NotRequired[int]
    weekly_recap_title: NotRequired[str]
    missing_session_dates: NotRequired[list[str]]


def try_generate_weekly_recap_for_reporting_date(
    *, reporting_date: date
) -> WeeklyRecapAttemptResult:
    """Write the weekly recap when 'reporting_date' is Friday and all required daily recaps are present.

    Skips on non-Friday sessions and when required daily recaps are still missing.
    """
    reporting_date_iso: str = reporting_date.isoformat()
    if reporting_date.weekday() != 4:
        return WeeklyRecapAttemptResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message="Not a Friday session, so no weekly recap was written.",
            reporting_date=reporting_date_iso,
            week_friday="",
        )
    try:
        weekly_recap: WeeklyRecapModel = generate_weekly_recap(
            week_friday=reporting_date
        )
    except WeeklyRecapIncompleteError as exc:
        logger.warning("%s", exc)
        return WeeklyRecapAttemptResult(
            status=OperationOutcomeChoices.SKIPPED.value,
            message=str(exc),
            reporting_date=reporting_date_iso,
            week_friday=reporting_date_iso,
            missing_session_dates=[
                missing_date.isoformat() for missing_date in exc.missing_session_dates
            ],
        )
    except Exception as exc:
        logger.exception(
            "Weekly recap generation failed for %s: %s",
            reporting_date_iso,
            exc,
        )
        return WeeklyRecapAttemptResult(
            status=OperationOutcomeChoices.ERROR.value,
            message=str(exc),
            reporting_date=reporting_date_iso,
            week_friday=reporting_date_iso,
        )
    return WeeklyRecapAttemptResult(
        status=OperationOutcomeChoices.SUCCESS.value,
        message=f"Weekly recap written for week ending {reporting_date_iso}.",
        reporting_date=reporting_date_iso,
        week_friday=reporting_date_iso,
        weekly_recap_id=weekly_recap.pk,
        weekly_recap_title=weekly_recap.title,
    )
