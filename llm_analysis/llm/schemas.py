"""Pydantic schemas for LLM structured outputs (article analysis, recap, chat)."""

from enum import StrEnum

from pydantic import BaseModel, Field


class EventType(StrEnum):
    """High-level category of a news event."""

    EARNINGS = "EARNINGS"
    GUIDANCE = "GUIDANCE"
    M_AND_A = "M_AND_A"
    REGULATION = "REGULATION"
    MACRO = "MACRO"
    EQUITY_INDEX = "EQUITY_INDEX"
    RATES = "RATES"
    CREDIT = "CREDIT"
    FX = "FX"
    CRYPTO = "CRYPTO"
    COMMODITIES = "COMMODITIES"
    MARKETS = "MARKETS"
    CORPORATE = "CORPORATE"
    OTHER = "OTHER"


class Sentiment(StrEnum):
    """Coarse sentiment of the article toward markets and events."""

    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    NEUTRAL = "NEUTRAL"
    MIXED = "MIXED"
    UNKNOWN = "UNKNOWN"


class _EvidenceItem(BaseModel):
    """A single claim backed by a source URL and quote/paraphrase."""

    claim: str = Field(..., max_length=500)
    source_url: str = Field(..., max_length=1000)
    quote_or_paraphrase: str = Field(..., max_length=800)
    is_interpretation: bool = False


class ArticleAnalysisOutput(BaseModel):
    """Structured analysis of one collected article (pipeline memory only)."""

    title: str = Field(default=..., max_length=500)
    summary: str = Field(default=..., max_length=2000)
    event_types: list[EventType] = Field(default_factory=list[EventType], max_length=10)
    companies: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="Company names mentioned as impacted.",
    )
    sectors: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="Sectors mentioned as impacted.",
    )
    sentiment: Sentiment
    key_facts: list[str] = Field(default_factory=list, max_length=15)
    uncertainties: list[str] = Field(default_factory=list, max_length=10)
    source_url: str = Field(default=..., max_length=1000)


class DailyRecapOutput(BaseModel):
    """LLM shape for the daily T-1 analysis saved on DailyRecapModel."""

    title: str = Field(
        default=...,
        max_length=300,
        description=(
            "Format: 'Day Month Year: one-liner', e.g. "
            "'23 October 2026: Oil-led risk-off as higher energy costs "
            "'weigh on equities'."
        ),
    )
    main_summary: str = Field(
        default=...,
        max_length=6000,
        description=(
            "High-level worldwide mainline only (US/EUR/Japan + RoW). Not detailed."
        ),
    )
    us_summary: str = Field(
        default=...,
        max_length=8000,
        description=(
            "US zone detail: mandatory one-sentence opener, then required "
            "detailed markdown thematic bullets '- Subtitle: content'. "
            "End with '- Uncertainties: …' when material."
        ),
    )
    eur_summary: str = Field(
        default=...,
        max_length=8000,
        description=(
            "EUR-denominated euro-area zone detail: mandatory one-sentence "
            "opener, then required detailed markdown thematic bullets "
            "'- Subtitle: content'. End with '- Uncertainties: …' when material."
        ),
    )
    jp_summary: str = Field(
        default=...,
        max_length=8000,
        description=(
            "Japan zone detail: mandatory one-sentence opener, then required "
            "detailed markdown thematic bullets '- Subtitle: content'. "
            "End with '- Uncertainties: …' when material."
        ),
    )
    additional_summary: str = Field(
        default=...,
        max_length=8000,
        description=(
            "Additional zone detail: mandatory one-sentence opener, then "
            "required detailed markdown thematic bullets '- Subtitle: content'. "
            "End with '- Uncertainties: …' when material."
        ),
    )


class WeeklyRecapOutput(BaseModel):
    """LLM shape for the weekly Mon–Fri analysis saved on WeeklyRecapModel."""

    title: str = Field(
        default=...,
        max_length=300,
        description=(
            "Two lines: Mon–Fri range on line 1 as 'dd Mon YYYY - dd Mon YYYY', "
            "then a newline, then the one-liner headline on line 2. Example: "
            "'24 Nov 2025 - 28 Nov 2025\\nYields climbed as US data "
            "repriced the Fed path'."
        ),
    )
    main_summary: str = Field(
        default=...,
        max_length=6000,
        description=(
            "High-level worldwide weekly mainline only (US/EUR/Japan + RoW). "
            "Not a day-by-day paste."
        ),
    )
    us_summary: str = Field(
        default=...,
        max_length=8000,
        description=(
            "US zone weekly detail: mandatory one-sentence opener, then "
            "required detailed markdown thematic bullets '- Subtitle: content'. "
            "Do not include an Uncertainties bullet."
        ),
    )
    eur_summary: str = Field(
        default=...,
        max_length=8000,
        description=(
            "EUR-denominated euro-area weekly detail: mandatory one-sentence "
            "opener, then required detailed markdown thematic bullets "
            "'- Subtitle: content'. Do not include an Uncertainties bullet. "
            "Watch DE–FR yield spreads when material."
        ),
    )
    jp_summary: str = Field(
        default=...,
        max_length=8000,
        description=(
            "Japan zone weekly detail: mandatory one-sentence opener, then "
            "required detailed markdown thematic bullets '- Subtitle: content'. "
            "Do not include an Uncertainties bullet."
        ),
    )
    additional_summary: str = Field(
        default=...,
        max_length=8000,
        description=(
            "Additional zone weekly detail: mandatory one-sentence opener, then "
            "required detailed markdown thematic bullets '- Subtitle: content'. "
            "Do not include an Uncertainties bullet."
        ),
    )


