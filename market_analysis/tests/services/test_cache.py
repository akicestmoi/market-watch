"""Tests for market analysis Redis cache helpers."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

from django.test import TestCase
from freezegun import freeze_time

from market_analysis.llm.config import PROMPT_VERSION
from market_analysis.llm.schemas import EventType, Sentiment
from market_analysis.models import ArticleRegionChoices
from market_analysis.services.cache import (
    ARTICLE_CACHE_TTL_SECONDS,
    CachedAnalysesListResult,
    CachedAnalysisPayload,
    _format_analysis_cache_entry_key,
    get_cached_analysis,
    list_cached_analyses,
    set_cached_analysis,
)
from market_analysis.services.llm_market_recap.article_analysis import AnalyzedArticle

_FREEZE_TIME: datetime = datetime(
    year=2025, month=12, day=12, hour=15, minute=30, second=0, tzinfo=UTC
)


def _sample_analyzed() -> AnalyzedArticle:
    """Return a sample AnalyzedArticle for cache tests."""
    return AnalyzedArticle(
        title="t",
        summary="s",
        event_types=[EventType.MACRO],
        companies=["Acme"],
        sectors=["Tech"],
        sentiment=Sentiment.NEUTRAL,
        key_facts=["f1"],
        uncertainties=[],
        source_url="https://example.com/a",
        source_name="Example",
        regions=[ArticleRegionChoices.GLOBAL],
    )


class AnalysisCacheServicesTests(TestCase):
    """Tests for article-analysis Redis cache helpers."""

    @freeze_time(time_to_freeze=_FREEZE_TIME)
    @patch(target="market_analysis.services.cache.get_redis_client")
    @patch(target="core.services.cache.get_redis_client")
    def test_set_get_list_roundtrip(
        self, mock_core_redis: MagicMock, mock_local_redis: MagicMock
    ) -> None:
        """
        GIVEN a mocked Redis client and an analyzed article
        WHEN the analysis is cached then fetched and listed
        THEN the stored payload matches the article and prompt version
        """
        store: dict[str, str] = {}
        index: set[str] = set()

        client: MagicMock = MagicMock()

        def setex(name: str, time: int, value: str) -> None:
            """Store a value under key in the fake Redis store."""
            store[name] = value

        def get(name: str) -> str | None:
            """Return a value from the fake Redis store by key."""
            return store.get(name)

        def sadd(name: str, member: str) -> None:
            """Add a member to the fake Redis set index."""
            index.add(member)

        def smembers(name: str) -> set[str]:
            """Return members of the fake Redis set index as strings."""
            return set(index)

        def expire(name: str, time: int) -> bool:
            """No-op expire that always succeeds for the fake Redis client."""
            return True

        pipe: MagicMock = MagicMock()
        pipe.setex.side_effect = setex
        pipe.sadd.side_effect = sadd
        pipe.expire.side_effect = expire
        pipe.execute.return_value = []
        client.pipeline.return_value = pipe
        client.get.side_effect = get
        client.smembers.side_effect = smembers
        mock_core_redis.return_value = client
        mock_local_redis.return_value = client

        day: date = date(year=2025, month=12, day=12)
        article: AnalyzedArticle = _sample_analyzed()
        expected_payload: CachedAnalysisPayload = CachedAnalysisPayload(
            source_url=article["source_url"],
            cached_at=_FREEZE_TIME.isoformat(),
            prompt_version=PROMPT_VERSION,
            analysis=article,
        )
        set_cached_analysis(
            reporting_date=day, article=article, source_url=article["source_url"]
        )
        key: str = _format_analysis_cache_entry_key(
            reporting_date=day, source_url=article["source_url"]
        )
        assert key in store

        got: CachedAnalysisPayload | None = get_cached_analysis(
            reporting_date=day, source_url=article["source_url"]
        )
        assert got == expected_payload

        listed: CachedAnalysesListResult = list_cached_analyses(reporting_date=day)
        assert listed == CachedAnalysesListResult(
            reporting_date=day.isoformat(),
            prompt_version=PROMPT_VERSION,
            ttl_seconds=ARTICLE_CACHE_TTL_SECONDS,
            count=1,
            items=[expected_payload],
        )
