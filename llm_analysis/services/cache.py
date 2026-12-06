"""Redis cache for same-day article analyses (keyed by URL + prompt version)."""

import json
import logging
from datetime import date
from typing import NamedTuple, NotRequired, TypedDict
from urllib.parse import quote

import redis
from django.utils import timezone as dj_timezone
from pydantic import TypeAdapter
from redis.client import Pipeline

from core.models import LocationChoices
from core.services.cache import RedisCacheLogLabel, get_cached_json, get_redis_client
from llm_analysis.llm.config import PROMPT_VERSION
from llm_analysis.llm.schemas import EventType, Sentiment
lazy from llm_analysis.services.market_analysis.article_analysis import (
    AnalyzedArticle,
)

logger: logging.Logger = logging.getLogger(name=__name__)
ARTICLE_CACHE_TTL_SECONDS: int = 24 * 60 * 60
_KEY_PREFIX: str = "llm_analysis:article_analysis"


def _format_analysis_cache_entry_key(reporting_date: date, source_url: str) -> str:
    """Build the Redis key for one article analysis entry."""
    return (
        f"{_KEY_PREFIX}:{reporting_date.isoformat()}:"
        f"{PROMPT_VERSION}:{quote(string=source_url.strip(), safe='')}"
    )


def _format_analysis_cache_index_key(reporting_date: date) -> str:
    """Build the Redis set key listing cached URLs for a reporting date."""
    return f"{_KEY_PREFIX}:index:{reporting_date.isoformat()}:{PROMPT_VERSION}"


class CachedAnalysisPayload(TypedDict):
    """Redis-cached article analysis with cache metadata."""

    source_url: str
    cached_at: str
    prompt_version: str
    analysis: AnalyzedArticle


class _CachedAnalysisWireAnalysis(TypedDict, total=False):
    """Wire-format analysis object as stored in Redis JSON (fields we read)."""

    title: str
    summary: str
    event_types: list[str]
    companies: list[str]
    sectors: list[str]
    sentiment: str
    key_facts: list[str]
    uncertainties: list[str]
    source_url: str
    source_name: str
    regions: list[str]


class _CachedAnalysisWirePayload(TypedDict, total=False):
    """Wire-format Redis cache JSON root (fields we read before mapping inward)."""

    source_url: str
    cached_at: str
    prompt_version: str
    analysis: _CachedAnalysisWireAnalysis


_CACHED_ANALYSIS_WIRE_ADAPTER: TypeAdapter[_CachedAnalysisWirePayload] = TypeAdapter[
    _CachedAnalysisWirePayload
](type=_CachedAnalysisWirePayload)


def _get_required_cached_wire_string(
    payload: _CachedAnalysisWirePayload | _CachedAnalysisWireAnalysis,
    field_name: str,
) -> str:
    """Return a non-empty string field from cached wire JSON or raise ValueError."""
    value: object | None = payload.get(field_name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"Cached article analysis payload is missing required field {field_name!r}."
        )
    return value


def _list_wire_event_types(
    *, raw_analysis: _CachedAnalysisWireAnalysis
) -> list[EventType]:
    """Keep event types that still match the closed set."""
    event_types: list[EventType] = []
    for event_type in raw_analysis.get("event_types") or []:
        try:
            event_types.append(EventType(value=str(event_type)))
        except ValueError:
            continue
    return event_types


def _get_wire_sentiment(*, raw_analysis: _CachedAnalysisWireAnalysis) -> Sentiment:
    """Return the stored sentiment, or neutral when the wire value is unknown."""
    try:
        return Sentiment(value=str(raw_analysis.get("sentiment") or "NEUTRAL"))
    except ValueError:
        return Sentiment.NEUTRAL


