"""API views for STIR futures prices."""

import logging
from datetime import date
from typing import NotRequired, TypedDict

from django.core.files.uploadedfile import UploadedFile
from rest_framework import status
from rest_framework.response import Response

from central_banks_overview.models import CentralBankChoices, StirFuturesModel
from central_banks_overview.open_api.request_serializers import (
    BulkUpdateStirFuturesPricesSerializer,
    CsvBulkUpdateStirFuturesPricesSerializer,
    DeleteStirFuturesPricesSerializer,
    EstrPriceIngestionViaPdfSerializer,
    ListStirFuturesPricesSerializer,
    StirFuturesPriceIngestionSerializer,
)
from central_banks_overview.open_api.response_serializers import (
    DeleteStirFuturesPricesResponseSerializer,
    StirFuturesPriceIngestionResponseSerializer,
    StirFuturesPriceResponseSerializer,
)
from central_banks_overview.services.scrapers.common import StirFutures
from central_banks_overview.services.scrapers.estr_futures import (
    extract_estr_prices_from_pdf,
)
from central_banks_overview.services.stir_prices_ingestion import (
    BulkUpdateFuturesPricesItem,
    bulk_update_futures_prices,
    bulk_update_futures_prices_from_csv,
    delete_stir_futures_prices,
    extract_all_stir_futures_prices,
    get_futures_prices,
    get_lock_key_for_stir_price_ingestion,
    ingest_stir_futures_prices,
)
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

logger: logging.Logger = logging.getLogger(name=__name__)


class _StirFuturesPriceIngestionValidatedData(TypedDict):
    """Validated data for 'StirFuturesPriceIngestionSerializer'."""

    date: date


