"""HTTP views for operator Redis cache invalidation."""

from typing import TypedDict

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from core.open_api.schema import ApiTags, OkOpenApiResponse, open_api
from core.open_api.serializers import get_serializer_payload
from core.services.cache import (
    VersionedRedisCacheBumpResult,
    bump_all_versioned_redis_caches,
)
from core.views import BaseAPIView
from management.open_api.response_serializers import (
    BumpAllCachesResponseSerializer,
)


class _BumpAllCachesResponseBody(TypedDict):
    """JSON body returned after bumping every version-stamped cache."""

    message: str
    caches: list[VersionedRedisCacheBumpResult]


class BumpAllCachesView(BaseAPIView):
    """Bump every registered version-stamped Redis cache."""

    @open_api(
        tags=[ApiTags.MANAGEMENT],
        summary="Bump all caches",
        description=(
            "Increment the version stamp for every registered Redis cache "
            "(economic display, sector analysis page, bond market page, "
            "earnings watchlist, and probability matrix) and delete their "
            "payload keys. Page get/set still lives in each owning app; this "
            "only invalidates."
        ),
        response=OkOpenApiResponse(response_serializer=BumpAllCachesResponseSerializer),
        error_responses=[],
    )
    def post(self, _request: Request) -> Response:
        """Bump all version-stamped caches and return the new versions."""
        caches: list[VersionedRedisCacheBumpResult] = bump_all_versioned_redis_caches()
        response_body: _BumpAllCachesResponseBody = _BumpAllCachesResponseBody(
            message="All version-stamped caches bumped.",
            caches=caches,
        )
        return Response(
            data=get_serializer_payload(
                serializer=BumpAllCachesResponseSerializer(instance=response_body)
            ),
            status=status.HTTP_200_OK,
        )
