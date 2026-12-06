"""Shared market-overview choices used by more than one domain module."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import get_choice_from_label, get_choice_labels


class EquityIndexChoices(models.TextChoices):
    """Equity index whose members we rebuild for sector analysis."""

    SPX = "SPX", _(message="S&P 500")
    CAC40 = "CAC40", _(message="CAC 40")
    NIKKEI225 = "NIKKEI225", _(message="Nikkei 225")

    @classmethod
    def from_label(cls, label: str) -> EquityIndexChoices:
        """Return the equity-index choice matching the given display label."""
        return get_choice_from_label(choices=cls, label=label)

    @classmethod
    def get_labels(cls) -> list[str]:
        """Display labels in declaration order."""
        return get_choice_labels(choices=cls)
