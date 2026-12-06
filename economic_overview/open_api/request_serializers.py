"""DRF request serializers for economic overview API inputs."""

from datetime import date

from rest_framework import serializers
from rest_framework.fields import BooleanField, CharField, ChoiceField, DateField

from core.open_api.fields import CommaSeparatedIntegerField
from core.open_api.serializers import APIListSerializer, APISerializer
from economic_overview.models.trade_ranking import TradeTypeChoices


class GetEconomicDataUpdateLogsSerializer(APISerializer):
    """Get Economic Data Update Logs Serializer."""

    period: DateField = serializers.DateField(required=False)
    ticker: CharField = serializers.CharField(required=False)


class LatestEconomicDataIngestionSerializer(APISerializer):
    """Latest Economic Data Ingestion Serializer."""

    update_schedule: BooleanField = serializers.BooleanField(
        required=False,
        default=True,
    )


class DayEconomicDataIngestionSerializer(APISerializer):
    """Ingest economic indicators scheduled to publish on one calendar day."""

    date: DateField = serializers.DateField(
        required=True,
        help_text="Publication calendar day (Europe/Paris) to ingest.",
    )
    update_schedule: BooleanField = serializers.BooleanField(
        required=False,
        default=True,
        help_text="Also roll publication schedules after ingesting.",
    )


class TradeRankingIngestionSerializer(APISerializer):
    """Trigger trade ranking ingest for one or both trade types."""

    trade_type: ChoiceField = serializers.ChoiceField(
        choices=TradeTypeChoices.choices,
        required=False,
        help_text=(
            "Which trade ranking family to ingest. Omit to ingest every trade type."
        ),
    )
    full_history: BooleanField = serializers.BooleanField(
        required=False,
        default=False,
        help_text="Scrape the full kept history window instead of only recent years.",
    )


class HistoricalEconomicDataIngestionSerializer(APISerializer):
    """Historical Economic Data Ingestion Serializer."""

    start_date: DateField = serializers.DateField(required=True)
    end_date: DateField = serializers.DateField(required=True)
    indicators: serializers.ListField = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
    )

    # Usage of dict: keys are incoming serializer field names; values are coerced field values.
    def validate(self, attrs: dict[str, object]) -> dict[str, object]:
        """Validate end_date is greater than or equal to start_date."""
        start_date_raw: object | None = attrs.get("start_date")
        end_date_raw: object | None = attrs.get("end_date")
        start_date: date | None = (
            start_date_raw if isinstance(start_date_raw, date) else None
        )
        end_date: date | None = end_date_raw if isinstance(end_date_raw, date) else None
        if (
            isinstance(start_date, date)
            and isinstance(end_date, date)
            and end_date < start_date
        ):
            raise serializers.ValidationError(
                detail="end_date must be greater than or equal to start_date.",
            )
        return attrs


class UpdatePublicationScheduleSerializer(APISerializer):
    """Update Publication Schedule Serializer."""

    indicator_names: serializers.ListField = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
        help_text="Indicator names to update. Omit or pass [] to update all.",
    )


class SyncNotSyncedIndicatorsSerializer(APISerializer):
    """Sync release calendars that are still marked not synced."""

    start_date: DateField = serializers.DateField(required=False)
    end_date: DateField = serializers.DateField(required=False)

    # Usage of dict: keys are incoming serializer field names; values are coerced field values.
    def validate(self, attrs: dict[str, object]) -> dict[str, object]:
        """Validate end_date is greater than or equal to start_date."""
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


class SpecificEconomicDataIngestionSerializerItem(APISerializer):
    """Specific Economic Data Ingestion Serializer Item."""

    indicator_name: CharField = serializers.CharField(required=True)
    periods: serializers.ListField = serializers.ListField(
        child=serializers.CharField(),
        required=True,
    )


class SpecificEconomicDataIngestionSerializer(APIListSerializer):
    """Specific Economic Data Ingestion Serializer."""

    # djangorestframework-stubs: ListSerializer.child is invariant Field|BaseSerializer;
    # no stub types our concrete child without an override mismatch.
    child: SpecificEconomicDataIngestionSerializerItem = (  # pyright: ignore[reportIncompatibleVariableOverride]
        SpecificEconomicDataIngestionSerializerItem()
    )


class ListEconomicDataSerializer(APISerializer):
    """List Economic Data Serializer."""

    indicator_names: serializers.ListField = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
    )
    period: CharField = serializers.CharField(required=False)


class DeleteEconomicDataSerializer(APISerializer):
    """Delete Economic Data Serializer."""

    ids: CommaSeparatedIntegerField = CommaSeparatedIntegerField(required=True)
