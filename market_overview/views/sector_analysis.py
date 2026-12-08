"""Serve sector-analysis ingestion and lookup endpoints."""

from datetime import date
from typing import NotRequired, TypedDict

import redis.lock
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core.models import LocationChoices, OperationOutcomeChoices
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
from core.services.locks import release_redis_lock, try_acquire_redis_lock
from core.views import BaseAPIView
from market_overview.models.common import EquityIndexChoices
from market_overview.open_api.request_serializers import (
    GetSectorAnalysisSerializer,
    IngestHistoricalSectorAnalysisSerializer,
    IngestSectorAnalysisSerializer,
)
from market_overview.open_api.response_serializers import (
    GenerateBaseIndexMembersResponseSerializer,
    GetSectorAnalysisResponseSerializer,
    IngestSectorAnalysisResponseSerializer,
)
from market_overview.services.sector_analysis import (
    SectorAnalysisIngestionResult,
    SubsectorDailyMovesForLocation,
    get_lock_key_for_sector_analysis_ingestion,
    ingest_all_equity_index_subsector_daily_moves_for_date_range,
    ingest_equity_index_subsector_daily_moves_for_date_range,
    list_subsector_daily_moves_for_location_on_date,
    seed_index_members_from_json,
)


class GenerateBaseIndexMembersView(BaseAPIView):
    """Seed the Postgres index members from 'index_members.json'."""

    @open_api(
        tags=[ApiTags.SECTOR_ANALYSIS],
        summary="Generate base index members",
        description=(
            "Upsert every entry from 'index_members.json' into the Postgres "
            "index members used by sector-analysis ingest."
        ),
        response=OkOpenApiResponse(
            response_serializer=GenerateBaseIndexMembersResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="Invalid index_members.json"),
        ],
    )
    def post(self, _request: Request) -> Response:
        """Seed the index members from the JSON file."""
        try:
            index_member_count: int = seed_index_members_from_json()
        except ValueError as exc:
            raise ValidationError(detail=str(exc)) from exc
        return Response(
            data=get_serializer_payload(
                serializer=GenerateBaseIndexMembersResponseSerializer(
                    instance={
                        "message": "Index members successfully generated.",
                        "index_members": index_member_count,
                    }
                )
            ),
            status=status.HTTP_200_OK,
        )


class _IngestSectorAnalysisValidatedData(TypedDict):
    """Validated data for 'IngestSectorAnalysisSerializer'."""

    date: date
    equity_index: NotRequired[str]


class _IngestHistoricalSectorAnalysisValidatedData(TypedDict):
    """Validated data for 'IngestHistoricalSectorAnalysisSerializer'."""

    start_date: date
    end_date: date
    equity_index: NotRequired[str]


