"""Ingest closing prices from external market data sources."""

import logging
from collections import defaultdict
from datetime import date, timedelta
from typing import NamedTuple, Protocol, TypedDict

from core.models import LocationChoices, OperationOutcomeChoices
from core.services.cache import bump_all_versioned_redis_caches
from core.services.calendar import get_market_watch_as_of_date
from core.services.concurrency import get_scraper_max_workers, map_concurrently
from core.services.orm import upsert_with_logs
from market_overview.models.market_prices import (
    AssetModel,
    MarketPriceModel,
    PriceSourceChoices,
    PriceUpdateLogModel,
    SpecialComment,
)
from market_overview.services.holidays import is_holiday_at_location
from market_overview.services.market_data import (
    AssetWithoutPrice,
    get_assets_without_prices,
)
from market_overview.services.scrapers.bb_jgb import get_jgb_yield_from_bb
from market_overview.services.scrapers.boj_mutan import get_mutan_rate_from_boj
from market_overview.services.scrapers.bundesbank import get_bund_yield_from_bundesbank
from market_overview.services.scrapers.common import ScrapingResult
from market_overview.services.scrapers.dept_treasury import (
    get_treasury_yield_from_dep_treasury,
)
from market_overview.services.scrapers.global_rates import scrap_from_global_rates
from market_overview.services.scrapers.nyfed import scrap_rate_from_nyfed_xml
from market_overview.services.scrapers.webstat import get_webstat_rates
from market_overview.services.scrapers.yahoo import get_yahoo_finance_closing_prices

logger: logging.Logger = logging.getLogger(name=__name__)


class _PriceScraper(Protocol):
    """Callable that scrapes one asset closing price for a target date."""

    def __call__(self, target_date: date, ticker: str) -> ScrapingResult:
        """Return the scraped closing price payload for 'ticker' on 'target_date'."""
        ...


SOURCE_SCRAP_MAP: dict[PriceSourceChoices, _PriceScraper] = {
    PriceSourceChoices.GOV_TREASURY_DEPT: get_treasury_yield_from_dep_treasury,
    PriceSourceChoices.NYFED: scrap_rate_from_nyfed_xml,
    PriceSourceChoices.WEBSTAT: get_webstat_rates,
    PriceSourceChoices.BUNDESBANK: get_bund_yield_from_bundesbank,
    # BoJ mutan has a single series; the asset ticker is unused.
    PriceSourceChoices.BOJ: (
        lambda target_date, ticker: get_mutan_rate_from_boj(target_date=target_date)
    ),
    PriceSourceChoices.BB: get_jgb_yield_from_bb,
    PriceSourceChoices.GLOBAL_RATES: scrap_from_global_rates,
    PriceSourceChoices.YAHOO: get_yahoo_finance_closing_prices,
}


def get_lock_key_for_market_price_ingestion(price_date: date) -> str:
    """Return Redis lock key for market price ingestion."""
    return f"lock:market_price_ingestion:{price_date.isoformat()}"


class MarketData(TypedDict):
    """Scraped or holiday price payload for one asset on one date."""

    asset: AssetModel
    price: float | None
    date: date
    comment: str | None


def _is_holiday_at_location(target_date: date, location: LocationChoices) -> bool:
    """Check if target date is a holiday at a given location."""
    return is_holiday_at_location(target_date=target_date, location=location)


def _get_market_data(
    asset: AssetModel,
    target_date: date,
) -> MarketData:
    """Get price from scraping function."""
    if asset.location is not None and _is_holiday_at_location(
        target_date=target_date, location=LocationChoices(value=asset.location)
    ):
        logger.info(
            msg=f"No price found for {asset.short_name} on {
                target_date
            } as it is a bank holiday.",
        )
        return MarketData(
            asset=asset,
            price=None,
            date=target_date,
            comment=SpecialComment.BANK_HOLIDAY,
        )
    scraping_function: _PriceScraper | None = SOURCE_SCRAP_MAP.get(
        PriceSourceChoices(value=asset.source)
    )
    try:
        scraping_result: ScrapingResult = (
            scraping_function(target_date, asset.ticker)
            if scraping_function
            else ScrapingResult(price=None, comment="No scraping function found.")
        )
        if scraping_result.get("price") is None:
            logger.warning(msg="No price found.")
    except Exception as e:
        scraping_result = ScrapingResult(
            price=None, comment=f"Error getting market data: {str(e)}"
        )
    return MarketData(
        asset=asset,
        price=scraping_result.get("price"),
        date=target_date,
        comment=scraping_result.get("comment"),
    )


class _AssetDateScrapeRequest(NamedTuple):
    """One asset + target date to scrape."""

    asset: AssetModel
    target_date: date


def _scrape_asset_date_request(request: _AssetDateScrapeRequest) -> MarketData:
    """Scrape one asset on one date (thread-pool worker entrypoint)."""
    logger.info(
        "Scraping asset: %s for date: %s",
        request.asset.short_name,
        request.target_date.isoformat(),
    )
    return _get_market_data(asset=request.asset, target_date=request.target_date)


