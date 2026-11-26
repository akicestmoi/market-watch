"""Single-name catalog and daily subsector moves for equity-index sector analysis."""

from django.db import models

from core.models import BaseModel
from market_overview.models.common import EquityIndexChoices


class SingleNameModel(BaseModel):
    """One company in an equity-index single-name catalog."""

    company = models.CharField(
        max_length=255,
        help_text="Company display name used on sector-analysis pages.",
    )
    ticker = models.CharField(
        max_length=64,
        help_text="Yahoo / weight-source ticker for this name (for example AAPL or AC.PA).",
    )
    sector = models.CharField(
        max_length=100,
        help_text="Parent sector name for this company in the index.",
    )
    subsector = models.CharField(
        max_length=100,
        help_text="Subsector name for this company in the index.",
    )
    equity_index = models.CharField(
        max_length=16,
        choices=EquityIndexChoices.choices,
        help_text=(
            "Equity index this catalog entry belongs to "
            "(S&P 500, CAC 40, or Nikkei 225)."
        ),
    )

    class Meta:
        """One ticker per equity index in the single-name catalog."""

        constraints = [
            models.UniqueConstraint(
                fields=["equity_index", "ticker"],
                name="unique_single_name_catalog_equity_index_ticker",
            )
        ]


class IndexSubsectorDailyMoveModel(BaseModel):
    """One day's weight, return, contribution, and top names for one index subsector."""

    date = models.DateField(
        help_text="Trading day these subsector figures are for.",
    )
    equity_index = models.CharField(
        max_length=16,
        choices=EquityIndexChoices.choices,
        help_text=(
            "Parent equity index this subsector belongs to "
            "(S&P 500, CAC 40, or Nikkei 225)."
        ),
    )
    sector = models.CharField(
        max_length=100,
        help_text="Parent sector name from the single-names catalog.",
    )
    subsector = models.CharField(
        max_length=100,
        help_text="Subsector name from the single-names catalog.",
    )
    weight = models.FloatField(
        help_text=(
            "Share of the parent index in this subsector, in percent "
            "(for example 3.2 means 3.2% of the index)."
        ),
    )
    daily_return = models.FloatField(
        help_text=(
            "Weight-renormalized day move of names in this subsector, in percent "
            "(for example 1.5 means +1.5%)."
        ),
    )
    contribution = models.FloatField(
        help_text=(
            "How many percentage points of the index day move came from this "
            "subsector (weight as a fraction times daily return)."
        ),
    )
    top_movers = models.JSONField(
        default=list,
        help_text=(
            "Up to three companies in this subsector with the largest absolute "
            "index contribution. Each entry has company name, ticker, weight "
            "percent, daily return percent, and index contribution."
        ),
    )

    class Meta:
        """Unique daily move per index subsector."""

        constraints = [
            models.UniqueConstraint(
                fields=["equity_index", "date", "sector", "subsector"],
                name="unique_index_subsector_daily_move",
            )
        ]
