"""LLM chat — one shared agent; prior turns come from the request body."""

import logging
from contextvars import ContextVar, Token
from datetime import date
from typing import Literal, TypedDict

from django.conf import settings
from pydantic_ai import Agent, Tool

from core.services.calendar import get_local_today
from llm_analysis.llm.config import (
    MAX_CHAT_HISTORY_MESSAGES,
    PROMPT_VERSION,
    format_market_analysis_skills_as_prompt_block,
    is_llm_configured,
    load_instruction,
)
from llm_analysis.llm.schemas import ChatAnswerOutput
from llm_analysis.models import DailyRecapModel
from llm_analysis.services.market_analysis.article_analysis import EvidenceEntry
from llm_analysis.services.market_analysis.context.central_bank_context import (
    CentralBankContextEntry,
    ProbabilityMatrixShiftContextEntry,
    build_central_bank_context,
    build_probability_matrix_shift_context,
)
from llm_analysis.services.market_analysis.context.economic_context import (
    EconomicContextEntry,
    build_economic_context,
)
from llm_analysis.services.market_analysis.context.fx_context import (
    FxHeatmapContext,
    get_fx_heatmap_context,
)
from llm_analysis.services.market_analysis.context.market_context import (
    MarketContextEntry,
    build_market_context,
)
from llm_analysis.services.market_analysis.context.previous_recap_context import (
    list_previous_daily_recaps,
)

logger: logging.Logger = logging.getLogger(name=__name__)
_chat_agent: Agent[None, ChatAnswerOutput] | None = None
# Set True only when _update_daily_recap saves successfully in this ask().
_recap_updated_this_turn: ContextVar[bool] = ContextVar(
    "market_analysis_recap_updated_this_turn", default=False
)


class ChatMessage(TypedDict):
    """One user or assistant turn in the market-analysis chat."""

    role: Literal["user", "assistant"]
    content: str


class ChatAskResult(TypedDict):
    """Answer, citations, and proposed recap fields from one chat ask."""

    answer: str
    citations: list[EvidenceEntry]
    missing_information: list[str]
    uncertainties: list[str]
    messages: list[ChatMessage]
    proposed_recap_title: str | None
    proposed_main_summary: str | None
    proposed_us_summary: str | None
    proposed_eur_summary: str | None
    proposed_jp_summary: str | None
    proposed_additional_summary: str | None
    proposed_recap_reporting_date: str | None
    cursor_guidelines_prompt: str | None
    recap_updated: bool


class _PreviousRecapItem(TypedDict):
    """One daily recap returned by the get_previous_recaps tool."""

    id: int
    reporting_date: str
    title: str
    main_summary: str
    us_summary: str
    eur_summary: str
    jp_summary: str
    additional_summary: str
    source_urls: list[str]


class _UpdateDailyRecapResult(TypedDict, total=False):
    """Result of the update_daily_recap tool."""

    ok: bool
    error: str
    id: int
    reporting_date: str
    title: str


def _get_previous_recaps(days: int = 7, limit: int = 5) -> list[_PreviousRecapItem]:
    """Return recent daily analyses (full structured content) for chat tools."""
    return [
        _PreviousRecapItem(
            id=recap.pk,
            reporting_date=recap.reporting_date.isoformat(),
            title=recap.title,
            main_summary=recap.main_summary,
            us_summary=recap.us_summary,
            eur_summary=recap.eur_summary,
            jp_summary=recap.jp_summary,
            additional_summary=recap.additional_summary,
            source_urls=recap.source_urls,
        )
        for recap in list_previous_daily_recaps(
            end_date=get_local_today(),
            lookback_days=days,
            limit=limit,
            exclusive_end=False,
        )
    ]


def _get_market_context(reporting_date: str) -> list[MarketContextEntry]:
    """Return verified market prices for all assets as of an ISO date (YYYY-MM-DD)."""
    day: date = date.fromisoformat(reporting_date)
    return list(build_market_context(as_of=day))


def _get_economic_context(reporting_date: str) -> list[EconomicContextEntry]:
    """Return economic indicator context for an ISO reporting date (YYYY-MM-DD)."""
    day: date = date.fromisoformat(reporting_date)
    return list(build_economic_context(as_of=day))


def _get_central_bank_context(reporting_date: str) -> list[CentralBankContextEntry]:
    """Return Central Banks page key figures for FRB / ECB / BOJ as of an ISO date.

    Includes effective rate, key rates, and next meeting. Use for policy outlook.
    'reporting_date' must be YYYY-MM-DD.
    """
    day: date = date.fromisoformat(reporting_date)
    return list(build_central_bank_context(as_of=day))


