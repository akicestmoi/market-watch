"""Write and read quarterly and annual economic recaps."""

import hashlib
import json
import logging
from datetime import datetime
from typing import NamedTuple, TypedDict

from django.conf import settings
from django.db.models import Q
from pydantic import TypeAdapter, ValidationError
from pydantic_ai import Agent

from llm_analysis.llm.config import (
    ECONOMIC_RECAP_PROMPT_VERSION,
    format_economic_analysis_skill_as_prompt_block,
    load_instruction,
)
from llm_analysis.llm.schemas import (
    EconomicRecapClosingOutput,
    EconomicRecapOverviewOutput,
    EconomicRecapOverviewThemeOutput,
    EconomicRecapPillarOutput,
    EconomicRecapThemeOutput,
)
from llm_analysis.models import (
    EconomicRecapHorizonChoices,
    EconomicRecapModel,
    EconomicRecapPillarChoices,
    EconomicRecapPillarModel,
)
from llm_analysis.services.economic_analysis.consistency_gate import (
    ProseNumberGap,
    list_unbacked_prose_gaps,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.economic_recap_context import (
    EconomicRecapContext,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.indicator_series_context import (
    SeriesContext,
)
from llm_analysis.services.economic_analysis.context.previous_recap_context import (
    PreviousEconomicRecapContext,
    list_previous_economic_recap_context,
)

logger: logging.Logger = logging.getLogger(name=__name__)

_PILLAR_CATEGORY: dict[str, str] = {
    "macro": "MACROECONOMICS",
    "households": "HOUSEHOLD",
    "businesses": "BUSINESS",
    "government": "GOVERNMENT",
}
# Labels questions need even when the country's indicators files them under another category.
_SHARED_SERIES_LABELS: frozenset[str] = frozenset(
    {
        "Real GDP",
        "Nominal GDP",
        "Employment Level",
        "Unemployment Rate",
        "Capacity Utilisation",
        "Industrial Production",
        "Household Consumption",
        "Nominal Household Consumption",
        "Real Disposable Household Income",
        "Nominal Disposable Household Income",
        "Consumer Price Index",
        "Core CPI (excl. Food & Energy)",
        "Business Investment",
        "Corporate Gross Fixed Capital Formation",
        "New Business Orders",
        "Government Expenditure",
        "Government Revenue",
        "Government Debt",
        "Exports",
        "Imports",
        "Net Exports",
        "Output Gap",
    }
)


class EconomicRecapNumberError(Exception):
    """Prose still quotes a figure the recap context does not contain."""


class EconomicRecapTheme(TypedDict):
    """One theme bullet stored under a short summary."""

    subtitle: str
    content: str


class EconomicRecapPillarReport(TypedDict):
    """Overview, pillar, or risks: one-liner, short summary, then theme bullets."""

    subtitle: str
    summary: str
    themes: list[EconomicRecapTheme]


class EconomicRecapAnalysis(TypedDict):
    """The written report stored on 'EconomicRecapModel.analysis'."""

    overview: EconomicRecapPillarReport
    macro: EconomicRecapPillarReport
    households: EconomicRecapPillarReport
    businesses: EconomicRecapPillarReport
    government: EconomicRecapPillarReport
    risks: EconomicRecapPillarReport


class _MainEconomicRecapPillars(TypedDict):
    """The four main pillars the closing step writes from."""

    macro: EconomicRecapPillarReport
    households: EconomicRecapPillarReport
    businesses: EconomicRecapPillarReport
    government: EconomicRecapPillarReport


class _WrittenAnalysis(NamedTuple):
    """A finished report and the headline that goes with it."""

    analysis: EconomicRecapAnalysis
    title: str


class _StoredClosing(TypedDict):
    """Overview and risks kept after that step passes."""

    title: str
    overview: EconomicRecapPillarReport
    risks: EconomicRecapPillarReport


_PILLAR_REPORT_ADAPTER: TypeAdapter[EconomicRecapPillarReport] = TypeAdapter[
    EconomicRecapPillarReport
](type=EconomicRecapPillarReport)
_STORED_CLOSING_ADAPTER: TypeAdapter[_StoredClosing] = TypeAdapter[_StoredClosing](
    type=_StoredClosing
)


def get_economic_recap(
    *,
    location: str,
    horizon: str,
    year: int | None = None,
    quarter: int | None = None,
) -> EconomicRecapModel | None:
    """Return one saved recap, or the newest one when year is omitted."""
    queryset = EconomicRecapModel.objects.filter(location=location, horizon=horizon)
    if year is None:
        return queryset.first()
    if horizon == EconomicRecapHorizonChoices.ANNUAL.value:
        return queryset.filter(year=year, quarter__isnull=True).first()
    return queryset.filter(year=year, quarter=quarter).first()


def delete_economic_recap_pillar_drafts_older_than(*, cutoff: datetime) -> int:
    """Delete passed drafts whose 'date_added' is before 'cutoff'."""
    deleted_count, _ = EconomicRecapPillarModel.objects.filter(
        date_added__lt=cutoff
    ).delete()
    return deleted_count


def _write_analysis(
    *, recap_context: EconomicRecapContext, horizon: str
) -> _WrittenAnalysis:
    """Call the model pillar by pillar, then write the overview and the risks."""
    macro: EconomicRecapPillarReport = _write_pillar(
        pillar="macro", recap_context=recap_context, horizon=horizon
    )
    households: EconomicRecapPillarReport = _write_pillar(
        pillar="households", recap_context=recap_context, horizon=horizon
    )
    businesses: EconomicRecapPillarReport = _write_pillar(
        pillar="businesses", recap_context=recap_context, horizon=horizon
    )
    government: EconomicRecapPillarReport = _write_pillar(
        pillar="government", recap_context=recap_context, horizon=horizon
    )
    main_pillars: _MainEconomicRecapPillars = _MainEconomicRecapPillars(
        macro=macro,
        households=households,
        businesses=businesses,
        government=government,
    )
    closing: EconomicRecapClosingOutput = _write_closing(
        recap_context=recap_context,
        horizon=horizon,
        main_pillars=main_pillars,
    )
    analysis: EconomicRecapAnalysis = EconomicRecapAnalysis(
        overview=_get_block_report(output=closing.overview),
        macro=macro,
        households=households,
        businesses=businesses,
        government=government,
        risks=_get_block_report(output=closing.risks),
    )
    return _WrittenAnalysis(analysis=analysis, title=closing.title)


def _format_continuity(*, recap_context: EconomicRecapContext) -> str:
    """Format earlier recaps as narrative memory. Their figures are not context figures."""
    context: list[PreviousEconomicRecapContext] = list_previous_economic_recap_context(
        location=recap_context["location"],
        horizon=recap_context["horizon"],
        year=recap_context["year"],
        quarter=recap_context["quarter"],
    )
    if not context:
        return "No earlier economic recap is stored for this country."
    return json.dumps(obj=context, sort_keys=True, default=str)


def _get_writer_input_fingerprint(*, recap_context: EconomicRecapContext) -> str:
    """Hash the evidence pack and prior-recap memory the writer sees."""
    return hashlib.sha256(
        json.dumps(
            obj={
                "cutoff": recap_context["cutoff"],
                "vintage_note": recap_context["vintage_note"],
                "series": recap_context["series"],
                "cross_series": recap_context["cross_series"],
                "policy_rates": recap_context["policy_rates"],
                "market_yields": recap_context["market_yields"],
                "continuity": _format_continuity(recap_context=recap_context),
            },
            sort_keys=True,
            default=str,
        ).encode(encoding="utf-8")
    ).hexdigest()


def _get_step_content_hash(*, pillar: str, recap_context: EconomicRecapContext) -> str:
    """Hash the period, writer inputs, prompt version, and model for one step."""
    quarter_label: str = (
        "year" if recap_context["quarter"] is None else str(recap_context["quarter"])
    )
    fingerprint: str = "|".join(
        [
            recap_context["location"],
            recap_context["horizon"],
            str(recap_context["year"]),
            quarter_label,
            pillar,
            _get_writer_input_fingerprint(recap_context=recap_context),
            ECONOMIC_RECAP_PROMPT_VERSION,
            settings.LLM_MODEL_NAME,
        ]
    )
    return hashlib.sha256(fingerprint.encode(encoding="utf-8")).hexdigest()


def _get_closing_content_hash(
    *,
    recap_context: EconomicRecapContext,
    main_pillars: _MainEconomicRecapPillars,
) -> str:
    """Hash the closing inputs, including the four pillar reports it summarizes."""
    main_pillars_fingerprint: str = hashlib.sha256(
        data=json.dumps(obj=main_pillars, sort_keys=True, default=str).encode(
            encoding="utf-8"
        )
    ).hexdigest()
    return hashlib.sha256(
        data="|".join(
            [
                _get_step_content_hash(
                    pillar=EconomicRecapPillarChoices.CLOSING,
                    recap_context=recap_context,
                ),
                main_pillars_fingerprint,
            ]
        ).encode(encoding="utf-8")
    ).hexdigest()


def _get_saved_pillar_report(
    *, pillar: str, content_hash: str, recap_context: EconomicRecapContext
) -> EconomicRecapPillarReport | None:
    """Return a passed pillar draft when its hash still matches."""
    stored: EconomicRecapPillarModel | None = EconomicRecapPillarModel.objects.filter(
        location=recap_context["location"],
        horizon=recap_context["horizon"],
        year=recap_context["year"],
        quarter=recap_context["quarter"],
        pillar=pillar,
        content_hash=content_hash,
    ).first()
    if stored is None:
        return None
    try:
        # validate_python's first argument is positional-only.
        return _PILLAR_REPORT_ADAPTER.validate_python(stored.content)
    except ValidationError:
        logger.info("Discarding invalid %s economic-recap draft.", pillar)
        return None


def _get_saved_closing(
    *, content_hash: str, recap_context: EconomicRecapContext
) -> EconomicRecapClosingOutput | None:
    """Return a passed closing draft when its hash still matches."""
    stored: EconomicRecapPillarModel | None = EconomicRecapPillarModel.objects.filter(
        location=recap_context["location"],
        horizon=recap_context["horizon"],
        year=recap_context["year"],
        quarter=recap_context["quarter"],
        pillar=EconomicRecapPillarChoices.CLOSING,
        content_hash=content_hash,
    ).first()
    if stored is None:
        return None
    try:
        # validate_python's first argument is positional-only.
        saved: _StoredClosing = _STORED_CLOSING_ADAPTER.validate_python(stored.content)
    except ValidationError:
        logger.info("Discarding invalid closing economic-recap draft.")
        return None
    overview_report: EconomicRecapPillarReport = saved["overview"]
    risks_report: EconomicRecapPillarReport = saved["risks"]
    return EconomicRecapClosingOutput(
        title=saved["title"],
        overview=EconomicRecapOverviewOutput(
            subtitle=overview_report["subtitle"],
            summary=overview_report["summary"],
            themes=[
                EconomicRecapOverviewThemeOutput(
                    subtitle=theme["subtitle"],
                    content=theme["content"],
                )
                for theme in overview_report["themes"]
            ],
        ),
        risks=_get_pillar_output(report=risks_report),
    )


def _save_economic_recap_pillar(
    *,
    pillar: str,
    content_hash: str,
    content: EconomicRecapPillarReport | _StoredClosing,
    recap_context: EconomicRecapContext,
) -> None:
    """Keep one passed draft for this country, period, and step."""
    EconomicRecapPillarModel.objects.update_or_create(
        location=recap_context["location"],
        horizon=recap_context["horizon"],
        year=recap_context["year"],
        quarter=recap_context["quarter"],
        pillar=pillar,
        defaults={
            "content_hash": content_hash,
            "content": content,
        },
    )


def _get_pillar_instruction(*, pillar: str) -> str:
    """Return the per-pillar writing instruction for the model."""
    return (
        f"Answer only the {pillar} questions in the skill. "
        "Put a one-sentence headline in subtitle. "
        "Put a short conclusion in summary: a few sentences of plain prose, "
        "not a heavy paragraph. "
        "Put the other answers in themes. "
        "Each theme subtitle is a short phrase of what that point is about — "
        "not an indicator name alone, and not the skill question text or number. "
        "Answer each question in plain prose. Do not restate or number the question. "
        "A series in this context is available even when its category "
        "belongs to another pillar. Do not call it missing."
    )


def _get_closing_instruction() -> str:
    """Return the overview-and-risks writing instruction for the model."""
    return (
        "Write the title, the overview (D.1 through D.7), and risks D.8–D.9. "
        "Overview and risks use the same shape: one-sentence subtitle, then a "
        "short summary (a few sentences, not a heavy paragraph), then themes. "
        "Overview themes are brief — one or two short sentences each — at "
        "overview depth, not pillar detail. "
        "Risks themes cover current fragilities (D.8) and the conditional "
        "next-period monitoring points (D.9), without a separate section. "
        "Each theme subtitle is a short phrase of what that point is about — "
        "not an indicator name alone, and not the skill question text or number. "
        "Answer in plain prose. Do not restate or number the question. "
        "Do not write a watchlist. Use the pillar reports and the series context. "
        "Do not call a series missing when it is in the series context."
    )


def _write_pillar(
    *, pillar: str, recap_context: EconomicRecapContext, horizon: str
) -> EconomicRecapPillarReport:
    """Write one pillar from that category's series, reusing a passed draft."""
    content_hash: str = _get_step_content_hash(
        pillar=pillar, recap_context=recap_context
    )
    saved_report: EconomicRecapPillarReport | None = _get_saved_pillar_report(
        pillar=pillar,
        content_hash=content_hash,
        recap_context=recap_context,
    )
    if saved_report is not None:
        logger.info("Reusing saved %s economic-recap draft.", pillar)
        return saved_report
    category: str = _PILLAR_CATEGORY[pillar]
    pillar_series: list[SeriesContext] = [
        series
        for series in recap_context["series"]
        if series["category"] == category
        or series["series_label"] in _SHARED_SERIES_LABELS
    ]
    prompt_context_text: str = json.dumps(
        obj={
            "series": pillar_series,
            "cross_series": recap_context["cross_series"],
            "policy_rates": recap_context["policy_rates"],
            "market_yields": recap_context["market_yields"],
        },
        default=str,
    )
    # Number check uses the full context so a quote from another pillar still passes.
    check_context_text: str = json.dumps(obj=recap_context, default=str)
    prompt: str = _build_prompt(
        horizon=horizon,
        instruction=_get_pillar_instruction(pillar=pillar),
        context_text=prompt_context_text,
        continuity_text=_format_continuity(recap_context=recap_context),
    )
    output: EconomicRecapPillarOutput = _run_checked_pillar(
        prompt=prompt, context_text=check_context_text
    )
    report: EconomicRecapPillarReport = _get_block_report(output=output)
    _save_economic_recap_pillar(
        pillar=pillar,
        content_hash=content_hash,
        content=report,
        recap_context=recap_context,
    )
    return report


def _write_closing(
    *,
    recap_context: EconomicRecapContext,
    horizon: str,
    main_pillars: _MainEconomicRecapPillars,
) -> EconomicRecapClosingOutput:
    """Write the overview and the risks, reusing a passed draft."""
    content_hash: str = _get_closing_content_hash(
        recap_context=recap_context,
        main_pillars=main_pillars,
    )
    saved_closing: EconomicRecapClosingOutput | None = _get_saved_closing(
        content_hash=content_hash,
        recap_context=recap_context,
    )
    if saved_closing is not None:
        logger.info("Reusing saved closing economic-recap draft.")
        return saved_closing
    context_text: str = json.dumps(
        obj={
            "pillars": main_pillars,
            "series": recap_context["series"],
            "cross_series": recap_context["cross_series"],
            "policy_rates": recap_context["policy_rates"],
            "market_yields": recap_context["market_yields"],
            "vintage_note": recap_context["vintage_note"],
            "cutoff": recap_context["cutoff"],
            "year": recap_context["year"],
            "quarter": recap_context["quarter"],
        },
        default=str,
    )
    prompt: str = _build_prompt(
        horizon=horizon,
        instruction=_get_closing_instruction(),
        context_text=context_text,
        continuity_text=_format_continuity(recap_context=recap_context),
    )
    output: EconomicRecapClosingOutput = _run_checked_closing(
        prompt=prompt, context_text=context_text
    )
    _save_economic_recap_pillar(
        pillar=EconomicRecapPillarChoices.CLOSING,
        content_hash=content_hash,
        content=_StoredClosing(
            title=output.title,
            overview=_get_block_report(output=output.overview),
            risks=_get_block_report(output=output.risks),
        ),
        recap_context=recap_context,
    )
    return output


def _build_prompt(
    *, horizon: str, instruction: str, context_text: str, continuity_text: str
) -> str:
    """Prepend the economic-analysis skill to one call's context."""
    horizon_note: str = (
        "This is an annual recap. IV.3 answers the expenditure allocation in full."
        if horizon == EconomicRecapHorizonChoices.ANNUAL.value
        else (
            "This is a quarterly recap. IV.3 cites the latest annual allocation "
            "and its year only."
        )
    )
    return (
        f"{format_economic_analysis_skill_as_prompt_block()}\n\n"
        f"{horizon_note}\n{instruction}\n\n"
        "PRIOR RECAPS\n"
        "Narrative memory only. Do not quote a figure from a prior recap unless "
        "that same figure is in EVIDENCE.\n"
        f"{continuity_text}\n\nCONTEXT\n{context_text}"
    )


def _format_prose_number_gaps(*, gaps: list[ProseNumberGap]) -> str:
    """Describe each unbacked quote and how far it sits from the context."""
    pieces: list[str] = []
    for gap in gaps:
        if gap.closest is None or gap.difference is None:
            pieces.append(gap.token)
            continue
        pieces.append(
            f"{gap.token} (closest context figure {gap.closest}, difference {gap.difference})"
        )
    return ", ".join(pieces)


def _prompt_with_rejected_figures(*, prompt: str, gaps: list[ProseNumberGap]) -> str:
    """Ask the model to replace rejected quotes with the nearest context figures."""
    gap_text: str = _format_prose_number_gaps(gaps=gaps)
    return (
        f"{prompt}\n\n"
        "The previous draft quoted figures that are not in the context: "
        f"{gap_text}. "
        "Replace each of them with the closest context figure figure, or drop it. "
        "Do not compute a new figure."
    )


def _join_pillar_prose(*, output: EconomicRecapPillarOutput) -> str:
    """Join block and theme subtitles with body text so the number check sees every literal."""
    parts: list[str] = [output.subtitle, output.summary]
    for theme in output.themes:
        parts.append(theme.subtitle)
        parts.append(theme.content)
    return "\n".join(parts)


def _join_closing_prose(*, output: EconomicRecapClosingOutput) -> str:
    """Join overview and risks titles, subtitles, and body text for the number check."""
    parts: list[str] = [output.title, output.overview.subtitle, output.overview.summary]
    for theme in output.overview.themes:
        parts.append(theme.subtitle)
        parts.append(theme.content)
    parts.append(output.risks.subtitle)
    parts.append(output.risks.summary)
    for theme in output.risks.themes:
        parts.append(theme.subtitle)
        parts.append(theme.content)
    return "\n".join(parts)


def _run_pillar_agent(*, prompt: str) -> EconomicRecapPillarOutput:
    """Call the model for one pillar."""
    agent: Agent[None, EconomicRecapPillarOutput] = Agent(
        model=settings.LLM_MODEL_NAME,
        output_type=EconomicRecapPillarOutput,
        instructions=load_instruction(name="economic_recap_system.md"),
    )
    return agent.run_sync(user_prompt=prompt).output


def _run_closing_agent(*, prompt: str) -> EconomicRecapClosingOutput:
    """Call the model for the overview and the risks."""
    agent: Agent[None, EconomicRecapClosingOutput] = Agent(
        model=settings.LLM_MODEL_NAME,
        output_type=EconomicRecapClosingOutput,
        instructions=load_instruction(name="economic_recap_system.md"),
    )
    return agent.run_sync(user_prompt=prompt).output


def _run_checked_pillar(*, prompt: str, context_text: str) -> EconomicRecapPillarOutput:
    """Run one pillar call and retry once when a figure is not in the context."""
    output: EconomicRecapPillarOutput = _run_pillar_agent(prompt=prompt)
    gaps: list[ProseNumberGap] = list_unbacked_prose_gaps(
        prose=_join_pillar_prose(output=output),
        context_text=context_text,
    )
    if not gaps:
        return output
    retried: EconomicRecapPillarOutput = _run_pillar_agent(
        prompt=_prompt_with_rejected_figures(prompt=prompt, gaps=gaps)
    )
    retried_gaps: list[ProseNumberGap] = list_unbacked_prose_gaps(
        prose=_join_pillar_prose(output=retried),
        context_text=context_text,
    )
    if retried_gaps:
        raise EconomicRecapNumberError(
            "Pillar prose quoted figures that are not in the context: "
            f"{_format_prose_number_gaps(gaps=retried_gaps)}."
        )
    return retried


def _run_checked_closing(
    *, prompt: str, context_text: str
) -> EconomicRecapClosingOutput:
    """Run the closing call and retry once when a figure is not in the context."""
    output: EconomicRecapClosingOutput = _run_closing_agent(prompt=prompt)
    gaps: list[ProseNumberGap] = list_unbacked_prose_gaps(
        prose=_join_closing_prose(output=output),
        context_text=context_text,
    )
    if not gaps:
        return output
    retried: EconomicRecapClosingOutput = _run_closing_agent(
        prompt=_prompt_with_rejected_figures(prompt=prompt, gaps=gaps)
    )
    retried_gaps: list[ProseNumberGap] = list_unbacked_prose_gaps(
        prose=_join_closing_prose(output=retried),
        context_text=context_text,
    )
    if retried_gaps:
        raise EconomicRecapNumberError(
            "Closing prose quoted figures that are not in the context: "
            f"{_format_prose_number_gaps(gaps=retried_gaps)}."
        )
    return retried


def _get_block_report(
    *, output: EconomicRecapPillarOutput | EconomicRecapOverviewOutput
) -> EconomicRecapPillarReport:
    """Copy one overview, pillar, or risks block into the stored report shape."""
    return EconomicRecapPillarReport(
        subtitle=output.subtitle,
        summary=output.summary,
        themes=[
            EconomicRecapTheme(subtitle=theme.subtitle, content=theme.content)
            for theme in output.themes
        ],
    )


def _get_pillar_output(
    *, report: EconomicRecapPillarReport
) -> EconomicRecapPillarOutput:
    """Rebuild a pillar or risks model output from a saved draft."""
    return EconomicRecapPillarOutput(
        subtitle=report["subtitle"],
        summary=report["summary"],
        themes=[
            EconomicRecapThemeOutput(
                subtitle=theme["subtitle"],
                content=theme["content"],
            )
            for theme in report["themes"]
        ],
    )


def _upsert_economic_recap(
    *,
    location: str,
    horizon: str,
    year: int,
    quarter: int | None,
    title: str,
    analysis: EconomicRecapAnalysis,
) -> EconomicRecapModel:
    """Insert or replace the recap for one country and period."""
    lookup: Q = Q(location=location, horizon=horizon, year=year, quarter=quarter)
    existing: EconomicRecapModel | None = EconomicRecapModel.objects.filter(
        lookup
    ).first()
    if existing is None:
        return EconomicRecapModel.objects.create(
            location=location,
            horizon=horizon,
            year=year,
            quarter=quarter,
            title=title,
            analysis=analysis,
            model_name=settings.LLM_MODEL_NAME,
            prompt_version=ECONOMIC_RECAP_PROMPT_VERSION,
        )
    existing.title = title
    existing.analysis = analysis
    existing.model_name = settings.LLM_MODEL_NAME
    existing.prompt_version = ECONOMIC_RECAP_PROMPT_VERSION
    existing.save()
    return existing


def write_economic_recap(
    *,
    location: str,
    horizon: str,
    year: int,
    quarter: int | None,
    recap_context: EconomicRecapContext,
) -> EconomicRecapModel:
    """Write pillars and closing from 'recap_context', then upsert the saved recap."""
    written: _WrittenAnalysis = _write_analysis(
        recap_context=recap_context, horizon=horizon
    )
    return _upsert_economic_recap(
        location=location,
        horizon=horizon,
        year=year,
        quarter=quarter,
        title=written.title,
        analysis=written.analysis,
    )
