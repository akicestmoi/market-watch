"""API views for market price ingestion and queries."""

import logging
from datetime import date
from typing import NotRequired, TypedDict

from django.core.files.uploadedfile import UploadedFile
from rest_framework import status
from rest_framework.response import Response

from core.models import OperationOutcomeChoices
from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    ConflictOpenApiResponse,
    CreatedOpenApiResponse,
    NotFoundOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.services.locks import acquire_redis_lock
from core.views import BaseAPIView
from market_overview.models.market_prices import MarketPriceModel
from market_overview.open_api.request_serializers import (
    BatchPriceIngestionSerializer,
    BulkUpdateAssetsPricesSerializer,
    CsvBulkUpdateAssetsPricesSerializer,
    DeleteMarketPricesSerializer,
    GetAssetsWithoutPricesSerializer,
    GetMarketPriceSerializer,
    IngestMissingPricesSerializer,
    ListMarketPricesSerializer,
    MarkAsHolidaySerializer,
    MarketPriceIngestionSerializer,
)
from market_overview.open_api.response_serializers import (
    BatchPriceIngestionResponseSerializer,
    DeleteMarketPricesResponseSerializer,
    GetAssetWithoutPriceResponseSerializer,
    IngestMissingPricesResponseSerializer,
    MarkAsHolidayResponseSerializer,
    MarketPriceIngestionResponseSerializer,
    MarketPriceResponseSerializer,
)
from market_overview.services.market_data import (
    AssetWithoutPrice,
    BulkUpdateAssetsPricesItem,
    MarkAsHolidayItem,
    MarkAsHolidayResult,
    bulk_update_assets_prices,
    bulk_update_assets_prices_from_csv,
    delete_market_prices,
    get_all_asset_prices_for_date,
    get_assets_without_prices,
    mark_prices_as_holiday,
)
from market_overview.services.price_ingestion import (
    BatchPriceIngestionItem,
    BatchPriceIngestionResult,
    IngestionNotUpdatedResult,
    MarketData,
    MissingPriceIngestionResult,
    batch_ingest_specific_asset_market_prices,
    get_lock_key_for_market_price_ingestion,
    get_market_data,
    ingest_assets_missing_prices,
    ingest_market_data,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class _MarketPriceIngestionValidatedData(TypedDict):
    """Validated data for 'MarketPriceIngestionSerializer'."""

    date: date


class IngestMarketPricesView(BaseAPIView):
    """Ingest Market Prices APIView."""

    @open_api(
        tags=[ApiTags.ASSET_PRICES],
        summary="Ingest Market Prices",
        description="Ingest market prices gathered from various sources for a specific date. This endpoint scrapes data from multiple sources and stores it in the database.",
        request_serializer=MarketPriceIngestionSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=MarketPriceIngestionResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="Date is required"),
            ConflictOpenApiResponse(
                message="Market price ingestion is already in progress for this date."
            ),
        ],
    )
    def post(self, validated_data: _MarketPriceIngestionValidatedData) -> Response:
        """Ingest market prices gathered from various sources."""
        price_date: date = validated_data["date"]

        logger.info(msg=f"Ingesting market data for date: {price_date}")
        with acquire_redis_lock(
            key=get_lock_key_for_market_price_ingestion(price_date=price_date),
            locked_detail="Market price ingestion is already in progress for "
            f"{price_date.isoformat()}.",
        ):
            prices_to_ingest: list[MarketData] = get_market_data(target_date=price_date)
            ingestion_result: IngestionNotUpdatedResult = ingest_market_data(
                market_data=prices_to_ingest
            )
        asset_not_updated: list[str] = ingestion_result["asset_not_updated"]
        asset_not_updated_holiday: list[str] = ingestion_result[
            "asset_not_updated_holiday"
        ]
        return Response(
            data=get_serializer_payload(
                serializer=MarketPriceIngestionResponseSerializer(
                    instance={
                        "message": "Market prices successfully ingested",
                        "asset_not_updated": asset_not_updated,
                        "asset_not_updated_holiday": asset_not_updated_holiday,
                        "date": price_date,
                        "status": (
                            OperationOutcomeChoices.PARTIAL.value
                            if asset_not_updated or asset_not_updated_holiday
                            else OperationOutcomeChoices.SUCCESS.value
                        ),
                    },
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class _BatchIngestMarketPricesItemValidatedData(TypedDict):
    """Validated data for one item of 'BatchPriceIngestionSerializer'."""

    short_name: str
    start_date: date
    end_date: NotRequired[date | None]


class BatchIngestMarketPricesView(BaseAPIView):
    """Batch Ingest Market Prices APIView."""

    @open_api(
        tags=[ApiTags.ASSET_PRICES],
        summary="Batch Ingest Market Prices",
        description="Ingest market prices for specific assets over target periods. This endpoint scrapes historical data for multiple assets.",
        request_serializer=BatchPriceIngestionSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=BatchPriceIngestionResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="List cannot be empty. | "
                "end_date must be greater than or equal to start_date."
            )
        ],
    )
    def post(
        self, validated_data: list[_BatchIngestMarketPricesItemValidatedData]
    ) -> Response:
        """Ingest market prices for specific assets over target periods."""
        batch_ingestion_items: list[BatchPriceIngestionItem] = [
            BatchPriceIngestionItem(
                short_name=item["short_name"],
                start_date=item["start_date"],
                end_date=item.get("end_date"),
            )
            for item in validated_data
        ]

        results: list[BatchPriceIngestionResult] = (
            batch_ingest_specific_asset_market_prices(
                batch_ingestion_items=batch_ingestion_items
            )
        )
        return Response(
            data=get_serializer_payload(
                serializer=BatchPriceIngestionResponseSerializer(
                    instance={
                        "message": "Asset prices ingestion completed",
                        "results": results,
                        "status": (
                            OperationOutcomeChoices.PARTIAL.value
                            if any(
                                result["status"] != OperationOutcomeChoices.SUCCESS
                                for result in results
                            )
                            else OperationOutcomeChoices.SUCCESS.value
                        ),
                    },
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class _GetMarketPriceValidatedData(TypedDict):
    """Validated data for 'GetMarketPriceSerializer'."""

    date: date
    short_name: str


class _DeleteMarketPricesValidatedData(TypedDict, total=False):
    """Validated data for 'DeleteMarketPricesSerializer'."""

    ids: list[int] | None


class GetMarketPriceView(BaseAPIView):
    """Get Market Price APIView."""

    @open_api(
        tags=[ApiTags.ASSET_PRICES],
        summary="Get Market Price",
        description="Get market price for a specific asset and date.",
        request_serializer=GetMarketPriceSerializer,
        response=OkOpenApiResponse(response_serializer=MarketPriceResponseSerializer),
        error_responses=[
            BadRequestOpenApiResponse(
                message="date is required | short_name is required"
            ),
            NotFoundOpenApiResponse(message="Market price not found"),
        ],
    )
    def get(self, validated_data: _GetMarketPriceValidatedData) -> Response:
        """Get or list all market prices."""
        price_date: date = validated_data["date"]
        short_name: str = validated_data["short_name"]

        asset: MarketPriceModel = MarketPriceModel.objects.get(
            date=price_date, asset__short_name=short_name
        )
        return Response(
            data=get_serializer_payload(
                serializer=MarketPriceResponseSerializer(instance=asset)
            ),
            status=status.HTTP_200_OK,
        )

    @open_api(
        tags=[ApiTags.ASSET_PRICES],
        summary="Delete Market Prices",
        description="Delete market prices by IDs.",
        request_serializer=DeleteMarketPricesSerializer,
        response=OkOpenApiResponse(
            response_serializer=DeleteMarketPricesResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="IDs must be comma-separated integers.")
        ],
    )
    def delete(self, validated_data: _DeleteMarketPricesValidatedData) -> Response:
        """Delete market prices by IDs."""
        ids: list[int] = validated_data.get("ids") or []

        deleted_count: int = delete_market_prices(ids=ids)
        return Response(
            data=get_serializer_payload(
                serializer=DeleteMarketPricesResponseSerializer(
                    instance={
                        "message": "Market prices successfully deleted.",
                        "deleted_count": deleted_count,
                    },
                )
            ),
            status=status.HTTP_200_OK,
        )


class _ListMarketPricesValidatedData(TypedDict):
    """Validated data for 'ListMarketPricesSerializer'."""

    date: date


class ListMarketPricesView(BaseAPIView):
    """List Market Prices APIView."""

    @open_api(
        tags=[ApiTags.ASSET_PRICES],
        summary="List Market Prices",
        description="List all market prices for a specific date.",
        request_serializer=ListMarketPricesSerializer,
        response=OkOpenApiResponse(response_serializer=MarketPriceResponseSerializer),
        error_responses=[BadRequestOpenApiResponse(message="date is required")],
    )
    def get(self, validated_data: _ListMarketPricesValidatedData) -> Response:
        """List all market prices for a specific date."""
        price_date: date = validated_data["date"]

        market_prices: list[MarketPriceModel] = get_all_asset_prices_for_date(
            price_date=price_date
        )
        return Response(
            data=get_serializer_payload(
                serializer=MarketPriceResponseSerializer(
                    instance=market_prices, many=True
                )
            ),
            status=status.HTTP_200_OK,
        )


class _GetAssetsWithoutPricesValidatedData(TypedDict, total=False):
    """Validated data for 'GetAssetsWithoutPricesSerializer'."""

    start_date: date
    end_date: date
    include_holidays: bool


class GetAssetsWithoutPricesView(BaseAPIView):
    """Get Assets Without Prices APIView."""

    @open_api(
        tags=[ApiTags.ASSET_PRICES],
        summary="Get Assets Without Prices",
        description="Get assets without prices.",
        request_serializer=GetAssetsWithoutPricesSerializer,
        response=OkOpenApiResponse(
            response_serializer=GetAssetWithoutPriceResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="end_date must be greater than or equal to start_date."
            )
        ],
    )
    def get(self, validated_data: _GetAssetsWithoutPricesValidatedData) -> Response:
        """Get assets without prices."""
        start_date: date | None = validated_data.get("start_date")
        end_date: date | None = validated_data.get("end_date")
        include_holidays: bool = validated_data.get("include_holidays", False)
        assets_without_prices: list[AssetWithoutPrice] = get_assets_without_prices(
            start_date=start_date,
            end_date=end_date,
            include_holidays=include_holidays,
        )
        return Response(
            data=get_serializer_payload(
                serializer=GetAssetWithoutPriceResponseSerializer(
                    instance=assets_without_prices,
                    many=True,
                )
            ),
            status=status.HTTP_200_OK,
        )


class _IngestMissingPricesValidatedData(TypedDict, total=False):
    """Validated data for 'IngestMissingPricesSerializer'."""

    start_date: date
    end_date: date


class IngestMissingPricesView(BaseAPIView):
    """Ingest prices only for assets that are still missing one."""

    @open_api(
        tags=[ApiTags.ASSET_PRICES],
        summary="Ingest Missing Prices",
        description=(
            "List assets that are still missing a price, then scrape only those. "
            "Holiday rows are left alone. Omit both dates to cover every missing "
            "price; pass one or both to limit the window."
        ),
        request_serializer=IngestMissingPricesSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=IngestMissingPricesResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="end_date must be greater than or equal to start_date."
            )
        ],
    )
    def post(self, validated_data: _IngestMissingPricesValidatedData) -> Response:
        """Scrape prices for assets that are still missing one in the window."""
        result: MissingPriceIngestionResult = ingest_assets_missing_prices(
            start_date=validated_data.get("start_date"),
            end_date=validated_data.get("end_date"),
        )
        return Response(
            data=get_serializer_payload(
                serializer=IngestMissingPricesResponseSerializer(instance=result)
            ),
            status=status.HTTP_201_CREATED,
        )


