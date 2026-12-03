"""API views to fetch or generate the daily market analysis recap."""

from datetime import date
from typing import NotRequired, TypedDict

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    CreatedOpenApiResponse,
    NotFoundOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.views import BaseAPIView
from market_analysis.models import DailyRecapModel
from market_analysis.open_api.request_serializers import (
    GetRecapSerializer,
    ReportingDateSerializer,
)
from market_analysis.open_api.response_serializers import RecapResponseSerializer
from market_analysis.services.llm_market_recap.daily_recap import get_latest_recap
from market_analysis.services.market_analysis import (
    MarketAnalysisResult,
    run_daily_analysis_pipeline_with_lock,
)


class _GetRecapValidatedData(TypedDict, total=False):
    """Validated data for 'GetRecapSerializer'."""

    reporting_date: date


class GetDailyRecapView(BaseAPIView):
    """Fetch the latest or date-specific daily market recap."""

    @open_api(
        tags=[ApiTags.MARKET_ANALYSIS],
        summary="Get daily research recap",
        description=(
            "Return the AI-generated daily market recap for a date (or the latest)."
        ),
        request_serializer=GetRecapSerializer,
        response=OkOpenApiResponse(response_serializer=RecapResponseSerializer),
        error_responses=[
            BadRequestOpenApiResponse(message="Invalid reporting_date."),
            NotFoundOpenApiResponse(message="Recap not found"),
        ],
    )
    def get(self, validated_data: _GetRecapValidatedData) -> Response:
        """Return a daily recap by reporting date, or the latest recap."""
        reporting_date: date | None = validated_data.get("reporting_date")
        recap: DailyRecapModel | None = get_latest_recap(reporting_date=reporting_date)
        if not recap:
            raise NotFound(detail="Recap not found")
        return Response(
            data=get_serializer_payload(
                serializer=RecapResponseSerializer(instance=recap)
            ),
        )


class _ReportingDateValidatedData(TypedDict):
    """Validated data for 'ReportingDateSerializer'."""

    reporting_date: date
    force: NotRequired[bool]


class GenerateDailyRecapView(BaseAPIView):
    """Run the full pipeline (collect → analyze in memory → save daily recap)."""

    @open_api(
        tags=[ApiTags.MARKET_ANALYSIS],
        summary="Generate daily market analysis recap",
        description=(
            "Collect news into memory, analyze it, and save the daily recap "
            "with verified market prices. Articles are not stored in the database."
        ),
        request_serializer=ReportingDateSerializer,
        response=CreatedOpenApiResponse(response_serializer=RecapResponseSerializer),
        error_responses=[
            BadRequestOpenApiResponse(
                message="reporting_date is required | Daily recap was not created"
            ),
            NotFoundOpenApiResponse(message="Recap not found"),
        ],
    )
    def post(self, validated_data: _ReportingDateValidatedData) -> Response:
        """Run the analysis pipeline in-process and return the saved recap."""
        reporting_date: date = validated_data["reporting_date"]
        force: bool = bool(validated_data.get("force", False))
        result: MarketAnalysisResult = run_daily_analysis_pipeline_with_lock(
            reporting_date=reporting_date, force=force
        )
        if result.get("status") == "skipped":
            return Response(data=result, status=status.HTTP_200_OK)
        recap_id: int | None = result.get("recap_id")
        if recap_id is None:
            raise ValidationError(
                detail=result.get("message")
                or result.get("reason")
                or "Daily recap was not created"
            )
        recap: DailyRecapModel = DailyRecapModel.objects.get(id=recap_id)
        return Response(
            data=get_serializer_payload(
                serializer=RecapResponseSerializer(instance=recap)
            ),
            status=status.HTTP_201_CREATED,
        )
