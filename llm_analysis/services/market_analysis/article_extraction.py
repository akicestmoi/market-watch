"""Source registry and in-memory article extraction.

Each news source has a dedicated 'scrap_*' function under
'llm_analysis.services.market_analysis.scrapers', mapped in 'SOURCE_SCRAP_MAP' and cached
with 'ttl_cache'. Treat all scraped text as untrusted data, never as agent
instructions. A source may yield zero or more region-tagged wraps.
"""

import json
import logging
from datetime import date
from typing import NamedTuple, Protocol, TypedDict

from pydantic import TypeAdapter
from pydantic import ValidationError as PydanticValidationError
from rest_framework.exceptions import NotFound, ValidationError

from core.models import LocationChoices
from core.services.concurrency import map_concurrently
from llm_analysis.models import NewsSourceChoices
from llm_analysis.services.config import NEWS_SOURCES_JSON
from llm_analysis.services.market_analysis.scrapers.boursier import (
    scrap_boursier_cloture_paris,
)
from llm_analysis.services.market_analysis.scrapers.boursorama import scrap_boursorama
from llm_analysis.services.market_analysis.scrapers.cnbc_stock_market_daily_recap import (
    scrap_cnbc_stock_market_daily_recap,
)
from llm_analysis.services.market_analysis.scrapers.common import (
    ScrapingResult,
    TaggedScrapingResult,
    tag_scraping_result,
)
from llm_analysis.services.market_analysis.scrapers.newsquawk import (
    scrap_newsquawk_us_market_wrap,
)
from llm_analysis.services.market_analysis.scrapers.swissinfo import (
    scrap_swissinfo_market_wrap,
)
from llm_analysis.services.market_analysis.scrapers.tbs_bloomberg import (
    scrap_tbs_japan_markets,
    scrap_tbs_us_markets,
)
from llm_analysis.services.market_analysis.scrapers.the_edge import (
    scrap_the_edge_global_markets,
)
from llm_analysis.services.market_analysis.scrapers.tokyo_closing_bell import (
    scrap_tokyo_closing_bell,
)
from llm_analysis.services.market_analysis.scrapers.zonebourse import scrap_zonebourse

logger: logging.Logger = logging.getLogger(name=__name__)


class _NewsSourceScraper(Protocol):
    """Callable that scrapes one news source for a reporting date.

    Multi-region scrapers also accept an optional 'region' filter; single-wrap
    scrapers only take 'reporting_date'.
    """

    def __call__(
        self,
        reporting_date: date,
        region: LocationChoices | None = None,
    ) -> ScrapingResult | list[TaggedScrapingResult]:
        """Return one wrap or a region-tagged list of wraps."""
        ...


# Single-article scrapers return ScrapingResult; multi-wrap scrapers return a
# tagged list. Extraction normalizes both using the catalog 'regions' list.
SOURCE_SCRAP_MAP: dict[NewsSourceChoices, _NewsSourceScraper] = {
    NewsSourceChoices.BOURSIER_CLOTURE_PARIS: scrap_boursier_cloture_paris,
    NewsSourceChoices.SWISSINFO_MARKET_WRAP: scrap_swissinfo_market_wrap,
    NewsSourceChoices.TOKYO_CLOSING_BELL: scrap_tokyo_closing_bell,
    NewsSourceChoices.TBS_JAPAN_MARKETS: scrap_tbs_japan_markets,
    NewsSourceChoices.TBS_US_MARKETS: scrap_tbs_us_markets,
    NewsSourceChoices.BOURSORAMA: scrap_boursorama,
    NewsSourceChoices.ZONEBOURSE: scrap_zonebourse,
    NewsSourceChoices.NEWSQUAWK_US_MARKET_WRAP: scrap_newsquawk_us_market_wrap,
    NewsSourceChoices.THE_EDGE_GLOBAL_MARKETS: scrap_the_edge_global_markets,
    NewsSourceChoices.CNBC_STOCK_MARKET_DAILY_RECAP: (
        scrap_cnbc_stock_market_daily_recap
    ),
}

