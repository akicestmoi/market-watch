"""HTTP views for operator delayed-job status."""

from typing import TypedDict
from uuid import UUID

from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from core.open_api.schema import (
    ApiTags,
    NotFoundOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.views import BaseAPIView
from management.models.celery_tasks import DelayedJob, DelayedJobStatusChoices
from management.open_api.response_serializers import DelayedJobStatusResponseSerializer
from management.services.celery_tasks.delayed_jobs import (
    get_delayed_job_by_request_id,
)


class _DelayedJobStatusPayload(TypedDict, total=False):
    """JSON body for GET delayed-job status polling."""

    request_id: str
    status: str
    task_name: str
    result: dict[str, object] | None
    error_message: str | None


class DelayedJobStatusView(BaseAPIView):
    """Return the current status of one delayed job by request_id."""

    @open_api(
        tags=[ApiTags.MANAGEMENT],
        summary="Get Delayed Job Status",
        description=(
            "Return the current status of an operator delayed job by "
            "request_id. Responds 202 while the job is still pending, or 200 "
            "with status success or failed when finished. Clients that need a "
            "terminal result may call again with backoff while the response is 202."
        ),
        response=OkOpenApiResponse(
            response_serializer=DelayedJobStatusResponseSerializer
        ),
        error_responses=[
            NotFoundOpenApiResponse(message="No delayed job found for request_id"),
        ],
    )
    def get(self, request: Request, request_id: str) -> Response:
        """Return pending (202) or terminal (200) status for a delayed job."""
        try:
            parsed_request_id: UUID = UUID(hex=request_id)
        except ValueError as exc:
            raise Http404("No delayed job found for request_id") from exc
        try:
            delayed_job: DelayedJob = get_delayed_job_by_request_id(
                request_id=parsed_request_id
            )
        except NotFound as exc:
            raise Http404("No delayed job found for request_id") from exc

        payload: _DelayedJobStatusPayload = _DelayedJobStatusPayload(
            request_id=str(delayed_job.request_id),
            status=delayed_job.status,
            task_name=delayed_job.task_name,
            result=delayed_job.result_payload,
            error_message=delayed_job.error_message,
        )
        http_status: int = (
            status.HTTP_202_ACCEPTED
            if delayed_job.status == DelayedJobStatusChoices.PENDING.value
            else status.HTTP_200_OK
        )
        return Response(
            data=get_serializer_payload(
                serializer=DelayedJobStatusResponseSerializer(instance=payload)
            ),
            status=http_status,
        )
