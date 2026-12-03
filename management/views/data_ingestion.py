"""HTTP views for cross-domain Market Watch ingest orchestration."""

from datetime import date
from typing import TypedDict
from uuid import UUID

from rest_framework import status
from rest_framework.response import Response

from core.open_api.schema import (
    AcceptedOpenApiResponse,
    ApiTags,
    BadRequestOpenApiResponse,
    CreatedOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.views import BaseAPIView
from management.delayed import ingest_market_watch_historical_task
from management.open_api.request_serializers import (
    IngestHistoricalSerializer,
    IngestSerializer,
)
from management.open_api.response_serializers import (
    IngestHistoricalQueuedResponseSerializer,
    IngestResponseSerializer,
)
from management.services.data_ingestion import (
    DayIngestRunResult,
    DayIngestStepResult,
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


class _IngestHistoricalQueuedResponseBody(TypedDict):
    """JSON body returned when historical ingest is queued on Celery."""

    message: str
    request_id: str
    task_id: str
    start_date: str
    end_date: str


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
            "and the remaining steps still run. Finished steps update the "
            "scheduled-task runs so dependents (market analysis) can queue."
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
    """Queue Market Watch day ingest for an inclusive calendar-day window."""

    @open_api(
        tags=[ApiTags.MANAGEMENT],
        summary="Ingest All Data (Historical)",
        description=(
            "Queue the Market Watch ingest bundle for every calendar day from "
            "start_date through end_date inclusive on Celery. Returns 202 with "
            "a request_id immediately; poll GET /management/delayed-jobs/"
            "<request_id>/ with exponential backoff until the job leaves "
            "pending. Each day uses the same per-step Redis locks as the "
            "single-day endpoint."
        ),
        request_serializer=IngestHistoricalSerializer,
        response=AcceptedOpenApiResponse(
            response_serializer=IngestHistoricalQueuedResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="start_date is required | end_date is required | "
                "end_date must be greater than or equal to start_date"
            ),
        ],
    )
    def post(self, validated_data: _IngestHistoricalValidatedData) -> Response:
        """Queue historical Market Watch ingest for the requested date window."""
        start_date: date = validated_data["start_date"]
        end_date: date = validated_data["end_date"]
        async_result: object = ingest_market_watch_historical_task.delay(
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
        )
        request_id_raw: object = getattr(async_result, "delayed_job_request_id")
        if not isinstance(request_id_raw, UUID):
            raise TypeError(
                "Historical ingest queue did not attach delayed_job_request_id."
            )
        celery_task_id: str = str(async_result.id)
        response_body: _IngestHistoricalQueuedResponseBody = (
            _IngestHistoricalQueuedResponseBody(
                message="Market Watch historical ingest queued",
                request_id=str(request_id_raw),
                task_id=celery_task_id,
                start_date=start_date.isoformat(),
                end_date=end_date.isoformat(),
            )
        )
        return Response(
            data=get_serializer_payload(
                serializer=IngestHistoricalQueuedResponseSerializer(
                    instance=response_body
                )
            ),
            status=status.HTTP_202_ACCEPTED,
        )
