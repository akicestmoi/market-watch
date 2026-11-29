"""API views for central bank data ingestion and retrieval."""

from datetime import date
from typing import TypedDict

from django.db.models import QuerySet
from rest_framework import status
from rest_framework.response import Response

import central_banks_overview.services.central_banks_data as central_banks_data
from central_banks_overview.models import CentralBankChoices, CentralBankDataModel
from central_banks_overview.open_api.request_serializers import (
    CentralBankDataIngestionSerializer,
    DeleteCentralBankDataSerializer,
    ListCentralBankDataSerializer,
)
from central_banks_overview.open_api.response_serializers import (
    CentralBankDataIngestionResponseSerializer,
    CentralBankDataResponseSerializer,
    DeleteCentralBankDataResponseSerializer,
)
from central_banks_overview.services.central_banks_data import CentralBankDataDate
from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    ConflictOpenApiResponse,
    CreatedOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.services.locks import acquire_redis_locks
from core.views import BaseAPIView


class _CentralBankDataIngestionItemValidatedData(TypedDict):
    """One item from 'CentralBankDataIngestionSerializer' (ChoiceField → str)."""

    central_bank: str
    date: date


class CentralBankDataIngestionView(BaseAPIView):
    """Central Bank Data Ingestion APIView."""

    @open_api(
        tags=[ApiTags.CENTRAL_BANKS],
        summary="Ingest Central Bank Data",
        description="Ingest Central Bank Data for a given date by central bank.",
        request_serializer=CentralBankDataIngestionSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=CentralBankDataIngestionResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="central_bank is required | date is required"
            ),
            ConflictOpenApiResponse(
                message="Central bank data ingestion is already in progress."
            ),
        ],
    )
    def post(
        self, validated_data: list[_CentralBankDataIngestionItemValidatedData]
    ) -> Response:
        """Ingest central bank data."""
        dates_to_ingest_by_central_bank: list[CentralBankDataDate] = [
            CentralBankDataDate(
                central_bank=CentralBankChoices(item["central_bank"]),
                date=item["date"],
            )
            for item in validated_data
        ]
        lock_keys: list[str] = [
            central_banks_data.get_lock_key_for_cb_data_ingestion(
                central_bank=item["central_bank"], price_date=item["date"]
            )
            for item in dates_to_ingest_by_central_bank
        ]
        with acquire_redis_locks(
            keys=lock_keys,
            locked_detail="Central bank data ingestion is already in progress.",
        ):
            central_bank_data_updated: list[
                central_banks_data.CentralBankDataIngestionResponseItem
            ] = central_banks_data.ingest_requested_central_bank_data(
                dates_to_ingest_by_central_bank=dates_to_ingest_by_central_bank
            )
        return Response(
            data=get_serializer_payload(
                serializer=CentralBankDataIngestionResponseSerializer(
                    instance={
                        "message": "Central Bank Data successfully ingested",
                        "updates": central_bank_data_updated,
                    }
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class _ListCentralBankDataValidatedData(TypedDict, total=False):
    """Validated data for 'ListCentralBankDataSerializer'."""

    central_banks: list[CentralBankChoices] | None
    date: date | None
    last_value: bool


class _DeleteCentralBankDataValidatedData(TypedDict, total=False):
    """Validated data for 'DeleteCentralBankDataSerializer'."""

    central_banks: list[CentralBankChoices] | None
    ids: list[int] | None


class ListCentralBankDataView(BaseAPIView):
    """List Central Bank Data APIView."""

    @open_api(
        tags=[ApiTags.CENTRAL_BANKS],
        summary="List Central Bank Data",
        description="List Central Bank Data for a specific date and central bank.",
        request_serializer=ListCentralBankDataSerializer,
        response=OkOpenApiResponse(
            response_serializer=CentralBankDataResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="Invalid central_banks, date, or last_value."
            )
        ],
    )
    def get(self, validated_data: _ListCentralBankDataValidatedData) -> Response:
        """List Central Bank Data for a specific date and central bank."""
        target_date: date | None = validated_data.get("date")
        last_value: bool = validated_data.get("last_value", False)
        central_banks: list[CentralBankChoices] = (
            validated_data.get("central_banks") or []
        )

        central_bank_data: QuerySet[CentralBankDataModel] = (
            central_banks_data.get_central_bank_data(
                target_date=target_date,
                central_banks=central_banks,
                last_value=last_value,
            )
        )
        return Response(
            data=get_serializer_payload(
                serializer=CentralBankDataResponseSerializer(
                    instance=central_bank_data, many=True
                )
            ),
            status=status.HTTP_200_OK,
        )

    @open_api(
        tags=[ApiTags.CENTRAL_BANKS],
        summary="Delete Central Bank Data",
        description="Delete Central Bank Data by IDs.",
        request_serializer=DeleteCentralBankDataSerializer,
        response=OkOpenApiResponse(
            response_serializer=DeleteCentralBankDataResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="IDs must be comma-separated integers.")
        ],
    )
    def delete(self, validated_data: _DeleteCentralBankDataValidatedData) -> Response:
        """Delete Central Bank Data by IDs."""
        ids: list[int] = validated_data.get("ids") or []

        deleted_count: int = central_banks_data.delete_central_bank_data(ids=ids)
        return Response(
            data=get_serializer_payload(
                serializer=DeleteCentralBankDataResponseSerializer(
                    instance={
                        "message": "Central Bank Data successfully deleted",
                        "deleted_count": deleted_count,
                    }
                )
            ),
            status=status.HTTP_200_OK,
        )
