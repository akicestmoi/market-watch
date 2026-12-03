"""API views for holiday ingestion and lookup."""

import logging
from datetime import date
from typing import TypedDict

from django.db.models import QuerySet
from rest_framework import status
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
from market_overview.models.common import LocationChoices
from market_overview.models.holidays import HolidayModel
from market_overview.open_api.request_serializers import (
    DeleteHolidaysSerializer,
    IngestHolidaysSerializer,
    ListHolidaysSerializer,
)
from market_overview.open_api.response_serializers import (
    DeleteHolidaysResponseSerializer,
    HolidayResponseSerializer,
)
from market_overview.services.config import HOLIDAY_COUNTRIES
from market_overview.services.holidays import (
    delete_holidays_before_date,
    get_holidays,
    ingest_one_year_holidays,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class _IngestHolidaysValidatedData(TypedDict, total=False):
    """Validated data for 'IngestHolidaysSerializer'."""

    date: date
    location: str


class IngestHolidaysView(BaseAPIView):
    """Ingest Holidays APIView."""

    @open_api(
        tags=[ApiTags.HOLIDAYS],
        summary="Ingest Holidays",
        description=(
            "Ingest holidays for a given year and country code from external API."
        ),
        request_serializer=IngestHolidaysSerializer,
        response=CreatedOpenApiResponse(),
        error_responses=[
            BadRequestOpenApiResponse(message="Invalid location or date.")
        ],
    )
    def post(self, validated_data: _IngestHolidaysValidatedData) -> Response:
        """Ingest holidays for a given year and country code."""
        holiday_date: date = validated_data.get("date", get_local_today())
        location_raw: str | None = validated_data.get("location")
        location: LocationChoices | None = (
            LocationChoices(value=location_raw) if location_raw else None
        )

        all_locations: list[LocationChoices] = (
            HOLIDAY_COUNTRIES if not location else [location]
        )
        for location in all_locations:
            logger.info(
                msg=f"Ingesting holidays for {location.value} starting from {holiday_date}",
            )
            ingest_one_year_holidays(holiday_start_date=holiday_date, location=location)
        return Response(
            data={"message": "Holidays successfully ingested."},
            status=status.HTTP_201_CREATED,
        )


class _ListHolidaysValidatedData(TypedDict, total=False):
    """Validated data for 'ListHolidaysSerializer'."""

    location: str
    year: int
    months: list[int]


class _DeleteHolidaysValidatedData(TypedDict):
    """Validated data for 'DeleteHolidaysSerializer'."""

    date: date


class HolidaysDetailsView(BaseAPIView):
    """Holidays Details APIView."""

    @open_api(
        tags=[ApiTags.HOLIDAYS],
        summary="List Holidays",
        description=("List holidays for a given date and country code."),
        request_serializer=ListHolidaysSerializer,
        response=OkOpenApiResponse(response_serializer=HolidayResponseSerializer),
        error_responses=[BadRequestOpenApiResponse(message="Invalid month.")],
    )
    def get(self, validated_data: _ListHolidaysValidatedData) -> Response:
        """List holidays for a given year, country code, and optionally by months."""
        location_raw: str | None = validated_data.get("location")
        location: LocationChoices | None = (
            LocationChoices(value=location_raw) if location_raw else None
        )
        year: int | None = validated_data.get("year")
        months: list[int] = validated_data.get("months") or []

        holiday_rows: QuerySet[HolidayModel] = get_holidays(
            location=location, year=year, months=months
        )
        return Response(
            data=get_serializer_payload(
                serializer=HolidayResponseSerializer(instance=holiday_rows, many=True)
            ),
            status=status.HTTP_200_OK,
        )

    @open_api(
        tags=[ApiTags.HOLIDAYS],
        summary="Delete Holidays",
        description="Delete holidays before a given year.",
        request_serializer=DeleteHolidaysSerializer,
        response=OkOpenApiResponse(
            response_serializer=DeleteHolidaysResponseSerializer
        ),
        error_responses=[BadRequestOpenApiResponse(message="date is required")],
    )
    def delete(self, validated_data: _DeleteHolidaysValidatedData) -> Response:
        """Delete holidays before a given year."""
        holiday_date: date = validated_data["date"]

        delete_holidays_before_date(holiday_date=holiday_date)
        return Response(
            data=get_serializer_payload(
                serializer=DeleteHolidaysResponseSerializer(
                    instance={"message": "Holidays successfully deleted."},
                )
            ),
            status=status.HTTP_200_OK,
        )