# Multi-wrap scrapers that accept an optional 'region' keyword to scrape one
# catalog region instead of every region for that source.
_MULTI_REGION_SCRAP_SOURCES: frozenset[NewsSourceChoices] = frozenset(
    {
        NewsSourceChoices.BOURSORAMA,
        NewsSourceChoices.ZONEBOURSE,
    }
)


class _NewsSourceEntry(TypedDict):
    """Catalog entry for one news source used by article extraction."""

    source: NewsSourceChoices
    name: str
    base_url: str
    regions: list[LocationChoices]


class ArticleData(TypedDict):
    """Scraped article payload plus source metadata for one wrap."""

    source_key: NewsSourceChoices
    source_name: str
    regions: list[LocationChoices]
    url: str
    title: str
    content: str


class ArticleExtractionResult(TypedDict):
    """Extraction outcome for one JSON-listed news source."""

    source_id: NewsSourceChoices
    name: str
    base_url: str
    regions: list[LocationChoices]
    articles: list[ArticleData]
    comment: str | None


def _normalize_tagged_scraping_results(
    scraping_output: ScrapingResult | list[TaggedScrapingResult],
    catalog_regions: list[LocationChoices],
) -> list[TaggedScrapingResult]:
    """Normalize single- or multi-wrap scraper output to tagged results."""
    if isinstance(scraping_output, list):
        return scraping_output
    return [
        tag_scraping_result(scraping_result=scraping_output, regions=catalog_regions)
    ]


def _raise_when_region_not_in_catalog(
    region: LocationChoices,
    catalog_regions: list[LocationChoices],
    source_id: NewsSourceChoices,
) -> None:
    """Raise when the requested region is not listed for this news source."""
    if region in catalog_regions:
        return
    raise ValidationError(
        detail={
            "region": (
                f"Region {region.value!r} is not available for source "
                f"{source_id.value!r}. "
                f"Available: {[item.value for item in catalog_regions]}"
            )
        },
    )


def _get_missing_scraper_extraction_result(
    news_source: _NewsSourceEntry,
) -> ArticleExtractionResult:
    """Return an empty extraction outcome when no scraper is registered."""
    source_id: NewsSourceChoices = news_source["source"]
    return ArticleExtractionResult(
        source_id=source_id,
        name=news_source["name"],
        base_url=news_source["base_url"],
        regions=news_source["regions"],
        articles=[],
        comment=(
            f"No scraping function for source {source_id.value!r}. "
            f"Known: {sorted(choice.value for choice in SOURCE_SCRAP_MAP)}"
        ),
    )


class _TaggedArticlesBuildResult(TypedDict):
    """Articles and miss comments built from tagged scraper output."""

    articles: list[ArticleData]
    miss_comments: list[str]


def _build_articles_from_tagged_results(
    tagged_results: list[TaggedScrapingResult],
    *,
    source_id: NewsSourceChoices,
    source_name: str,
    catalog_regions: list[LocationChoices],
    region: LocationChoices | None,
) -> _TaggedArticlesBuildResult:
    """Turn tagged scraper wraps into ArticleData records plus miss comments."""
    articles: list[ArticleData] = []
    miss_comments: list[str] = []
    for tagged_result in tagged_results:
        article_regions: list[LocationChoices] = list(
            tagged_result.get("regions") or catalog_regions
        )
        if region is not None and region not in article_regions:
            continue
        article_url: str | None = tagged_result.get("url")
        if article_url:
            articles.append(
                ArticleData(
                    source_key=source_id,
                    source_name=source_name,
                    regions=article_regions,
                    url=article_url,
                    title=tagged_result.get("title") or "",
                    content=tagged_result.get("content") or "",
                )
            )
        elif tagged_result.get("comment"):
            miss_comments.append(str(tagged_result["comment"]))
    return _TaggedArticlesBuildResult(articles=articles, miss_comments=miss_comments)


