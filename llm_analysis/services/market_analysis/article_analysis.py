"""LLM market recap — article analysis."""

import logging
from datetime import date
from typing import NamedTuple, TypedDict

from django.conf import settings
from pydantic_ai import Agent

from core.models import LocationChoices
from llm_analysis.llm.config import (
    MAX_ARTICLE_CHARS,
    format_market_analysis_skills_as_prompt_block,
    is_llm_configured,
    load_instruction,
    wrap_untrusted_content_safely,
)
from llm_analysis.llm.schemas import (
    ArticleAnalysisOutput,
    EventType,
    Sentiment,
)
from llm_analysis.services.cache import (
    CachedAnalysisPayload,
    get_cached_analysis,
    set_cached_analysis,
)
from llm_analysis.services.market_analysis.article_extraction import ArticleData

logger: logging.Logger = logging.getLogger(name=__name__)


class EvidenceEntry(TypedDict):
    """One cited claim used as evidence in a market-recap answer."""

    claim: str
    source_url: str
    quote_or_paraphrase: str
    is_interpretation: bool


class AnalyzedArticle(TypedDict):
    """Structured article analysis (process memory only; not stored in the DB)."""

    title: str
    summary: str
    event_types: list[EventType]
    companies: list[str]
    sectors: list[str]
    sentiment: Sentiment
    key_facts: list[str]
    uncertainties: list[str]
    source_url: str
    source_name: str
    regions: list[LocationChoices]


def _get_analyzed_article_from_cache_hit(
    article: ArticleData,
    cached_analysis: AnalyzedArticle,
) -> AnalyzedArticle:
    """Merge cached analysis with fresh catalog metadata from the article record."""
    # Refresh catalog metadata on cache hits (region/label may change).
    return AnalyzedArticle(
        title=cached_analysis["title"],
        summary=cached_analysis["summary"],
        event_types=list(cached_analysis["event_types"]),
        companies=list(cached_analysis["companies"]),
        sectors=list(cached_analysis["sectors"]),
        sentiment=cached_analysis["sentiment"],
        key_facts=list(cached_analysis["key_facts"]),
        uncertainties=list(cached_analysis["uncertainties"]),
        source_url=cached_analysis["source_url"],
        source_name=article["source_name"],
        regions=list(article["regions"]),
    )


def _trim_article_content_for_analysis(content: str) -> str:
    """Truncate article body when it exceeds the LLM article analysis cap."""
    if len(content) > MAX_ARTICLE_CHARS:
        return content[: MAX_ARTICLE_CHARS - 20] + "\n…[truncated]"
    return content


def _build_article_analysis_prompt(article: ArticleData, content: str) -> str:
    """Assemble the article-analysis prompt with skills and untrusted content."""
    return (
        f"{format_market_analysis_skills_as_prompt_block()}\n\n"
        f"Article URL: {article['url']}\n"
        f"Title: {article['title']}\n"
        f"Source: {article['source_name']} ({article['source_key']})\n"
        f"Regions: {', '.join(article['regions'])}\n\n"
        f"{wrap_untrusted_content_safely(text=content)}\n\n"
        "Return structured analysis in English. Use company/sector names as "
        "written in the article (do not invent tickers). Never invent URLs."
    )


def _run_llm_article_analysis_agent(
    article: ArticleData,
    prompt: str,
    reporting_date: date,
    use_cache: bool,
) -> AnalyzedArticle:
    """Call the LLM agent for one article and optionally store the digest cache."""
    logger.info(
        "LLM article analysis starting for %s (%s)",
        article.get("source_key"),
        article["url"],
    )
    agent: Agent[None, ArticleAnalysisOutput] = Agent(
        model=settings.LLM_MODEL_NAME,
        output_type=ArticleAnalysisOutput,
        instructions=load_instruction(name="analysis_system.md"),
    )
    output: ArticleAnalysisOutput = agent.run_sync(user_prompt=prompt).output
    analyzed: AnalyzedArticle = AnalyzedArticle(
        title=output.title[:500],
        summary=output.summary,
        event_types=list(output.event_types),
        companies=output.companies,
        sectors=output.sectors,
        sentiment=output.sentiment,
        key_facts=output.key_facts,
        uncertainties=output.uncertainties,
        source_url=article["url"][:1000],
        source_name=article["source_name"],
        regions=list(article["regions"]),
    )
    if use_cache and article["url"]:
        set_cached_analysis(
            reporting_date=reporting_date, article=analyzed, source_url=article["url"]
        )
    logger.info(
        "LLM article analysis finished for %s (%s)",
        article.get("source_key"),
        article["url"],
    )
    return analyzed


