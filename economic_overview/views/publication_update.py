"""API views for publication schedule and monthly calendar-less updates."""

from datetime import date
from typing import TypedDict

from django.db.models import QuerySet
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from core.models import OperationOutcomeChoices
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
from core.services.locks import acquire_redis_lock
from core.views import BaseAPIView
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
)
from economic_overview.open_api.request_serializers import (
    SyncNotSyncedIndicatorsSerializer,
    UpdatePublicationScheduleSerializer,
)
from economic_overview.open_api.response_serializers import (
    ListScheduleNotSyncedIndicatorsResponseSerializer,
    MonthlyPublicationUpdateResponseSerializer,
    SyncNotSyncedIndicatorsResponseSerializer,
    UpdatePublicationScheduleResponseSerializer,
)
from economic_overview.services.economic_data.indicators import (
    ScheduleNotSyncedIndicator,
    SyncNotSyncedIndicatorsResult,
    get_economic_indicators_by_names,
    list_schedule_not_synced_indicators,
    sync_not_synced_indicators,
)
from economic_overview.services.economic_data.monthly_update import (
    MonthlyUpdateReport,
    run_monthly_publication_update,
)
from economic_overview.services.publication import update_publication_schedules
from economic_overview.views.economic_data import EconomicOverviewBaseView


class _ListScheduleNotSyncedIndicatorsResponse(TypedDict):
    """JSON body for the schedule-not-synced indicators list."""

    indicators: list[ScheduleNotSyncedIndicator]


class ListScheduleNotSyncedIndicatorsView(BaseAPIView):
    """List calendar-mode indicators whose release schedule is still not synced."""

    @open_api(
        tags=[ApiTags.PUBLICATION_SCHEDULE],
        summary="List schedule-not-synced indicators",
        description=(
            "Return indicators whose release calendar is marked not synced, "
            "including hidden ones, with their current and next publication "
            "dates when known."
        ),
        response=OkOpenApiResponse(
            response_serializer=ListScheduleNotSyncedIndicatorsResponseSerializer
        ),
        error_responses=[],
    )
    def get(self, _request: Request) -> Response:
        """Return every indicator still waiting on a calendar roll."""
        response_body: _ListScheduleNotSyncedIndicatorsResponse = (
            _ListScheduleNotSyncedIndicatorsResponse(
                indicators=list_schedule_not_synced_indicators()
            )
        )
        return Response(
            data=get_serializer_payload(
                serializer=ListScheduleNotSyncedIndicatorsResponseSerializer(
                    instance=response_body
                )
            ),
            status=status.HTTP_200_OK,
        )


class _SyncNotSyncedIndicatorsValidatedData(TypedDict, total=False):
    """Validated data for 'SyncNotSyncedIndicatorsSerializer'."""

    start_date: date
    end_date: date


class SyncNotSyncedIndicatorsView(BaseAPIView):
    """Roll release calendars that are still marked not synced."""

    @open_api(
        tags=[ApiTags.PUBLICATION_SCHEDULE],
        summary="Sync not-synced indicators",
        description=(
            "List indicators whose release calendar is still not synced, then "
            "roll only those. Omit both dates to sync every one. Pass one or "
            "both dates to keep indicators whose current or next publication "
            "date falls in that window."
        ),
        request_serializer=SyncNotSyncedIndicatorsSerializer,
        response=OkOpenApiResponse(
            response_serializer=SyncNotSyncedIndicatorsResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="end_date must be greater than or equal to start_date."
            )
        ],
    )
    def post(self, validated_data: _SyncNotSyncedIndicatorsValidatedData) -> Response:
        """Roll calendars that are still marked not synced."""
        result: SyncNotSyncedIndicatorsResult = sync_not_synced_indicators(
            start_date=validated_data.get("start_date"),
            end_date=validated_data.get("end_date"),
        )
        return Response(
            data=get_serializer_payload(
                serializer=SyncNotSyncedIndicatorsResponseSerializer(instance=result)
            ),
            status=status.HTTP_200_OK,
        )


class RunMonthlyPublicationUpdateView(BaseAPIView):
    """Update indicators tagged for monthly calendar-less refresh."""

    @open_api(
        tags=[ApiTags.ECONOMIC_DATA],
        summary="Run Monthly Publication Update",
        description=(
            "Refresh indicators without an official release calendar "
            "(MONTHLY_UPDATE). Manual trigger: runs immediately regardless of "
            "calendar day."
        ),
        response=CreatedOpenApiResponse(
            response_serializer=MonthlyPublicationUpdateResponseSerializer
        ),
        error_responses=[
            ConflictOpenApiResponse(
                message="Monthly publication update is already in progress."
            ),
        ],
    )
    def post(self, _request: Request) -> Response:
        """Run the monthly calendar-less publication update."""
        with acquire_redis_lock(
            key="economic_overview:monthly_publication_update",
            locked_detail="Monthly publication update is already in progress.",
        ):
            report: MonthlyUpdateReport = run_monthly_publication_update(force=True)
        return Response(
            data=get_serializer_payload(
                serializer=MonthlyPublicationUpdateResponseSerializer(instance=report)
            ),
            status=status.HTTP_201_CREATED,
        )


class _UpdatePublicationScheduleValidatedData(TypedDict, total=False):
    """Validated data for 'UpdatePublicationScheduleSerializer'."""

    indicator_names: list[str]


class UpdatePublicationScheduleView(EconomicOverviewBaseView):
    """Update Publication Schedule APIView."""

    @open_api(
        tags=[ApiTags.PUBLICATION_SCHEDULE],
        summary="Update Publication Schedule",
        description=(
            "Update publication schedules. Pass `indicator_names` to restrict; "
            "omit or pass an empty list to update all indicators."
        ),
        request_serializer=UpdatePublicationScheduleSerializer,
        response=OkOpenApiResponse(
            response_serializer=UpdatePublicationScheduleResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="indicator_names must be a list of strings."
            ),
            NotFoundOpenApiResponse(message="Indicator not found"),
        ],
    )
    def post(self, validated_data: _UpdatePublicationScheduleValidatedData) -> Response:
        """Update publication schedule for specific economic indicators."""
        indicator_names: list[str] = validated_data.get("indicator_names", [])

        self._validate_indicators_exist(indicator_names=indicator_names)

        indicators: QuerySet[EconomicIndicatorInformationModel] = (
            get_economic_indicators_by_names(indicator_names=indicator_names)
        )
        schedule_not_updated: list[str] = update_publication_schedules(
            indicators=indicators
        )
        return Response(
            data=get_serializer_payload(
                serializer=UpdatePublicationScheduleResponseSerializer(
                    instance={
                        "message": "Publication schedule successfully updated.",
                        "schedule_not_updated": schedule_not_updated,
                        "status": (
                            OperationOutcomeChoices.PARTIAL.value
                            if schedule_not_updated
                            else OperationOutcomeChoices.SUCCESS.value
                        ),
                    },
                )
            ),
            status=status.HTTP_200_OK,
        )