def _list_weekday_dates(start_date: date, end_date: date) -> list[date]:
    """Return inclusive Mon–Fri dates from 'start_date' through 'end_date'."""
    return [
        start_date + timedelta(days=offset)
        for offset in range((end_date - start_date).days + 1)
        if (start_date + timedelta(days=offset)).weekday() < 5
    ]


def get_market_data(target_date: date) -> list[MarketData]:
    """Get market data for every asset, scraping sources in parallel."""
    assets: list[AssetModel] = list(AssetModel.objects.all())
    logger.info(
        "Scraping %s assets for %s with up to %s workers",
        len(assets),
        target_date.isoformat(),
        get_scraper_max_workers(),
    )
    scrape_requests: list[_AssetDateScrapeRequest] = [
        _AssetDateScrapeRequest(asset=asset, target_date=target_date)
        for asset in assets
    ]
    return map_concurrently(function=_scrape_asset_date_request, items=scrape_requests)


class IngestionNotUpdatedResult(TypedDict):
    """Assets skipped during price ingestion, split by holiday vs missing price."""

    asset_not_updated: list[str]
    asset_not_updated_holiday: list[str]


def ingest_market_data(
    market_data: list[MarketData],
) -> IngestionNotUpdatedResult:
    """Ingest market data."""
    asset_not_updated: list[MarketData] = []
    asset_not_updated_holiday: list[MarketData] = []
    for data in market_data:
        if data["price"] is None:
            if data["comment"] == SpecialComment.BANK_HOLIDAY:
                asset_not_updated_holiday.append(data)
            else:
                asset_not_updated.append(data)
        upsert_with_logs(
            model=MarketPriceModel,
            log_model=PriceUpdateLogModel,
            lookup_kwargs={"date": data["date"], "asset": data["asset"]},
            updates={
                "logs": f"Automated price update on {data['asset'].short_name}.",
                "price": data["price"],
                "comment": data["comment"],
            },
            logging_on_fields=["price"],
            none_skip_fields=["price"],
        )
    bump_all_versioned_redis_caches()
    return IngestionNotUpdatedResult(
        asset_not_updated=[data["asset"].short_name for data in asset_not_updated],
        asset_not_updated_holiday=[
            data["asset"].short_name for data in asset_not_updated_holiday
        ],
    )


class BatchPriceIngestionItem(TypedDict):
    """Date range request to ingest prices for one asset."""

    short_name: str
    start_date: date
    end_date: date | None


class BatchPriceIngestionResult(TypedDict):
    """Per-asset outcome of a batch price ingestion run."""

    short_name: str
    status: OperationOutcomeChoices
    error: str | None
    asset_not_updated: list[str]
    asset_not_updated_holiday: list[str]


class _BatchPriceScrapeJob(NamedTuple):
    """One flattened asset/date scrape, or a missing-asset error marker."""

    short_name: str
    asset: AssetModel | None
    target_date: date | None
    error: str | None


class _BatchPriceScrapeRow(NamedTuple):
    """Result of one flattened batch scrape job."""

    short_name: str
    market_data: MarketData | None
    error: str | None


def _list_batch_price_scrape_jobs(
    batch_ingestion_items: list[BatchPriceIngestionItem],
) -> list[_BatchPriceScrapeJob]:
    """Flatten batch items into one scrape job per weekday (or an error marker)."""
    scrape_jobs: list[_BatchPriceScrapeJob] = []
    for item in batch_ingestion_items:
        short_name: str = item["short_name"]
        asset: AssetModel | None = AssetModel.objects.filter(
            short_name=short_name
        ).first()
        if asset is None:
            scrape_jobs.append(
                _BatchPriceScrapeJob(
                    short_name=short_name,
                    asset=None,
                    target_date=None,
                    error=f"Asset: {short_name} does not exist in database.",
                )
            )
            continue
        end_date_or_none: date | None = item.get("end_date")
        target_end_date: date = (
            end_date_or_none
            if end_date_or_none is not None
            else get_market_watch_as_of_date()
        )
        weekday_dates: list[date] = _list_weekday_dates(
            start_date=item["start_date"], end_date=target_end_date
        )
        if not weekday_dates:
            # Keep a success marker so empty ranges still return a result entry.
            scrape_jobs.append(
                _BatchPriceScrapeJob(
                    short_name=short_name,
                    asset=asset,
                    target_date=None,
                    error=None,
                )
            )
            continue
        for target_date in weekday_dates:
            scrape_jobs.append(
                _BatchPriceScrapeJob(
                    short_name=short_name,
                    asset=asset,
                    target_date=target_date,
                    error=None,
                )
            )
    return scrape_jobs


def _run_batch_price_scrape_job(job: _BatchPriceScrapeJob) -> _BatchPriceScrapeRow:
    """Run one flattened batch scrape job in a worker thread."""
    if job.error is not None:
        return _BatchPriceScrapeRow(
            short_name=job.short_name, market_data=None, error=job.error
        )
    if job.asset is None or job.target_date is None:
        return _BatchPriceScrapeRow(
            short_name=job.short_name, market_data=None, error=None
        )
    return _BatchPriceScrapeRow(
        short_name=job.short_name,
        market_data=_scrape_asset_date_request(
            request=_AssetDateScrapeRequest(
                asset=job.asset, target_date=job.target_date
            )
        ),
        error=None,
    )


