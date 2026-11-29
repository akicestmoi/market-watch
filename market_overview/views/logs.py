"""API views for price update / ingestion logs."""

from datetime import date
from typing import TypedDict

from rest_framework import status
from rest_framework.response import Response

import market_overview.services.market_data as market_data
from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    NotFoundOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.views import BaseAPIView
from market_overview.models.market_prices import AssetModel, PriceUpdateLogModel
from market_overview.open_api.request_serializers import GetPriceUpdateLogsSerializer
from market_overview.open_api.response_serializers import (
    PriceUpdateLogResponseSerializer,
)


class _GetPriceUpdateLogsValidatedData(TypedDict, total=False):
    """Validated data for 'GetPriceUpdateLogsSerializer'."""

    price_date: date
    short_name: str


class GetPriceUpdateLogsView(BaseAPIView):
    """Get Price Update Logs APIView."""

    @open_api(
        tags=[ApiTags.LOGS],
        summary="Get Market Price Change Logs",
        description="Get price update logs with optional filtering.",
        request_serializer=GetPriceUpdateLogsSerializer,
        response=OkOpenApiResponse(
            response_serializer=PriceUpdateLogResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="Invalid price_date."),
            NotFoundOpenApiResponse(message="Asset not found"),
        ],
    )
    def get(self, validated_data: _GetPriceUpdateLogsValidatedData) -> Response:
        """Get price update logs with optional filtering."""
        price_date: date | None = validated_data.get("price_date")
        short_name: str | None = validated_data.get("short_name")

        if short_name:
            AssetModel.objects.get(short_name=short_name)

        price_update_logs: list[PriceUpdateLogModel] = (
            market_data.get_price_update_logs(
                price_date=price_date, short_name=short_name
            )
        )
        return Response(
            data=get_serializer_payload(
                serializer=PriceUpdateLogResponseSerializer(
                    instance=price_update_logs,
                    many=True,
                )
            ),
            status=status.HTTP_200_OK,
        )
