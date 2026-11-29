"""DRF request serializers for central banks overview API inputs."""

from rest_framework import serializers
from rest_framework.fields import (
    BooleanField,
    CharField,
    ChoiceField,
    DateField,
    FileField,
    FloatField,
)

from central_banks_overview.models import CentralBankChoices
from core.open_api.fields import CommaSeparatedChoiceField, CommaSeparatedIntegerField
from core.open_api.serializers import APIListSerializer, APISerializer


class CentralBankBaseSerializer(APISerializer):
    """Central Bank Base Serializer."""

    central_banks: CommaSeparatedChoiceField = CommaSeparatedChoiceField(
        choices=CentralBankChoices.choices,
        enum_class=CentralBankChoices,
        required=False,
        allow_blank=True,
        allow_null=True,
    )


class CentralBankDataIngestionItemSerializer(APISerializer):
    """Central Bank Data Ingestion Item Serializer."""

    central_bank: ChoiceField = serializers.ChoiceField(
        choices=CentralBankChoices.choices
    )
    date: DateField = serializers.DateField()


class CentralBankDataIngestionSerializer(APIListSerializer):
    """Central Bank Data Ingestion Serializer."""

    # djangorestframework-stubs: ListSerializer.child is invariant Field|BaseSerializer;
    # djangorestframework-stubs: ListSerializer.child is invariant; no stub types our concrete child without an override mismatch.
    child: CentralBankDataIngestionItemSerializer = (  # pyright: ignore[reportIncompatibleVariableOverride]
        CentralBankDataIngestionItemSerializer(required=False)
    )


class ListCentralBankDataSerializer(CentralBankBaseSerializer):
    """List Central Bank Data Serializer."""

    date: DateField = serializers.DateField(required=False, allow_null=True)
    last_value: BooleanField = serializers.BooleanField(required=False, default=False)


class GetCentralBankMeetingDatesSerializer(CentralBankBaseSerializer):
    """Get Central Bank Meeting Dates Serializer."""

    pass


class StirFuturesPriceIngestionSerializer(APISerializer):
    """Stir Futures Price Ingestion Serializer."""

    date: DateField = serializers.DateField()


class EstrPriceIngestionViaPdfSerializer(APISerializer):
    """ESTR Price Ingestion via PDF Serializer."""

    pdf_file: FileField = serializers.FileField()
    date: DateField = serializers.DateField()


class ListStirFuturesPricesSerializer(CentralBankBaseSerializer):
    """List Stir Futures Prices Serializer."""

    date: DateField = serializers.DateField(required=False, allow_null=True)


class BulkUpdateStirFuturesPricesItemSerializer(APISerializer):
    """Bulk Update Stir Futures Prices Item Serializer."""

    date: DateField = serializers.DateField()
    short_name: CharField = serializers.CharField()
    maturity: CharField = serializers.CharField()
    price: FloatField = serializers.FloatField()
    logs: CharField = serializers.CharField(required=False)


class BulkUpdateStirFuturesPricesSerializer(APIListSerializer):
    """Bulk Update Stir Futures Prices Serializer."""

    # djangorestframework-stubs: ListSerializer.child is invariant Field|BaseSerializer;
    # djangorestframework-stubs: ListSerializer.child is invariant; no stub types our concrete child without an override mismatch.
    child: BulkUpdateStirFuturesPricesItemSerializer = (  # pyright: ignore[reportIncompatibleVariableOverride]
        BulkUpdateStirFuturesPricesItemSerializer()
    )


class CsvBulkUpdateStirFuturesPricesSerializer(APISerializer):
    """Csv Bulk Update Stir Futures Prices Serializer."""

    csv_file: FileField = serializers.FileField()


class GetCentralBankProbabilityMatrixSerializer(CentralBankBaseSerializer):
    """Get Central Bank Probability Matrix Serializer."""

    date: DateField = serializers.DateField()


class DeleteStirFuturesPricesSerializer(CentralBankBaseSerializer):
    """Delete STIR Futures Prices Serializer."""

    ids: CommaSeparatedIntegerField = CommaSeparatedIntegerField(
        required=False, allow_blank=True, allow_null=True
    )


class DeleteCentralBankDataSerializer(CentralBankBaseSerializer):
    """Delete Central Bank Data Serializer."""

    ids: CommaSeparatedIntegerField = CommaSeparatedIntegerField(
        required=False, allow_blank=True, allow_null=True
    )
