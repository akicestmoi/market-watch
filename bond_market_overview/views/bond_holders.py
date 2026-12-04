"""Serve bond-holder ingest and list endpoints."""

from datetime import date
from typing import NotRequired, TypedDict

from rest_framework import status
from rest_framework.response import Response

from bond_market_overview.models.bond_holders import BondHolderInstrumentTypeChoices
from bond_market_overview.open_api.request_serializers import (
    GetBondHoldersSerializer,
    IngestBondHoldersSerializer,
    IngestHistoricalBondHoldersSerializer,
)
from bond_market_overview.open_api.response_serializers import (
    GetBondHoldersResponseSerializer,
    IngestBondHoldersResponseSerializer,
)
from bond_market_overview.services.bond_holders import (
    BondHolderIngestionResult,
    BondHolderIngestionRunResult,
    BondHolderRecord,
    QuarterWindow,
    get_quarter_window_containing_date,
    ingest_bond_holders,
    list_bond_holders,
)
from bond_market_overview.services.config import BOND_HOLDER_LOCATIONS
from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    ConflictOpenApiResponse,
    CreatedOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.services.locks import ResourceLocked
from core.views import BaseAPIView
from market_overview.models.common import LocationChoices


class _IngestBondHoldersValidatedData(TypedDict):
    """Validated data for 'IngestBondHoldersSerializer'."""

    date: date
    location: NotRequired[str | None]


class _IngestHistoricalBondHoldersValidatedData(TypedDict):
    """Validated data for 'IngestHistoricalBondHoldersSerializer'."""

    start_date: date
    end_date: date
    location: NotRequired[str | None]


class _IngestBondHoldersResponse(TypedDict):
    """Hold the JSON body returned after a bond-holder ingest run."""

    message: str
    start_date: str
    end_date: str
    results: list[BondHolderIngestionResult]


