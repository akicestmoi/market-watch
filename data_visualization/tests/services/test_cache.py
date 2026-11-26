"""Tests for Redis-backed economic display payload caching."""

from typing import TypedDict
from unittest.mock import patch

from django.test import TestCase
from pydantic import TypeAdapter

from data_visualization.services.cache import (
    EconomicDisplayCacheType,
    _format_economic_display_cache_key,
    bump_economic_display_cache,
    bump_sector_analysis_page_cache,
    get_cache_version_for_economic_display,
    get_cached_economic_display,
    set_cached_economic_display,
)


class ChartCacheProbe(TypedDict):
    """Minimal payload shape used to probe Redis cache round-trips."""

    category: str
    label: str


_CHART_CACHE_PROBE_ADAPTER = TypeAdapter(list[ChartCacheProbe])


class _FakeRedis:
    """Minimal Redis stand-in for versioned JSON cache helpers."""

    def __init__(self) -> None:
        """Create an empty in-memory key store."""
        self.stored: dict[str, str] = {}

    def setex(self, key: str, _ttl: int, value: str) -> None:
        """Store a value under key."""
        self.stored[key] = value

    def get(self, key: str) -> str | None:
        """Return a previously stored value."""
        return self.stored.get(key)

    def incr(self, key: str) -> int:
        """Increment an integer value at key, creating it at 1 when missing."""
        new_version = int(self.stored.get(key, "0")) + 1
        self.stored[key] = str(new_version)
        return new_version

    def scan_iter(self, match: str, count: int = 200):
        """Yield keys that match a trailing '*' glob."""
        del count
        if not match.endswith("*"):
            return
        prefix = match[:-1]
        for redis_key in list(self.stored):
            if redis_key.startswith(prefix):
                yield redis_key

    def delete(self, key: str) -> int:
        """Delete one key and return 1 when it existed."""
        if key in self.stored:
            del self.stored[key]
            return 1
        return 0


class TestEconomicDisplayCache(TestCase):
    """Tests for economic display Redis helpers."""

    @patch("core.services.cache.get_redis_client")
    def test_set_and_get_cached_economic_display(self, mock_get_redis_client):
        """
        GIVEN a Redis client that stores setex values
        WHEN setting then getting a typed payload
        THEN the validated payload is returned
        """
        fake_redis = _FakeRedis()
        mock_get_redis_client.return_value = fake_redis
        payload: list[ChartCacheProbe] = [{"category": "Growth", "label": "GDP"}]

        set_cached_economic_display(
            EconomicDisplayCacheType.CHARTS, "us|5Y|GROWTH:GDP|YoY", payload
        )
        result = get_cached_economic_display(
            EconomicDisplayCacheType.CHARTS,
            "us|5Y|GROWTH:GDP|YoY",
            _CHART_CACHE_PROBE_ADAPTER,
        )

        assert result == payload
        assert fake_redis.stored

    @patch("core.services.cache.get_redis_client")
    def test_get_cached_economic_display_miss(self, mock_get_redis_client):
        """
        GIVEN Redis has no entry for the key
        WHEN getting a cached payload
        THEN None is returned
        """
        mock_get_redis_client.return_value = _FakeRedis()

        result = get_cached_economic_display(
            EconomicDisplayCacheType.RECAP, "FR,JP,US", _CHART_CACHE_PROBE_ADAPTER
        )
        assert result is None

    @patch("core.services.cache.get_redis_client")
    def test_format_economic_display_cache_key_includes_version(
        self, mock_get_redis_client
    ):
        """
        GIVEN the current economic Redis version stamp
        WHEN building a cache key
        THEN the key embeds that version and a fingerprint digest
        """
        fake_redis = _FakeRedis()
        fake_redis.stored["data_visualization:economic_display:version"] = "7"
        mock_get_redis_client.return_value = fake_redis
        version = get_cache_version_for_economic_display()
        key = _format_economic_display_cache_key(
            EconomicDisplayCacheType.RECAP, "FR,US"
        )
        assert version == "7"
        assert version in key
        assert key.startswith("data_visualization:economic_display:recap:")

    @patch("core.services.cache.get_redis_client")
    def test_bump_economic_display_cache_bumps_version_and_deletes_payloads(
        self, mock_get_redis_client
    ):
        """
        GIVEN a cached economic display payload
        WHEN bump_economic_display_cache runs
        THEN the version bumps and the payload key is deleted
        """
        fake_redis = _FakeRedis()
        mock_get_redis_client.return_value = fake_redis
        set_cached_economic_display(
            EconomicDisplayCacheType.CHARTS,
            "us|5Y",
            [{"category": "Growth", "label": "GDP"}],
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

    @patch("core.services.cache.get_redis_client")
    def test_bump_sector_analysis_page_cache_bumps_version(self, mock_get_redis_client):
        """
        GIVEN a sector-analysis page version key
        WHEN bump_sector_analysis_page_cache runs
        THEN the version is incremented
        """
        fake_redis = _FakeRedis()
        fake_redis.stored["data_visualization:sector_analysis_page:version"] = "3"
        mock_get_redis_client.return_value = fake_redis

        bump_sector_analysis_page_cache()

        assert (
            fake_redis.stored.get("data_visualization:sector_analysis_page:version")
            == "4"
        )
