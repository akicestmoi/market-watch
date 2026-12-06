"""ORM models for scheduled Beat tasks, runs, and operator delayed jobs."""

import uuid
from datetime import date, datetime

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel, OperationOutcomeChoices


class ScheduledTaskScheduleGroupChoices(models.TextChoices):
    """Beat schedule bucket shown on the Management Tasks panel."""

    DAILY_INGESTION = "daily_ingestion", _(message="Daily ingestion")
    WEEKLY_UPDATE = "weekly_update", _(message="Weekly update")
    MONTHLY_CLEANUP_AND_UPDATE = (
        "monthly_cleanup_and_update",
        _(message="Monthly cleanup and update"),
    )


class ScheduledTaskTypeChoices(models.TextChoices):
    """What kind of Beat work this task does."""

    INGESTION = "ingestion", _(message="Ingestion")
    UPDATE = "update", _(message="Update")
    CLEANUP = "cleanup", _(message="Cleanup")

    @classmethod
    def ordered(cls) -> list[ScheduledTaskTypeChoices]:
        """Sort order for the Tasks panel: ingestion, then update, then cleanup."""
        return [cls.INGESTION, cls.UPDATE, cls.CLEANUP]


class ScheduledTaskTagChoices(models.TextChoices):
    """Domain chip for a scheduled task run."""

    MARKET_PRICES = "market_prices", _(message="Market prices")
    ECONOMIC_DATA = "economic_data", _(message="Economic data")
    STIR = "stir", _(message="STIR")
    BOND_AUCTIONS = "bond_auctions", _(message="Bond auctions")
    BOND_HOLDERS = "bond_holders", _(message="Bond holders")
    SECTOR_ANALYSIS = "sector_analysis", _(message="Sector analysis")
    EARNINGS = "earnings", _(message="Earnings")
    HOLIDAYS = "holidays", _(message="Holidays")
    CENTRAL_BANKS = "central_banks", _(message="Central banks")
    INDUSTRY_PROFITABILITY = (
        "industry_profitability",
        _(message="Industry profitability"),
    )
    TRADE_RANKINGS = "trade_rankings", _(message="Trade rankings")
    MARKET_ANALYSIS = "market_analysis", _(message="Market analysis")
    ECONOMIC_ANALYSIS = "economic_analysis", _(message="Economic analysis")
    MANAGEMENT = "management", _(message="Management")

    @classmethod
    def ordered(cls) -> list[ScheduledTaskTagChoices]:
        """Domain sort order for the Tasks panel."""
        return [
            cls.MARKET_PRICES,
            cls.STIR,
            cls.ECONOMIC_DATA,
            cls.BOND_AUCTIONS,
            cls.BOND_HOLDERS,
            cls.SECTOR_ANALYSIS,
            cls.EARNINGS,
            cls.CENTRAL_BANKS,
            cls.HOLIDAYS,
            cls.INDUSTRY_PROFITABILITY,
            cls.TRADE_RANKINGS,
            cls.MARKET_ANALYSIS,
            cls.ECONOMIC_ANALYSIS,
            cls.MANAGEMENT,
        ]


class DelayedJobStatusChoices(models.TextChoices):
    """Lifecycle status for an operator-triggered delayed job."""

    PENDING = "pending", _(message="Pending")
    SUCCESS = "success", _(message="Success")
    FAILED = "failed", _(message="Failed")


