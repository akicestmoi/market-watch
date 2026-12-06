"""DRF response serializers for economic overview API outputs."""

from rest_framework import serializers
from rest_framework.fields import BooleanField, CharField, IntegerField

from core.open_api.serializers import APIModelSerializer, APISerializer
from economic_overview.models.economic_indicators import (
    EconomicDataModel,
    EconomicDataUpdateLogModel,
    EconomicIndicatorInformationModel,
)


class EconomicDataUpdateLogResponseSerializer(APIModelSerializer):
    """Economic Data Update Log Response Serializer."""

    # djangorestframework-stubs: nested Meta options are invariant vs Serializer.Meta; no alternate stub pattern found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Economic data update log response serializer metadata."""

        model: type[EconomicDataUpdateLogModel] = EconomicDataUpdateLogModel
        fields: list[str] = [
            "economic_data_id",
            "logs",
        ]


class UpdatePublicationScheduleResponseSerializer(APISerializer):
    """Update Publication Schedule Response Serializer."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    schedule_not_updated: serializers.ListField = serializers.ListField(
        child=serializers.CharField()
    )


class ScheduleNotSyncedIndicatorSerializer(APISerializer):
    """One indicator whose release calendar is still not synced."""

    full_name: CharField = serializers.CharField()
    location: CharField = serializers.CharField()
    # djangorestframework-stubs: field name "source" shadows Field.source; invariant in stubs.
    source: CharField = serializers.CharField()  # pyright: ignore[reportIncompatibleVariableOverride]
    is_hidden: BooleanField = serializers.BooleanField()
    schedule_sync_status: CharField = serializers.CharField()
    current_publication_date: CharField = serializers.CharField(allow_null=True)
    next_publication_date: CharField = serializers.CharField(allow_null=True)


class ListScheduleNotSyncedIndicatorsResponseSerializer(APISerializer):
    """Response listing indicators with a not-synced release calendar."""

    indicators: ScheduleNotSyncedIndicatorSerializer = (
        ScheduleNotSyncedIndicatorSerializer(many=True)
    )


class SyncNotSyncedIndicatorsResponseSerializer(APISerializer):
    """Not-synced indicators that were synced, and any that still failed."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    indicators: ScheduleNotSyncedIndicatorSerializer = (
        ScheduleNotSyncedIndicatorSerializer(many=True)
    )
    schedule_not_updated: serializers.ListField = serializers.ListField(
        child=serializers.CharField()
    )


class LatestEconomicDataIngestionResponseSerializer(APISerializer):
    """Latest Economic Data Ingestion Response Serializer."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    updated_indicators: serializers.ListField = serializers.ListField(
        child=serializers.CharField()
    )
    indicator_not_updated: serializers.ListField = serializers.ListField(
        child=serializers.CharField()
    )
    schedule_not_updated: serializers.ListField = serializers.ListField(
        child=serializers.CharField()
    )


class DayEconomicDataIngestionResponseSerializer(APISerializer):
    """Response after ingesting indicators due on one publication day."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    date: CharField = serializers.CharField()
    updated_indicators: serializers.ListField = serializers.ListField(
        child=serializers.CharField()
    )
    indicator_not_updated: serializers.ListField = serializers.ListField(
        child=serializers.CharField()
    )
    schedule_not_updated: serializers.ListField = serializers.ListField(
        child=serializers.CharField()
    )


class TradeRankingLocationResultSerializer(APISerializer):
    """One location result inside a trade ranking ingest report."""

    location: CharField = serializers.CharField()
    trade_type: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    upserted_count: IntegerField = serializers.IntegerField()
    message: CharField = serializers.CharField()


class TradeRankingIngestionResponseSerializer(APISerializer):
    """Trade ranking ingest report."""

    as_of: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    message: CharField = serializers.CharField()
    results: TradeRankingLocationResultSerializer = (
        TradeRankingLocationResultSerializer(many=True)
    )


class IndustryProfitabilityLocationResultSerializer(APISerializer):
    """One location result inside an industry profitability ingest report."""

    location: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    upserted_count: IntegerField = serializers.IntegerField()
    message: CharField = serializers.CharField()


class IndustryProfitabilityIngestionResponseSerializer(APISerializer):
    """Industry profitability ingest report."""

    as_of: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    message: CharField = serializers.CharField()
    results: IndustryProfitabilityLocationResultSerializer = (
        IndustryProfitabilityLocationResultSerializer(many=True)
    )


class MonthlyPublicationUpdateIndicatorResultSerializer(APISerializer):
    """Per-indicator result from a monthly publication-update run."""

    name: CharField = serializers.CharField()
    status: CharField = serializers.CharField()


class MonthlyPublicationUpdateResponseSerializer(APISerializer):
    """Monthly calendar-less publication update report."""

    as_of: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    message: CharField = serializers.CharField()
    checked: IntegerField = serializers.IntegerField()
    updated: serializers.ListField = serializers.ListField(
        child=serializers.CharField()
    )
    failed: serializers.ListField = serializers.ListField(child=serializers.CharField())
    results: MonthlyPublicationUpdateIndicatorResultSerializer = (
        MonthlyPublicationUpdateIndicatorResultSerializer(many=True)
    )


class SpecificEconomicDataIngestionResponseSerializerItem(APISerializer):
    """Specific Economic Data Ingestion Response Serializer Item."""

    indicator: CharField = serializers.CharField()
    period: CharField = serializers.CharField()


class SpecificEconomicDataIngestionResponseSerializer(APISerializer):
    """Specific Economic Data Ingestion Response Serializer."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    indicator_not_updated: serializers.ListField = serializers.ListField(
        child=SpecificEconomicDataIngestionResponseSerializerItem()
    )


class HistoricalEconomicDataIngestionResponseSerializer(APISerializer):
    """Historical Economic Data Ingestion Response Serializer."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    updated_indicators: serializers.ListField = serializers.ListField(
        child=serializers.CharField()
    )
    indicator_not_updated: serializers.ListField = serializers.ListField(
        child=SpecificEconomicDataIngestionResponseSerializerItem()
    )


class EconomicIndicatorInformationSerializer(APIModelSerializer):
    """Economic Indicator Information Serializer."""

    # djangorestframework-stubs: nested Meta options are invariant vs Serializer.Meta; no alternate stub pattern found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Economic indicator information serializer metadata."""

        model: type[EconomicIndicatorInformationModel] = (
            EconomicIndicatorInformationModel
        )
        fields: list[str] = [
            "full_name",
            "location",
            "category",
            "subcategory",
            "series_label",
            "technical_name",
            "frequency",
            "source",
            "ticker",
            "description",
            "source_url",
            "measure_type",
            "parent_series_label",
            "expansion_relation",
            "is_hidden",
            "publication_schedule_mode",
            "schedule_sync_status",
        ]


class EconomicDataResponseSerializer(APIModelSerializer):
    """Economic Data Response Serializer."""

    indicator: EconomicIndicatorInformationSerializer = (
        EconomicIndicatorInformationSerializer(read_only=True)
    )
    id: IntegerField = serializers.IntegerField(source="pk", read_only=True)

    # djangorestframework-stubs: nested Meta options are invariant vs Serializer.Meta; no alternate stub pattern found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Economic data response serializer metadata."""

        model: type[EconomicDataModel] = EconomicDataModel
        fields: list[str] = [
            "id",
            "indicator",
            "period",
            "data_value",
            "comment",
        ]


class DeleteEconomicDataResponseSerializer(APISerializer):
    """Delete Economic Data Response Serializer."""

    message: CharField = serializers.CharField()
    deleted_count: IntegerField = serializers.IntegerField()
