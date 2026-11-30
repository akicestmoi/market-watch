"""HTTP views for cross-domain Market Watch ingest orchestration."""

from datetime import date
from typing import TypedDict

from rest_framework import status
from rest_framework.response import Response

from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    CreatedOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.views import BaseAPIView
from management.open_api.request_serializers import (
    IngestHistoricalSerializer,
    IngestSerializer,
)
from management.open_api.response_serializers import (
    IngestHistoricalResponseSerializer,
    IngestResponseSerializer,
)
from management.services.ingest import (
    DayIngestRunResult,
    DayIngestStepResult,
    HistoricalIngestRunResult,
    ingest_market_watch_date_range,
    ingest_market_watch_day,
)


class _IngestValidatedData(TypedDict):
    """Validated data for 'IngestSerializer'."""

    date: date


class _IngestHistoricalValidatedData(TypedDict):
    """Validated data for 'IngestHistoricalSerializer'."""

    start_date: date
    end_date: date


class _IngestResponseBody(TypedDict):
    """JSON body returned by the same-day ingest endpoint."""

    message: str
    date: str
    steps: list[DayIngestStepResult]


class _IngestHistoricalResponseBody(TypedDict):
    """JSON body returned by the historical ingest endpoint."""

    message: str
    start_date: str
    end_date: str
    days: list[DayIngestRunResult]


class IngestView(BaseAPIView):
    """Ingest every Market Watch day feed for one calendar day."""

    @open_api(
        tags=[ApiTags.MANAGEMENT],
        summary="Ingest All Data",
        description=(
            "Run the same-day Market Watch ingest bundle for one date: market "
            "prices, STIR futures, sector analysis, earnings watchlist, bond "
            "auctions, and economic indicators due that publication day. Each "
            "step uses its own Redis lock; locked or failing steps are reported "
            "and the remaining steps still run."
        ),
        request_serializer=IngestSerializer,
        response=CreatedOpenApiResponse(response_serializer=IngestResponseSerializer),
        error_responses=[
            BadRequestOpenApiResponse(message="date is required"),
        ],
    )
    def post(self, validated_data: _IngestValidatedData) -> Response:
        """Ingest every Market Watch day feed for the requested date."""
        target_date: date = validated_data["date"]
        run_result: DayIngestRunResult = ingest_market_watch_day(
            target_date=target_date
        )
        response_body: _IngestResponseBody = _IngestResponseBody(
            message="Market Watch day ingest finished",
            date=run_result["date"],
            steps=run_result["steps"],
        )
        return Response(
            data=get_serializer_payload(
                serializer=IngestResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_201_CREATED,
        )


class IngestHistoricalView(BaseAPIView):
    """Ingest every Market Watch day feed for an inclusive calendar-day window."""

    @open_api(
        tags=[ApiTags.MANAGEMENT],
        summary="Ingest All Data (Historical)",
        description=(
            "Run the Market Watch ingest bundle for every calendar day from "
            "start_date through end_date inclusive. Each day uses the same "
            "per-step Redis locks as the single-day endpoint; locked or failing "
            "steps are reported per day and remaining steps / days still run."
        ),
        request_serializer=IngestHistoricalSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=IngestHistoricalResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="start_date is required | end_date is required | "
                "end_date must be greater than or equal to start_date"
            ),
        ],
    )
    def post(self, validated_data: _IngestHistoricalValidatedData) -> Response:
        """Ingest every Market Watch day feed for the requested date window."""
        run_result: HistoricalIngestRunResult = ingest_market_watch_date_range(
            start_date=validated_data["start_date"],
            end_date=validated_data["end_date"],
        )
        response_body: _IngestHistoricalResponseBody = _IngestHistoricalResponseBody(
            message="Market Watch historical ingest finished",
            start_date=run_result["start_date"],
            end_date=run_result["end_date"],
            days=run_result["days"],
        )
        return Response(
            data=get_serializer_payload(
                serializer=IngestHistoricalResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_201_CREATED,
        )