def _parse_optional_bond_holder_location(
    location_raw: str | None,
) -> LocationChoices | None | Response:
    """Return a supported location, None for all, or a 400 Response if invalid."""
    if not location_raw:
        return None
    location: LocationChoices = LocationChoices(value=location_raw)
    if location not in BOND_HOLDER_LOCATIONS:
        return Response(
            data={"message": "location must be US, FR, or JP"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return location


def _parse_optional_bond_holder_instrument_type(
    instrument_type_raw: str | None,
) -> BondHolderInstrumentTypeChoices | None:
    """Return an instrument filter, or None when the query omits it."""
    if not instrument_type_raw:
        return None
    return BondHolderInstrumentTypeChoices(value=instrument_type_raw)


class IngestBondHoldersView(BaseAPIView):
    """Ingest bond holders for the quarter that contains one date."""

    @open_api(
        tags=[ApiTags.BOND_HOLDERS],
        summary="Ingest bond holders",
        description=(
            "Scrape official US, French, and Japanese sovereign-debt holder "
            "stocks for the quarter that contains the given date, then upsert "
            "them. Omit location to ingest every supported country. History "
            "from 2000 is available on the historical ingest endpoint."
        ),
        request_serializer=IngestBondHoldersSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=IngestBondHoldersResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="date is required | location is not a valid choice | "
                "location must be US, FR, or JP"
            ),
            ConflictOpenApiResponse(
                message="Bond holder ingestion already in progress."
            ),
        ],
    )
    def post(self, validated_data: _IngestBondHoldersValidatedData) -> Response:
        """Ingest bond holders for the quarter that contains the requested date."""
        location_or_error: LocationChoices | None | Response = (
            _parse_optional_bond_holder_location(
                location_raw=validated_data.get("location")
            )
        )
        if isinstance(location_or_error, Response):
            return location_or_error
        quarter_window: QuarterWindow = get_quarter_window_containing_date(
            day=validated_data["date"]
        )
        try:
            run_result: BondHolderIngestionRunResult = ingest_bond_holders(
                location=location_or_error,
                start_date=quarter_window.start_date,
                end_date=quarter_window.end_date,
            )
        except ResourceLocked:
            return Response(
                data={"message": "Bond holder ingestion already in progress."},
                status=status.HTTP_409_CONFLICT,
            )
        response_body: _IngestBondHoldersResponse = _IngestBondHoldersResponse(
            message="Bond holders ingested successfully.",
            start_date=run_result["start_date"],
            end_date=run_result["end_date"],
            results=run_result["results"],
        )
        return Response(
            data=get_serializer_payload(
                serializer=IngestBondHoldersResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_201_CREATED,
        )


class IngestHistoricalBondHoldersView(BaseAPIView):
    """Ingest bond holders over an inclusive date window."""

    @open_api(
        tags=[ApiTags.BOND_HOLDERS],
        summary="Ingest historical bond holders",
        description=(
            "Scrape official US, French, and Japanese sovereign-debt holder "
            "stocks whose quarter-end falls in the inclusive window, then "
            "upsert them. A start date of 2000-01-01 backfills from 2000-Q1. "
            "Omit location to ingest every supported country."
        ),
        request_serializer=IngestHistoricalBondHoldersSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=IngestBondHoldersResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="start_date is required | end_date is required | "
                "location is not a valid choice | location must be US, FR, or JP | "
                "end_date must be greater than or equal to start_date."
            ),
            ConflictOpenApiResponse(
                message="Bond holder ingestion already in progress."
            ),
        ],
    )
    def post(
        self, validated_data: _IngestHistoricalBondHoldersValidatedData
    ) -> Response:
        """Ingest bond holders for the requested inclusive date window."""
        location_or_error: LocationChoices | None | Response = (
            _parse_optional_bond_holder_location(
                location_raw=validated_data.get("location")
            )
        )
        if isinstance(location_or_error, Response):
            return location_or_error
        try:
            run_result: BondHolderIngestionRunResult = ingest_bond_holders(
                location=location_or_error,
                start_date=validated_data["start_date"],
                end_date=validated_data["end_date"],
            )
        except ResourceLocked:
            return Response(
                data={"message": "Bond holder ingestion already in progress."},
                status=status.HTTP_409_CONFLICT,
            )
        response_body: _IngestBondHoldersResponse = _IngestBondHoldersResponse(
            message="Bond holders ingested successfully.",
            start_date=run_result["start_date"],
            end_date=run_result["end_date"],
            results=run_result["results"],
        )
        return Response(
            data=get_serializer_payload(
                serializer=IngestBondHoldersResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_201_CREATED,
        )


class _GetBondHoldersValidatedData(TypedDict):
    """Validated data for 'GetBondHoldersSerializer'."""

    location: NotRequired[str]
    instrument_type: NotRequired[str]
    start_date: NotRequired[date]
    end_date: NotRequired[date]


class _GetBondHoldersResponse(TypedDict):
    """Hold stored bond holders returned by the list endpoint."""

    holders: list[BondHolderRecord]


class GetBondHoldersView(BaseAPIView):
    """List stored bond holders filtered by location, instrument, and date window."""

    @open_api(
        tags=[ApiTags.BOND_HOLDERS],
        summary="Get bond holders",
        description=(
            "Return stored US / FR / JP sovereign-debt holder amounts. Filter by "
            "location, instrument type, and an optional inclusive reference-date "
            "window."
        ),
        request_serializer=GetBondHoldersSerializer,
        response=OkOpenApiResponse(
            response_serializer=GetBondHoldersResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="location is not a valid choice | location must be US, FR, "
                "or JP | instrument_type is not a valid choice | start_date is not "
                "a valid date | end_date is not a valid date | end_date is before "
                "start_date"
            ),
        ],
    )
    def get(self, validated_data: _GetBondHoldersValidatedData) -> Response:
        """Return stored bond holders for the requested filters."""
        location_or_error: LocationChoices | None | Response = (
            _parse_optional_bond_holder_location(
                location_raw=validated_data.get("location")
            )
        )
        if isinstance(location_or_error, Response):
            return location_or_error
        start_date: date | None = validated_data.get("start_date")
        end_date: date | None = validated_data.get("end_date")
        if start_date is not None and end_date is not None and end_date < start_date:
            return Response(
                data={"message": "end_date is before start_date"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        response_body: _GetBondHoldersResponse = _GetBondHoldersResponse(
            holders=list_bond_holders(
                location=location_or_error,
                instrument_type=_parse_optional_bond_holder_instrument_type(
                    instrument_type_raw=validated_data.get("instrument_type")
                ),
                start_date=start_date,
                end_date=end_date,
            ),
        )
        return Response(
            data=get_serializer_payload(
                serializer=GetBondHoldersResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_200_OK,
        )
