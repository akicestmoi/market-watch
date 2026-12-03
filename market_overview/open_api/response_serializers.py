"""DRF response serializers for market overview API outputs."""

from rest_framework import serializers
from rest_framework.fields import (
    CharField,
    DateField,
    FloatField,
    IntegerField,
    ListField,
)

from core.open_api.serializers import (
    APIListSerializer,
    APIModelSerializer,
    APISerializer,
)
from market_overview.models.holidays import HolidayModel
from market_overview.models.market_prices import (
    AssetModel,
    MarketPriceModel,
    PriceUpdateLogModel,
)


class AssetNamesResponseSerializerItem(APISerializer):
    """Asset Names Response Serializer Item."""

    short_name: CharField = serializers.CharField()
    full_name: CharField = serializers.CharField()


class GetAssetNamesResponseSerializer(APIListSerializer):
    """Get Asset Names Response Serializer."""

    # djangorestframework-stubs: ListSerializer.child is invariant Field|BaseSerializer;
    # no stub types our concrete child without an override mismatch.
    child: AssetNamesResponseSerializerItem = (  # pyright: ignore[reportIncompatibleVariableOverride]
        AssetNamesResponseSerializerItem()
    )


class MarketPriceIngestionResponseSerializer(APISerializer):
    """Market Price Ingestion Response Serializer."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    asset_not_updated: ListField = serializers.ListField(child=serializers.CharField())
    asset_not_updated_holiday: ListField = serializers.ListField(
        child=serializers.CharField()
    )
    date: DateField = serializers.DateField()


class BatchPriceIngestionResponseSerializerItem(APISerializer):
    """Batch Price Ingestion Response Serializer Item."""

    short_name: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    error: CharField = serializers.CharField()
    asset_not_updated: ListField = serializers.ListField(child=serializers.CharField())
    asset_not_updated_holiday: ListField = serializers.ListField(
        child=serializers.CharField()
    )


class BatchPriceIngestionResponseSerializer(APISerializer):
    """Batch Price Ingestion Response Serializer."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    results: ListField = serializers.ListField(
        child=BatchPriceIngestionResponseSerializerItem()
    )


class AssetResponseSerializer(APIModelSerializer):
    """Asset Serializer."""

    # djangorestframework-stubs: nested Meta options are invariant vs Serializer.Meta; no alternate stub pattern found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Asset response serializer metadata."""

        model: type[AssetModel] = AssetModel
        fields: list[str] = [
            "asset_id",
            "short_name",
            "full_name",
            "asset_class",
            "location",
            "maturity",
            "asset_type",
            "ticker",
            "source",
        ]


class GetAssetWithoutPriceResponseSerializer(APISerializer):
    """Get Asset Without Price Response Serializer."""

    date: DateField = serializers.DateField()
    short_name: CharField = serializers.CharField()
    full_name: CharField = serializers.CharField()
    maturity: FloatField = serializers.FloatField()
    comment: CharField = serializers.CharField()


class MarketPriceResponseSerializer(APIModelSerializer):
    """Market Price Serializer with Asset information."""

    id: IntegerField = serializers.IntegerField(source="pk", read_only=True)
    asset: AssetResponseSerializer = AssetResponseSerializer(read_only=True)

    # djangorestframework-stubs: nested Meta options are invariant vs Serializer.Meta; no alternate stub pattern found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Market price response serializer metadata."""

        model: type[MarketPriceModel] = MarketPriceModel
        fields: list[str] = [
            "id",
            "date",
            "price",
            "comment",
            "asset",
        ]


class PriceUpdateLogResponseSerializer(APIModelSerializer):
    """Price Update Log Response Serializer."""

    # djangorestframework-stubs: nested Meta options are invariant vs Serializer.Meta; no alternate stub pattern found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Price update log response serializer metadata."""

        model: type[PriceUpdateLogModel] = PriceUpdateLogModel
        fields: list[str] = [
            "market_price_id",
            "logs",
        ]


class HolidayResponseSerializer(APIModelSerializer):
    """Holiday Response Serializer."""

    # djangorestframework-stubs: nested Meta options are invariant vs Serializer.Meta; no alternate stub pattern found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Holiday response serializer metadata."""

        model: type[HolidayModel] = HolidayModel
        fields: list[str] = [
            "date",
            "name",
            "location",
        ]


class DeleteAssetResponseSerializer(APISerializer):
    """Delete Asset Response Serializer."""

    message: CharField = serializers.CharField()


class DeleteHolidaysResponseSerializer(APISerializer):
    """Delete Holidays Response Serializer."""

    message: CharField = serializers.CharField()


class DeleteMarketPricesResponseSerializer(APISerializer):
    """Delete Market Prices Response Serializer."""

    message: CharField = serializers.CharField()
    deleted_count: IntegerField = serializers.IntegerField()


class MarkAsHolidayResponseSerializer(APISerializer):
    """Mark As Holiday Response Serializer."""

    message: CharField = serializers.CharField()
    updated_count: IntegerField = serializers.IntegerField()
    not_found: ListField = serializers.ListField(child=serializers.CharField())