def _build_batch_price_ingestion_result(
    short_name: str,
    scrape_rows: list[_BatchPriceScrapeRow],
) -> BatchPriceIngestionResult:
    """Upsert scraped rows for one asset and build the batch result payload."""
    error_row: _BatchPriceScrapeRow | None = next(
        (row for row in scrape_rows if row.error is not None),
        None,
    )
    if error_row is not None:
        return BatchPriceIngestionResult(
            short_name=short_name,
            status=OperationOutcomeChoices.ERROR,
            error=error_row.error,
            asset_not_updated=[],
            asset_not_updated_holiday=[],
        )
    market_data: list[MarketData] = [
        row.market_data for row in scrape_rows if row.market_data is not None
    ]
    ingestion_result: IngestionNotUpdatedResult = ingest_market_data(
        market_data=market_data
    )
    asset_not_updated: list[str] = ingestion_result["asset_not_updated"]
    asset_not_updated_holiday: list[str] = ingestion_result["asset_not_updated_holiday"]
    return BatchPriceIngestionResult(
        short_name=short_name,
        status=(
            OperationOutcomeChoices.PARTIAL
            if asset_not_updated or asset_not_updated_holiday
            else OperationOutcomeChoices.SUCCESS
        ),
        error=None,
        asset_not_updated=asset_not_updated,
        asset_not_updated_holiday=asset_not_updated_holiday,
    )


def batch_ingest_specific_asset_market_prices(
    batch_ingestion_items: list[BatchPriceIngestionItem],
) -> list[BatchPriceIngestionResult]:
    """Batch ingest market prices for multiple assets, scraping in parallel."""
    scrape_jobs: list[_BatchPriceScrapeJob] = _list_batch_price_scrape_jobs(
        batch_ingestion_items=batch_ingestion_items
    )
    logger.info(
        "Batch price scrape: %s jobs across %s assets with up to %s workers",
        len(scrape_jobs),
        len(batch_ingestion_items),
        get_scraper_max_workers(),
    )
    scrape_rows: list[_BatchPriceScrapeRow] = map_concurrently(
        function=_run_batch_price_scrape_job, items=scrape_jobs
    )
    # Usage of dict: short_name -> scrape rows for that asset, in job order.
    rows_by_short_name: dict[str, list[_BatchPriceScrapeRow]] = defaultdict(list)
    for row in scrape_rows:
        rows_by_short_name[row.short_name].append(row)
    return [
        _build_batch_price_ingestion_result(
            short_name=item["short_name"],
            scrape_rows=rows_by_short_name[item["short_name"]],
        )
        for item in batch_ingestion_items
    ]


class MissingPriceIngestionResult(TypedDict):
    """Assets that were missing a price, and the ingestion outcome for each."""

    message: str
    status: str
    assets: list[AssetWithoutPrice]
    results: list[BatchPriceIngestionResult]


def _list_missing_price_batch_items(
    assets_without_prices: list[AssetWithoutPrice],
) -> list[BatchPriceIngestionItem]:
    """Group missing prices into one date span per asset."""
    # Usage of dict: keys are asset short names; values are dates still missing a price.
    dates_by_short_name: dict[str, list[date]] = defaultdict(list)
    for asset_without_price in assets_without_prices:
        dates_by_short_name[asset_without_price["short_name"]].append(
            asset_without_price["date"]
        )
    return [
        BatchPriceIngestionItem(
            short_name=short_name,
            start_date=min(missing_dates),
            end_date=max(missing_dates),
        )
        for short_name, missing_dates in sorted(dates_by_short_name.items())
    ]


def ingest_assets_missing_prices(
    start_date: date | None = None,
    end_date: date | None = None,
) -> MissingPriceIngestionResult:
    """Scrape prices only for assets that are still missing one in the window.

    Holiday rows are left alone. When no dates are passed, every missing price
    is included.
    """
    assets_without_prices: list[AssetWithoutPrice] = get_assets_without_prices(
        start_date=start_date,
        end_date=end_date,
        include_holidays=False,
    )
    if not assets_without_prices:
        return MissingPriceIngestionResult(
            message="No assets are missing a price.",
            status=OperationOutcomeChoices.SUCCESS.value,
            assets=[],
            results=[],
        )
    results: list[BatchPriceIngestionResult] = (
        batch_ingest_specific_asset_market_prices(
            batch_ingestion_items=_list_missing_price_batch_items(
                assets_without_prices=assets_without_prices
            )
        )
    )
    return MissingPriceIngestionResult(
        message="Missing prices ingestion completed.",
        status=(
            OperationOutcomeChoices.PARTIAL.value
            if any(
                result["status"] != OperationOutcomeChoices.SUCCESS
                for result in results
            )
            else OperationOutcomeChoices.SUCCESS.value
        ),
        assets=assets_without_prices,
        results=results,
    )
