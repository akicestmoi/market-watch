"""HTTP views for scheduled-task slots and stored run listings."""

from datetime import date
from typing import TypedDict

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    CreatedOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.services.calendar import get_local_today
from core.views import BaseAPIView
from management.open_api.request_serializers import ScheduledTaskRunsListSerializer
from management.open_api.response_serializers import (
    GenerateBaseScheduledTasksResponseSerializer,
    ScheduledTaskRunsListResponseSerializer,
)
from management.services.celery_tasks.scheduled_tasks import (
    ScheduledTaskRunRecord,
    list_scheduled_task_runs_for_run_date,
    seed_scheduled_task_events_from_json,
)


class _GenerateBaseScheduledTasksResponseBody(TypedDict):
    """JSON body returned after generating base scheduled-task slots."""

    message: str
    upserted_count: int


class GenerateBaseScheduledTasksView(BaseAPIView):
    """Upsert ScheduledTaskEvent slots from scheduled_tasks.json."""

    @open_api(
        tags=[ApiTags.MANAGEMENT],
        summary="Generate Base Scheduled Task",
        description=(
            "Upsert every slot from management/data_sources/scheduled_tasks.json "
            "into ScheduledTaskEvent (like generating base assets)."
        ),
        response=CreatedOpenApiResponse(
            response_serializer=GenerateBaseScheduledTasksResponseSerializer
        ),
        error_responses=[],
    )
    def post(self, _request: Request) -> Response:
        """Generate scheduled-task events from the scheduled_tasks.json file."""
        upserted_count: int = seed_scheduled_task_events_from_json()
        response_body: _GenerateBaseScheduledTasksResponseBody = (
            _GenerateBaseScheduledTasksResponseBody(
                message="Scheduled tasks seeded",
                upserted_count=upserted_count,
            )
        )
        return Response(
            data=get_serializer_payload(
                serializer=GenerateBaseScheduledTasksResponseSerializer(
                    instance=response_body
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class _ScheduledTaskRunsListValidatedData(TypedDict, total=False):
    """Validated query params for the scheduled-task-runs list."""

    date: date
    event_id: int


class _ScheduledTaskRunsListResponseBody(TypedDict):
    """JSON body for GET scheduled-task-runs."""

    date: str
    runs: list[ScheduledTaskRunRecord]


class ScheduledTaskRunsListView(BaseAPIView):
    """List stored scheduled-task runs for one Paris run date."""

    @open_api(
        tags=[ApiTags.MANAGEMENT],
        summary="List Scheduled Task Runs",
        description=(
            "Return stored ScheduledTaskRun records started on a Paris calendar "
            "day. When date is omitted, uses today's Paris date. Optional "
            "event_id limits the list to one scheduled-task slot."
        ),
        request_serializer=ScheduledTaskRunsListSerializer,
        response=OkOpenApiResponse(
            response_serializer=ScheduledTaskRunsListResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message=(
                    "date must be a valid YYYY-MM-DD | event_id must be a valid integer"
                )
            ),
        ],
    )
    def get(
        self,
        validated_data: _ScheduledTaskRunsListValidatedData,
    ) -> Response:
        """Return stored scheduled-task runs for the requested run date."""
        run_date: date = validated_data.get("date") or get_local_today()
        event_id: int | None = validated_data.get("event_id")
        runs: list[ScheduledTaskRunRecord] = list_scheduled_task_runs_for_run_date(
            run_date=run_date,
            event_id=event_id,
        )
        response_body: _ScheduledTaskRunsListResponseBody = (
            _ScheduledTaskRunsListResponseBody(
                date=run_date.isoformat(),
                runs=runs,
            )
        )
        return Response(
            data=get_serializer_payload(
                serializer=ScheduledTaskRunsListResponseSerializer(
                    instance=response_body
                )
            )
        )
