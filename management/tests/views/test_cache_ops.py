"""Tests for POST /management/cache/bump."""

from unittest.mock import MagicMock, patch

from rest_framework.response import Response
from rest_framework.test import APITestCase

from core.services.cache import VersionedRedisCacheBumpResult, VersionedRedisCacheName


class TestBumpAllCachesView(APITestCase):
    """Test cases for bumping every version-stamped Redis cache."""

    def setUp(self) -> None:
        """Configure the path under test."""
        self.base_url: str = "/management/cache/bump"

    @patch(target="management.views.cache_ops.bump_all_versioned_redis_caches")
    def test_bump_all_caches(
        self, mock_bump_all_versioned_redis_caches: MagicMock
    ) -> None:
        """
        GIVEN bump_all_versioned_redis_caches returns stamped cache names
        WHEN POST /management/cache/bump is called
        THEN a 200 response lists every bumped cache
        """
        mock_bump_all_versioned_redis_caches.return_value = [
            VersionedRedisCacheBumpResult(
                name=cache_name.value,
                version="3",
            )
            for cache_name in VersionedRedisCacheName
        ]

        response: Response = self.client.post(path=self.base_url)

        assert response.status_code == 200
        assert response.json() == {
            "message": "All version-stamped caches bumped.",
            "caches": [
                {"name": cache_name.value, "version": "3"}
                for cache_name in VersionedRedisCacheName
            ],
        }
        mock_bump_all_versioned_redis_caches.assert_called_once_with()