def _get_fx_heatmap_context(reporting_date: str) -> FxHeatmapContext:
    """
    Return FX heatmap DoD % matrix and RMS currency-move magnitude for an ISO
    date.
    """
    day: date = date.fromisoformat(reporting_date)
    return get_fx_heatmap_context(as_of=day)


def _get_probability_matrix_shift_context(
    reporting_date: str,
) -> list[ProbabilityMatrixShiftContextEntry]:
    """Return FRB / ECB / BOJ probability matrices and DoD shifts for an ISO date."""
    day: date = date.fromisoformat(reporting_date)
    return list(build_probability_matrix_shift_context(as_of=day))


class _DailyRecapPatchFields(TypedDict, total=False):
    """Optional DailyRecap fields passed from the chat update tool."""

    title: str | None
    main_summary: str | None
    us_summary: str | None
    eur_summary: str | None
    jp_summary: str | None
    additional_summary: str | None


def _signal_missing_daily_recap_patch_fields_error(
    patch_fields: _DailyRecapPatchFields,
) -> _UpdateDailyRecapResult | None:
    """Return a client error when the chat tool sent no fields to change."""
    if any(value for value in patch_fields.values()):
        return None
    return _UpdateDailyRecapResult(
        ok=False,
        error=(
            "Provide title and/or at least one summary field "
            "(main_summary, us_summary, eur_summary, jp_summary, additional_summary)"
        ),
    )


def _apply_daily_recap_patch_fields(
    recap: DailyRecapModel,
    patch_fields: _DailyRecapPatchFields,
) -> None:
    """Apply non-empty patch fields onto the stored stored daily recap."""
    title: str | None = patch_fields.get("title")
    if title:
        recap.title = title[:300]
    main_summary: str | None = patch_fields.get("main_summary")
    if main_summary is not None and main_summary != "":
        recap.main_summary = main_summary
    us_summary: str | None = patch_fields.get("us_summary")
    if us_summary is not None and us_summary != "":
        recap.us_summary = us_summary
    eur_summary: str | None = patch_fields.get("eur_summary")
    if eur_summary is not None and eur_summary != "":
        recap.eur_summary = eur_summary
    jp_summary: str | None = patch_fields.get("jp_summary")
    if jp_summary is not None and jp_summary != "":
        recap.jp_summary = jp_summary
    additional_summary: str | None = patch_fields.get("additional_summary")
    if additional_summary is not None and additional_summary != "":
        recap.additional_summary = additional_summary
    recap.model_name = settings.LLM_MODEL_NAME
    recap.prompt_version = PROMPT_VERSION
    recap.save()


def _update_daily_recap(
    reporting_date: str,
    title: str | None = None,
    main_summary: str | None = None,
    us_summary: str | None = None,
    eur_summary: str | None = None,
    jp_summary: str | None = None,
    additional_summary: str | None = None,
) -> _UpdateDailyRecapResult:
    """Update the stored DailyRecap for a date.

    Call only after explicit user agreement to a proposal, or when the user
    explicitly orders an update. Never call on ambiguous intent.
    Pass only the fields that should change; leave others empty.
    """
    patch_fields: _DailyRecapPatchFields = _DailyRecapPatchFields(
        title=title,
        main_summary=main_summary,
        us_summary=us_summary,
        eur_summary=eur_summary,
        jp_summary=jp_summary,
        additional_summary=additional_summary,
    )
    missing_patch_fields_error: _UpdateDailyRecapResult | None = (
        _signal_missing_daily_recap_patch_fields_error(patch_fields=patch_fields)
    )
    if missing_patch_fields_error is not None:
        return missing_patch_fields_error
    day: date = date.fromisoformat(reporting_date)
    recap: DailyRecapModel | None = DailyRecapModel.objects.filter(
        reporting_date=day
    ).first()
    if not recap:
        return _UpdateDailyRecapResult(
            ok=False,
            error=f"No DailyRecap for {reporting_date}",
        )
    _apply_daily_recap_patch_fields(recap=recap, patch_fields=patch_fields)
    _recap_updated_this_turn.set(True)
    logger.info("DailyRecap %s updated via chat", reporting_date)
    return _UpdateDailyRecapResult(
        ok=True,
        id=recap.pk,
        reporting_date=reporting_date,
        title=recap.title,
    )


