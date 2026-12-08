"""LLM analysis models (market recaps, economic recaps) and news-source enums."""

from datetime import date

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel, LocationChoices


class NewsSourceChoices(models.TextChoices):
    """Registered news scrapers (mapped to discover functions in code)."""

    BOURSIER_CLOTURE_PARIS = (
        "BOURSIER_CLOTURE_PARIS",
        _(message="Boursier — Clôture Paris"),
    )
    SWISSINFO_MARKET_WRAP = (
        "SWISSINFO_MARKET_WRAP",
        _(message="Swissinfo — Markets Wrap"),
    )
    TOKYO_CLOSING_BELL = "TOKYO_CLOSING_BELL", _(message="Tokyo Closing Bell")
    TBS_JAPAN_MARKETS = "TBS_JAPAN_MARKETS", _(message="TBS Bloomberg — 日本市況")
    TBS_US_MARKETS = "TBS_US_MARKETS", _(message="TBS Bloomberg — 米国市況")
    BOURSORAMA = "BOURSORAMA", _(message="Boursorama")
    ZONEBOURSE = "ZONEBOURSE", _(message="Zonebourse")
    NEWSQUAWK_US_MARKET_WRAP = (
        "NEWSQUAWK_US_MARKET_WRAP",
        _(message="Newsquawk — US Market Wrap"),
    )
    THE_EDGE_GLOBAL_MARKETS = (
        "THE_EDGE_GLOBAL_MARKETS",
        _(message="The Edge — Global Markets"),
    )
    CNBC_STOCK_MARKET_DAILY_RECAP = (
        "CNBC_STOCK_MARKET_DAILY_RECAP",
        _(message="CNBC — Stock Market Daily Recap"),
    )


class DailyRecapModel(BaseModel):
    """AI-generated daily financial news analysis."""

    reporting_date: models.DateField[date, date] = models.DateField(
        unique=True,
        help_text="Market session / calendar day this recap covers.",
    )
    title: models.CharField[str, str] = models.CharField(
        max_length=300,
        help_text="Short headline for the daily recap.",
    )
    main_summary: models.TextField[str, str] = models.TextField(
        help_text="Short worldwide summary (not a detailed country wrap)."
    )
    us_summary: models.TextField[str, str] = models.TextField(
        blank=True,
        default="",
        help_text="US-focused market wrap section; empty when not covered.",
    )
    eur_summary: models.TextField[str, str] = models.TextField(
        blank=True,
        default="",
        help_text=(
            "Euro-area / Europe-focused market wrap section; empty when not covered."
        ),
    )
    jp_summary: models.TextField[str, str] = models.TextField(
        blank=True,
        default="",
        help_text="Japan-focused market wrap section; empty when not covered.",
    )
    additional_summary: models.TextField[str, str] = models.TextField(
        blank=True,
        default="",
        help_text="Extra items such as commodities, crypto, or other regions.",
    )
    source_urls: models.JSONField = models.JSONField(
        default=list,
        blank=True,
        help_text="List of article URLs used as inputs for this recap.",
    )
    model_name: models.CharField[str, str] = models.CharField(
        max_length=100,
        help_text="LLM model id that generated this recap.",
    )
    prompt_version: models.CharField[str, str] = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text=(
            "Version of the writing instructions used, so we can reproduce the run."
        ),
    )
    input_fingerprint: models.CharField[str, str] = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text=(
            "Hash of the market, economic, and article inputs used for this recap "
            "so we can regenerate when those inputs change."
        ),
    )

    # django-stubs: nested Meta options are invariant vs Model.Meta; no alternate stub found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Daily recap model metadata (newest reporting date first)."""

        ordering: list[str] = ["-reporting_date", "-date_added"]

    def __str__(self) -> str:
        return f"Recap {self.reporting_date}: {self.title[:60]}"


