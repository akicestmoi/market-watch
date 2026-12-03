"""Market analysis models (DailyRecap, WeeklyRecap) and news-source enums."""

from datetime import date

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel


class ArticleRegionChoices(models.TextChoices):
    """UI / catalog region for a scraped market wrap."""

    GLOBAL = "GLOBAL", _(message="Global")
    US = "US", _(message="US")
    EU = "EU", _(message="EU")
    FR = "FR", _(message="FR")
    JP = "JP", _(message="JP")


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
