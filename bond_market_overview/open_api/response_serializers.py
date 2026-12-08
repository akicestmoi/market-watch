"""DRF response serializers for bond auction and bond holder API outputs."""

from rest_framework import serializers
from rest_framework.fields import CharField, FloatField, IntegerField, ListField

from core.open_api.serializers import APISerializer


class BondAuctionResponseSerializer(APISerializer):
    """One stored bond auction in list responses."""

    location: CharField = serializers.CharField()
    auction_date: CharField = serializers.CharField()
    maturity_date: CharField = serializers.CharField()
    security_identifier: CharField = serializers.CharField()
    announced_tenor_label: CharField = serializers.CharField(allow_null=True)
    tenor_bucket: CharField = serializers.CharField()
    bond_type: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    announced_amount: FloatField = serializers.FloatField(allow_null=True)
    amount_bid: FloatField = serializers.FloatField(allow_null=True)
    amount_allotted: FloatField = serializers.FloatField(allow_null=True)
    stop_price: FloatField = serializers.FloatField(allow_null=True)
    average_price: FloatField = serializers.FloatField(allow_null=True)
    low_price: FloatField = serializers.FloatField(allow_null=True)
    stop_out_rate_pct: FloatField = serializers.FloatField(allow_null=True)
    realized_rate_pct: FloatField = serializers.FloatField(allow_null=True)
    low_rate_pct: FloatField = serializers.FloatField(allow_null=True)
    bid_to_cover: FloatField = serializers.FloatField(allow_null=True)
    yield_tail_bps: FloatField = serializers.FloatField(allow_null=True)


class BondAuctionIngestionResultResponseSerializer(APISerializer):
    """Per-location tallies from a bond-auction ingest run."""

    location: CharField = serializers.CharField()
    auctions_upserted: IntegerField = serializers.IntegerField()
    start_date: CharField = serializers.CharField()
    end_date: CharField = serializers.CharField()
    missing_bond_labels: ListField = serializers.ListField(
        child=serializers.CharField()
    )


class IngestBondAuctionsResponseSerializer(APISerializer):
    """Response body after a bond-auction ingest run."""

    message: CharField = serializers.CharField()
    start_date: CharField = serializers.CharField()
    end_date: CharField = serializers.CharField()
    results: BondAuctionIngestionResultResponseSerializer = (
        BondAuctionIngestionResultResponseSerializer(many=True)
    )


class GetBondAuctionsResponseSerializer(APISerializer):
    """Stored bond auctions for the requested filters."""

    auctions: BondAuctionResponseSerializer = BondAuctionResponseSerializer(many=True)


class BondHolderResponseSerializer(APISerializer):
    """One stored sovereign-debt holder amount in list responses."""

    location: CharField = serializers.CharField()
    reference_date: CharField = serializers.CharField()
    holder_type: CharField = serializers.CharField()
    instrument_type: CharField = serializers.CharField()
    amount: CharField = serializers.CharField()


class GetBondHoldersResponseSerializer(APISerializer):
    """Stored bond holders for the requested filters."""

    holders: BondHolderResponseSerializer = BondHolderResponseSerializer(many=True)


class BondHolderIngestionResultResponseSerializer(APISerializer):
    """Per-country tallies from a bond-holder ingest run."""

    location: CharField = serializers.CharField()
    holders_upserted: IntegerField = serializers.IntegerField()
    start_date: CharField = serializers.CharField()
    end_date: CharField = serializers.CharField()


class IngestBondHoldersResponseSerializer(APISerializer):
    """Response body after a bond-holder ingest run."""

    message: CharField = serializers.CharField()
    start_date: CharField = serializers.CharField()
    end_date: CharField = serializers.CharField()
    results: BondHolderIngestionResultResponseSerializer = (
        BondHolderIngestionResultResponseSerializer(many=True)
    )
