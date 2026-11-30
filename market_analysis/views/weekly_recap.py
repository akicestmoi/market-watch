"""API views to fetch or generate the weekly market analysis recap."""

from datetime import date
from typing import TypedDict

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    ConflictOpenApiResponse,
    CreatedOpenApiResponse,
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
from market_analysis.models import WeeklyRecapModel
from market_analysis.open_api.request_serializers import (
    GenerateWeeklyRecapSerializer,
    GetWeeklyRecapSerializer,
)
from market_analysis.open_api.response_serializers import (
    WeeklyRecapReadinessResponseSerializer,
    WeeklyRecapResponseSerializer,
)
from market_analysis.services.llm_market_recap.weekly_recap import (
    WeeklyRecapIncompleteError,
    WeeklyRecapReadiness,
    generate_weekly_recap,
    get_weekly_recap,
    get_weekly_recap_readiness,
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
        tags=[ApiTags.MARKET_ANALYSIS],
        summary="Get weekly research recap",
        description=(
            "Return the AI-generated weekly market recap for the Mon–Fri week "
            "ending on week_friday."
        ),
        request_serializer=GetWeeklyRecapSerializer,
        response=OkOpenApiResponse(response_serializer=WeeklyRecapResponseSerializer),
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
                serializer=WeeklyRecapResponseSerializer(instance=recap)
            ),
        )


class GenerateWeeklyRecapView(BaseAPIView):
    """Generate or regenerate the weekly market recap for one Mon–Fri week."""

    @open_api(
        tags=[ApiTags.MARKET_ANALYSIS],
        summary="Generate weekly market analysis recap",
        description=(
            "Generate the weekly market recap for the Mon–Fri week ending on "
            "week_friday. Requires a daily recap for every session day unless "
            "US, France, and Japan are all on holiday that day."
        ),
        request_serializer=GenerateWeeklyRecapSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=WeeklyRecapResponseSerializer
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
        """Generate the weekly recap in-process and return the saved weekly recap."""
        week_friday: date = validated_data["week_friday"]
        if week_friday.weekday() != 4:
            raise ValidationError(detail="week_friday must be a Friday.")
        if not is_weekly_recap_calendar_unlocked(
            week_friday=week_friday, today=get_local_today()
        ):
            raise ValidationError(
                detail=(
                    "Weekly recap unlocks on the calendar Saturday after that "
                    "week's Friday."
                )
            )
        try:
            recap: WeeklyRecapModel = generate_weekly_recap(week_friday=week_friday)
        except WeeklyRecapIncompleteError:
            readiness_body: _WeeklyRecapReadinessResponseBody = (
                _get_weekly_recap_readiness_response_body(week_friday=week_friday)
            )
            return Response(
                data=get_serializer_payload(
                    serializer=WeeklyRecapReadinessResponseSerializer(
                        instance=readiness_body
                    )
                ),
                status=status.HTTP_409_CONFLICT,
            )
        return Response(
            data=get_serializer_payload(
                serializer=WeeklyRecapResponseSerializer(instance=recap)
            ),
            status=status.HTTP_201_CREATED,
        )
