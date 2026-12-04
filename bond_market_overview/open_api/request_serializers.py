"""DRF request serializers for bond auction and bond holder API inputs."""

from datetime import date

from rest_framework import serializers
from rest_framework.fields import ChoiceField, DateField

from bond_market_overview.models.bond_holders import BondHolderInstrumentTypeChoices
from bond_market_overview.services.config import (
    BOND_AUCTION_LOCATIONS,
    BOND_HOLDER_LOCATIONS,
)
from core.open_api.serializers import APISerializer

_BOND_AUCTION_LOCATION_CHOICES: list[tuple[str, object]] = [
    (location.value, location.label) for location in BOND_AUCTION_LOCATIONS
]


class IngestBondAuctionsSerializer(APISerializer):
    """Ingest bond auctions for one as-of auction day."""

    date: DateField = serializers.DateField(
        required=True,
        help_text="Auction day to ingest (usually Market Watch as-of).",
    )
    location: ChoiceField = serializers.ChoiceField(
        choices=_BOND_AUCTION_LOCATION_CHOICES,
        required=False,
        allow_blank=True,
        allow_null=True,
    )


class IngestHistoricalBondAuctionsSerializer(APISerializer):
    """Ingest bond auctions over an inclusive auction-date window."""

    start_date: DateField = serializers.DateField(required=True)
    end_date: DateField = serializers.DateField(required=True)
    location: ChoiceField = serializers.ChoiceField(
        choices=_BOND_AUCTION_LOCATION_CHOICES,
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
        choices=_BOND_AUCTION_LOCATION_CHOICES,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    start_date: DateField = serializers.DateField(required=False)
    end_date: DateField = serializers.DateField(required=False)


_BOND_HOLDER_LOCATION_CHOICES: list[tuple[str, object]] = [
    (location.value, location.label) for location in BOND_HOLDER_LOCATIONS
]
_BOND_HOLDER_INSTRUMENT_CHOICES: list[tuple[str, object]] = [
    (instrument_type.value, instrument_type.label)
    for instrument_type in BondHolderInstrumentTypeChoices
]


class GetBondHoldersSerializer(APISerializer):
    """List stored bond holders filtered by location, instrument, and date window."""

    location: ChoiceField = serializers.ChoiceField(
        choices=_BOND_HOLDER_LOCATION_CHOICES,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    instrument_type: ChoiceField = serializers.ChoiceField(
        choices=_BOND_HOLDER_INSTRUMENT_CHOICES,
        required=False,
        allow_blank=True,
        allow_null=True,
    )
    start_date: DateField = serializers.DateField(required=False)
    end_date: DateField = serializers.DateField(required=False)


class IngestBondHoldersSerializer(APISerializer):
    """Ingest bond holders for the quarter that contains one date."""

    date: DateField = serializers.DateField(required=True)
    location: ChoiceField = serializers.ChoiceField(
        choices=_BOND_HOLDER_LOCATION_CHOICES,
        required=False,
        allow_blank=True,
        allow_null=True,
    )


class IngestHistoricalBondHoldersSerializer(APISerializer):
    """Ingest bond holders over an inclusive quarter-end window."""

    start_date: DateField = serializers.DateField(required=True)
    end_date: DateField = serializers.DateField(required=True)
    location: ChoiceField = serializers.ChoiceField(
        choices=_BOND_HOLDER_LOCATION_CHOICES,
        required=False,
        allow_blank=True,
        allow_null=True,
    )

    # Usage of dict: keys are incoming serializer field names; values are coerced field values.
    def validate(self, attrs: dict[str, object]) -> dict[str, object]:
        """Reject a window whose end date is before its start date."""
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
