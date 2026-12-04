"""Tests for shared Redis cache helpers and version-stamped namespaces."""

from unittest.mock import MagicMock, patch

from django.test import TestCase

from core.services.cache import (
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME,
    VERSIONED_REDIS_CACHE_NAMESPACES,
    VersionedRedisCacheBumpResult,
    VersionedRedisCacheName,
    bump_all_versioned_redis_caches,
    bump_versioned_redis_cache,
)
from core.testing import MockRedis


class TestBumpVersionedRedisCaches(TestCase):
    """Tests for bumping registered version-stamped Redis caches."""

    @patch(target="core.services.cache.get_redis_client")
    def test_bump_versioned_redis_cache(self, mock_get_redis_client: MagicMock) -> None:
        """
        GIVEN a Redis store with a bond-market version stamp and a payload key
        WHEN bump_versioned_redis_cache runs for that namespace
        THEN the version increments and the payload key is deleted
        """
        fake_redis: MockRedis = MockRedis(
            stored={
                "data_visualization:bond_market_page:version": "4",
                "data_visualization:bond_market_page:4:abc": '{"ok": true}',
            }
        )
        mock_get_redis_client.return_value = fake_redis

        new_version: str = bump_versioned_redis_cache(
            namespace=VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
                VersionedRedisCacheName.BOND_MARKET_PAGE
            ]
        )

        assert new_version == "5"
        assert fake_redis.stored == {
            "data_visualization:bond_market_page:version": "5",
        }

    @patch(target="core.services.cache.get_redis_client")
    def test_bump_all_versioned_redis_caches(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN Redis stores version keys for every registered namespace
        WHEN bump_all_versioned_redis_caches runs
        THEN each cache name is bumped and returned with its new version
        """
        fake_redis: MockRedis = MockRedis()
        for namespace in VERSIONED_REDIS_CACHE_NAMESPACES:
            fake_redis.stored[namespace.version_key] = "2"
        mock_get_redis_client.return_value = fake_redis

        bump_results: list[VersionedRedisCacheBumpResult] = (
            bump_all_versioned_redis_caches()
        )

        assert bump_results == [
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
