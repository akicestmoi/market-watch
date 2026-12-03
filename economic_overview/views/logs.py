"""API views for economic data update logs."""

from datetime import date
from typing import TypedDict

from rest_framework import status
from rest_framework.response import Response

from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    NotFoundOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.views import BaseAPIView
from economic_overview.models.economic_indicators import (
    EconomicDataUpdateLogModel,
    EconomicIndicatorInformationModel,
)
from economic_overview.open_api.request_serializers import (
    GetEconomicDataUpdateLogsSerializer,
)
from economic_overview.open_api.response_serializers import (
    EconomicDataUpdateLogResponseSerializer,
)
from economic_overview.services.economic_data.indicators import (
    get_economic_data_update_logs,
)


class _GetEconomicDataUpdateLogsValidatedData(TypedDict, total=False):
    """Validated data for 'GetEconomicDataUpdateLogsSerializer'."""

    period: date
    ticker: str


class GetEconomicDataUpdateLogsView(BaseAPIView):
    """Get Economic Data Update Logs APIView."""

    @open_api(
        tags=[ApiTags.LOGS],
        summary="Get Economic Data Change Logs",
        description="Get economic data update logs with optional filtering.",
        request_serializer=GetEconomicDataUpdateLogsSerializer,
        response=OkOpenApiResponse(
            response_serializer=EconomicDataUpdateLogResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="Invalid period."),
            NotFoundOpenApiResponse(message="Indicator not found"),
        ],
    )
    def get(self, validated_data: _GetEconomicDataUpdateLogsValidatedData) -> Response:
        """Get economic data update logs with optional filtering."""
        period: date | None = validated_data.get("period")
        ticker: str | None = validated_data.get("ticker")

        if ticker is not None:
            EconomicIndicatorInformationModel.objects.get(ticker=ticker)

        economic_data_update_logs: list[EconomicDataUpdateLogModel] = (
            get_economic_data_update_logs(period=period, ticker=ticker)
        )
        return Response(
            data=get_serializer_payload(
                serializer=EconomicDataUpdateLogResponseSerializer(
                    instance=economic_data_update_logs,
                    many=True,
                )
            ),
            status=status.HTTP_200_OK,
        )