class WeeklyRecapModel(BaseModel):
    """AI-generated weekly financial news analysis for one Mon–Fri market week."""

    week_friday: models.DateField[date, date] = models.DateField(
        unique=True,
        help_text="Friday that ends the Mon–Fri week this weekly recap covers.",
    )
    title: models.CharField[str, str] = models.CharField(
        max_length=300,
        help_text="Short headline for the weekly recap.",
    )
    main_summary: models.TextField[str, str] = models.TextField(
        help_text="Short worldwide weekly summary (not a detailed country wrap)."
    )
    us_summary: models.TextField[str, str] = models.TextField(
        blank=True,
        default="",
        help_text="US-focused weekly market wrap section; empty when not covered.",
    )
    eur_summary: models.TextField[str, str] = models.TextField(
        blank=True,
        default="",
        help_text=(
            "Euro-area / Europe-focused weekly market wrap section; "
            "empty when not covered."
        ),
    )
    jp_summary: models.TextField[str, str] = models.TextField(
        blank=True,
        default="",
        help_text="Japan-focused weekly market wrap section; empty when not covered.",
    )
    additional_summary: models.TextField[str, str] = models.TextField(
        blank=True,
        default="",
        help_text="Extra weekly items such as commodities, crypto, or other regions.",
    )
    source_urls: models.JSONField = models.JSONField(
        default=list,
        blank=True,
        help_text="List of article URLs used as inputs for this weekly recap.",
    )
    model_name: models.CharField[str, str] = models.CharField(
        max_length=100,
        help_text="LLM model id that generated this weekly recap.",
    )
    prompt_version: models.CharField[str, str] = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text=(
            "Version of the writing instructions used, so we can reproduce the run."
        ),
    )

    # django-stubs: nested Meta options are invariant vs Model.Meta; no alternate stub found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Weekly recap model metadata (newest week Friday first)."""

        ordering: list[str] = ["-week_friday", "-date_added"]

    def __str__(self) -> str:
        return f"Weekly recap {self.week_friday}: {self.title[:60]}"


class EconomicRecapHorizonChoices(models.TextChoices):
    """Whether an economic recap covers one quarter or one calendar year."""

    QUARTERLY = "quarterly", _(message="Quarterly")
    ANNUAL = "annual", _(message="Annual")


class EconomicRecapModel(BaseModel):
    """AI-written conjunctural analysis for one country and one quarter or year."""

    location: models.CharField[str, str] = models.CharField(
        max_length=8,
        choices=LocationChoices.main_coverage_choices(),
        help_text="Country this recap covers: the United States, France, or Japan.",
    )
    horizon: models.CharField[str, str] = models.CharField(
        max_length=16,
        choices=EconomicRecapHorizonChoices.choices,
        help_text="Whether this recap covers one calendar quarter or one calendar year.",
    )
    year: models.PositiveIntegerField[int, int] = models.PositiveIntegerField(
        help_text="Calendar year the recap is about.",
    )
    quarter: models.PositiveSmallIntegerField[int | None, int | None] = (
        models.PositiveSmallIntegerField(
            null=True,
            blank=True,
            help_text=(
                "Calendar quarter (1 to 4) when the recap is quarterly. "
                "Empty for an annual recap."
            ),
        )
    )
    title: models.CharField[str, str] = models.CharField(
        max_length=300,
        help_text="Short headline for this economic recap.",
    )
    # Usage of dict: report sections vary by pillar; stored as the writer JSON.
    analysis: models.JSONField = models.JSONField(
        help_text=(
            "The written report: overview, four pillars, and risks. Each block "
            "has a one-line subtitle, a short summary, then theme bullets."
        ),
    )
    model_name: models.CharField[str, str] = models.CharField(
        max_length=100,
        help_text="LLM model id that wrote this recap.",
    )
    prompt_version: models.CharField[str, str] = models.CharField(
        max_length=64,
        blank=True,
        default="",
        help_text=(
            "Version of the economic-analysis skill used, so we can reproduce the run."
        ),
    )

    # django-stubs: nested Meta options are invariant vs Model.Meta; no alternate stub found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Economic recap metadata (newest year and quarter first)."""

        ordering: list[str] = ["-year", "-quarter", "-date_added"]
        constraints: list[models.BaseConstraint] = [
            models.UniqueConstraint(
                fields=["location", "horizon", "year", "quarter"],
                condition=models.Q(quarter__isnull=False),
                name="llm_analysis_economic_recap_quarter_unique",
            ),
            models.UniqueConstraint(
                fields=["location", "horizon", "year"],
                condition=models.Q(horizon="annual"),
                name="llm_analysis_economic_recap_year_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        horizon="quarterly",
                        quarter__gte=1,
                        quarter__lte=4,
                    )
                    | models.Q(horizon="annual", quarter__isnull=True)
                ),
                name="llm_analysis_economic_recap_quarter_matches_horizon",
            ),
        ]

    def __str__(self) -> str:
        if self.quarter is None:
            return f"{self.location} {self.year}: {self.title[:60]}"
        return f"{self.location} {self.year} Q{self.quarter}: {self.title[:60]}"