def _list_wire_regions(
    *, raw_analysis: _CachedAnalysisWireAnalysis
) -> list[LocationChoices]:
    """Keep regions that still match the closed set, or global when none do."""
    regions: list[LocationChoices] = []
    for region_value in raw_analysis.get("regions") or []:
        try:
            regions.append(LocationChoices(value=str(region_value)))
        except ValueError:
            continue
    if regions:
        return regions
    return [LocationChoices.GLOBAL]


def _get_analyzed_article_from_wire(
    *, raw_analysis: _CachedAnalysisWireAnalysis, source_url: str
) -> AnalyzedArticle:
    """Map one wire analysis object into the inward article record."""
    analysis_source_url: str | None = raw_analysis.get("source_url")
    if not isinstance(analysis_source_url, str) or not analysis_source_url.strip():
        analysis_source_url = source_url
    return AnalyzedArticle(
        title=_get_required_cached_wire_string(
            payload=raw_analysis, field_name="title"
        ),
        summary=_get_required_cached_wire_string(
            payload=raw_analysis, field_name="summary"
        ),
        event_types=_list_wire_event_types(raw_analysis=raw_analysis),
        companies=list(raw_analysis.get("companies") or []),
        sectors=list(raw_analysis.get("sectors") or []),
        sentiment=_get_wire_sentiment(raw_analysis=raw_analysis),
        key_facts=list(raw_analysis.get("key_facts") or []),
        uncertainties=list(raw_analysis.get("uncertainties") or []),
        source_url=analysis_source_url,
        source_name=_get_required_cached_wire_string(
            payload=raw_analysis, field_name="source_name"
        ),
        regions=_list_wire_regions(raw_analysis=raw_analysis),
    )


def _map_wire_payload_to_cached(
    data: _CachedAnalysisWirePayload,
) -> CachedAnalysisPayload:
    """Map validated Redis wire JSON into an inward CachedAnalysisPayload."""
    raw_analysis: _CachedAnalysisWireAnalysis | None = data.get("analysis")
    if raw_analysis is None:
        raise ValueError(
            "Cached article analysis payload is missing required field 'analysis'."
        )
    source_url: str = _get_required_cached_wire_string(
        payload=data, field_name="source_url"
    )
    return CachedAnalysisPayload(
        source_url=source_url,
        cached_at=_get_required_cached_wire_string(
            payload=data, field_name="cached_at"
        ),
        prompt_version=_get_required_cached_wire_string(
            payload=data, field_name="prompt_version"
        ),
        analysis=_get_analyzed_article_from_wire(
            raw_analysis=raw_analysis, source_url=source_url
        ),
    )


def get_cached_analysis(
    reporting_date: date, source_url: str
) -> CachedAnalysisPayload | None:
    """Fetch one cached analysis by reporting date and article URL."""
    wire: _CachedAnalysisWirePayload | None = get_cached_json(
        key=_format_analysis_cache_entry_key(
            reporting_date=reporting_date, source_url=source_url
        ),
        adapter=_CACHED_ANALYSIS_WIRE_ADAPTER,
        log_label=RedisCacheLogLabel.ARTICLE_ANALYSIS,
    )
    if wire is None:
        return None
    try:
        return _map_wire_payload_to_cached(data=wire)
    except ValueError as exc:
        logger.warning(
            "Skipping invalid article analysis cache entry for %s: %s",
            source_url,
            exc,
        )
        return None


def set_cached_analysis(
    reporting_date: date,
    article: AnalyzedArticle,
    source_url: str,
) -> None:
    """Store an analysis digest keyed by reporting date and article URL.

    Uses a Redis pipeline so the entry and day index stay in sync (beyond the
    plain 'set_cached_json' helper).
    """
    try:
        client: redis.Redis = get_redis_client(decode_responses=True)
        key: str = _format_analysis_cache_entry_key(
            reporting_date=reporting_date, source_url=source_url
        )
        index: str = _format_analysis_cache_index_key(reporting_date=reporting_date)
        payload: CachedAnalysisPayload = CachedAnalysisPayload(
            source_url=source_url,
            cached_at=dj_timezone.now().isoformat(),
            prompt_version=PROMPT_VERSION,
            analysis=article,
        )
        # redis-py: pipeline() return type is loosely typed in published stubs.
        pipe: Pipeline = client.pipeline()  # pyright: ignore[reportUnknownMemberType]
        pipe.setex(
            name=key,
            time=ARTICLE_CACHE_TTL_SECONDS,
            value=json.dumps(obj=payload, ensure_ascii=False),
        )
        pipe.sadd(index, source_url)
        pipe.expire(name=index, time=ARTICLE_CACHE_TTL_SECONDS)
        pipe.execute()
    except Exception as exc:
        logger.warning("Article analysis cache set failed: %s", exc)


