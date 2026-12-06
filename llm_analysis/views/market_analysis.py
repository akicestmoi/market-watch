"""API views to fetch or generate daily and weekly market analysis recaps."""

from datetime import date
from typing import NotRequired, TypedDict

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from core.open_api.schema import (
    AcceptedOpenApiResponse,
    ApiTags,
    BadRequestOpenApiResponse,
    ConflictOpenApiResponse,
    NotFoundOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.services.calendar import (
    get_local_today,
    is_weekly_recap_calendar_unlocked,
)
from core.views import BaseAPIView
from llm_analysis.delayed import (
    QueuedAnalysisResponse,
    get_queued_analysis_response,
)
from llm_analysis.models import DailyRecapModel, WeeklyRecapModel
from llm_analysis.open_api.request_serializers import (
    GenerateWeeklyRecapSerializer,
    GetRecapSerializer,
    GetWeeklyRecapSerializer,
    ReportingDateSerializer,
)
from llm_analysis.open_api.response_serializers import (
    DailyMarketRecapResponseSerializer,
    QueuedAnalysisResponseSerializer,
    WeeklyMarketRecapResponseSerializer,
    WeeklyRecapReadinessResponseSerializer,
)
from llm_analysis.services.market_analysis.daily_recap import get_latest_recap
from llm_analysis.services.market_analysis.weekly_recap import (
    WeeklyRecapReadiness,
    get_weekly_recap,
    get_weekly_recap_readiness,
)


class _GetRecapValidatedData(TypedDict, total=False):
    """Validated data for 'GetRecapSerializer'."""

    reporting_date: date


class GetDailyRecapView(BaseAPIView):
    """Fetch the latest or date-specific daily market recap."""

    @open_api(
        tags=[ApiTags.LLM_ANALYSIS],
        summary="Get daily research recap",
        description=(
            "Return the AI-generated daily market recap for a date (or the latest)."
        ),
        request_serializer=GetRecapSerializer,
        response=OkOpenApiResponse(
            response_serializer=DailyMarketRecapResponseSerializer
        ),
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
                serializer=DailyMarketRecapResponseSerializer(instance=recap)
            ),
        )


class _ReportingDateValidatedData(TypedDict):
    """Validated data for 'ReportingDateSerializer'."""

    reporting_date: date
    force: NotRequired[bool]


class GenerateDailyRecapView(BaseAPIView):
    """Queue the full pipeline (collect → analyze in memory → save daily recap)."""

    @open_api(
        tags=[ApiTags.LLM_ANALYSIS],
        summary="Generate daily market analysis recap",
        description=(
            "Queue the daily recap on Celery and return 202 with a request_id. "
            "When a matching job is already pending, returns that request_id "
            "with already_running true. Poll GET /management/delayed-jobs/"
            "<request_id>/ until the job leaves pending. Articles are not "
            "stored in the database."
        ),
        request_serializer=ReportingDateSerializer,
        response=AcceptedOpenApiResponse(
            response_serializer=QueuedAnalysisResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="reporting_date is required"),
        ],
    )
    def post(self, validated_data: _ReportingDateValidatedData) -> Response:
        """Queue the daily analysis pipeline and return the delayed-job id."""
        reporting_date: date = validated_data["reporting_date"]
        force: bool = bool(validated_data.get("force", False))
        reporting_date_text: str = reporting_date.isoformat()
        # Usage of dict: Celery kwargs for the delayed daily-recap task.
        task_kwargs: dict[str, object] = {
            "reporting_date": reporting_date_text,
            "force": force,
        }
        response_body: QueuedAnalysisResponse = get_queued_analysis_response(
            task_name="llm_analysis.delayed.generate_daily_recap_task",
            task_kwargs=task_kwargs,
            queued_message="Daily recap queued",
            already_running_message="Daily recap already running",
        )
        return Response(
            data=get_serializer_payload(
                serializer=QueuedAnalysisResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_202_ACCEPTED,
        )


class _GetWeeklyRecapValidatedData(TypedDict):
    """Validated data for 'GetWeeklyRecapSerializer'."""

    week_friday: date


class _GenerateWeeklyRecapValidatedData(TypedDict):
    """Validated data for 'GenerateWeeklyRecapSerializer'."""

    week_friday: date


class _WeeklyRecapReadinessResponseBody(TypedDict):
    """JSON body for weekly recap readiness / unlock status."""

    week_friday: str
    week_label: str
    session_dates: list[str]
    full_holiday_dates: list[str]
    missing_session_dates: list[str]
    is_complete: bool
    unlocked: bool
    has_weekly_recap: bool


def _get_weekly_recap_readiness_response_body(
    week_friday: date,
) -> _WeeklyRecapReadinessResponseBody:
    """Build readiness payload including calendar unlock and existing weekly."""
    readiness: WeeklyRecapReadiness = get_weekly_recap_readiness(
        week_friday=week_friday
    )
    return _WeeklyRecapReadinessResponseBody(
        week_friday=readiness["week_friday"],
        week_label=readiness["week_label"],
        session_dates=readiness["session_dates"],
        full_holiday_dates=readiness["full_holiday_dates"],
        missing_session_dates=readiness["missing_session_dates"],
        is_complete=readiness["is_complete"],
        unlocked=is_weekly_recap_calendar_unlocked(
            week_friday=week_friday, today=get_local_today()
        ),
        has_weekly_recap=get_weekly_recap(week_friday=week_friday) is not None,
    )


class GetWeeklyRecapView(BaseAPIView):
    """Fetch the weekly market recap for the week ending on 'week_friday'."""

    @open_api(
        tags=[ApiTags.LLM_ANALYSIS],
        summary="Get weekly research recap",
        description=(
            "Return the AI-generated weekly market recap for the Mon–Fri week "
            "ending on week_friday."
        ),
        request_serializer=GetWeeklyRecapSerializer,
        response=OkOpenApiResponse(
            response_serializer=WeeklyMarketRecapResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="week_friday is required | week_friday must be a Friday"
            ),
            NotFoundOpenApiResponse(message="Weekly recap not found"),
            ConflictOpenApiResponse(
                message="Weekly recap is missing daily recaps for one or more sessions."
            ),
        ],
    )
    def get(self, validated_data: _GetWeeklyRecapValidatedData) -> Response:
        """Return a weekly recap, or readiness details when it cannot be served."""
        week_friday: date = validated_data["week_friday"]
        if week_friday.weekday() != 4:
            raise ValidationError(detail="week_friday must be a Friday.")
        readiness_body: _WeeklyRecapReadinessResponseBody = (
            _get_weekly_recap_readiness_response_body(week_friday=week_friday)
        )
        if not readiness_body["unlocked"]:
            raise ValidationError(
                detail=(
                    "Weekly recap unlocks on the calendar Saturday after that "
                    "week's Friday."
                )
            )
        if not readiness_body["is_complete"]:
            return Response(
                data=get_serializer_payload(
                    serializer=WeeklyRecapReadinessResponseSerializer(
                        instance=readiness_body
                    )
                ),
                status=status.HTTP_409_CONFLICT,
            )
        recap: WeeklyRecapModel | None = get_weekly_recap(week_friday=week_friday)
        if recap is None:
            raise NotFound(detail="Weekly recap not found")
        return Response(
            data=get_serializer_payload(
                serializer=WeeklyMarketRecapResponseSerializer(instance=recap)
            ),
        )


