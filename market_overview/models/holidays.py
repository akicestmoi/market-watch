"""Market holiday calendar models."""

from datetime import date

from django.db import models

from core.models import BaseModel
from market_overview.models.common import LocationChoices


class HolidayModel(BaseModel):
    """One market holiday on a calendar day for a location."""

    date: models.DateField[date, date] = models.DateField(
        help_text="Calendar day of the market holiday.",
    )
    name: models.CharField[str, str] = models.CharField(
        max_length=100,
        help_text="Holiday display name (e.g. New Year's Day).",
    )
    location: models.CharField[str, str] = models.CharField(
        max_length=100,
        choices=LocationChoices.choices,
        help_text="Market location for which this day is a holiday.",
    )