class _BulkUpdateAssetsPricesItemValidatedData(TypedDict):
    """Validated data for one item of 'BulkUpdateAssetsPricesSerializer'."""

    short_name: str
    date: date
    price: float
    logs: NotRequired[str | None]


class BulkUpdateAssetsPricesView(BaseAPIView):
    """Bulk Update Assets Prices APIView."""

    @open_api(
        tags=[ApiTags.ASSET_PRICES],
        summary="Bulk Update Assets Prices",
        description="Bulk update assets prices.",
        request_serializer=BulkUpdateAssetsPricesSerializer,
        response=OkOpenApiResponse(response_serializer=MarketPriceResponseSerializer),
        error_responses=[
            BadRequestOpenApiResponse(
                message="short_name is required | date is required | price is required"
            ),
            NotFoundOpenApiResponse(message="Market price not found"),
        ],
    )
    def patch(
        self, validated_data: list[_BulkUpdateAssetsPricesItemValidatedData]
    ) -> Response:
        """Bulk update assets prices."""
        updates: list[BulkUpdateAssetsPricesItem] = [
            BulkUpdateAssetsPricesItem(
                short_name=item["short_name"],
                date=item["date"],
                price=item["price"],
                logs=item.get("logs"),
            )
            for item in validated_data
        ]

        updated_prices: list[MarketPriceModel] = bulk_update_assets_prices(
            updates=updates
        )
        return Response(
            data=get_serializer_payload(
                serializer=MarketPriceResponseSerializer(
                    instance=updated_prices, many=True
                )
            ),
            status=status.HTTP_200_OK,
        )


