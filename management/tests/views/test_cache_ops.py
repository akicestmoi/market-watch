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
                name=VersionedRedisCacheName.ECONOMIC_DISPLAY.value,
                version="3",
            ),
            VersionedRedisCacheBumpResult(
                name=VersionedRedisCacheName.SECTOR_ANALYSIS_PAGE.value,
                version="3",
            ),
            VersionedRedisCacheBumpResult(
                name=VersionedRedisCacheName.BOND_MARKET_PAGE.value,
                version="3",
            ),
            VersionedRedisCacheBumpResult(
                name=VersionedRedisCacheName.EARNINGS_WATCHLIST_COMPANIES.value,
                version="3",
            ),
            VersionedRedisCacheBumpResult(
                name=VersionedRedisCacheName.PROBABILITY_MATRIX.value,
                version="3",
            ),
        ]

        response: Response = self.client.post(path=self.base_url)

        assert response.status_code == 200
        assert response.json() == {
            "message": "All version-stamped caches bumped.",
            "caches": [
                {"name": "economic_display", "version": "3"},
                {"name": "sector_analysis_page", "version": "3"},
                {"name": "bond_market_page", "version": "3"},
                {"name": "earnings_watchlist_companies", "version": "3"},
                {"name": "probability_matrix", "version": "3"},
            ],
        }
        mock_bump_all_versioned_redis_caches.assert_called_once_with()
