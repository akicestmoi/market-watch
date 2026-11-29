"""Serve bond-auction ingest and list endpoints."""

from datetime import date
from typing import NotRequired, TypedDict

import redis.lock
from rest_framework import status
from rest_framework.response import Response

import market_overview.services.bond_auctions as bond_auctions
from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    ConflictOpenApiResponse,
    CreatedOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.services.calendar import get_local_today, get_market_watch_as_of_date
from core.services.locks import release_redis_lock, try_acquire_redis_lock
from core.views import BaseAPIView
from market_overview.models.common import LocationChoices
from market_overview.open_api.request_serializers import (
    GetBondAuctionsSerializer,
    IngestBondAuctionsSerializer,
)
from market_overview.open_api.response_serializers import (
    GetBondAuctionsResponseSerializer,
    IngestBondAuctionsResponseSerializer,
)
from market_overview.services.bond_auctions import BondAuctionIngestionRunResult
from market_overview.services.config import BOND_AUCTION_LOCATIONS


class _IngestBondAuctionsValidatedData(TypedDict):
    """Validated data for 'IngestBondAuctionsSerializer'."""

    location: NotRequired[str]
    start_date: NotRequired[date]
    end_date: NotRequired[date]


class _IngestBondAuctionsResponse(TypedDict):
    """Hold the JSON body returned after a bond-auction ingest run."""

    message: str
    start_date: str
    end_date: str
    results: list[bond_auctions.BondAuctionIngestionResult]


class IngestBondAuctionsView(BaseAPIView):
    """Ingest bond auctions for an optional location and date window."""

    @open_api(
        tags=[ApiTags.BOND_AUCTIONS],
        summary="Ingest bond auctions",
        description=(
            "Scrape official US / FR / JP auction calendars and results, then upsert "
            "stored auctions. Omit location to ingest every supported country. "
            "Omit dates to use the short T+1 results lookback through the calendar "
            "forward window."
        ),
        request_serializer=IngestBondAuctionsSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=IngestBondAuctionsResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="location is not a valid choice | start_date is not a valid date | "
                "end_date is not a valid date | end_date is before start_date"
            ),
            ConflictOpenApiResponse(
                message="Bond auction ingestion already in progress."
            ),
        ],
    )
    def post(self, validated_data: _IngestBondAuctionsValidatedData) -> Response:
        """Ingest bond auctions for the requested location and date window."""
        location_raw: str | None = validated_data.get("location")
        location: LocationChoices | None = (
            LocationChoices(value=location_raw) if location_raw else None
        )
        if location is not None and location not in BOND_AUCTION_LOCATIONS:
            return Response(
                data={"message": "location must be US, FR, or JP"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        as_of: date = get_market_watch_as_of_date()
        start_date: date = validated_data.get("start_date") or (
            bond_auctions.get_lookback_start_for_bond_auction_results(as_of=as_of)
        )
        end_date: date = validated_data.get("end_date") or (
            bond_auctions.get_window_end_for_bond_auction_calendar(
                as_of=get_local_today()
            )
        )
        if end_date < start_date:
            return Response(
                data={"message": "end_date is before start_date"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        lock_key: str = bond_auctions.get_lock_key_for_bond_auction_ingestion(
            location=location
        )
        lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
        if lock is None:
            return Response(
                data={"message": "Bond auction ingestion already in progress."},
                status=status.HTTP_409_CONFLICT,
            )
        try:
            run_result: BondAuctionIngestionRunResult = (
                bond_auctions.ingest_bond_auctions(
                    location=location,
                    start_date=start_date,
                    end_date=end_date,
                )
            )
            return Response(
                data=_IngestBondAuctionsResponse(
                    message="Bond auctions ingested successfully.",
                    start_date=run_result["start_date"],
                    end_date=run_result["end_date"],
                    results=run_result["results"],
                ),
                status=status.HTTP_201_CREATED,
            )
        finally:
            release_redis_lock(lock=lock, key=lock_key)


class _GetBondAuctionsValidatedData(TypedDict):
    """Validated data for 'GetBondAuctionsSerializer'."""

    location: NotRequired[str]
    start_date: NotRequired[date]
    end_date: NotRequired[date]


class _GetBondAuctionsResponse(TypedDict):
    """Hold stored bond auctions returned by the list endpoint."""

    auctions: list[bond_auctions.BondAuctionRecord]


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
                message="location is not a valid choice | start_date is not a valid date | "
                "end_date is not a valid date | end_date is before start_date"
            ),
        ],
    )
    def get(self, validated_data: _GetBondAuctionsValidatedData) -> Response:
        """Return stored bond auctions for the requested filters."""
        location_raw: str | None = validated_data.get("location")
        location: LocationChoices | None = (
            LocationChoices(value=location_raw) if location_raw else None
        )
        if location is not None and location not in BOND_AUCTION_LOCATIONS:
            return Response(
                data={"message": "location must be US, FR, or JP"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        start_date: date | None = validated_data.get("start_date")
        end_date: date | None = validated_data.get("end_date")
        if start_date is not None and end_date is not None and end_date < start_date:
            return Response(
                data={"message": "end_date is before start_date"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        response_body: _GetBondAuctionsResponse = _GetBondAuctionsResponse(
            auctions=bond_auctions.list_bond_auctions(
                location=location,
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
