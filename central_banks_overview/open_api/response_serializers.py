"""DRF response serializers for central banks overview API outputs."""

from django.db.models import Model
from rest_framework import serializers
from rest_framework.fields import (
    CharField,
    ChoiceField,
    DateField,
    IntegerField,
    ListField,
)

from central_banks_overview.models import (
    CentralBankChoices,
    CentralBankDataModel,
    StirFuturesModel,
)
from core.open_api.serializers import APIModelSerializer, APISerializer


class CentralBankDataIngestionResponseItemSerializer(APISerializer):
    """Central Bank Data Ingestion Response Item Serializer."""

    data_name: CharField = serializers.CharField()
    date: DateField = serializers.DateField()


class CentralBankDataIngestionResponseSerializer(APISerializer):
    """Stir Futures Price Response Serializer."""

    message: CharField = serializers.CharField()
    updates: ListField = serializers.ListField(
        child=CentralBankDataIngestionResponseItemSerializer()
    )


class CentralBankDataResponseSerializer(APIModelSerializer):
    """Central Bank Data Response Serializer."""

    id: IntegerField = serializers.IntegerField(source="pk", read_only=True)

    # djangorestframework-stubs: nested Meta options are invariant vs Serializer.Meta; no alternate stub pattern found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Central bank data serializer metadata."""

        model: type[Model] = CentralBankDataModel
        fields: list[str] = [
            "id",
            "central_bank",
            "short_name",
            "full_name",
            "date",
            "value",
            "comment",
        ]


class CentralBankMeetingDatesResponseSerializer(APISerializer):
    """Central Bank Meeting Dates Response Serializer."""

    central_bank: ChoiceField = serializers.ChoiceField(
        choices=CentralBankChoices.choices
    )
    meeting_dates: ListField = serializers.ListField(child=serializers.DateTimeField())


class CentralBankMeetingDatesIngestionResponseSerializer(APISerializer):
    """Central Bank Meeting Dates Ingestion Response Serializer."""

    message: CharField = serializers.CharField()


class StirFuturesPriceIngestionResponseSerializer(APISerializer):
    """Stir Futures Price Response Serializer."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    stir_futures_updated: ListField = serializers.ListField(
        child=serializers.CharField()
    )
    scraped_count: IntegerField = serializers.IntegerField()
    ingested_count: IntegerField = serializers.IntegerField()
    date: DateField = serializers.DateField()


class StirFuturesPriceResponseSerializer(APIModelSerializer):
    """Stir Futures Price Response Serializer."""

    id: IntegerField = serializers.IntegerField(source="pk", read_only=True)

    # djangorestframework-stubs: nested Meta options are invariant vs Serializer.Meta; no alternate stub pattern found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """STIR futures price serializer metadata."""

        model: type[Model] = StirFuturesModel
        fields: list[str] = [
            "id",
            "central_bank",
            "full_name",
            "maturity",
            "first_accrual_date",
            "last_accrual_date",
            "date",
            "price",
            "source",
            "comment",
        ]


class MeetingProbabilitiesResponseSerializer(APISerializer):
    """Meeting Probabilities Response Serializer."""

    expected_rate_step: IntegerField = serializers.IntegerField()
    probabilities: ListField = serializers.ListField(child=serializers.FloatField())


class CentralBankProbabilityMatrixResponseSerializer(APISerializer):
    """Central Bank Probability Matrix Response Serializer."""

    central_bank: ChoiceField = serializers.ChoiceField(
        choices=CentralBankChoices.choices
    )
    meeting_dates: ListField = serializers.ListField(child=serializers.DateField())
    probability_matrix: ListField = serializers.ListField(
        child=MeetingProbabilitiesResponseSerializer()
    )


class DeleteStirFuturesPricesResponseSerializer(APISerializer):
    """Delete STIR Futures Prices Response Serializer."""

    message: CharField = serializers.CharField()
    deleted_count: IntegerField = serializers.IntegerField()


class DeleteCentralBankDataResponseSerializer(APISerializer):
    """Delete Central Bank Data Response Serializer."""

    message: CharField = serializers.CharField()
    deleted_count: IntegerField = serializers.IntegerField()