class ChatAnswerOutput(BaseModel):
    """LLM shape for a chat reply."""

    answer: str = Field(..., max_length=8000)
    citations: list[_EvidenceItem] = Field(
        default_factory=list[_EvidenceItem], max_length=15
    )
    missing_information: list[str] = Field(default_factory=list, max_length=10)
    uncertainties: list[str] = Field(default_factory=list, max_length=10)
    proposed_recap_title: str | None = Field(
        default=None,
        max_length=300,
        description=(
            "Proposed DailyRecap title only if it would change; "
            "apply only after user agrees or orders. Leave null if unchanged."
        ),
    )
    proposed_main_summary: str | None = Field(
        default=None,
        max_length=6000,
        description="Only if main_summary would change; else null.",
    )
    proposed_us_summary: str | None = Field(
        default=None,
        max_length=8000,
        description="Only if us_summary would change; else null.",
    )
    proposed_eur_summary: str | None = Field(
        default=None,
        max_length=8000,
        description="Only if eur_summary would change; else null.",
    )
    proposed_jp_summary: str | None = Field(
        default=None,
        max_length=8000,
        description="Only if jp_summary would change; else null.",
    )
    proposed_additional_summary: str | None = Field(
        default=None,
        max_length=8000,
        description="Only if additional_summary would change; else null.",
    )
    proposed_recap_reporting_date: str | None = Field(
        default=None,
        description="ISO date for the recap being discussed/updated.",
    )
    cursor_guidelines_prompt: str | None = Field(
        default=None,
        max_length=8000,
        description=(
            "Prompt for the user to paste into Cursor Agent to edit "
            "market-analysis.md. "
            "Only after a recap update was agreed or ordered."
        ),
    )
    recap_updated: bool = Field(
        default=False,
        description=(
            "Informational only for the model. The API sets this from whether "
            "_update_daily_recap actually saved changes."
        ),
    )


class EconomicRecapThemeOutput(BaseModel):
    """One theme bullet after the short summary."""

    subtitle: str = Field(
        default=...,
        max_length=80,
        description=(
            "Short phrase of what this point is about. Not an indicator name alone, "
            "and not the skill question text or number."
        ),
    )
    content: str = Field(default=..., max_length=4000)


class EconomicRecapOverviewThemeOutput(BaseModel):
    """One overview theme bullet kept shorter than pillar themes."""

    subtitle: str = Field(
        default=...,
        max_length=80,
        description=(
            "Short phrase of what this point is about. Not an indicator name alone, "
            "and not the skill question text or number."
        ),
    )
    content: str = Field(
        default=...,
        max_length=450,
        description="One or two short sentences at overview depth.",
    )


class EconomicRecapPillarOutput(BaseModel):
    """One pillar or risks block: one-liner, short summary, then theme bullets."""

    subtitle: str = Field(
        default=...,
        max_length=200,
        description="One-sentence headline for this block.",
    )
    summary: str = Field(
        default=...,
        max_length=1500,
        description=(
            "Short conclusion for this block: a few sentences of plain prose, "
            "not a heavy paragraph."
        ),
    )
    themes: list[EconomicRecapThemeOutput] = Field(
        default=..., min_length=1, max_length=12
    )


class EconomicRecapOverviewOutput(BaseModel):
    """Overview block: one-liner, short summary, then brief theme bullets."""

    subtitle: str = Field(
        default=...,
        max_length=200,
        description="One-sentence headline for the overview.",
    )
    summary: str = Field(
        default=...,
        max_length=1500,
        description=(
            "Short conclusion that connects the four pillars: a few sentences "
            "of plain prose, not a heavy paragraph."
        ),
    )
    themes: list[EconomicRecapOverviewThemeOutput] = Field(
        default=..., min_length=1, max_length=12
    )


class EconomicRecapClosingOutput(BaseModel):
    """Overview and risks written after the four pillars."""

    title: str = Field(default=..., max_length=300)
    overview: EconomicRecapOverviewOutput = Field(default=...)
    risks: EconomicRecapPillarOutput = Field(default=...)