class _CsvBulkUpdateAssetsPricesValidatedData(TypedDict):
    """Validated data for 'CsvBulkUpdateAssetsPricesSerializer'."""

    csv_file: UploadedFile[bytes]


class CsvBulkUpdateAssetsPricesView(BaseAPIView):
    """Bulk Update Assets Prices from CSV APIView."""

    @open_api(
        tags=[ApiTags.ASSET_PRICES],
        summary="Bulk Update Assets Prices from CSV",
        description="Bulk update assets prices from a CSV file.",
        request_serializer=CsvBulkUpdateAssetsPricesSerializer,
        response=OkOpenApiResponse(response_serializer=MarketPriceResponseSerializer),
        error_responses=[
            BadRequestOpenApiResponse(
                message="Invalid request data. Please check your input."
            ),
            NotFoundOpenApiResponse(message="Market price not found"),
        ],
    )
    def post(self, validated_data: _CsvBulkUpdateAssetsPricesValidatedData) -> Response:
        """Bulk update assets prices from a CSV file."""
        uploaded_file: UploadedFile[bytes] = validated_data["csv_file"]
        csv_file_bytes: bytes = uploaded_file.read()
        updated_prices: list[MarketPriceModel] = bulk_update_assets_prices_from_csv(
            csv_file=csv_file_bytes
        )
        return Response(
            data=get_serializer_payload(
                serializer=MarketPriceResponseSerializer(
                    instance=updated_prices, many=True
                )
            ),
            status=status.HTTP_200_OK,
        )