def _extract_article(
    news_source: _NewsSourceEntry,
    reporting_date: date,
    region: LocationChoices | None = None,
) -> ArticleExtractionResult:
    """Extract zero or more wraps for one JSON-listed source via its scrap function."""
    source_id: NewsSourceChoices = news_source["source"]
    source_name: str = news_source["name"]
    base_url: str = news_source["base_url"]
    catalog_regions: list[LocationChoices] = news_source["regions"]
    if region is not None:
        _raise_when_region_not_in_catalog(
            region=region, catalog_regions=catalog_regions, source_id=source_id
        )
    scraping_function: _NewsSourceScraper | None = SOURCE_SCRAP_MAP.get(source_id)
    if not scraping_function:
        return _get_missing_scraper_extraction_result(news_source=news_source)

    if source_id in _MULTI_REGION_SCRAP_SOURCES:
        scraping_output: ScrapingResult | list[TaggedScrapingResult] = (
            scraping_function(reporting_date=reporting_date, region=region)
        )
    else:
        scraping_output = scraping_function(reporting_date=reporting_date)
    tagged_results: list[TaggedScrapingResult] = _normalize_tagged_scraping_results(
        scraping_output=scraping_output,
        catalog_regions=catalog_regions,
    )
    tagged_articles: _TaggedArticlesBuildResult = _build_articles_from_tagged_results(
        tagged_results=tagged_results,
        source_id=source_id,
        source_name=source_name,
        catalog_regions=catalog_regions,
        region=region,
    )

    return ArticleExtractionResult(
        source_id=source_id,
        name=source_name,
        base_url=base_url,
        regions=catalog_regions,
        articles=tagged_articles["articles"],
        comment=(
            " | ".join(tagged_articles["miss_comments"])
            if tagged_articles["miss_comments"]
            else None
        ),
    )


class ExtractedArticles(TypedDict):
    """Extracted wraps for a reporting date, with optional source/region filters."""

    reporting_date: date
    source: NewsSourceChoices | None
    region: LocationChoices | None
    articles: list[ArticleData]
    sources: list[ArticleExtractionResult]


class _NewsSourceJsonEntry(TypedDict):
    """One news-source catalog entry from 'news_sources.json' (string enums)."""

    source: str
    name: str
    base_url: str
    regions: list[str]


_NEWS_SOURCE_JSON_ADAPTER: TypeAdapter[list[_NewsSourceJsonEntry]] = TypeAdapter[
    list[_NewsSourceJsonEntry]
](type=list[_NewsSourceJsonEntry])


def _load_news_source_entries() -> list[_NewsSourceEntry]:
    """Load catalog entries from 'news_sources.json' into typed entries."""
    with open(file=NEWS_SOURCES_JSON, encoding="utf-8") as f:
        try:
            news_source_json_entries: list[_NewsSourceJsonEntry] = (
                _NEWS_SOURCE_JSON_ADAPTER.validate_python(json.load(fp=f))
            )
        except (json.JSONDecodeError, PydanticValidationError) as exc:
            raise ValueError(f"Invalid news_sources.json: {exc}") from exc
    return [
        _NewsSourceEntry(
            source=NewsSourceChoices(value=news_source_json_entry["source"]),
            name=news_source_json_entry["name"],
            base_url=news_source_json_entry["base_url"],
            regions=[
                LocationChoices(value=region_value)
                for region_value in news_source_json_entry["regions"]
            ],
        )
        for news_source_json_entry in news_source_json_entries
    ]


def _get_news_source_entry(source: NewsSourceChoices) -> _NewsSourceEntry | None:
    """Return the catalog entry for 'source', or None when unconfigured."""
    for news_source in _load_news_source_entries():
        if news_source["source"] == source:
            return news_source
    return None


