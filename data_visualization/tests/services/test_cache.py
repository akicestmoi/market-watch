"""Tests for Redis-backed visualization page payload caching."""

from typing import TypedDict
from unittest.mock import MagicMock, patch

from django.test import TestCase
from pydantic import TypeAdapter

from core.testing import MockRedis
from data_visualization.services.cache import (
    BondMarketPageCacheType,
    EconomicDataDisplayCacheType,
    VisualizationPageCacheName,
    _format_visualization_page_cache_key,
    bump_visualization_page_cache,
    get_cached_visualization_page,
    set_cached_visualization_page,
)


class ChartCacheProbe(TypedDict):
    """Minimal payload shape used to probe Redis cache round-trips."""

    category: str
    label: str


_CHART_CACHE_PROBE_ADAPTER: TypeAdapter[list[ChartCacheProbe]] = TypeAdapter[
    list[ChartCacheProbe]
](type=list[ChartCacheProbe])


class TestEconomicDisplayCache(TestCase):
    """Tests for economic display Redis helpers."""

    @patch(target="core.services.cache.get_redis_client")
    def test_set_and_get_cached_visualization_page(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a Redis client that stores setex values
        WHEN setting then getting a typed payload
        THEN the validated payload is returned
        """
        fake_redis: MockRedis = MockRedis()
        mock_get_redis_client.return_value = fake_redis
        payload: list[ChartCacheProbe] = [
            ChartCacheProbe(category="Growth", label="GDP")
        ]

        set_cached_visualization_page(
            cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
            fingerprint="us|5Y|GROWTH:GDP|YoY",
            payload=payload,
            cache_type=EconomicDataDisplayCacheType.CHARTS,
        )
        result: list[ChartCacheProbe] | None = get_cached_visualization_page(
            cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
            fingerprint="us|5Y|GROWTH:GDP|YoY",
            adapter=_CHART_CACHE_PROBE_ADAPTER,
            cache_type=EconomicDataDisplayCacheType.CHARTS,
        )

        assert result == payload
        assert fake_redis.stored

    @patch(target="core.services.cache.get_redis_client")
    def test_get_cached_visualization_page_miss(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN Redis has no entry for the key
        WHEN getting a cached payload
        THEN None is returned
        """
        mock_get_redis_client.return_value = MockRedis()

        result: list[ChartCacheProbe] | None = get_cached_visualization_page(
            cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
            fingerprint="FR,JP,US",
            adapter=_CHART_CACHE_PROBE_ADAPTER,
            cache_type=EconomicDataDisplayCacheType.RECAP,
        )
        assert result is None

    @patch(target="core.services.cache.get_redis_client")
    def test_format_visualization_page_cache_key_includes_version(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN the current economic Redis version stamp
        WHEN building a cache key
        THEN the key embeds that version and a fingerprint digest
        """
        fake_redis: MockRedis = MockRedis()
        fake_redis.stored["data_visualization:economic_data_display:version"] = "7"
        mock_get_redis_client.return_value = fake_redis
        key: str = _format_visualization_page_cache_key(
            cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
            fingerprint="FR,US",
            cache_type=EconomicDataDisplayCacheType.RECAP,
        )
        assert "7" in key
        assert key.startswith("data_visualization:economic_data_display:recap:")

    @patch(target="core.services.cache.get_redis_client")
    def test_bump_visualization_page_cache_bumps_version_and_deletes_payloads(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a cached economic display payload
        WHEN bump_visualization_page_cache runs for that page
        THEN the version bumps and the payload key is deleted
        """
        fake_redis: MockRedis = MockRedis()
        mock_get_redis_client.return_value = fake_redis
        set_cached_visualization_page(
            cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY,
            fingerprint="us|5Y",
            payload=[ChartCacheProbe(category="Growth", label="GDP")],
            cache_type=EconomicDataDisplayCacheType.CHARTS,
        )
        assert any(
            key.startswith("data_visualization:economic_data_display:charts:")
            for key in fake_redis.stored
        )

        bump_visualization_page_cache(
            cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY
        )

        assert (
            fake_redis.stored.get("data_visualization:economic_data_display:version")
            == "1"
        )
        assert not any(
            key.startswith("data_visualization:economic_data_display:charts:")
            for key in fake_redis.stored
        )

    @patch(target="core.services.cache.get_redis_client")
    def test_bump_sector_analysis_page_cache_bumps_version(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a sector-analysis page version key
        WHEN bump_visualization_page_cache runs for that page
        THEN the version is incremented
        """
        fake_redis: MockRedis = MockRedis()
        fake_redis.stored["data_visualization:sector_analysis_page:version"] = "3"
        mock_get_redis_client.return_value = fake_redis

        bump_visualization_page_cache(
            cache_name=VisualizationPageCacheName.SECTOR_ANALYSIS_PAGE
        )

        assert (
            fake_redis.stored.get("data_visualization:sector_analysis_page:version")
            == "4"
        )


class TestBondMarketPageCache(TestCase):
    """Tests for Bond Market page Redis helpers."""

    @patch(target="core.services.cache.get_redis_client")
    def test_set_and_get_cached_bond_market_page(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a Redis client that stores setex values
        WHEN setting then getting a typed Bond Market payload
        THEN the validated payload is returned
        """
        fake_redis: MockRedis = MockRedis()
        mock_get_redis_client.return_value = fake_redis
        payload: list[ChartCacheProbe] = [
            ChartCacheProbe(category="Ownership", label="Foreign")
        ]

        set_cached_visualization_page(
            cache_name=VisualizationPageCacheName.BOND_MARKET_PAGE,
            fingerprint="ownership",
            payload=payload,
            cache_type=BondMarketPageCacheType.OWNERSHIP,
        )
        result: list[ChartCacheProbe] | None = get_cached_visualization_page(
            cache_name=VisualizationPageCacheName.BOND_MARKET_PAGE,
            fingerprint="ownership",
            adapter=_CHART_CACHE_PROBE_ADAPTER,
            cache_type=BondMarketPageCacheType.OWNERSHIP,
        )

        assert result == payload
        assert fake_redis.stored

    @patch(target="core.services.cache.get_redis_client")
    def test_bump_bond_market_page_cache_bumps_version_and_deletes_payloads(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a cached Bond Market page payload
        WHEN bump_visualization_page_cache runs for that page
        THEN the version bumps and the payload key is deleted
        """
        fake_redis: MockRedis = MockRedis()
        mock_get_redis_client.return_value = fake_redis
        set_cached_visualization_page(
            cache_name=VisualizationPageCacheName.BOND_MARKET_PAGE,
            fingerprint="US|2026-01-15",
            payload=[ChartCacheProbe(category="Auction", label="10Y")],
            cache_type=BondMarketPageCacheType.AUCTION,
        )
        version_before: str | None = fake_redis.stored.get(
            "data_visualization:bond_market_page:version"
        )

        bump_visualization_page_cache(
            cache_name=VisualizationPageCacheName.BOND_MARKET_PAGE
        )

        assert (
            fake_redis.stored.get("data_visualization:bond_market_page:version")
            != version_before
        )
        assert (
            fake_redis.stored.get("data_visualization:bond_market_page:version") == "1"
        )
        assert not any(
            key.startswith("data_visualization:bond_market_page:auction:")
            for key in fake_redis.stored
        )
