"""Tests for market price ingestion orchestration."""

from datetime import date, timedelta
from unittest.mock import MagicMock, Mock, patch

from django.db.models import QuerySet
from django.test import TestCase

from core.models import OperationOutcomeChoices
from core.services.calendar import get_local_today
from core.services.orm import convert_query_to_dictionary_list
from market_overview.models.common import LocationChoices
from market_overview.models.holidays import HolidayModel
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceSourceChoices,
    PriceUpdateLogModel,
    SpecialComment,
)
from market_overview.services.price_ingestion import (
    BatchPriceIngestionItem,
    BatchPriceIngestionResult,
    IngestionNotUpdatedResult,
    MarketData,
    ScrapingResult,
    _list_batch_price_scrape_jobs,
    _run_batch_price_scrape_job,
    batch_ingest_specific_asset_market_prices,
    get_market_data,
    ingest_market_data,
)


def _scraper_side_effect(_: object, ticker: str) -> ScrapingResult:
    if ticker == "TEST":
        return ScrapingResult(price=100.0, comment="")
    return ScrapingResult(price=None, comment="No price")


class TestGetMarketData(TestCase):
    """Test cases for get_market_data function."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.target_date: date = get_local_today()
        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
            ticker="TEST",
            source=PriceSourceChoices.YAHOO,
        )

    @patch(
        target="market_overview.services.price_ingestion.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_get_market_data_success(self, mock_source_map: MagicMock) -> None:
        """
        GIVEN a date with assets that can be successfully scraped
        WHEN getting market data
        THEN all assets are returned with their prices
        """
        mock_scraper: Mock = Mock()
        mock_scraper.return_value = ScrapingResult(price=100.0, comment="")
        mock_source_map[PriceSourceChoices.YAHOO] = mock_scraper

        result: list[MarketData] = get_market_data(target_date=self.target_date)
        assert result == [
            MarketData(
                asset=self.asset,
                price=100.0,
                date=self.target_date,
                comment="",
            )
        ]

    @patch(
        target="market_overview.services.price_ingestion.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_get_market_data_some_none_prices(self, mock_source_map: MagicMock) -> None:
        """
        GIVEN a date where some assets return prices and some return None
        WHEN getting market data
        THEN all assets are returned with their respective prices or None
        """
        none_price_asset: AssetModel = AssetModel.objects.create(
            short_name="NONE_PRICE",
            full_name="None Price Asset",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
            ticker="NONE_PRICE",
            source=PriceSourceChoices.YAHOO,
        )
        mock_scraper: Mock = Mock()
        mock_scraper.side_effect = _scraper_side_effect
        mock_source_map[PriceSourceChoices.YAHOO] = mock_scraper

        result: list[MarketData] = get_market_data(target_date=self.target_date)

        assert result == [
            MarketData(
                asset=self.asset,
                price=100.0,
                date=self.target_date,
                comment="",
            ),
            MarketData(
                asset=none_price_asset,
                price=None,
                date=self.target_date,
                comment="No price",
            ),
        ]

    @patch(target="market_overview.services.price_ingestion._is_holiday_at_location")
    def test_get_market_data_holiday_skip(self, mock_is_holiday: MagicMock) -> None:
        """
        GIVEN a date that is a holiday for some locations
        WHEN getting market data
        THEN assets return None price with holiday comment
        """
        mock_is_holiday.return_value = True
        result: list[MarketData] = get_market_data(target_date=self.target_date)
        assert result == [
            MarketData(
                asset=self.asset,
                price=None,
                date=self.target_date,
                comment="Bank holiday",
            ),
        ]

    def test_get_market_data_empty_assets(self) -> None:
        """
        GIVEN an empty AssetModel queryset
        WHEN getting market data
        THEN an empty list is returned
        """
        AssetModel.objects.all().delete()

        result: list[MarketData] = get_market_data(target_date=self.target_date)

        assert len(result) == 0

    @patch(
        target="market_overview.services.price_ingestion.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_get_market_data_no_scraping_function(
        self, mock_source_map: MagicMock
    ) -> None:
        """
        GIVEN an asset that has no scraping function in SOURCE_SCRAP_MAP
        WHEN getting market data
        THEN the asset is returned with None price and appropriate comment
        """
        no_source_asset: AssetModel = AssetModel.objects.create(
            short_name="NO_SOURCE",
            full_name="No Source Asset",
            asset_id=3,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
            ticker="NOSOURCE",
            source=PriceSourceChoices.GOV_TREASURY_DEPT,
        )
        mock_scraper: Mock = Mock()
        mock_scraper.return_value = ScrapingResult(price=100.0, comment="")
        mock_source_map[PriceSourceChoices.YAHOO] = mock_scraper

        result: list[MarketData] = get_market_data(target_date=self.target_date)

        assert result == [
            MarketData(
                asset=self.asset,
                price=100.0,
                date=self.target_date,
                comment="",
            ),
            MarketData(
                asset=no_source_asset,
                price=None,
                date=self.target_date,
                comment="No scraping function found.",
            ),
        ]

    @patch(
        target="market_overview.services.price_ingestion.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_get_market_data_scraping_function_raises_exception(
        self, mock_source_map: MagicMock
    ) -> None:
        """
        GIVEN an asset with a scraping function that raises an exception
        WHEN getting market data
        THEN the exception is caught and the asset is returned with None price
        """
        AssetModel.objects.all().delete()
        network_error_asset: AssetModel = AssetModel.objects.create(
            short_name="NETWORK_ERROR_ASSET",
            full_name="Network Error Asset",
            asset_id=4,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
            ticker="NETWORK_ERROR",
            source=PriceSourceChoices.YAHOO,
        )
        mock_scraper_success: Mock = Mock()
        mock_scraper_success.return_value = ScrapingResult(price=100.0, comment="")
        mock_scraper_error: Mock = Mock()
        mock_scraper_error.side_effect = Exception("Network error")
        mock_source_map[PriceSourceChoices.YAHOO] = mock_scraper_success

        # Create a separate asset with error-prone scraper
        source_error_asset: AssetModel = AssetModel.objects.create(
            short_name="SOURCE_ERROR_ASSET",
            full_name="Source Error Asset",
            asset_id=5,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
            ticker="SOURCE_ERROR",
            source=PriceSourceChoices.GOV_TREASURY_DEPT,
        )
        mock_source_map[PriceSourceChoices.GOV_TREASURY_DEPT] = mock_scraper_error

        result: list[MarketData] = get_market_data(target_date=self.target_date)
        assert result == [
            MarketData(
                asset=network_error_asset,
                price=100.0,
                date=self.target_date,
                comment="",
            ),
            MarketData(
                asset=source_error_asset,
                price=None,
                date=self.target_date,
                comment="Error getting market data: Network error",
            ),
        ]

    @patch(
        target="market_overview.services.price_ingestion.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_get_market_data_no_price_found(self, mock_source_map: MagicMock) -> None:
        """
        GIVEN an asset with a scraping function that returns no price
        WHEN getting market data
        THEN a warning is logged and the asset is returned with None price
        """
        AssetModel.objects.all().delete()
        no_price_asset: AssetModel = AssetModel.objects.create(
            short_name="NO_PRICE",
            full_name="No Price Asset",
            asset_id=6,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
            ticker="NO_PRICE",
            source=PriceSourceChoices.YAHOO,
        )
        mock_scraper: Mock = Mock()
        mock_scraper.return_value = ScrapingResult(price=None, comment="No price")
        mock_source_map[PriceSourceChoices.YAHOO] = mock_scraper

        result: list[MarketData] = get_market_data(target_date=self.target_date)
        assert result == [
            MarketData(
                asset=no_price_asset,
                price=None,
                date=self.target_date,
                comment="No price",
            ),
        ]


def _sync_map_concurrently(function: object, items: list[object]) -> list[object]:
    """Run 'map_concurrently' sequentially for deterministic tests."""
    return [function(item) for item in items]  # type: ignore[operator,misc]


class BatchSpecificAssetMarketPricesTest(TestCase):
    """Test cases for batch-specific-asset price ingestion."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
            ticker="TEST",
            source=PriceSourceChoices.YAHOO,
        )
        self.start_date: date = date(year=2024, month=1, day=1)
        self.end_date: date = date(year=2024, month=1, day=10)

    def test_list_batch_price_scrape_jobs_valid_range(self) -> None:
        """
        GIVEN a valid date range for a specific asset
        WHEN listing batch price scrape jobs
        THEN one job is created per weekday in the range
        """
        batch_item: BatchPriceIngestionItem = BatchPriceIngestionItem(
            short_name=self.asset.short_name,
            start_date=self.start_date,
            end_date=self.end_date,
        )

        scrape_jobs = _list_batch_price_scrape_jobs(batch_ingestion_items=[batch_item])

        weekday_targets: list[date] = [
            job.target_date for job in scrape_jobs if job.target_date is not None
        ]
        assert len(weekday_targets) == 8
        assert all(target_date.weekday() < 5 for target_date in weekday_targets)

    def test_list_batch_price_scrape_jobs_start_equals_end(self) -> None:
        """
        GIVEN a start date equal to end date
        WHEN listing batch price scrape jobs
        THEN a single weekday job is returned if the date is a weekday
        """
        batch_item: BatchPriceIngestionItem = BatchPriceIngestionItem(
            short_name=self.asset.short_name,
            start_date=self.start_date,
            end_date=self.start_date,
        )

        scrape_jobs = _list_batch_price_scrape_jobs(batch_ingestion_items=[batch_item])

        if self.start_date.weekday() < 5:
            assert len(scrape_jobs) == 1
            assert scrape_jobs[0].short_name == self.asset.short_name
            assert scrape_jobs[0].asset == self.asset
            assert scrape_jobs[0].target_date == self.start_date
            assert scrape_jobs[0].error is None
        else:
            assert len(scrape_jobs) == 1
            assert scrape_jobs[0].short_name == self.asset.short_name
            assert scrape_jobs[0].asset == self.asset
            assert scrape_jobs[0].target_date is None
            assert scrape_jobs[0].error is None

    def test_batch_ingest_nonexistent_asset(self) -> None:
        """
        GIVEN a non-existent asset short name
        WHEN batch ingesting specific asset market prices
        THEN an error result is returned without raising
        """
        batch_items: list[BatchPriceIngestionItem] = [
            BatchPriceIngestionItem(
                short_name="NONEXISTENT",
                start_date=self.start_date,
                end_date=self.end_date,
            )
        ]

        result: list[BatchPriceIngestionResult] = (
            batch_ingest_specific_asset_market_prices(batch_ingestion_items=batch_items)
        )

        assert result == [
            BatchPriceIngestionResult(
                short_name="NONEXISTENT",
                status=OperationOutcomeChoices.ERROR,
                error="Asset: NONEXISTENT does not exist in database.",
                asset_not_updated=[],
                asset_not_updated_holiday=[],
            )
        ]

    @patch(target="market_overview.services.price_ingestion._scrape_asset_date_request")
    @patch(target="market_overview.services.price_ingestion.map_concurrently")
    def test_batch_ingest_skips_weekends(
        self,
        mock_map_concurrently: MagicMock,
        mock_scrape_asset_date_request: MagicMock,
    ) -> None:
        """
        GIVEN a date range that includes a weekend
        WHEN batch ingesting specific asset market prices
        THEN weekends are skipped and only weekdays are scraped
        """
        friday: date = date(year=2024, month=1, day=5)
        monday: date = date(year=2024, month=1, day=8)
        mock_map_concurrently.side_effect = _sync_map_concurrently

        def _scrape_side_effect(request: object) -> MarketData:
            asset_date_request = request
            return MarketData(
                asset=asset_date_request.asset,  # type: ignore[attr-defined]
                price=100.0,
                date=asset_date_request.target_date,  # type: ignore[attr-defined]
                comment="",
            )

        mock_scrape_asset_date_request.side_effect = _scrape_side_effect
        batch_items: list[BatchPriceIngestionItem] = [
            BatchPriceIngestionItem(
                short_name=self.asset.short_name,
                start_date=friday,
                end_date=monday,
            )
        ]

        result: list[BatchPriceIngestionResult] = (
            batch_ingest_specific_asset_market_prices(batch_ingestion_items=batch_items)
        )

        assert result == [
            BatchPriceIngestionResult(
                short_name="TEST",
                status=OperationOutcomeChoices.SUCCESS,
                error=None,
                asset_not_updated=[],
                asset_not_updated_holiday=[],
            )
        ]
        assert mock_scrape_asset_date_request.call_count == 2
        scraped_dates: list[date] = [
            call.kwargs["request"].target_date
            for call in mock_scrape_asset_date_request.call_args_list
        ]
        assert scraped_dates == [friday, monday]

    @patch(target="market_overview.services.price_ingestion._is_holiday_at_location")
    @patch(
        target="market_overview.services.price_ingestion.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    @patch(target="market_overview.services.price_ingestion.map_concurrently")
    def test_batch_ingest_skips_holidays(
        self,
        mock_map_concurrently: MagicMock,
        mock_source_map: MagicMock,
        mock_is_holiday: MagicMock,
    ) -> None:
        """
        GIVEN a date range that includes a holiday
        WHEN batch ingesting specific asset market prices
        THEN holidays are scraped but recorded in asset_not_updated_holiday
        """
        holiday_date: date = date(year=2024, month=1, day=3)
        HolidayModel.objects.create(
            date=holiday_date,
            name="Test Holiday",
            location=LocationChoices.US.value,
        )

        def _is_holiday_side_effect(target_date: date, location: LocationChoices):
            """Mock _is_holiday_at_location to return True only for the holiday date."""
            return target_date == holiday_date and location == LocationChoices.US

        mock_is_holiday.side_effect = _is_holiday_side_effect
        mock_scraper: Mock = Mock()
        mock_scraper.return_value = ScrapingResult(price=100.0, comment="")
        mock_source_map[PriceSourceChoices.YAHOO] = mock_scraper
        mock_map_concurrently.side_effect = _sync_map_concurrently
        batch_items: list[BatchPriceIngestionItem] = [
            BatchPriceIngestionItem(
                short_name=self.asset.short_name,
                start_date=self.start_date,
                end_date=self.end_date,
            )
        ]

        result: list[BatchPriceIngestionResult] = (
            batch_ingest_specific_asset_market_prices(batch_ingestion_items=batch_items)
        )

        assert result == [
            BatchPriceIngestionResult(
                short_name="TEST",
                status=OperationOutcomeChoices.PARTIAL,
                error=None,
                asset_not_updated=[],
                asset_not_updated_holiday=["TEST"],
            )
        ]
        scrape_jobs = _list_batch_price_scrape_jobs(batch_ingestion_items=batch_items)
        holiday_job = next(
            job for job in scrape_jobs if job.target_date == holiday_date
        )
        holiday_row = _run_batch_price_scrape_job(job=holiday_job)
        assert holiday_row.market_data == MarketData(
            asset=self.asset,
            price=None,
            date=holiday_date,
            comment="Bank holiday",
        )


class IngestMarketDataTest(TestCase):
    """Test cases for ingest_market_data function."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        self.target_date: date = get_local_today()

    def test_ingest_market_data_all_with_prices(self) -> None:
        """
        GIVEN market data where all entries have prices
        WHEN ingesting market data
        THEN all prices are ingested and none are in asset_not_updated
        """
        market_data: list[MarketData] = [
            MarketData(
                asset=self.asset, price=100.0, date=self.target_date, comment=""
            ),
        ]

        result: IngestionNotUpdatedResult = ingest_market_data(market_data=market_data)

        assert result == IngestionNotUpdatedResult(
            asset_not_updated=[],
            asset_not_updated_holiday=[],
        )
        queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
            asset=self.asset, date=self.target_date
        )
        prices: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset
        )
        assert prices == [
            {
                "asset_id": self.asset.asset_id,
                "asset_short_name": self.asset.short_name,
                "date": self.target_date,
                "price": 100.0,
                "comment": "",
            },
        ]

    def test_ingest_market_data_some_none_prices(self) -> None:
        """
        GIVEN market data where some entries have prices and some have None
        WHEN ingesting market data
        THEN entries with prices are ingested and entries with None
        are in asset_not_updated
        """
        market_data: list[MarketData] = [
            MarketData(
                asset=self.asset, price=100.0, date=self.target_date, comment=""
            ),
            MarketData(
                asset=self.asset,
                price=None,
                date=self.target_date + timedelta(days=1),
                comment="No price",
            ),
        ]

        result: IngestionNotUpdatedResult = ingest_market_data(market_data=market_data)

        assert result == IngestionNotUpdatedResult(
            asset_not_updated=[self.asset.short_name],
            asset_not_updated_holiday=[],
        )
        queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
            asset=self.asset, date=self.target_date
        )
        prices: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset
        )
        assert prices == [
            {
                "asset_id": self.asset.asset_id,
                "asset_short_name": self.asset.short_name,
                "date": self.target_date,
                "price": 100.0,
                "comment": "",
            },
        ]

    def test_ingest_market_data_all_none_prices(self) -> None:
        """
        GIVEN market data where all entries have None prices
        WHEN ingesting market data
        THEN all entries are in asset_not_updated
        """
        market_data: list[MarketData] = [
            MarketData(
                asset=self.asset, price=None, date=self.target_date, comment="No price"
            ),
        ]

        result: IngestionNotUpdatedResult = ingest_market_data(market_data=market_data)

        assert result == IngestionNotUpdatedResult(
            asset_not_updated=[self.asset.short_name],
            asset_not_updated_holiday=[],
        )
        queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
            asset=self.asset, date=self.target_date
        )
        prices: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset
        )
        assert prices == [
            {
                "asset_id": self.asset.asset_id,
                "asset_short_name": self.asset.short_name,
                "date": self.target_date,
                "price": None,
                "comment": "No price",
            },
        ]

    def test_ingest_market_data_empty_list(self) -> None:
        """
        GIVEN an empty market data list
        WHEN ingesting market data
        THEN an empty list is returned
        """
        market_data: list[MarketData] = []

        result: IngestionNotUpdatedResult = ingest_market_data(market_data=market_data)

        assert result == IngestionNotUpdatedResult(
            asset_not_updated=[],
            asset_not_updated_holiday=[],
        )

    def test_ingest_market_data_holiday_entries(self) -> None:
        """
        GIVEN market data where some entries are holidays
        WHEN ingesting market data
        THEN holiday entries are in asset_not_updated_holiday
        """
        market_data: list[MarketData] = [
            MarketData(
                asset=self.asset, price=100.0, date=self.target_date, comment=""
            ),
            MarketData(
                asset=self.asset,
                price=None,
                date=self.target_date + timedelta(days=1),
                comment=SpecialComment.BANK_HOLIDAY,
            ),
        ]

        result: IngestionNotUpdatedResult = ingest_market_data(market_data=market_data)

        assert result == IngestionNotUpdatedResult(
            asset_not_updated=[],
            asset_not_updated_holiday=[self.asset.short_name],
        )

    def test_ingest_market_data_creates_price_update_log(self) -> None:
        """
        GIVEN an existing market price
        WHEN ingesting market data to update it
        THEN a price update log is created
        """

        MarketPriceModel.objects.create(
            asset=self.asset, date=self.target_date, price=90.0
        )
        market_data: list[MarketData] = [
            MarketData(
                asset=self.asset, price=100.0, date=self.target_date, comment=""
            ),
        ]

        ingest_market_data(market_data=market_data)

        market_price: MarketPriceModel = MarketPriceModel.objects.get(
            asset=self.asset, date=self.target_date
        )
        queryset: QuerySet[PriceUpdateLogModel] = PriceUpdateLogModel.objects.filter(
            market_price=market_price
        )
        logs: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset, remove_foreign_key=True
        )
        assert logs == [
            {
                "logs": (
                    "Automated price update on TEST. Updated price from 90.0 to 100.0."
                ),
            },
        ]

    def test_ingest_market_data_updates_existing(self) -> None:
        """
        GIVEN an existing market price for an asset and date
        WHEN ingesting market data for the same asset and date
        THEN the existing price is updated, not duplicated
        """
        MarketPriceModel.objects.create(
            asset=self.asset, date=self.target_date, price=90.0
        )
        market_data: list[MarketData] = [
            MarketData(
                asset=self.asset, price=100.0, date=self.target_date, comment="Updated"
            ),
        ]

        ingest_market_data(market_data=market_data)

        queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
            asset=self.asset, date=self.target_date
        )
        prices: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset
        )
        assert prices == [
            {
                "asset_id": self.asset.asset_id,
                "asset_short_name": self.asset.short_name,
                "date": self.target_date,
                "price": 100.0,
                "comment": "Updated",
            },
        ]

    def test_ingest_market_data_does_not_override_existing_price_with_none(
        self,
    ) -> None:
        """
        GIVEN an existing market price for an asset and date with a price
        WHEN ingesting market data for the same asset and date with a None price
        THEN the existing price model is not updated
        """
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=self.target_date,
            price=90.0,
            comment="Existing price",
        )
        market_data: list[MarketData] = [
            MarketData(
                asset=self.asset, price=None, date=self.target_date, comment="No price"
            ),
        ]

        ingest_market_data(market_data=market_data)

        queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
            asset=self.asset, date=self.target_date
        )
        prices: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset
        )
        assert prices == [
            {
                "asset_id": self.asset.asset_id,
                "asset_short_name": self.asset.short_name,
                "date": self.target_date,
                "price": 90.0,
                "comment": "Existing price",
            },
        ]

    def test_ingest_market_data_with_custom_comments(self) -> None:
        """
        GIVEN market data with custom comments
        WHEN ingesting market data
        THEN the custom comments are stored in the price model
        """
        market_data: list[MarketData] = [
            MarketData(
                asset=self.asset,
                price=100.0,
                date=self.target_date,
                comment="Custom comment",
            ),
        ]

        ingest_market_data(market_data=market_data)

        queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
            asset=self.asset, date=self.target_date
        )
        prices: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset
        )
        assert prices == [
            {
                "asset_id": self.asset.asset_id,
                "asset_short_name": self.asset.short_name,
                "date": self.target_date,
                "price": 100.0,
                "comment": "Custom comment",
            },
        ]

    def test_ingest_market_data_multiple_assets(self) -> None:
        """
        GIVEN market data for multiple assets
        WHEN ingesting market data
        THEN all assets are ingested with their respective prices
        """
        second_asset: AssetModel = AssetModel.objects.create(
            short_name="SECOND_ASSET",
            full_name="Second Asset",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        market_data: list[MarketData] = [
            MarketData(
                asset=self.asset, price=100.0, date=self.target_date, comment=""
            ),
            MarketData(
                asset=second_asset, price=200.0, date=self.target_date, comment=""
            ),
        ]

        result: IngestionNotUpdatedResult = ingest_market_data(market_data=market_data)

        assert result == IngestionNotUpdatedResult(
            asset_not_updated=[],
            asset_not_updated_holiday=[],
        )
        queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
            asset=self.asset
        )
        prices: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset
        )
        assert prices == [
            {
                "asset_id": self.asset.asset_id,
                "asset_short_name": self.asset.short_name,
                "date": self.target_date,
                "price": 100.0,
                "comment": "",
            },
        ]
        second_queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
            asset=second_asset
        )
        second_prices: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=second_queryset
        )
        assert second_prices == [
            {
                "asset_id": second_asset.asset_id,
                "asset_short_name": second_asset.short_name,
                "date": self.target_date,
                "price": 200.0,
                "comment": "",
            },
        ]