def _analyze_extracted_article(
    article: ArticleData,
    reporting_date: date,
    use_cache: bool = True,
) -> AnalyzedArticle:
    """Analyze one extracted article; optionally reuse the Redis digest cache."""
    if not is_llm_configured():
        raise RuntimeError("OPENAI_API_KEY is not configured.")

    if use_cache and article["url"]:
        cached: CachedAnalysisPayload | None = get_cached_analysis(
            reporting_date=reporting_date, source_url=article["url"]
        )
        if cached:
            logger.info("Article analysis cache hit for %s", article["url"])
            return _get_analyzed_article_from_cache_hit(
                article=article, cached_analysis=cached["analysis"]
            )

    content: str = _trim_article_content_for_analysis(content=article["content"] or "")
    prompt: str = _build_article_analysis_prompt(article=article, content=content)

    try:
        return _run_llm_article_analysis_agent(
            article=article,
            prompt=prompt,
            reporting_date=reporting_date,
            use_cache=use_cache,
        )
    except Exception as exc:
        logger.error("Article analysis failed for %s: %s", article["url"], exc)
        raise


class ArticleAnalysisFailure(TypedDict):
    """Failed article analysis with the source URL and error message."""

    url: str
    error: str


class ArticleBatchAnalysisResult(TypedDict):
    """Batch outcome of analyzing extracted articles for one reporting date."""

    analyses: list[AnalyzedArticle]
    analyzed_count: int
    failed: list[ArticleAnalysisFailure]
    cache_hits: int
    cache_misses: int


class _SingleArticleBatchOutcome(NamedTuple):
    """Outcome of analyzing one article inside a batch run."""

    analyzed: AnalyzedArticle | None
    failure: ArticleAnalysisFailure | None
    cache_hit: bool
    cache_miss: bool


def _analyze_single_article_in_batch(
    article: ArticleData,
    reporting_date: date,
    use_cache: bool,
    index: int,
    total: int,
) -> _SingleArticleBatchOutcome:
    """Analyze one article in a batch, counting cache hits and failures."""
    logger.info(
        "Article analysis %s/%s: %s",
        index,
        total,
        article.get("url") or article.get("source_key"),
    )
    try:
        if use_cache and article["url"]:
            cached: CachedAnalysisPayload | None = get_cached_analysis(
                reporting_date=reporting_date, source_url=article["url"]
            )
            if cached:
                logger.info("Article analysis cache hit (%s/%s)", index, total)
                return _SingleArticleBatchOutcome(
                    analyzed=cached["analysis"],
                    failure=None,
                    cache_hit=True,
                    cache_miss=False,
                )
        return _SingleArticleBatchOutcome(
            analyzed=_analyze_extracted_article(
                article=article,
                reporting_date=reporting_date,
                use_cache=use_cache,
            ),
            failure=None,
            cache_hit=False,
            cache_miss=True,
        )
    except Exception as exc:
        logger.warning(
            "Article analysis %s/%s failed: %s",
            index,
            total,
            exc,
        )
        return _SingleArticleBatchOutcome(
            analyzed=None,
            failure=ArticleAnalysisFailure(url=article["url"], error=str(exc)),
            cache_hit=False,
            cache_miss=False,
        )


def analyze_extracted_articles(
    articles: list[ArticleData],
    reporting_date: date,
    use_cache: bool = True,
) -> ArticleBatchAnalysisResult:
    """Analyze extracted articles in source order."""
    analyzed: list[AnalyzedArticle] = []
    failed: list[ArticleAnalysisFailure] = []
    cache_hits: int = 0
    cache_misses: int = 0
    total: int = len(articles)

    logger.info(
        "Analyzing %s article(s) for %s (use_cache=%s)",
        total,
        reporting_date.isoformat(),
        use_cache,
    )
    for index, article in enumerate(articles, start=1):
        outcome: _SingleArticleBatchOutcome = _analyze_single_article_in_batch(
            article=article,
            reporting_date=reporting_date,
            use_cache=use_cache,
            index=index,
            total=total,
        )
        if outcome.analyzed is not None:
            analyzed.append(outcome.analyzed)
        if outcome.failure is not None:
            failed.append(outcome.failure)
        if outcome.cache_hit:
            cache_hits += 1
        if outcome.cache_miss:
            cache_misses += 1

    logger.info(
        "Article batch analysis complete for %s: analyzed=%s failed=%s "
        "cache_hits=%s cache_misses=%s",
        reporting_date.isoformat(),
        len(analyzed),
        len(failed),
        cache_hits,
        cache_misses,
    )
    return ArticleBatchAnalysisResult(
        analyses=analyzed,
        analyzed_count=len(analyzed),
        failed=failed,
        cache_hits=cache_hits,
        cache_misses=cache_misses,
    )