class SectorAnalysisIngestionResultSerializer(APISerializer):
    """One equity-index result from a sector-analysis ingestion run."""

    date: CharField = serializers.CharField()
    equity_index: CharField = serializers.CharField()
    subsectors_upserted: IntegerField = serializers.IntegerField()
    names_missing_weight: ListField = serializers.ListField(
        child=serializers.CharField()
    )
    names_missing_return: ListField = serializers.ListField(
        child=serializers.CharField()
    )


class IngestSectorAnalysisResponseSerializer(APISerializer):
    """Sector-analysis ingestion response."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    results: ListField = serializers.ListField(
        child=SectorAnalysisIngestionResultSerializer()
    )


class GenerateBaseSingleNameCatalogResponseSerializer(APISerializer):
    """Single-name catalog seed response."""

    message: CharField = serializers.CharField()
    catalog_entries: IntegerField = serializers.IntegerField()


class SubsectorTopMoverResponseSerializer(APISerializer):
    """One company among the top contributors inside a subsector day."""

    company: CharField = serializers.CharField()
    ticker: CharField = serializers.CharField()
    weight: FloatField = serializers.FloatField()
    daily_return: FloatField = serializers.FloatField()
    contribution: FloatField = serializers.FloatField()


class SubsectorDailyMoveResponseSerializer(APISerializer):
    """One stored subsector day move from the sector-analysis table."""

    date: CharField = serializers.CharField()
    equity_index: CharField = serializers.CharField()
    sector: CharField = serializers.CharField()
    subsector: CharField = serializers.CharField()
    weight: FloatField = serializers.FloatField()
    daily_return: FloatField = serializers.FloatField()
    contribution: FloatField = serializers.FloatField()
    top_movers: SubsectorTopMoverResponseSerializer = (
        SubsectorTopMoverResponseSerializer(many=True)
    )


class EarningsIngestionResultSerializer(APISerializer):
    """Summary of one earnings watchlist ingest or refresh run for one index."""

    equity_index: CharField = serializers.CharField()
    companies_updated: IntegerField = serializers.IntegerField()
    tickers_failed: ListField = serializers.ListField(child=serializers.CharField())
    as_of: CharField = serializers.CharField(required=False)


class EarningsWatchlistRunResponseSerializer(APISerializer):
    """Shared response for earnings ingest (update, weights, roll) and refresh."""

    message: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    as_of: CharField = serializers.CharField()
    earnings_results: EarningsIngestionResultSerializer = (
        EarningsIngestionResultSerializer(many=True)
    )
    weight_results: EarningsIngestionResultSerializer = (
        EarningsIngestionResultSerializer(many=True)
    )
    tickers_failed: ListField = serializers.ListField(child=serializers.CharField())


class UpcomingEarningsInformationResponseSerializer(APISerializer):
    """Stored upcoming_* fields for one watchlist company."""

    announcement_datetime: CharField = serializers.CharField(allow_null=True)
    reporting_period_end: CharField = serializers.CharField(allow_null=True)
    eps_expected: FloatField = serializers.FloatField(allow_null=True)
    revenue_expected: FloatField = serializers.FloatField(allow_null=True)


class ReportedEarningsInformationResponseSerializer(APISerializer):
    """Stored current_* or previous_* fields for one watchlist company."""

    reporting_period_end: CharField = serializers.CharField(allow_null=True)
    eps: FloatField = serializers.FloatField(allow_null=True)
    eps_expected: FloatField = serializers.FloatField(allow_null=True)
    revenue_expected: FloatField = serializers.FloatField(allow_null=True)
    revenue: FloatField = serializers.FloatField(allow_null=True)
    operating_income: FloatField = serializers.FloatField(allow_null=True)
    gross_profit: FloatField = serializers.FloatField(allow_null=True)
    ebitda: FloatField = serializers.FloatField(allow_null=True)


class EarningsWatchlistCompanyResponseSerializer(APISerializer):
    """One stored earnings watchlist company in GET responses."""

    company: CharField = serializers.CharField()
    ticker: CharField = serializers.CharField()
    equity_index: CharField = serializers.CharField()
    weight_pct: FloatField = serializers.FloatField(allow_null=True)
    upcoming: UpcomingEarningsInformationResponseSerializer = (
        UpcomingEarningsInformationResponseSerializer()
    )
    current: ReportedEarningsInformationResponseSerializer = (
        ReportedEarningsInformationResponseSerializer()
    )
    previous: ReportedEarningsInformationResponseSerializer = (
        ReportedEarningsInformationResponseSerializer()
    )


class GetEarningsWatchlistResponseSerializer(APISerializer):
    """Stored earnings watchlist companies for one region."""

    location: CharField = serializers.CharField()
    companies: EarningsWatchlistCompanyResponseSerializer = (
        EarningsWatchlistCompanyResponseSerializer(many=True)
    )


class GetSectorAnalysisResponseSerializer(APISerializer):
    """Stored subsector day moves for one region and trading day."""

    location: CharField = serializers.CharField()
    date: CharField = serializers.CharField()
    equity_index: CharField = serializers.CharField()
    subsectors: SubsectorDailyMoveResponseSerializer = (
        SubsectorDailyMoveResponseSerializer(many=True)
    )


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
