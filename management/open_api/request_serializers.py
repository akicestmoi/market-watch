"""DRF request serializers for management API inputs."""

from datetime import date
from typing import TypedDict

from rest_framework import serializers
from rest_framework.fields import DateField, IntegerField

from core.open_api.serializers import APISerializer


class IngestSerializer(APISerializer):
    """Ingest every Market Watch day feed for one calendar day."""

    date: DateField = serializers.DateField(
        required=True,
        help_text=(
            "Trading / publication day to ingest (usually Market Watch as-of, "
            "Paris previous business day)."
        ),
    )


class _IngestHistoricalValidatedAttrs(TypedDict):
    """Validated fields for 'IngestHistoricalSerializer'."""

    start_date: date
    end_date: date


class IngestHistoricalSerializer(APISerializer):
    """Ingest every Market Watch day feed for an inclusive calendar-day window."""

    start_date: DateField = serializers.DateField(
        required=True,
        help_text="First calendar day of the inclusive ingest window.",
    )
    end_date: DateField = serializers.DateField(
        required=True,
        help_text="Last calendar day of the inclusive ingest window.",
    )

    def validate(
        self,
        attrs: _IngestHistoricalValidatedAttrs,
    ) -> _IngestHistoricalValidatedAttrs:
        """Validate end_date is greater than or equal to start_date."""
        if attrs["end_date"] < attrs["start_date"]:
            raise serializers.ValidationError(
                detail="end_date must be greater than or equal to start_date.",
            )
        return attrs


class RunScheduledTaskSerializer(APISerializer):
    """Body for running one scheduled-task slot again."""

    event_id: IntegerField = serializers.IntegerField(
        required=True,
        help_text="Scheduled-task slot to run again.",
    )
    reporting_date: DateField = serializers.DateField(
        required=False,
        help_text=(
            "As-of date for a task that waits on other tasks. "
            "Clock-scheduled slots ignore it and use their stored lag."
        ),
    )


class ScheduledTaskRunsListSerializer(APISerializer):
    """Query params for listing scheduled task runs by Paris run date."""

    date: DateField = serializers.DateField(
        required=False,
        help_text=(
            "Paris calendar day the tasks ran on. "
            "Defaults to today's Paris date when omitted."
        ),
    )
    event_id: IntegerField = serializers.IntegerField(
        required=False,
        help_text=(
            "Optional scheduled-task slot id. When set, only runs for that "
            "slot are returned."
        ),
    )
