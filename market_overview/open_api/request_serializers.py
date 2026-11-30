"""DRF request serializers for market overview API inputs."""

from datetime import date

from rest_framework import serializers
from rest_framework.fields import (
    BooleanField,
    CharField,
    ChoiceField,
    DateField,
    FileField,
    FloatField,
    IntegerField,
)

from core.open_api.fields import CommaSeparatedIntegerField
from core.open_api.serializers import APIListSerializer, APISerializer
from market_overview.models.common import EquityIndexChoices, LocationChoices
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetTypeChoices,
    PriceSourceChoices,
)


class MonthListField(CommaSeparatedIntegerField):
    """CSV of calendar months (1–12) with a month-specific error message."""

    def to_internal_value(self, data: object) -> list[int] | None:
        """Validate month tokens; map integer errors to 'Invalid month.'."""
        if not isinstance(data, str):
            raise serializers.ValidationError(detail="Invalid month.")
        try:
            return super().to_internal_value(data=data)
        except serializers.ValidationError as exc:
            messages: list[str] = (
                [str(message) for message in exc.detail]
                if isinstance(exc.detail, list)
                else [str(exc.detail)]
            )
            if any("integer" in str(message).lower() for message in messages):
                raise serializers.ValidationError(detail="Invalid month.") from exc
            raise


class BaseAssetSerializer(APISerializer):
    """Base Asset Serializer."""

    short_name: CharField = serializers.CharField()


