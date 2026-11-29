"""Central bank, meeting, STIR futures, and related data models."""

from datetime import date, datetime

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import (
    BaseLogModel,
    BaseModel,
    get_choice_from_label,
    get_choice_labels,
)
from market_overview.models.common import LocationChoices


class CentralBankChoices(models.TextChoices):
    """Major central banks tracked for meetings and key rates."""

    FRB = "FRB", _(message="Federal Reserve (FRB)")
    BOJ = "BOJ", _(message="Bank of Japan (BOJ)")
    ECB = "ECB", _(message="European Central Bank (ECB)")

    @classmethod
    def from_label(cls, label: str) -> CentralBankChoices:
        """Return the central-bank choice matching the given display label."""
        return get_choice_from_label(choices=cls, label=label)

    @classmethod
    def ordered(cls) -> list[CentralBankChoices]:
        """Ordered list of central bank choices."""
        order: list[str] = ["FRB", "ECB", "BOJ"]
        return [cls[value] for value in order]

    @classmethod
    def get_labels(cls) -> list[str]:
        """Display labels in 'ordered()' order."""
        return get_choice_labels(choices=cls)

    def get_location(self) -> LocationChoices:
        """Return the economic / market location associated with this central bank."""
        match self:
            case CentralBankChoices.FRB:
                return LocationChoices.US
            case CentralBankChoices.BOJ:
                return LocationChoices.JP
            case CentralBankChoices.ECB:
                return LocationChoices.EU


class CentralBankMeetingStatusChoices(models.TextChoices):
    """Lifecycle of a stored policy meeting for calendar vs key-rate ingest."""

    UPCOMING = "UPCOMING", _(message="Upcoming")
    OCCURRED = "OCCURRED", _(message="Occurred")
    RATES_INGESTED = "RATES_INGESTED", _(message="Rates ingested")


class CentralBankMeetingModel(BaseModel):
    """One scheduled policy meeting and its ingest status."""

    central_bank: models.CharField[str, str] = models.CharField(
        max_length=255,
        choices=CentralBankChoices.choices,
        help_text="Central bank that holds this policy meeting.",
    )
    date: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        help_text=(
            "Scheduled announcement time in UTC "
            "(local announcement time converted on ingest)."
        ),
    )
    status: models.CharField[str, str] = models.CharField(
        max_length=32,
        choices=CentralBankMeetingStatusChoices.choices,
        default=CentralBankMeetingStatusChoices.UPCOMING,
        help_text=(
            "Meeting progress: upcoming (not yet announced), occurred "
            "(announcement time passed but rates not stored yet), or rates "
            "ingested (decision-day key rates are stored for the display date)."
        ),
    )


class CentralBankDataModel(BaseModel):
    """One key-rate observation for a central bank on a calendar day."""

    cb_data_id: models.IntegerField[int | None, int | None] = models.IntegerField(
        default=None,
        null=True,
        blank=True,
        help_text="Fixed series id from the central-banks catalog file.",
    )
    central_bank: models.CharField[str, str] = models.CharField(
        max_length=255,
        choices=CentralBankChoices.choices,
        help_text="Central bank to which this data set belongs.",
    )
    short_name: models.CharField[str, str] = models.CharField(
        max_length=255,
        default="",
        help_text="Short series code (e.g. BOJ_MUTAN, ECB_Deposit).",
    )
    full_name: models.CharField[str, str] = models.CharField(
        max_length=255,
        help_text="Full series name shown in the UI.",
    )
    date: models.DateField[date, date] = models.DateField(
        help_text="Key-rate date (display calendar day, not a datetime).",
    )
    value: models.FloatField[float | None, float | None] = models.FloatField(
        null=True,
        blank=True,
        default=None,
        help_text="Key-rate level. Empty when the fetch found none.",
    )
    comment: models.TextField[str | None, str | None] = models.TextField(
        null=True,
        blank=True,
        default="",
        help_text="Optional note from fetching or saving this rate.",
    )


class StirFuturesNameChoices(models.TextChoices):
    """Short names for STIR futures families we track."""

    FF1M = "FF1M", _(message="1 Month Fed Funds STIR Futures")
    ESTR3M = "ESTR3M", _(message="3 Month ESTR Futures")
    MUTAN3M = "MUTAN3M", _(message="3 Month Mutan STIR Futures")


class StirFuturesSourceChoices(models.TextChoices):
    """Where we fetch STIR futures prices from."""

    YAHOO = "YAHOO", _(message="Yahoo Finance")
    TFX = "TFX", _(message="TFX")
    PDF = "PDF", _(message="PDF")


class StirFuturesModel(BaseModel):
    """One STIR futures price on a calendar day."""

    central_bank: models.CharField[str, str] = models.CharField(
        max_length=255,
        choices=CentralBankChoices.choices,
        help_text="Central bank to which this contract belongs.",
    )
    short_name: models.CharField[str, str] = models.CharField(
        max_length=255,
        choices=StirFuturesNameChoices.choices,
        help_text="Contract family short code (FF1M / ESTR3M / MUTAN3M).",
    )
    full_name: models.CharField[str, str] = models.CharField(
        max_length=255,
        help_text="Human-readable futures contract name.",
    )
    maturity: models.TextField[str | None, str | None] = models.TextField(
        blank=True,
        null=True,
        help_text="Contract maturity label (e.g. 26.03).",
    )
    first_accrual_date: models.DateField[date | None, date | None] = models.DateField(
        null=True,
        blank=True,
        default=None,
        help_text="First accrual date when the source provides one.",
    )
    last_accrual_date: models.DateField[date | None, date | None] = models.DateField(
        null=True,
        blank=True,
        default=None,
        help_text="Last accrual date when the source provides one.",
    )
    date: models.DateField[date, date] = models.DateField(
        help_text="Price date.",
    )
    price: models.FloatField[float | None, float | None] = models.FloatField(
        null=True,
        blank=True,
        default=None,
        help_text="Settled or last price. Empty when missing.",
    )
    source: models.CharField[str, str] = models.CharField(
        max_length=255,
        choices=StirFuturesSourceChoices.choices,
        help_text="Where we fetch this futures price from.",
    )
    comment: models.TextField[str | None, str | None] = models.TextField(
        null=True,
        blank=True,
        default="",
        help_text="Optional note from fetching or saving this price.",
    )


class StirFuturesPriceUpdateLogModel(BaseLogModel):
    """Change log for one STIR futures price update."""

    fk_name: str = "stir_futures"
    stir_futures: models.ForeignKey[StirFuturesModel, StirFuturesModel] = (
        models.ForeignKey(
            to="StirFuturesModel",
            on_delete=models.CASCADE,
            related_name="stir_futures_price_update_logs",
            help_text="STIR futures this price-update log belongs to.",
        )
    )