class GenerateWeeklyRecapView(BaseAPIView):
    """Queue the weekly market recap for one Mon–Fri week."""

    @open_api(
        tags=[ApiTags.LLM_ANALYSIS],
        summary="Generate weekly market analysis recap",
        description=(
            "Queue the weekly market recap for the Mon–Fri week ending on "
            "week_friday. Returns 202 with a request_id. Requires a daily "
            "recap for every session day unless US, France, and Japan are "
            "all on holiday that day."
        ),
        request_serializer=GenerateWeeklyRecapSerializer,
        response=AcceptedOpenApiResponse(
            response_serializer=QueuedAnalysisResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message=(
                    "week_friday is required | week_friday must be a Friday | "
                    "Weekly recap unlocks on the calendar Saturday after that "
                    "week's Friday."
                )
            ),
            ConflictOpenApiResponse(
                message="Weekly recap is missing daily recaps for one or more sessions."
            ),
        ],
    )
    def post(self, validated_data: _GenerateWeeklyRecapValidatedData) -> Response:
        """Queue the weekly recap when the week is complete and unlocked."""
        week_friday: date = validated_data["week_friday"]
        if week_friday.weekday() != 4:
            raise ValidationError(detail="week_friday must be a Friday.")
        readiness_body: _WeeklyRecapReadinessResponseBody = (
            _get_weekly_recap_readiness_response_body(week_friday=week_friday)
        )
        if not readiness_body["unlocked"]:
            raise ValidationError(
                detail=(
                    "Weekly recap unlocks on the calendar Saturday after that "
                    "week's Friday."
                )
            )
        if not readiness_body["is_complete"]:
            return Response(
                data=get_serializer_payload(
                    serializer=WeeklyRecapReadinessResponseSerializer(
                        instance=readiness_body
                    )
                ),
                status=status.HTTP_409_CONFLICT,
            )
        week_friday_text: str = week_friday.isoformat()
        # Usage of dict: Celery kwargs for the delayed weekly-recap task.
        task_kwargs: dict[str, object] = {"week_friday": week_friday_text}
        response_body: QueuedAnalysisResponse = get_queued_analysis_response(
            task_name="llm_analysis.delayed.generate_weekly_recap_task",
            task_kwargs=task_kwargs,
            queued_message="Weekly recap queued",
            already_running_message="Weekly recap already running",
        )
        return Response(
            data=get_serializer_payload(
                serializer=QueuedAnalysisResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_202_ACCEPTED,
        )