class EconomicRecapPillarChoices(models.TextChoices):
    """The five economic-recap drafts kept so a later failure can resume."""

    MACRO = "macro", _(message="Macro")
    HOUSEHOLDS = "households", _(message="Households")
    BUSINESSES = "businesses", _(message="Businesses")
    GOVERNMENT = "government", _(message="Government")
    CLOSING = "closing", _(message="Closing")


class EconomicRecapPillarModel(BaseModel):
    """One passed economic-recap draft for a country, period, and step.

    A matching content hash reuses the draft. A new period keeps its own rows;
    changed evidence, prompt, or model updates that period's draft for the step.
    """

    location: models.CharField[str, str] = models.CharField(
        max_length=8,
        choices=LocationChoices.main_coverage_choices(),
        help_text="Country this draft belongs to: the United States, France, or Japan.",
    )
    horizon: models.CharField[str, str] = models.CharField(
        max_length=16,
        choices=EconomicRecapHorizonChoices.choices,
        help_text="Whether this draft is for a quarterly or annual recap.",
    )
    year: models.PositiveIntegerField[int, int] = models.PositiveIntegerField(
        help_text="Calendar year the draft is about.",
    )
    quarter: models.PositiveSmallIntegerField[int | None, int | None] = (
        models.PositiveSmallIntegerField(
            null=True,
            blank=True,
            help_text=(
                "Calendar quarter (1 to 4) when the draft is quarterly. "
                "Empty for an annual draft."
            ),
        )
    )
    pillar: models.CharField[str, str] = models.CharField(
        max_length=16,
        choices=EconomicRecapPillarChoices.choices,
        help_text=(
            "Which draft this is: macro, households, businesses, government, "
            "or the closing (overview and risks)."
        ),
    )
    content_hash: models.CharField[str, str] = models.CharField(
        max_length=64,
        help_text=(
            "Hash of the country, period, writer inputs (evidence and prior "
            "recaps), prompt version, and model. A matching hash means this "
            "draft can be reused."
        ),
    )
    # Usage of dict: pillar answers or the closing draft, shaped by the step.
    content: models.JSONField = models.JSONField(
        help_text="The draft that already passed the number check for this step.",
    )

    # django-stubs: nested Meta options are invariant vs Model.Meta; no alternate stub found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """One stored draft per country, period, and economic-recap step."""

        constraints: list[models.BaseConstraint] = [
            models.UniqueConstraint(
                fields=["location", "horizon", "year", "quarter", "pillar"],
                condition=models.Q(quarter__isnull=False),
                name="llm_analysis_economic_recap_pillar_quarter_unique",
            ),
            models.UniqueConstraint(
                fields=["location", "horizon", "year", "pillar"],
                condition=models.Q(horizon="annual"),
                name="llm_analysis_economic_recap_pillar_year_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        horizon="quarterly",
                        quarter__gte=1,
                        quarter__lte=4,
                    )
                    | models.Q(horizon="annual", quarter__isnull=True)
                ),
                name="llm_analysis_economic_recap_pillar_quarter_matches_horizon",
            ),
        ]

    def __str__(self) -> str:
        if self.quarter is None:
            return f"{self.location} {self.year} {self.pillar}"
        return f"{self.location} {self.year} Q{self.quarter} {self.pillar}"