class StirFuturesPriceIngestionView(BaseAPIView):
    """Stir Futures Price Ingestion APIView."""

    @open_api(
        tags=[ApiTags.CENTRAL_BANKS],
        summary="Ingest Stir Futures Prices",
        description="Ingest Stir Futures Prices for a given date and maturity month.",
        request_serializer=StirFuturesPriceIngestionSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=StirFuturesPriceIngestionResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="date is required"),
            ConflictOpenApiResponse(
                message="STIR Futures prices ingestion is already in progress for this date."
            ),
        ],
    )
    def post(self, validated_data: _StirFuturesPriceIngestionValidatedData) -> Response:
        """Ingest market prices gathered from various sources."""
        price_date: date = validated_data["date"]

        logger.info(f"Ingesting STIR Futures prices for date: {price_date}")
        with acquire_redis_lock(
            key=get_lock_key_for_stir_price_ingestion(price_date=price_date),
            locked_detail=(
                "STIR Futures prices ingestion is already in progress for "
                f"{price_date.isoformat()}."
            ),
        ):
            stir_futures_prices: list[StirFutures] = extract_all_stir_futures_prices(
                price_date=price_date
            )
            stir_futures_updated: list[StirFutures] = ingest_stir_futures_prices(
                stir_futures_prices=stir_futures_prices
            )
        scraped_count: int = len(stir_futures_prices)
        ingested_count: int = len(stir_futures_updated)
        return Response(
            data=get_serializer_payload(
                serializer=StirFuturesPriceIngestionResponseSerializer(
                    instance={
                        "message": "STIR Futures prices successfully ingested",
                        "stir_futures_updated": [
                            f"{stir_future_price['short_name']}."
                            f"{stir_future_price['maturity']}"
                            for stir_future_price in stir_futures_updated
                        ],
                        "scraped_count": scraped_count,
                        "ingested_count": ingested_count,
                        "date": price_date,
                        "status": (
                            OperationOutcomeChoices.PARTIAL.value
                            if scraped_count > ingested_count
                            else OperationOutcomeChoices.SUCCESS.value
                        ),
                    }
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class _EstrPriceIngestionViaPdfValidatedData(TypedDict):
    """Validated data for 'EstrPriceIngestionViaPdfSerializer'."""

    pdf_file: UploadedFile[bytes]
    date: date


class EstrPriceIngestionViaPdfView(BaseAPIView):
    """ESTR Price Ingestion via PDF APIView."""

    @open_api(
        tags=[ApiTags.CENTRAL_BANKS],
        summary="Ingest ESTR Prices via PDF",
        description="Ingest ESTR Prices via PDF for a given date.",
        request_serializer=EstrPriceIngestionViaPdfSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=StirFuturesPriceIngestionResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="pdf_file is required | date is required"
            ),
            ConflictOpenApiResponse(
                message="STIR Futures prices ingestion is already in progress for this date."
            ),
        ],
    )
    def post(self, validated_data: _EstrPriceIngestionViaPdfValidatedData) -> Response:
        """Ingest PDF Prices for a given date."""
        pdf_file: UploadedFile[bytes] = validated_data["pdf_file"]
        price_date: date = validated_data["date"]

        with acquire_redis_lock(
            key=get_lock_key_for_stir_price_ingestion(price_date=price_date),
            locked_detail=(
                "STIR Futures prices ingestion is already in progress for "
                f"{price_date.isoformat()}."
            ),
        ):
            estr_prices: list[StirFutures] = extract_estr_prices_from_pdf(
                pdf_file=pdf_file.read(), price_date=price_date
            )
            stir_futures_updated: list[StirFutures] = ingest_stir_futures_prices(
                stir_futures_prices=estr_prices
            )
        scraped_count: int = len(estr_prices)
        ingested_count: int = len(stir_futures_updated)
        return Response(
            data=get_serializer_payload(
                serializer=StirFuturesPriceIngestionResponseSerializer(
                    instance={
                        "message": "STIR Futures prices successfully ingested",
                        "stir_futures_updated": [
                            f"{stir_future_price['short_name']}."
                            f"{stir_future_price['maturity']}"
                            for stir_future_price in stir_futures_updated
                        ],
                        "scraped_count": scraped_count,
                        "ingested_count": ingested_count,
                        "date": price_date,
                        "status": (
                            OperationOutcomeChoices.PARTIAL.value
                            if scraped_count > ingested_count
                            else OperationOutcomeChoices.SUCCESS.value
                        ),
                    }
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class _ListStirFuturesPricesValidatedData(TypedDict):
    """Validated data for 'ListStirFuturesPricesSerializer'."""

    date: date
    central_banks: NotRequired[list[CentralBankChoices] | None]


class _DeleteStirFuturesPricesValidatedData(TypedDict, total=False):
    """Validated data for 'DeleteStirFuturesPricesSerializer'."""

    central_banks: list[CentralBankChoices] | None
    ids: list[int] | None


class ListStirFuturesPricesView(BaseAPIView):
    """List Stir Futures Prices APIView."""

    @open_api(
        tags=[ApiTags.CENTRAL_BANKS],
        summary="List Stir Futures Prices",
        description="List Stir Futures Prices for a given date.",
        request_serializer=ListStirFuturesPricesSerializer,
        response=OkOpenApiResponse(
            response_serializer=StirFuturesPriceResponseSerializer
        ),
        error_responses=[BadRequestOpenApiResponse(message="date is required")],
    )
    def get(self, validated_data: _ListStirFuturesPricesValidatedData) -> Response:
        """List Stir Futures Prices for a given date."""
        price_date: date = validated_data["date"]
        central_banks: list[CentralBankChoices] = (
            validated_data.get("central_banks") or []
        )

        prices: list[StirFuturesModel] = get_futures_prices(
            price_date=price_date, central_banks=central_banks
        )
        return Response(
            data=get_serializer_payload(
                serializer=StirFuturesPriceResponseSerializer(
                    instance=prices, many=True
                )
            ),
            status=status.HTTP_200_OK,
        )

    @open_api(
        tags=[ApiTags.CENTRAL_BANKS],
        summary="Delete STIR Futures Prices",
        description="Delete STIR futures prices by IDs.",
        request_serializer=DeleteStirFuturesPricesSerializer,
        response=OkOpenApiResponse(
            response_serializer=DeleteStirFuturesPricesResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="IDs must be comma-separated integers.")
        ],
    )
    def delete(self, validated_data: _DeleteStirFuturesPricesValidatedData) -> Response:
        """Delete STIR futures prices by IDs."""
        ids: list[int] = validated_data.get("ids") or []

        deleted_count: int = delete_stir_futures_prices(ids=ids)
        return Response(
            data=get_serializer_payload(
                serializer=DeleteStirFuturesPricesResponseSerializer(
                    instance={
                        "message": "STIR futures prices successfully deleted.",
                        "deleted_count": deleted_count,
                    }
                )
            ),
            status=status.HTTP_200_OK,
        )


class _BulkUpdateStirFuturesPricesValidatedData(TypedDict):
    """Validated data for one item of 'BulkUpdateStirFuturesPricesSerializer'."""

    date: date
    short_name: str
    maturity: str
    price: float
    logs: NotRequired[str | None]


class BulkUpdateStirFuturesPricesView(BaseAPIView):
    """Bulk Update Stir Futures Prices APIView."""

    @open_api(
        tags=[ApiTags.CENTRAL_BANKS],
        summary="Bulk Update Stir Futures Prices",
        description="Bulk update stir futures prices.",
        request_serializer=BulkUpdateStirFuturesPricesSerializer,
        response=OkOpenApiResponse(
            response_serializer=StirFuturesPriceResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="date is required | short_name is required | maturity is required | "
                "price is required"
            ),
            NotFoundOpenApiResponse(message="STIR futures price not found"),
        ],
    )
    def patch(
        self, validated_data: list[_BulkUpdateStirFuturesPricesValidatedData]
    ) -> Response:
        """Bulk update stir futures prices."""
        updates: list[BulkUpdateFuturesPricesItem] = [
            BulkUpdateFuturesPricesItem(
                date=item["date"],
                short_name=item["short_name"],
                maturity=item["maturity"],
                price=item["price"],
                logs=item.get("logs"),
            )
            for item in validated_data
        ]

        futures_prices: list[StirFuturesModel] = bulk_update_futures_prices(
            updates=updates
        )
        return Response(
            data=get_serializer_payload(
                serializer=StirFuturesPriceResponseSerializer(
                    instance=futures_prices, many=True
                )
            ),
            status=status.HTTP_200_OK,
        )


class _CsvBulkUpdateStirFuturesPricesValidatedData(TypedDict):
    """Validated data for 'CsvBulkUpdateStirFuturesPricesSerializer'."""

    csv_file: UploadedFile[bytes]


class CsvBulkUpdateStirFuturesPricesView(BaseAPIView):
    """Bulk Update Stir Futures Prices from CSV APIView."""

    @open_api(
        tags=[ApiTags.CENTRAL_BANKS],
        summary="Bulk Update Stir Futures Prices from CSV",
        description="Bulk update stir futures prices from a CSV file.",
        request_serializer=CsvBulkUpdateStirFuturesPricesSerializer,
        response=OkOpenApiResponse(
            response_serializer=StirFuturesPriceResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="Invalid request data. Please check your input."
            ),
            NotFoundOpenApiResponse(message="STIR futures price not found"),
        ],
    )
    def post(
        self, validated_data: _CsvBulkUpdateStirFuturesPricesValidatedData
    ) -> Response:
        """Bulk update stir futures prices from a CSV file."""
        uploaded_file: UploadedFile[bytes] = validated_data["csv_file"]
        csv_file_bytes: bytes = uploaded_file.read()
        futures_prices: list[StirFuturesModel] = bulk_update_futures_prices_from_csv(
            csv_file=csv_file_bytes
        )
        return Response(
            data=get_serializer_payload(
                serializer=StirFuturesPriceResponseSerializer(
                    instance=futures_prices, many=True
                )
            ),
            status=status.HTTP_200_OK,
        )