def _get_chat_agent() -> Agent[None, ChatAnswerOutput]:
    """Shared chat agent (same tools + instructions across requests)."""
    global _chat_agent
    if _chat_agent is None:
        if not is_llm_configured():
            raise RuntimeError("OPENAI_API_KEY is not configured.")
        _chat_agent = Agent(
            model=settings.LLM_MODEL_NAME,
            output_type=ChatAnswerOutput,
            instructions=load_instruction(name="chat_system.md"),
            tools=[
                Tool(function=_get_previous_recaps, name="get_previous_recaps"),
                Tool(function=_get_market_context, name="get_market_context"),
                Tool(function=_get_economic_context, name="get_economic_context"),
                Tool(
                    function=_get_central_bank_context, name="get_central_bank_context"
                ),
                Tool(function=_get_fx_heatmap_context, name="get_fx_heatmap_context"),
                Tool(
                    function=_get_probability_matrix_shift_context,
                    name="get_probability_matrix_shift_context",
                ),
                Tool(function=_update_daily_recap, name="update_daily_recap"),
            ],
        )
    return _chat_agent


def _trim_chat_history_messages(
    messages: list[ChatMessage] | None,
) -> list[ChatMessage]:
    """Keep the last valid user/assistant turns for the chat prompt."""
    return [
        ChatMessage(role=message["role"], content=message["content"])
        for message in (messages or [])
        if message.get("role") in ("user", "assistant") and message.get("content")
    ][-MAX_CHAT_HISTORY_MESSAGES:]


def _build_chat_ask_prompt(question: str, history: list[ChatMessage]) -> str:
    """Assemble the full chat prompt from skills, history, and the new question."""
    prompt_parts: list[str] = [
        format_market_analysis_skills_as_prompt_block(),
        "",
        "Conversation so far:",
    ]
    for message in history:
        prompt_parts.append(f"{message['role'].upper()}: {message['content']}")
    prompt_parts.append(f"USER: {question.strip()}")
    prompt_parts.append(
        "Respond clearly. Use tools for recaps, market context, or economic "
        "context. Propose recap edits in the structured fields when helpful; "
        "call _update_daily_recap only after explicit user agreement or order. "
        "Only after a recap update is agreed/ordered may you fill "
        "cursor_guidelines_prompt for missing regime logic."
    )
    return "\n".join(prompt_parts)


def _format_chat_ask_result(
    question: str,
    history: list[ChatMessage],
    output: ChatAnswerOutput,
    recap_updated: bool,
) -> ChatAskResult:
    """Map structured LLM output into the chat API response payload."""
    return ChatAskResult(
        answer=output.answer,
        citations=[EvidenceEntry(**c.model_dump()) for c in output.citations],
        missing_information=output.missing_information,
        uncertainties=output.uncertainties,
        messages=history
        + [
            ChatMessage(role="user", content=question.strip()),
            ChatMessage(role="assistant", content=output.answer),
        ],
        proposed_recap_title=output.proposed_recap_title,
        proposed_main_summary=output.proposed_main_summary,
        proposed_us_summary=output.proposed_us_summary,
        proposed_eur_summary=output.proposed_eur_summary,
        proposed_jp_summary=output.proposed_jp_summary,
        proposed_additional_summary=output.proposed_additional_summary,
        proposed_recap_reporting_date=output.proposed_recap_reporting_date,
        cursor_guidelines_prompt=output.cursor_guidelines_prompt,
        recap_updated=recap_updated,
    )


def ask(
    question: str,
    messages: list[ChatMessage] | None = None,
) -> ChatAskResult:
    """Answer one turn using optional prior messages sent by the client.

    Chat is stateless on the server.
    The DB never stores turns — the client owns history and sends it back each request.
    """
    if not is_llm_configured():
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    history: list[ChatMessage] = _trim_chat_history_messages(messages=messages)
    prompt: str = _build_chat_ask_prompt(question=question, history=history)

    updated_token: Token[bool] = _recap_updated_this_turn.set(False)
    try:
        output: ChatAnswerOutput = _get_chat_agent().run_sync(user_prompt=prompt).output
        # Save flag comes from the update tool, not the LLM's structured guess.
        recap_updated: bool = _recap_updated_this_turn.get()
        return _format_chat_ask_result(
            question=question,
            history=history,
            output=output,
            recap_updated=recap_updated,
        )
    except Exception as exc:
        logger.error("Chat failed: %s", exc)
        raise
    finally:
        _recap_updated_this_turn.reset(updated_token)