class GetAssetNamesSerializer(APISerializer):
    """Get Asset Names Serializer."""

    asset_class: ChoiceField = serializers.ChoiceField(
        choices=AssetClassChoices.choices,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    asset_type: ChoiceField = serializers.ChoiceField(
        choices=AssetTypeChoices.choices,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    location: ChoiceField = serializers.ChoiceField(
        choices=LocationChoices.choices,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    # djangorestframework-stubs: field name "source" shadows Field.source; invariant in stubs.
    source: ChoiceField = serializers.ChoiceField(  # pyright: ignore[reportIncompatibleVariableOverride]
        choices=PriceSourceChoices.choices,
        required=False,
        allow_blank=True,
        allow_null=True,
    )


class MarketPriceIngestionSerializer(APISerializer):
    """Market Price Ingestion Serializer."""

    date: DateField = serializers.DateField()


class BatchPriceIngestionItemSerializer(APISerializer):
    """Batch Price Ingestion Item Serializer."""

    short_name: CharField = serializers.CharField()
    start_date: DateField = serializers.DateField()
    end_date: DateField = serializers.DateField(required=False)

    # Usage of dict: keys are incoming serializer field names; values are coerced field values.
    def validate(self, attrs: dict[str, object]) -> dict[str, object]:
        """Validate end_date is greater than start_date."""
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


class BatchPriceIngestionSerializer(APIListSerializer):
    """Batch Price Ingestion Serializer."""

    # djangorestframework-stubs: ListSerializer.child is invariant Field|BaseSerializer;
    # no stub types our concrete child without an override mismatch.
    child: BatchPriceIngestionItemSerializer = (  # pyright: ignore[reportIncompatibleVariableOverride]
        BatchPriceIngestionItemSerializer()
    )

    # Usage of dict: keys are incoming serializer field names; values are coerced field values.
    def validate(self, attrs: dict[str, object]):
        """Validate list is not empty."""
        if not attrs:
            raise serializers.ValidationError(detail="List cannot be empty.")
        return attrs


class GetMarketPriceSerializer(APISerializer):
    """Get Market Price Serializer."""

    date: DateField = serializers.DateField()
    short_name: CharField = serializers.CharField()


class ListMarketPricesSerializer(APISerializer):
    """List Market Prices Serializer."""

    date: DateField = serializers.DateField()


class GetPriceUpdateLogsSerializer(APISerializer):
    """Get Price Update Logs Serializer."""

    price_date: DateField = serializers.DateField(required=False)
    short_name: CharField = serializers.CharField(required=False)


class GetAssetsWithoutPricesSerializer(APISerializer):
    """Get Assets Without Prices Serializer."""

    start_date: DateField = serializers.DateField(required=False)
    end_date: DateField = serializers.DateField(required=False)
    include_holidays: BooleanField = serializers.BooleanField(required=False)


class BulkUpdateAssetsPricesItemSerializer(APISerializer):
    """Bulk Update Assets Prices Item Serializer."""

    short_name: CharField = serializers.CharField()
    date: DateField = serializers.DateField()
    price: FloatField = serializers.FloatField()
    logs: CharField = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )


class BulkUpdateAssetsPricesSerializer(APIListSerializer):
    """Bulk Update list-level validation (cross-item checks)."""

    # djangorestframework-stubs: ListSerializer.child is invariant Field|BaseSerializer;
    # no stub types our concrete child without an override mismatch.
    child: BulkUpdateAssetsPricesItemSerializer = (  # pyright: ignore[reportIncompatibleVariableOverride]
        BulkUpdateAssetsPricesItemSerializer()
    )


class CsvBulkUpdateAssetsPricesSerializer(APISerializer):
    """Csv Bulk Update Assets Prices Serializer."""

    csv_file: FileField = serializers.FileField()


class IngestHolidaysSerializer(APISerializer):
    """Ingest Holidays Serializer."""

    date: DateField = serializers.DateField(required=False)
    location: ChoiceField = serializers.ChoiceField(
        choices=LocationChoices.choices, required=False
    )


class ListHolidaysSerializer(APISerializer):
    """List Holidays Serializer."""

    location: ChoiceField = serializers.ChoiceField(
        choices=LocationChoices.choices, required=False
    )
    year: IntegerField = serializers.IntegerField(required=False)
    months: MonthListField = MonthListField(
        required=False,
        allow_blank=True,
        allow_null=True,
        min_value=1,
        max_value=12,
    )


class DeleteHolidaysSerializer(APISerializer):
    """Delete Holidays Serializer."""

    date: DateField = serializers.DateField()


class DeleteMarketPricesSerializer(APISerializer):
    """Delete Market Prices Serializer."""

    ids: CommaSeparatedIntegerField = CommaSeparatedIntegerField(
        required=False, allow_blank=True, allow_null=True
    )


class MarkAsHolidayItemSerializer(APISerializer):
    """Mark As Holiday Item Serializer."""

    short_name: CharField = serializers.CharField(required=True)
    date: DateField = serializers.DateField(required=True)


class MarkAsHolidaySerializer(APIListSerializer):
    """Mark As Holiday Serializer - list of short_name and date pairs."""

    # djangorestframework-stubs: ListSerializer.child is invariant Field|BaseSerializer;
    # no stub types our concrete child without an override mismatch.
    child: MarkAsHolidayItemSerializer = (  # pyright: ignore[reportIncompatibleVariableOverride]
        MarkAsHolidayItemSerializer()
    )

    # Usage of dict: keys are incoming serializer field names; values are coerced field values.
    def validate(self, attrs: dict[str, object]):
        """Validate list is not empty."""
        if not attrs:
            raise serializers.ValidationError(detail="List cannot be empty.")
        return attrs


class IngestSectorAnalysisSerializer(APISerializer):
    """Ingest sector-analysis subsector day moves for one trading day."""

    date: DateField = serializers.DateField(required=True)
    equity_index: ChoiceField = serializers.ChoiceField(
        choices=EquityIndexChoices.choices,
        required=False,
        allow_blank=True,
        allow_null=True,
    )


class IngestHistoricalSectorAnalysisSerializer(APISerializer):
    """Ingest sector-analysis subsector day moves for a date window."""

    start_date: DateField = serializers.DateField(required=True)
    end_date: DateField = serializers.DateField(required=True)
    equity_index: ChoiceField = serializers.ChoiceField(
        choices=EquityIndexChoices.choices,
        required=False,
        allow_blank=True,
        allow_null=True,
    )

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


# Usage of tuple: DRF ChoiceField choices are (stored value, display label) pairs.
_SECTOR_ANALYSIS_LOCATION_CHOICES: list[tuple[str, object]] = [
    (LocationChoices.US.value, LocationChoices.US.label),
    (LocationChoices.FR.value, LocationChoices.FR.label),
    (LocationChoices.JP.value, LocationChoices.JP.label),
]


class GetSectorAnalysisSerializer(APISerializer):
    """Get stored subsector day moves for one region and trading day."""

    date: DateField = serializers.DateField(required=True)
    location: ChoiceField = serializers.ChoiceField(
        choices=_SECTOR_ANALYSIS_LOCATION_CHOICES,
        required=True,
    )


class IngestEarningsWatchlistSerializer(APISerializer):
    """Ingest earnings watchlist: update, refresh weights, and T+1 roll."""

    equity_index: ChoiceField = serializers.ChoiceField(
        choices=EquityIndexChoices.choices,
        required=False,
        allow_blank=True,
        allow_null=True,
    )


class RefreshEarningsWatchlistSerializer(APISerializer):
    """Refresh earnings watchlist: update upcoming and weights (no roll)."""

    as_of: DateField = serializers.DateField(required=False)
    equity_index: ChoiceField = serializers.ChoiceField(
        choices=EquityIndexChoices.choices,
        required=False,
        allow_blank=True,
        allow_null=True,
    )


class GetEarningsWatchlistSerializer(APISerializer):
    """Get stored earnings watchlist companies for one region."""

    location: ChoiceField = serializers.ChoiceField(
        choices=_SECTOR_ANALYSIS_LOCATION_CHOICES,
        required=True,
    )


class IngestBondAuctionsSerializer(APISerializer):
    """Ingest bond auctions for one as-of auction day."""

    date: DateField = serializers.DateField(
        required=True,
        help_text="Auction day to ingest (usually Market Watch as-of).",
    )
    location: ChoiceField = serializers.ChoiceField(
        choices=_SECTOR_ANALYSIS_LOCATION_CHOICES,
        required=False,
        allow_blank=True,
        allow_null=True,
    )


class IngestHistoricalBondAuctionsSerializer(APISerializer):
    """Ingest bond auctions over an inclusive auction-date window."""

    start_date: DateField = serializers.DateField(required=True)
    end_date: DateField = serializers.DateField(required=True)
    location: ChoiceField = serializers.ChoiceField(
        choices=_SECTOR_ANALYSIS_LOCATION_CHOICES,
        required=False,
        allow_blank=True,
        allow_null=True,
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


class GetBondAuctionsSerializer(APISerializer):
    """List stored bond auctions filtered by location and optional date window."""

    location: ChoiceField = serializers.ChoiceField(
        choices=_SECTOR_ANALYSIS_LOCATION_CHOICES,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    start_date: DateField = serializers.DateField(required=False)
    end_date: DateField = serializers.DateField(required=False)