class CachedAnalysesListResult(TypedDict):
    """Listed Redis-cached article analyses for one reporting date."""

    reporting_date: str
    prompt_version: str
    ttl_seconds: int
    count: int
    items: list[CachedAnalysisPayload]
    error: NotRequired[str]


def _format_cached_analyses_list_result(
    *,
    reporting_date: date,
    items: list[CachedAnalysisPayload],
    error: str | None = None,
) -> CachedAnalysesListResult:
    """Build the list response for cached article analyses on one reporting day."""
    result: CachedAnalysesListResult = CachedAnalysesListResult(
        reporting_date=reporting_date.isoformat(),
        prompt_version=PROMPT_VERSION,
        ttl_seconds=ARTICLE_CACHE_TTL_SECONDS,
        count=len(items),
        items=items,
    )
    if error is not None:
        result["error"] = error
    return result


class _CachedAnalysisSourceUrls(NamedTuple):
    """Source URLs indexed for one reporting day, or an error message."""

    urls: list[str]
    error: str | None


def _list_cached_analysis_source_urls(
    *,
    client: redis.Redis,
    reporting_date: date,
) -> _CachedAnalysisSourceUrls:
    """Return sorted source URLs indexed for one reporting day, or an error message."""
    try:
        members_raw = client.smembers(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
            name=_format_analysis_cache_index_key(reporting_date=reporting_date)
        )
        if not isinstance(members_raw, set):
            return _CachedAnalysisSourceUrls(
                urls=[], error="Unexpected smembers result."
            )
        source_urls: list[str] = []
        for member in members_raw:  # pyright: ignore[reportUnknownVariableType]
            source_urls.append(f"{member}")
        return _CachedAnalysisSourceUrls(urls=source_urls, error=None)
    except Exception as exc:
        return _CachedAnalysisSourceUrls(urls=[], error=str(exc))


def list_cached_analyses(
    reporting_date: date,
    source_url: str | None = None,
) -> CachedAnalysesListResult:
    """List or fetch cached article analyses for a reporting day."""
    try:
        client: redis.Redis = get_redis_client(decode_responses=True)
    except Exception as exc:
        logger.warning("Article analysis cache list failed: %s", exc)
        return _format_cached_analyses_list_result(
            reporting_date=reporting_date, items=[], error=str(exc)
        )

    payload: CachedAnalysisPayload | None = None
    items: list[CachedAnalysisPayload] = []
    if source_url:
        payload = get_cached_analysis(
            reporting_date=reporting_date, source_url=source_url
        )
        items = [payload] if payload else []
        return _format_cached_analyses_list_result(
            reporting_date=reporting_date, items=items
        )

    indexed_urls: _CachedAnalysisSourceUrls = _list_cached_analysis_source_urls(
        client=client, reporting_date=reporting_date
    )
    if indexed_urls.error is not None:
        return _format_cached_analyses_list_result(
            reporting_date=reporting_date, items=[], error=indexed_urls.error
        )

    for url in sorted(indexed_urls.urls):
        payload = get_cached_analysis(reporting_date=reporting_date, source_url=url)
        if payload is not None:
            items.append(payload)

    return _format_cached_analyses_list_result(
        reporting_date=reporting_date, items=items
    )