def _ingest_sector_analysis_window(
    start_date: date,
    end_date: date,
    equity_index_raw: str | None,
) -> list[SectorAnalysisIngestionResult]:
    """Ingest one or all equity indexes for an inclusive date window."""
    try:
        if equity_index_raw:
            return ingest_equity_index_subsector_daily_moves_for_date_range(
                equity_index=EquityIndexChoices(value=equity_index_raw),
                start_date=start_date,
                end_date=end_date,
            )
        return ingest_all_equity_index_subsector_daily_moves_for_date_range(
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as exc:
        raise ValidationError(detail=str(exc)) from exc


def _post_sector_analysis_ingest(
    start_date: date,
    end_date: date,
    equity_index_raw: str | None,
) -> Response:
    """Lock, ingest, and return the sector-analysis ingest response."""
    lock_key: str = get_lock_key_for_sector_analysis_ingestion(
        start_date=start_date,
        end_date=end_date,
    )
    lock: redis.lock.Lock | None = try_acquire_redis_lock(key=lock_key)
    if lock is None:
        return Response(
            data={
                "message": (
                    "Sector analysis ingestion already in progress for "
                    f"{start_date.isoformat()} .. {end_date.isoformat()}."
                )
            },
            status=status.HTTP_409_CONFLICT,
        )
    try:
        results: list[SectorAnalysisIngestionResult] = _ingest_sector_analysis_window(
            start_date=start_date,
            end_date=end_date,
            equity_index_raw=equity_index_raw,
        )
        window_label: str = (
            start_date.isoformat()
            if start_date == end_date
            else f"{start_date.isoformat()} .. {end_date.isoformat()}"
        )
        if not results:
            raise NotFound(
                detail=(
                    "No trading days with usable sector-analysis data for "
                    f"{window_label}."
                )
            )
        return Response(
            data=get_serializer_payload(
                serializer=IngestSectorAnalysisResponseSerializer(
                    instance={
                        "message": (
                            f"Sector analysis ingested successfully for {window_label}."
                        ),
                        "results": results,
                        "status": (
                            OperationOutcomeChoices.PARTIAL.value
                            if any(
                                result["names_missing_weight"]
                                or result["names_missing_return"]
                                for result in results
                            )
                            else OperationOutcomeChoices.SUCCESS.value
                        ),
                    }
                )
            ),
            status=status.HTTP_201_CREATED,
        )
    finally:
        release_redis_lock(lock=lock, key=lock_key)


class IngestSectorAnalysisView(BaseAPIView):
    """Ingest sector-analysis subsector day moves for one trading day."""

    @open_api(
        tags=[ApiTags.SECTOR_ANALYSIS],
        summary="Ingest sector analysis",
        description=(
            "Scrape single-name closes and index-weight proxies, aggregate to "
            "subsector weight / return / contribution, and store one trading day. "
            "Requires the index members "
            "(POST /markets/sector-analysis/generate-base-index-members)."
        ),
        request_serializer=IngestSectorAnalysisSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=IngestSectorAnalysisResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="date is required | equity_index is not a valid choice | "
                "Index members table is empty"
            ),
            NotFoundOpenApiResponse(
                message="No trading days with usable sector-analysis data"
            ),
            ConflictOpenApiResponse(
                message="Sector analysis ingestion already in progress for this date."
            ),
        ],
    )
    def post(self, validated_data: _IngestSectorAnalysisValidatedData) -> Response:
        """Ingest sector analysis for one date, optionally one equity index."""
        target_date: date = validated_data["date"]
        return _post_sector_analysis_ingest(
            start_date=target_date,
            end_date=target_date,
            equity_index_raw=validated_data.get("equity_index"),
        )


class IngestHistoricalSectorAnalysisView(BaseAPIView):
    """Ingest sector-analysis subsector day moves for a date window."""

    @open_api(
        tags=[ApiTags.SECTOR_ANALYSIS],
        summary="Ingest historical sector analysis",
        description=(
            "Scrape single-name closes and index-weight proxies, aggregate to "
            "subsector weight / return / contribution, and store every trading "
            "day in [start_date, end_date] inclusive. Requires the index members "
            "(POST /markets/sector-analysis/generate-base-index-members)."
        ),
        request_serializer=IngestHistoricalSectorAnalysisSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=IngestSectorAnalysisResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="start_date is required | end_date is required | "
                "end_date must be greater than or equal to start_date. | "
                "equity_index is not a valid choice | Index members table is empty"
            ),
            NotFoundOpenApiResponse(
                message="No trading days with usable sector-analysis data"
            ),
            ConflictOpenApiResponse(
                message="Sector analysis ingestion already in progress for this date window."
            ),
        ],
    )
    def post(
        self, validated_data: _IngestHistoricalSectorAnalysisValidatedData
    ) -> Response:
        """Ingest sector analysis for a date window, optionally one equity index."""
        return _post_sector_analysis_ingest(
            start_date=validated_data["start_date"],
            end_date=validated_data["end_date"],
            equity_index_raw=validated_data.get("equity_index"),
        )


class _GetSectorAnalysisValidatedData(TypedDict):
    """Validated data for 'GetSectorAnalysisSerializer'."""

    date: date
    location: str


class GetSectorAnalysisView(BaseAPIView):
    """Get stored subsector day moves for one region and trading day."""

    @open_api(
        tags=[ApiTags.SECTOR_ANALYSIS],
        summary="Get sector analysis",
        description=(
            "Return stored subsector weight, return, contribution, and top movers "
            "for one US / FR / JP region on a trading day."
        ),
        request_serializer=GetSectorAnalysisSerializer,
        response=OkOpenApiResponse(
            response_serializer=GetSectorAnalysisResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="date is required | location is required | "
                "location must be US, FR, or JP"
            ),
        ],
    )
    def get(self, validated_data: _GetSectorAnalysisValidatedData) -> Response:
        """Return stored subsector day moves for the requested location and date."""
        payload: SubsectorDailyMovesForLocation = (
            list_subsector_daily_moves_for_location_on_date(
                location=LocationChoices(value=validated_data["location"]),
                target_date=validated_data["date"],
            )
        )
        return Response(
            data=get_serializer_payload(
                serializer=GetSectorAnalysisResponseSerializer(instance=payload)
            ),
            status=status.HTTP_200_OK,
        )
