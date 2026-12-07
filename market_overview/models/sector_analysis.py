"""Index members and daily subsector moves for equity-index sector analysis."""

from datetime import date

from django.db import models

from core.models import BaseModel
from market_overview.models.common import EquityIndexChoices


class IndexMemberModel(BaseModel):
    """One equity-index constituent used by sector analysis."""

    company: models.CharField[str, str] = models.CharField(
        max_length=255,
        help_text="Company display name used on sector-analysis pages.",
    )
    ticker: models.CharField[str, str] = models.CharField(
        max_length=64,
        help_text=(
            "Yahoo / weight-source ticker for this name (for example AAPL or AC.PA)."
        ),
    )
    sector: models.CharField[str, str] = models.CharField(
        max_length=100,
        help_text="Parent sector name for this company in the index.",
    )
    subsector: models.CharField[str, str] = models.CharField(
        max_length=100,
        help_text="Subsector name for this company in the index.",
    )
    equity_index: models.CharField[str, str] = models.CharField(
        max_length=16,
        choices=EquityIndexChoices.choices,
        help_text=(
            "Equity index this member belongs to (S&P 500, CAC 40, or Nikkei 225)."
        ),
    )
    entry_date: models.DateField[date | None, date | None] = models.DateField(
        null=True,
        blank=True,
        help_text=(
            "First calendar day this name is active as an index member "
            "(null means it has always been active)."
        ),
    )
    exit_date: models.DateField[date | None, date | None] = models.DateField(
        null=True,
        blank=True,
        help_text=(
            "First calendar day this name is no longer active as an index "
            "member (null means it has not exited)."
        ),
    )

    # django-stubs: nested Meta options are invariant vs Model.Meta; no alternate stub found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """One ticker per equity index."""

        constraints: list[models.BaseConstraint] = [
            models.UniqueConstraint(
                fields=["equity_index", "ticker"],
                name="unique_index_member_equity_index_ticker",
            )
        ]


class IndexSubsectorDailyMoveModel(BaseModel):
    """One day's weight, return, contribution, and top names for one index subsector."""

    date: models.DateField[date, date] = models.DateField(
        help_text="Trading day these subsector figures are for.",
    )
    equity_index: models.CharField[str, str] = models.CharField(
        max_length=16,
        choices=EquityIndexChoices.choices,
        help_text=(
            "Parent equity index this subsector belongs to "
            "(S&P 500, CAC 40, or Nikkei 225)."
        ),
    )
    sector: models.CharField[str, str] = models.CharField(
        max_length=100,
        help_text="Parent sector name from the index members.",
    )
    subsector: models.CharField[str, str] = models.CharField(
        max_length=100,
        help_text="Subsector name from the index members.",
    )
    weight: models.FloatField[float, float] = models.FloatField(
        help_text=(
            "Share of the parent index in this subsector, in percent "
            "(for example 3.2 means 3.2% of the index)."
        ),
    )
    daily_return: models.FloatField[float, float] = models.FloatField(
        help_text=(
            "Weight-renormalized day move of names in this subsector, in percent "
            "(for example 1.5 means +1.5%)."
        ),
    )
    contribution: models.FloatField[float, float] = models.FloatField(
        help_text=(
            "How many percentage points of the index day move came from this "
            "subsector (weight as a fraction times daily return)."
        ),
    )
    top_movers: models.JSONField = models.JSONField(
        default=list,
        help_text=(
            "Up to three companies in this subsector with the largest absolute "
            "index contribution. Each entry has company name, ticker, weight "
            "percent, daily return percent, and index contribution."
        ),
    )

    # django-stubs: nested Meta options are invariant vs Model.Meta; no alternate stub found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Unique daily move per index subsector."""

        constraints: list[models.BaseConstraint] = [
            models.UniqueConstraint(
                fields=["equity_index", "date", "sector", "subsector"],
                name="unique_index_subsector_daily_move",
            )
        ]
