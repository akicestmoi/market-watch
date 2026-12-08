"""API views to fetch or generate a quarterly or annual economic recap."""

from typing import NotRequired, TypedDict

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from core.open_api.schema import (
    AcceptedOpenApiResponse,
    ApiTags,
    BadRequestOpenApiResponse,
    NotFoundOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.services.calendar import get_local_today
from core.views import BaseAPIView
from llm_analysis.delayed import (
    QueuedAnalysisResponse,
    get_queued_analysis_response,
)
from llm_analysis.models import EconomicRecapHorizonChoices, EconomicRecapModel
from llm_analysis.open_api.request_serializers import (
    GenerateEconomicRecapSerializer,
    GetEconomicRecapSerializer,
)
from llm_analysis.open_api.response_serializers import (
    EconomicRecapResponseSerializer,
    QueuedAnalysisResponseSerializer,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.coverage_period import (
    has_economic_recap_period_ended,
)
from llm_analysis.services.economic_analysis.economic_recap import get_economic_recap


class _EconomicRecapValidatedData(TypedDict):
    """Validated query or body for an economic recap request."""

    location: str
    horizon: str
    year: NotRequired[int | None]
    quarter: NotRequired[int | None]


def _require_period(*, horizon: str, year: int | None, quarter: int | None) -> None:
    """Reject a quarterly request without a quarter, or an annual request with one."""
    if horizon == EconomicRecapHorizonChoices.QUARTERLY.value and quarter is None:
        raise ValidationError(detail="quarter is required for a quarterly recap.")
    if horizon == EconomicRecapHorizonChoices.ANNUAL.value and quarter is not None:
        raise ValidationError(detail="quarter must be empty for an annual recap.")
    if year is None:
        raise ValidationError(detail="year is required.")
    if not has_economic_recap_period_ended(
        horizon=EconomicRecapHorizonChoices(horizon),
        year=year,
        quarter=quarter,
        today=get_local_today(),
    ):
        raise ValidationError(detail="period has not ended.")


class GetEconomicRecapView(BaseAPIView):
    """Fetch a saved economic recap, or the newest one for that country and horizon."""

    @open_api(
        tags=[ApiTags.LLM_ANALYSIS],
        summary="Get economic recap",
        description=(
            "Return the saved economic recap for a country and horizon. "
            "Omit year to load the newest saved recap. Pass year, and quarter "
            "when the horizon is quarterly, to load that period."
        ),
        request_serializer=GetEconomicRecapSerializer,
        response=OkOpenApiResponse(response_serializer=EconomicRecapResponseSerializer),
        error_responses=[
            BadRequestOpenApiResponse(
                message=(
                    "location is required | horizon is required | "
                    "quarter is required for a quarterly recap | "
                    "quarter must be empty for an annual recap"
                )
            ),
            NotFoundOpenApiResponse(message="Economic recap not found"),
        ],
    )
    def get(self, validated_data: _EconomicRecapValidatedData) -> Response:
        """Return one saved recap."""
        horizon: str = validated_data["horizon"]
        year: int | None = validated_data.get("year")
        quarter: int | None = validated_data.get("quarter")
        if year is not None or quarter is not None:
            _require_period(horizon=horizon, year=year, quarter=quarter)
        recap: EconomicRecapModel | None = get_economic_recap(
            location=validated_data["location"],
            horizon=horizon,
            year=year,
            quarter=quarter,
        )
        if recap is None:
            raise NotFound(detail="Economic recap not found.")
        return Response(
            data=get_serializer_payload(
                serializer=EconomicRecapResponseSerializer(instance=recap)
            )
        )


class GenerateEconomicRecapView(BaseAPIView):
    """Queue one economic recap for a finished quarter or year."""

    @open_api(
        tags=[ApiTags.LLM_ANALYSIS],
        summary="Generate economic recap",
        description=(
            "Queue the economic recap for one finished quarter or year. "
            "Returns 202 with a request_id. When a matching job is already "
            "pending, returns that request_id with already_running true. "
            "Poll GET /management/delayed-jobs/<request_id>/ until the job "
            "leaves pending."
        ),
        request_serializer=GenerateEconomicRecapSerializer,
        response=AcceptedOpenApiResponse(
            response_serializer=QueuedAnalysisResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message=(
                    "location is required | horizon is required | year is required | "
                    "quarter is required for a quarterly recap | "
                    "quarter must be empty for an annual recap | period has not ended"
                )
            ),
        ],
    )
    def post(self, validated_data: _EconomicRecapValidatedData) -> Response:
        """Queue one economic recap and return the delayed-job id."""
        horizon: str = validated_data["horizon"]
        year: int | None = validated_data.get("year")
        quarter: int | None = validated_data.get("quarter")
        _require_period(horizon=horizon, year=year, quarter=quarter)
        if year is None:
            raise ValidationError(detail="year is required.")
        location: str = validated_data["location"]
        # Usage of dict: Celery kwargs for the delayed economic-recap task.
        task_kwargs: dict[str, object] = {
            "location": location,
            "horizon": horizon,
            "year": year,
            "quarter": quarter,
        }
        response_body: QueuedAnalysisResponse = get_queued_analysis_response(
            task_name="llm_analysis.delayed.generate_economic_recap_task",
            task_kwargs=task_kwargs,
            queued_message="Economic recap queued",
            already_running_message="Economic recap already running",
        )
        return Response(
            data=get_serializer_payload(
                serializer=QueuedAnalysisResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_202_ACCEPTED,
        )