class _MarkAsHolidayItemValidatedData(TypedDict):
    """Validated data for one item of 'MarkAsHolidaySerializer'."""

    short_name: str
    date: date


class MarkAsHolidayView(BaseAPIView):
    """Mark Market Prices as Holiday APIView."""

    @open_api(
        tags=[ApiTags.ASSET_PRICES],
        summary="Mark As Holiday",
        description="Mark market prices as holiday for the given assets and dates. "
        "Sets the comment to 'Bank holiday' and price to null.",
        request_serializer=MarkAsHolidaySerializer,
        response=CreatedOpenApiResponse(
            response_serializer=MarkAsHolidayResponseSerializer
        ),
        error_responses=[BadRequestOpenApiResponse(message="List cannot be empty.")],
    )
    def post(self, validated_data: list[_MarkAsHolidayItemValidatedData]) -> Response:
        """Mark market prices as holiday."""
        items: list[MarkAsHolidayItem] = [
            MarkAsHolidayItem(short_name=item["short_name"], date=item["date"])
            for item in validated_data
        ]

        holiday_mark_result: MarkAsHolidayResult = mark_prices_as_holiday(items=items)

        return Response(
            data=get_serializer_payload(
                serializer=MarkAsHolidayResponseSerializer(
                    instance={
                        "message": "Market prices marked as holiday.",
                        "updated_count": holiday_mark_result["updated_count"],
                        "not_found": holiday_mark_result["not_found"],
                    },
                )
            ),
            status=status.HTTP_201_CREATED,
        )
