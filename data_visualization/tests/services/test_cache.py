"""Tests for Redis-backed economic display payload caching."""

from typing import TypedDict
from unittest.mock import MagicMock, patch

from django.test import TestCase
from pydantic import TypeAdapter

from core.testing import MockRedis
from data_visualization.services.cache import (
    BondMarketPageCacheType,
    EconomicDisplayCacheType,
    _format_economic_display_cache_key,
    _get_cache_version_for_bond_market_page,
    _get_cache_version_for_economic_display,
    bump_bond_market_page_cache,
    bump_economic_display_cache,
    bump_sector_analysis_page_cache,
    get_cached_bond_market_page,
    get_cached_economic_display,
    set_cached_bond_market_page,
    set_cached_economic_display,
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
    def test_set_and_get_cached_economic_display(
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

        set_cached_economic_display(
            cache_type=EconomicDisplayCacheType.CHARTS,
            fingerprint="us|5Y|GROWTH:GDP|YoY",
            payload=payload,
        )
        result: list[ChartCacheProbe] | None = get_cached_economic_display(
            cache_type=EconomicDisplayCacheType.CHARTS,
            fingerprint="us|5Y|GROWTH:GDP|YoY",
            adapter=_CHART_CACHE_PROBE_ADAPTER,
        )

        assert result == payload
        assert fake_redis.stored

    @patch(target="core.services.cache.get_redis_client")
    def test_get_cached_economic_display_miss(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN Redis has no entry for the key
        WHEN getting a cached payload
        THEN None is returned
        """
        mock_get_redis_client.return_value = MockRedis()

        result: list[ChartCacheProbe] | None = get_cached_economic_display(
            cache_type=EconomicDisplayCacheType.RECAP,
            fingerprint="FR,JP,US",
            adapter=_CHART_CACHE_PROBE_ADAPTER,
        )
        assert result is None

    @patch(target="core.services.cache.get_redis_client")
    def test_format_economic_display_cache_key_includes_version(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN the current economic Redis version stamp
        WHEN building a cache key
        THEN the key embeds that version and a fingerprint digest
        """
        fake_redis: MockRedis = MockRedis()
        fake_redis.stored["data_visualization:economic_display:version"] = "7"
        mock_get_redis_client.return_value = fake_redis
        version: str = _get_cache_version_for_economic_display()
        key: str = _format_economic_display_cache_key(
            cache_type=EconomicDisplayCacheType.RECAP, fingerprint="FR,US"
        )
        assert version == "7"
        assert version in key
        assert key.startswith("data_visualization:economic_display:recap:")

    @patch(target="core.services.cache.get_redis_client")
    def test_bump_economic_display_cache_bumps_version_and_deletes_payloads(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a cached economic display payload
        WHEN bump_economic_display_cache runs
        THEN the version bumps and the payload key is deleted
        """
        fake_redis: MockRedis = MockRedis()
        mock_get_redis_client.return_value = fake_redis
        set_cached_economic_display(
            cache_type=EconomicDisplayCacheType.CHARTS,
            fingerprint="us|5Y",
            payload=[ChartCacheProbe(category="Growth", label="GDP")],
        )
        assert any(
            key.startswith("data_visualization:economic_display:charts:")
            for key in fake_redis.stored
        )

        bump_economic_display_cache()

        assert (
            fake_redis.stored.get("data_visualization:economic_display:version") == "1"
        )
        assert not any(
            key.startswith("data_visualization:economic_display:charts:")
            for key in fake_redis.stored
        )

    @patch(target="core.services.cache.get_redis_client")
    def test_bump_sector_analysis_page_cache_bumps_version(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a sector-analysis page version key
        WHEN bump_sector_analysis_page_cache runs
        THEN the version is incremented
        """
        fake_redis: MockRedis = MockRedis()
        fake_redis.stored["data_visualization:sector_analysis_page:version"] = "3"
        mock_get_redis_client.return_value = fake_redis

        bump_sector_analysis_page_cache()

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

        set_cached_bond_market_page(
            cache_type=BondMarketPageCacheType.OWNERSHIP,
            fingerprint="ownership",
            payload=payload,
        )
        result: list[ChartCacheProbe] | None = get_cached_bond_market_page(
            cache_type=BondMarketPageCacheType.OWNERSHIP,
            fingerprint="ownership",
            adapter=_CHART_CACHE_PROBE_ADAPTER,
        )

        assert result == payload
        assert fake_redis.stored

    @patch(target="core.services.cache.get_redis_client")
    def test_bump_bond_market_page_cache_bumps_version_and_deletes_payloads(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a cached Bond Market page payload
        WHEN bump_bond_market_page_cache runs
        THEN the version bumps and the payload key is deleted
        """
        fake_redis: MockRedis = MockRedis()
        mock_get_redis_client.return_value = fake_redis
        set_cached_bond_market_page(
            cache_type=BondMarketPageCacheType.AUCTION,
            fingerprint="US|2026-01-15",
            payload=[ChartCacheProbe(category="Auction", label="10Y")],
        )
        version_before: str = _get_cache_version_for_bond_market_page()

        bump_bond_market_page_cache()

        assert _get_cache_version_for_bond_market_page() != version_before
        assert (
            fake_redis.stored.get("data_visualization:bond_market_page:version") == "1"
        )
        assert not any(
            key.startswith("data_visualization:bond_market_page:auction:")
            for key in fake_redis.stored
        )