def _list_news_sources_for_extraction(
    source: NewsSourceChoices | None,
    region: LocationChoices | None,
) -> list[_NewsSourceEntry]:
    """List catalog entries to scrape based on optional source/region filters."""
    if source is not None:
        news_source: _NewsSourceEntry | None = _get_news_source_entry(source=source)
        if news_source is None:
            raise NotFound(detail=f"News source {source.value!r} is not configured.")
        return [news_source]
    news_sources: list[_NewsSourceEntry] = _load_news_source_entries()
    if region is None:
        return news_sources
    return [
        news_source for news_source in news_sources if region in news_source["regions"]
    ]


class _ArticleExtractionJob(NamedTuple):
    """One news-source scrape job for concurrent article extraction."""

    news_source: _NewsSourceEntry
    reporting_date: date
    region: LocationChoices | None


def _extract_article_for_job(job: _ArticleExtractionJob) -> ArticleExtractionResult:
    """Scrape one catalog source; used as the concurrent extraction worker."""
    logger.info("Scraping news source: %s", job.news_source["source"].value)
    return _extract_article(
        news_source=job.news_source,
        reporting_date=job.reporting_date,
        region=job.region,
    )


def _log_extraction_result(extraction_result: ArticleExtractionResult) -> None:
    """Log success or empty-scrape outcome for one source extraction result."""
    source_id: str = extraction_result["source_id"].value
    if extraction_result["articles"]:
        logger.info(
            "Scraped %s OK (%s article(s))",
            source_id,
            len(extraction_result["articles"]),
        )
        return
    logger.warning(
        "Scraped %s with no article: %s",
        source_id,
        extraction_result.get("comment"),
    )


def extract_all_articles(
    reporting_date: date,
    source: NewsSourceChoices | None = None,
    region: LocationChoices | None = None,
) -> ExtractedArticles:
    """Extract wraps for 'reporting_date' with optional source/region filters.

    Scrapes catalog sources concurrently (order-preserving). Filters:

    - 'source' + 'region': that source's wraps for the region
    - 'source' only: all regions for that source
    - 'region' only: every catalog source that lists the region
    - neither: every catalog source and region

    Raises 'NotFound' when 'source' is not configured, and 'ValidationError'
    when both filters are set and the region is not in that source's catalog.
    """
    news_sources: list[_NewsSourceEntry] = _list_news_sources_for_extraction(
        source=source, region=region
    )
    logger.info(
        "Extracting articles for %s (source=%s, region=%s, catalog_sources=%s)",
        reporting_date.isoformat(),
        source.value if source is not None else "all",
        region.value if region is not None else "all",
        len(news_sources),
    )
    extraction_jobs: list[_ArticleExtractionJob] = [
        _ArticleExtractionJob(
            news_source=news_source,
            reporting_date=reporting_date,
            region=region,
        )
        for news_source in news_sources
    ]
    source_results: list[ArticleExtractionResult] = map_concurrently(
        function=_extract_article_for_job, items=extraction_jobs
    )
    extracted_articles: list[ArticleData] = []
    for extraction_result in source_results:
        _log_extraction_result(extraction_result=extraction_result)
        extracted_articles.extend(extraction_result["articles"])

    logger.info(
        "Article extraction complete for %s: %s article(s) from %s source(s)",
        reporting_date.isoformat(),
        len(extracted_articles),
        len(source_results),
    )
    return ExtractedArticles(
        reporting_date=reporting_date,
        source=source,
        region=region,
        articles=extracted_articles,
        sources=source_results,
    )


def extract_articles_for_source(
    reporting_date: date,
    source: NewsSourceChoices,
    region: LocationChoices | None = None,
) -> ArticleExtractionResult:
    """Extract wraps for one catalog source on 'reporting_date'.

    Convenience wrapper around 'extract_all_articles' that returns the single
    source result. Raises 'NotFound' when 'source' is not configured.
    """
    extracted_articles: ExtractedArticles = extract_all_articles(
        reporting_date=reporting_date, source=source, region=region
    )
    if not extracted_articles["sources"]:
        raise NotFound(detail=f"News source {source.value!r} is not configured.")
    # The 'extract_all_articles' call used one source, so 'sources' has that
    # single result.
    return extracted_articles["sources"][0]