class ScheduledTaskEvent(BaseModel):
    """One scheduled-tasks.json slot for the Tasks panel (cron or dependent)."""

    id: models.PositiveIntegerField[int, int] = models.PositiveIntegerField(
        primary_key=True,
        help_text="Stable id from scheduled_tasks.json.",
    )
    task_name: models.CharField[str, str] = models.CharField(
        max_length=255,
        help_text="Dotted Celery task path (for example market_overview.tasks.…).",
    )
    # Usage of dict: crontab parts from scheduled_tasks.json (hour/minute/…).
    schedule: models.JSONField = models.JSONField(
        null=True,
        blank=True,
        help_text=(
            "Celery Beat clock parts when this slot is on cron; "
            "empty when queued only after dependencies finish."
        ),
    )
    as_of_lag: models.PositiveSmallIntegerField[int | None, int | None] = (
        models.PositiveSmallIntegerField(
            null=True,
            blank=True,
            help_text=(
                "How many business days before today the Market Watch as-of is "
                "(1 is yesterday’s business day, 2 is the day before that)."
            ),
        )
    )
    # Usage of dict: list of other scheduled-task event ids this slot waits on.
    depends_on: models.JSONField = models.JSONField(
        default=list,
        blank=True,
        help_text=(
            "Other scheduled-task ids that must finish for the same as-of date "
            "before this one is queued (any result)."
        ),
    )
    display_name: models.CharField[str, str] = models.CharField(
        max_length=255,
        help_text="Title shown on the Tasks panel for this slot.",
    )
    description: models.TextField[str, str] = models.TextField(
        help_text="Short subtitle under the task name on the Tasks panel.",
    )
    tag: models.CharField[str, str] = models.CharField(
        max_length=64,
        choices=ScheduledTaskTagChoices.choices,
        help_text="Domain chip used to colour-code this task on the Tasks table.",
    )
    task_type: models.CharField[str, str] = models.CharField(
        max_length=32,
        choices=ScheduledTaskTypeChoices.choices,
        help_text="Whether this slot ingests, updates, or cleans up.",
    )
    schedule_group: models.CharField[str, str] = models.CharField(
        max_length=64,
        choices=ScheduledTaskScheduleGroupChoices.choices,
        help_text="Which Tasks-panel section this slot belongs to.",
    )

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Table options for scheduled-task events."""

        indexes: list[models.Index] = [
            models.Index(fields=["schedule_group", "id"]),
            models.Index(fields=["task_name"]),
        ]


class ScheduledTaskRun(BaseModel):
    """One recorded execution of a scheduled task."""

    event: models.ForeignKey[ScheduledTaskEvent | None, ScheduledTaskEvent | None] = (
        models.ForeignKey(
            to=ScheduledTaskEvent,
            on_delete=models.PROTECT,
            related_name="runs",
            null=True,
            blank=True,
            help_text="Scheduled-task slot this run belongs to.",
        )
    )
    celery_task_id: models.CharField[str | None, str | None] = models.CharField(
        max_length=255,
        unique=True,
        null=True,
        blank=True,
        help_text="Celery task id for this run when the worker has started it.",
    )
    as_of_date: models.DateField[date, date] = models.DateField(
        help_text=(
            "Market Watch calendar date this run is about "
            "(from the task payload when present)."
        ),
    )
    started_at: models.DateTimeField[datetime | None, datetime | None] = (
        models.DateTimeField(
            null=True,
            blank=True,
            help_text="UTC time when the worker started this run.",
        )
    )
    finished_at: models.DateTimeField[datetime | None, datetime | None] = (
        models.DateTimeField(
            null=True,
            blank=True,
            help_text=(
                "UTC time when this run finished (success, partial, skipped, or error)."
            ),
        )
    )
    outcome: models.CharField[str | None, str | None] = models.CharField(
        max_length=32,
        choices=OperationOutcomeChoices.choices,
        null=True,
        blank=True,
        help_text=("Operator-facing result: success, partial, skipped, or error."),
    )
    # Usage of dict: free-form task return / error payload for the details column.
    details: models.JSONField = models.JSONField(
        null=True,
        blank=True,
        help_text="JSON details: message, task return fields, or error text.",
    )

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Table options for scheduled task runs."""

        indexes: list[models.Index] = [
            models.Index(fields=["as_of_date", "event"]),
            models.Index(fields=["finished_at"]),
        ]


class DelayedJob(BaseModel):
    """One operator-triggered Celery job tracked for HTTP polling."""

    request_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        help_text="Public id returned on 202; clients poll with this value.",
    )
    celery_task_id: models.CharField[str | None, str | None] = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Celery task id assigned when the job was queued.",
    )
    task_name: models.CharField[str, str] = models.CharField(
        max_length=255,
        help_text="Dotted Celery task path for this delayed job.",
    )
    status: models.CharField[str, str] = models.CharField(
        max_length=32,
        choices=DelayedJobStatusChoices.choices,
        default=DelayedJobStatusChoices.PENDING,
        help_text="Pending until the worker finishes, then success or failure.",
    )
    # Usage of dict: original request kwargs / body snapshot for the operator.
    request_payload: models.JSONField = models.JSONField(
        null=True,
        blank=True,
        help_text="JSON snapshot of the arguments used to queue this job.",
    )
    # Usage of dict: task return value when the job succeeds.
    result_payload: models.JSONField = models.JSONField(
        null=True,
        blank=True,
        help_text="JSON result returned by the delayed task when it succeeds.",
    )
    error_message: models.TextField[str | None, str | None] = models.TextField(
        null=True,
        blank=True,
        help_text="Error text when the delayed job fails.",
    )
    started_at: models.DateTimeField[datetime | None, datetime | None] = (
        models.DateTimeField(
            null=True,
            blank=True,
            help_text="UTC time when the worker started this delayed job.",
        )
    )
    finished_at: models.DateTimeField[datetime | None, datetime | None] = (
        models.DateTimeField(
            null=True,
            blank=True,
            help_text="UTC time when this delayed job finished.",
        )
    )

    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Table options for delayed jobs."""

        indexes: list[models.Index] = [
            models.Index(fields=["status", "date_added"]),
            models.Index(fields=["finished_at"]),
        ]
