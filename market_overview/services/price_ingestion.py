"""Ingest closing prices from external market data sources."""

import logging
from datetime import date, timedelta
from typing import Literal, Protocol, TypedDict

import core.services.orm as core_services
from core.services.calendar import get_market_watch_as_of_date
from core.services.concurrency import map_concurrently
from market_overview.models.common import LocationChoices
from market_overview.models.holidays import HolidayModel
from market_overview.models.market_prices import (
    AssetModel,
    MarketPriceModel,
    PriceSourceChoices,
    PriceUpdateLogModel,
    SpecialComment,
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
    return HolidayModel.objects.filter(date=target_date, location=location).exists()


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


def get_market_data(target_date: date) -> list[MarketData]:
    """Get market data for every asset, scraping sources in parallel."""
    assets: list[AssetModel] = list(AssetModel.objects.all())

    def _scrape_asset(asset: AssetModel) -> MarketData:
        logger.info(msg=f"Scraping asset: {asset.short_name}")
        return _get_market_data(asset=asset, target_date=target_date)

    return map_concurrently(function=_scrape_asset, items=assets)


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
        core_services.upsert_with_logs(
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
    status: Literal["success", "error"]
    error: str | None
    asset_not_updated: list[str]
    asset_not_updated_holiday: list[str]


def _get_specific_asset_market_data(
    short_name: str,
    start_date: date,
    end_date: date,
) -> list[MarketData]:
    """Get specific asset market data."""
    asset: AssetModel = AssetModel.objects.get(short_name=short_name)
    delta_days: int = (end_date - start_date).days
    date_range: list[date] = [
        start_date + timedelta(days=i)
        for i in range(delta_days + 1)
        if (start_date + timedelta(days=i)).weekday() < 5
    ]

    def _scrape_date(target_date: date) -> MarketData:
        logger.info(msg=f"Scraping asset: {asset.short_name} for date: {target_date}")
        return _get_market_data(asset=asset, target_date=target_date)

    return map_concurrently(function=_scrape_date, items=date_range)


def _ingest_specific_asset_market_prices(
    short_name: str,
    start_date: date,
    end_date: date | None = None,
) -> BatchPriceIngestionResult:
    """Ingest market prices for a specific asset over a date range."""
    target_end_date: date = end_date if end_date else get_market_watch_as_of_date()
    if not AssetModel.objects.filter(short_name=short_name).exists():
        return BatchPriceIngestionResult(
            short_name=short_name,
            status="error",
            error=f"Asset: {short_name} does not exist in database.",
            asset_not_updated=[],
            asset_not_updated_holiday=[],
        )

    market_data: list[MarketData] = _get_specific_asset_market_data(
        short_name=short_name, start_date=start_date, end_date=target_end_date
    )
    ingestion_result: IngestionNotUpdatedResult = ingest_market_data(
        market_data=market_data
    )

    return BatchPriceIngestionResult(
        short_name=short_name,
        status="success",
        error=None,
        asset_not_updated=ingestion_result["asset_not_updated"],
        asset_not_updated_holiday=ingestion_result["asset_not_updated_holiday"],
    )


def batch_ingest_specific_asset_market_prices(
    batch_ingestion_items: list[BatchPriceIngestionItem],
) -> list[BatchPriceIngestionResult]:
    """Batch ingest market prices for multiple assets."""
    results: list[BatchPriceIngestionResult] = []
    for item in batch_ingestion_items:
        result: BatchPriceIngestionResult = _ingest_specific_asset_market_prices(
            short_name=item["short_name"],
            start_date=item["start_date"],
            end_date=item.get("end_date"),
        )
        results.append(result)

    return results
