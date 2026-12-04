"""Serve bond-auction ingest and list endpoints."""

from datetime import date
from typing import NotRequired, TypedDict

import redis.lock
from rest_framework import status
from rest_framework.response import Response

from bond_market_overview.open_api.request_serializers import (
    GetBondAuctionsSerializer,
    IngestBondAuctionsSerializer,
    IngestHistoricalBondAuctionsSerializer,
)
from bond_market_overview.open_api.response_serializers import (
    GetBondAuctionsResponseSerializer,
    IngestBondAuctionsResponseSerializer,
)
from bond_market_overview.services.bond_auctions import (
    BondAuctionIngestionResult,
    BondAuctionIngestionRunResult,
    BondAuctionRecord,
    get_lock_key_for_bond_auction_ingestion,
    ingest_bond_auctions,
    list_bond_auctions,
)
from bond_market_overview.services.config import BOND_AUCTION_LOCATIONS
from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    ConflictOpenApiResponse,
    CreatedOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.services.locks import release_redis_lock, try_acquire_redis_lock
from core.views import BaseAPIView
from market_overview.models.common import LocationChoices


class _IngestBondAuctionsValidatedData(TypedDict):
    """Validated data for 'IngestBondAuctionsSerializer'."""

    date: date
    location: NotRequired[str]


class _IngestHistoricalBondAuctionsValidatedData(TypedDict):
    """Validated data for 'IngestHistoricalBondAuctionsSerializer'."""

    start_date: date
    end_date: date
    location: NotRequired[str]


class _IngestBondAuctionsResponse(TypedDict):
    """Hold the JSON body returned after a bond-auction ingest run."""

    message: str
    start_date: str
    end_date: str
    results: list[BondAuctionIngestionResult]


def _parse_optional_bond_auction_location(
    location_raw: str | None,
) -> LocationChoices | None | Response:
    """Return a supported location, None for all, or a 400 Response if invalid."""
    if not location_raw:
        return None
    location: LocationChoices = LocationChoices(value=location_raw)
    if location not in BOND_AUCTION_LOCATIONS:
        return Response(
            data={"message": "location must be US, FR, or JP"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return location


def _ingest_bond_auctions_for_window(
    *,
    location: LocationChoices | None,
    start_date: date,
    end_date: date,
) -> Response:
    """Acquire the ingest lock and scrape/upsert auctions for the date window."""
    lock_key: str = get_lock_key_for_bond_auction_ingestion(location=location)
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        return Response(
            data={"message": "Bond auction ingestion already in progress."},
            status=status.HTTP_409_CONFLICT,
        )
    try:
        run_result: BondAuctionIngestionRunResult = ingest_bond_auctions(
            location=location,
            start_date=start_date,
            end_date=end_date,
        )
        response_body: _IngestBondAuctionsResponse = _IngestBondAuctionsResponse(
            message="Bond auctions ingested successfully.",
            start_date=run_result["start_date"],
            end_date=run_result["end_date"],
            results=run_result["results"],
        )
        return Response(
            data=get_serializer_payload(
                serializer=IngestBondAuctionsResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_201_CREATED,
        )
    finally:
        release_redis_lock(lock=lock, key=lock_key)


class IngestBondAuctionsView(BaseAPIView):
    """Ingest bond auctions for one as-of auction day."""

    @open_api(
        tags=[ApiTags.BOND_AUCTIONS],
        summary="Ingest bond auctions",
        description=(
            "Scrape official US / FR / JP auction calendars and results for one "
            "auction day, then upsert stored auctions. Omit location to ingest "
            "every supported country."
        ),
        request_serializer=IngestBondAuctionsSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=IngestBondAuctionsResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="date is required | location is not a valid choice | "
                "location must be US, FR, or JP"
            ),
            ConflictOpenApiResponse(
                message="Bond auction ingestion already in progress."
            ),
        ],
    )
    def post(self, validated_data: _IngestBondAuctionsValidatedData) -> Response:
        """Ingest bond auctions for the requested as-of auction day."""
        location_or_error: LocationChoices | None | Response = (
            _parse_optional_bond_auction_location(
                location_raw=validated_data.get("location")
            )
        )
        if isinstance(location_or_error, Response):
            return location_or_error
        as_of: date = validated_data["date"]
        return _ingest_bond_auctions_for_window(
            location=location_or_error,
            start_date=as_of,
            end_date=as_of,
        )


class IngestHistoricalBondAuctionsView(BaseAPIView):
    """Ingest bond auctions over an inclusive auction-date window."""

    @open_api(
        tags=[ApiTags.BOND_AUCTIONS],
        summary="Ingest historical bond auctions",
        description=(
            "Scrape official US / FR / JP auction calendars and results over an "
            "inclusive auction-date window, then upsert stored auctions. Omit "
            "location to ingest every supported country."
        ),
        request_serializer=IngestHistoricalBondAuctionsSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=IngestBondAuctionsResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="start_date is required | end_date is required | "
                "location is not a valid choice | location must be US, FR, or JP | "
                "end_date must be greater than or equal to start_date."
            ),
            ConflictOpenApiResponse(
                message="Bond auction ingestion already in progress."
            ),
        ],
    )
    def post(
        self, validated_data: _IngestHistoricalBondAuctionsValidatedData
    ) -> Response:
        """Ingest bond auctions for the requested inclusive date window."""
        location_or_error: LocationChoices | None | Response = (
            _parse_optional_bond_auction_location(
                location_raw=validated_data.get("location")
            )
        )
        if isinstance(location_or_error, Response):
            return location_or_error
        return _ingest_bond_auctions_for_window(
            location=location_or_error,
            start_date=validated_data["start_date"],
            end_date=validated_data["end_date"],
        )


class _GetBondAuctionsValidatedData(TypedDict):
    """Validated data for 'GetBondAuctionsSerializer'."""

    location: NotRequired[str]
    start_date: NotRequired[date]
    end_date: NotRequired[date]


class _GetBondAuctionsResponse(TypedDict):
    """Hold stored bond auctions returned by the list endpoint."""

    auctions: list[BondAuctionRecord]


class GetBondAuctionsView(BaseAPIView):
    """List stored bond auctions filtered by location and date window."""

    @open_api(
        tags=[ApiTags.BOND_AUCTIONS],
        summary="Get bond auctions",
        description=(
            "Return stored US / FR / JP bond auctions. Filter by location and an "
            "optional inclusive auction-date window."
        ),
        request_serializer=GetBondAuctionsSerializer,
        response=OkOpenApiResponse(
            response_serializer=GetBondAuctionsResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="location is not a valid choice | location must be US, FR, or JP | "
                "start_date is not a valid date | end_date is not a valid date | "
                "end_date is before start_date"
            ),
        ],
    )
    def get(self, validated_data: _GetBondAuctionsValidatedData) -> Response:
        """Return stored bond auctions for the requested filters."""
        location_or_error: LocationChoices | None | Response = (
            _parse_optional_bond_auction_location(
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
        response_body: _GetBondAuctionsResponse = _GetBondAuctionsResponse(
            auctions=list_bond_auctions(
                location=location_or_error,
                start_date=start_date,
                end_date=end_date,
            ),
        )
        return Response(
            data=get_serializer_payload(
                serializer=GetBondAuctionsResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_200_OK,
        )
