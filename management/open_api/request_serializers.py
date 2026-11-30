"""DRF request serializers for management API inputs."""

from datetime import date

from rest_framework import serializers
from rest_framework.fields import DateField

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

    def validate(self, attrs: dict[str, object]) -> dict[str, object]:
        """Validate end_date is greater than or equal to start_date."""
        # Usage of dict: DRF validated_data bag; keys are serializer field names.
        start_date_raw: object | None = attrs.get("start_date")
        end_date_raw: object | None = attrs.get("end_date")
        if (
            isinstance(start_date_raw, date)
            and isinstance(end_date_raw, date)
            and end_date_raw < start_date_raw
        ):
            raise serializers.ValidationError(
                detail="end_date must be greater than or equal to start_date.",
            )
        return attrs
