"""Tests for market_overview Celery tasks."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, Mock, patch

import pytest
from django.test import TestCase
from freezegun import freeze_time

from core.testing import MockResponse, parse_query_for_testing
from market_analysis.tasks import schedule_market_analysis_after_ingestion
from market_overview.models.holidays import HolidayModel
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceSourceChoices,
    PriceUpdateLogModel,
)
from market_overview.services.bond_auctions import (
    BondAuctionIngestionResult,
    BondAuctionIngestionRunResult,
)
from market_overview.services.earnings_watchlist.watchlist_update import (
    EarningsWatchlistRunResult,
)
from market_overview.services.scrapers.common import ScrapingResult
from market_overview.tasks import (
    _CeleryTaskResult,
    scheduled_bond_auction_calendar_ingestion,
    scheduled_bond_auction_results_ingestion,
    scheduled_earnings_watchlist_ingestion,
    scheduled_holidays_ingestion,
    scheduled_market_prices_ingestion,
    scheduled_price_update_logs_cleanup,
)


def _mock_ingestion_lock() -> MagicMock:
    """Return a MagicMock Redis lock with a no-op release method."""
    lock: MagicMock = MagicMock()
    lock.release = MagicMock()
    return lock


class TestScheduledMarketDataIngestion(TestCase):
    """Test cases for scheduled_market_data_ingestion task."""

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.schedule_market_analysis_after_ingestion")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    @patch(
        target="market_overview.services.price_ingestion.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_scheduled_market_data_ingestion_success_one_bday_ago(
        self,
        mock_source_map: MagicMock,
        mock_lock: MagicMock,
        mock_schedule_analysis: MagicMock,
    ) -> None:
        """
        GIVEN valid market data from scraping
        WHEN scheduled_market_data_ingestion is called with two_bdays_ago=False
        THEN the task should successfully ingest data for one business day ago
        """
        mock_lock.return_value = _mock_ingestion_lock()
        AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.STOCKS,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            ticker="TEST",
            source=PriceSourceChoices.YAHOO,
        )
        price_date: date = date(
            year=2025, month=12, day=12
        )  # One business day before 2025-12-15
        mock_scraper: Mock = Mock()
        mock_scraper.return_value = ScrapingResult(price=100.0, comment=None)
        mock_source_map[PriceSourceChoices.YAHOO] = mock_scraper

        # Verify no prices exist before
        assert MarketPriceModel.objects.filter(date=price_date).count() == 0

        result: _CeleryTaskResult = scheduled_market_prices_ingestion(
            two_bdays_ago=False
        )
        assert result == _CeleryTaskResult(
            status="success",
            message="Market data ingested successfully for 2025-12-12",
            date="2025-12-12",
            asset_not_updated=[],
            asset_not_updated_holiday=[],
        )
        assert parse_query_for_testing(queryset=MarketPriceModel.objects.all()) == [
            {
                "asset_id": 1,
                "asset_short_name": "TEST",
                "date": price_date,
                "comment": None,
                "price": 100.0,
            }
        ]
        mock_schedule_analysis.assert_called_once_with(price_date=price_date)

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.schedule_market_analysis_after_ingestion")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    @patch(
        target="market_overview.services.price_ingestion.SOURCE_SCRAP_MAP",
        new=dict[PriceSourceChoices, object](),
    )
    def test_scheduled_market_data_ingestion_success_one_bday_ago_no_scrapping_function(
        self,
        mock_lock: MagicMock,
        mock_schedule_analysis: MagicMock,
    ) -> None:
        """
        GIVEN an asset whose source has no scraping function
        WHEN scheduled_market_data_ingestion is called with two_bdays_ago=False
        THEN the task stores a None price and reports the asset as not updated
        """
        mock_lock.return_value = _mock_ingestion_lock()
        AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.STOCKS,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            ticker="TEST",
            source=PriceSourceChoices.YAHOO,
        )
        price_date: date = date(
            year=2025, month=12, day=12
        )  # One business day before 2025-12-15

        # Verify no prices exist before
        assert MarketPriceModel.objects.filter(date=price_date).count() == 0

        result: _CeleryTaskResult = scheduled_market_prices_ingestion(
            two_bdays_ago=False
        )
        assert result == _CeleryTaskResult(
            status="success",
            message="Market data ingested successfully for 2025-12-12",
            date="2025-12-12",
            asset_not_updated=[
                "TEST",
            ],
            asset_not_updated_holiday=[],
        )
        assert parse_query_for_testing(queryset=MarketPriceModel.objects.all()) == [
            {
                "asset_id": 1,
                "asset_short_name": "TEST",
                "date": price_date,
                "comment": "No scraping function found.",
                "price": None,
            }
        ]
        mock_schedule_analysis.assert_called_once_with(price_date=price_date)

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.schedule_market_analysis_after_ingestion")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    @patch(
        target="market_overview.services.price_ingestion.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_scheduled_market_data_ingestion_success_two_bdays_ago(
        self,
        mock_source_map: MagicMock,
        mock_lock: MagicMock,
        mock_schedule_analysis: MagicMock,
    ) -> None:
        """
        GIVEN valid market data from scraping
        WHEN scheduled_market_data_ingestion is called with two_bdays_ago=True
        THEN the task should successfully ingest data for two business days ago
        """
        mock_lock.return_value = _mock_ingestion_lock()
        AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.STOCKS,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            ticker="TEST",
            source=PriceSourceChoices.YAHOO,
        )
        price_date: date = date(
            year=2025, month=12, day=11
        )  # Two business days before 2025-12-15
        mock_scraper: Mock = Mock()
        mock_scraper.return_value = ScrapingResult(price=100.0, comment=None)
        mock_source_map[PriceSourceChoices.YAHOO] = mock_scraper

        # Verify no prices exist before
        assert MarketPriceModel.objects.filter(date=price_date).count() == 0

        result: _CeleryTaskResult = scheduled_market_prices_ingestion(
            two_bdays_ago=True
        )
        assert result == _CeleryTaskResult(
            status="success",
            message="Market data ingested successfully for 2025-12-11",
            date="2025-12-11",
            asset_not_updated=[],
            asset_not_updated_holiday=[],
        )
        assert parse_query_for_testing(queryset=MarketPriceModel.objects.all()) == [
            {
                "asset_id": 1,
                "asset_short_name": "TEST",
                "date": price_date,
                "comment": None,
                "price": 100.0,
            }
        ]
        mock_schedule_analysis.assert_called_once_with(price_date=price_date)

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.schedule_market_analysis_after_ingestion")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    @patch(target="market_overview.tasks.get_market_data")
    def test_scheduled_market_data_ingestion_error(
        self,
        mock_get_market_data: MagicMock,
        mock_lock: MagicMock,
        mock_schedule_analysis: MagicMock,
    ) -> None:
        """
        GIVEN an error occurs during scraping
        WHEN scheduled_market_data_ingestion is called
        THEN the exception is re-raised so Celery marks the task as FAILURE
        """
        mock_lock.return_value = _mock_ingestion_lock()
        mock_get_market_data.side_effect = Exception("Network error")

        with pytest.raises(expected_exception=Exception, match="Network error"):
            scheduled_market_prices_ingestion(two_bdays_ago=False)
        mock_schedule_analysis.assert_not_called()

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.schedule_market_analysis_after_ingestion")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    def test_scheduled_market_data_ingestion_skipped_when_locked(
        self, mock_lock: MagicMock, mock_schedule_analysis: MagicMock
    ) -> None:
        """
        GIVEN another ingestion already holds the Redis lock for the date
        WHEN scheduled_market_data_ingestion is called
        THEN the task should skip without scraping
        """
        mock_lock.return_value = None
        result: _CeleryTaskResult = scheduled_market_prices_ingestion(
            two_bdays_ago=False
        )
        assert result == _CeleryTaskResult(
            status="skipped",
            message="Market data ingestion already in progress for 2025-12-12",
            date="2025-12-12",
        )
        mock_schedule_analysis.assert_not_called()

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_analysis.tasks.scheduled_analysis_pipeline.delay")
    def test_schedule_market_analysis_after_ingestion_queues_immediately(
        self, mock_delay: MagicMock
    ) -> None:
        """
        GIVEN a successful price date
        WHEN schedule_market_analysis_after_ingestion is called
        THEN analysis is queued immediately for that date
        """
        price_date: date = date(year=2025, month=12, day=12)
        schedule_market_analysis_after_ingestion(price_date=price_date)
        mock_delay.assert_called_once_with(
            reporting_date="2025-12-12",
            force=False,
        )


class TestScheduledPriceUpdateLogsCleanup(TestCase):
    """Test cases for scheduled_price_update_logs_cleanup task."""

    @freeze_time(time_to_freeze="2025-12-15")
    def test_scheduled_price_update_logs_cleanup_success_not_january(self) -> None:
        """
        GIVEN it's not January
        WHEN scheduled_price_update_logs_cleanup is called
        THEN the task should clean up logs from the previous month
        """
        logs_date: date = date(year=2025, month=11, day=1)  # Previous month
        # Create test logs before cutoff date
        asset: AssetModel = AssetModel.objects.create(
            short_name="TEST_ASSET",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.STOCKS,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        market_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=asset,
            date=date(year=2025, month=12, day=15),
            price=100.0,
        )
        log_before: PriceUpdateLogModel = PriceUpdateLogModel.objects.create(
            market_price=market_price,
            logs="Test log before cutoff",
        )
        log_before.date_added = datetime(
            year=2025, month=10, day=15, hour=12, minute=0, second=0, tzinfo=UTC
        )
        log_before.save()

        log_after: PriceUpdateLogModel = PriceUpdateLogModel.objects.create(
            market_price=market_price,
            logs="Test log after cutoff",
        )
        log_after.date_added = datetime(
            year=2025, month=12, day=1, hour=12, minute=0, second=0, tzinfo=UTC
        )
        log_after.save()

        # Verify logs exist before cleanup
        assert parse_query_for_testing(queryset=PriceUpdateLogModel.objects.all()) == [
            {
                "market_price_id": market_price.pk,
                "logs": "Test log after cutoff",
            },
            {
                "market_price_id": market_price.pk,
                "logs": "Test log before cutoff",
            },
        ]

        result: _CeleryTaskResult = scheduled_price_update_logs_cleanup()
        assert result == _CeleryTaskResult(
            status="success",
            message="Price update logs deleted successfully for 2025-11-01",
            date=logs_date.isoformat(),
        )
        assert parse_query_for_testing(queryset=PriceUpdateLogModel.objects.all()) == [
            {
                "market_price_id": market_price.pk,
                "logs": "Test log after cutoff",
            }
        ]

    @freeze_time(time_to_freeze="2025-01-15")
    def test_scheduled_price_update_logs_cleanup_success_january(self) -> None:
        """
        GIVEN it's January
        WHEN scheduled_price_update_logs_cleanup is called
        THEN the task should clean up logs from December of the previous year
        """
        logs_date: date = date(year=2024, month=12, day=1)  # December of previous year
        # Create test logs before cutoff date
        asset: AssetModel = AssetModel.objects.create(
            short_name="TEST_ASSET",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.STOCKS,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        market_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=asset,
            date=date(year=2025, month=1, day=15),
            price=100.0,
        )
        log_before: PriceUpdateLogModel = PriceUpdateLogModel.objects.create(
            market_price=market_price,
            logs="Test log before cutoff",
        )
        log_before.date_added = datetime(
            year=2024, month=11, day=15, hour=12, minute=0, second=0, tzinfo=UTC
        )
        log_before.save()

        log_after: PriceUpdateLogModel = PriceUpdateLogModel.objects.create(
            market_price=market_price,
            logs="Test log after cutoff",
        )
        log_after.date_added = datetime(
            year=2025, month=1, day=1, hour=12, minute=0, second=0, tzinfo=UTC
        )
        log_after.save()

        # Verify logs exist before cleanup
        assert parse_query_for_testing(queryset=PriceUpdateLogModel.objects.all()) == [
            {
                "market_price_id": market_price.pk,
                "logs": "Test log after cutoff",
            },
            {
                "market_price_id": market_price.pk,
                "logs": "Test log before cutoff",
            },
        ]

        result: _CeleryTaskResult = scheduled_price_update_logs_cleanup()
        assert result == _CeleryTaskResult(
            status="success",
            message="Price update logs deleted successfully for 2024-12-01",
            date=logs_date.isoformat(),
        )
        assert parse_query_for_testing(queryset=PriceUpdateLogModel.objects.all()) == [
            {
                "market_price_id": market_price.pk,
                "logs": "Test log after cutoff",
            }
        ]

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.delete_price_update_logs_before_date")
    def test_scheduled_price_update_logs_cleanup_error(
        self, mock_delete: MagicMock
    ) -> None:
        """
        GIVEN an error occurs during log cleanup
        WHEN scheduled_price_update_logs_cleanup is called
        THEN the exception is re-raised so Celery marks the task as FAILURE
        """
        mock_delete.side_effect = Exception("Database error")

        with pytest.raises(expected_exception=Exception, match="Database error"):
            scheduled_price_update_logs_cleanup()


class TestScheduledHolidaysIngestion(TestCase):
    """Test cases for scheduled_holidays_ingestion task."""

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.services.holidays.requests.get")
    def test_scheduled_holidays_ingestion_success(
        self, mock_requests_get: MagicMock
    ) -> None:
        """
        GIVEN valid holiday data from scraping
        WHEN scheduled_holidays_ingestion is called
        THEN the task should successfully ingest holidays and delete old ones
        """
        # Create holidays before cutoff date
        # before_date = 2025-12-15 - 30 days = 2025-11-15
        HolidayModel.objects.create(
            date=date(year=2025, month=11, day=1),
            name="Old Holiday",
            location="US",
        )
        HolidayModel.objects.create(
            date=date(year=2025, month=11, day=10),
            name="Another Old Holiday",
            location="FR",
        )

        # Create holidays after cutoff date (should not be deleted)
        HolidayModel.objects.create(
            date=date(year=2025, month=11, day=20),
            name="Recent Holiday",
            location="US",
        )

        # Mock holiday API responses with actual holiday data
        mock_response: MockResponse = MockResponse(
            status_code=200,
            json_data=[
                {
                    "date": "2025-12-25",
                    "localName": "Christmas Day",
                    "countryCode": "US",
                },
                {
                    "date": "2026-01-01",
                    "localName": "New Year's Day",
                    "countryCode": "US",
                },
            ],
        )
        mock_requests_get.return_value = mock_response

        result: _CeleryTaskResult = scheduled_holidays_ingestion()
        assert result == _CeleryTaskResult(
            status="success",
            message="Holidays successfully ingested.",
        )
        # Verify new holidays were ingested
        holidays: list[dict[str, object]] = parse_query_for_testing(
            queryset=HolidayModel.objects.all()
        )
        assert holidays == [
            {
                "date": date(year=2025, month=11, day=20),
                "name": "Recent Holiday",
                "location": "US",
            },
            {
                "date": date(year=2025, month=12, day=25),
                "name": "Christmas Day",
                "location": "US",
            },
            {
                "date": date(year=2026, month=1, day=1),
                "name": "New Year's Day",
                "location": "US",
            },
        ]

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.services.holidays.requests.get")
    def test_scheduled_holidays_ingestion_error(
        self, mock_requests_get: MagicMock
    ) -> None:
        """
        GIVEN an error occurs during holidays scraping
        WHEN scheduled_holidays_ingestion is called
        THEN the exception is re-raised so Celery marks the task as FAILURE
        """
        mock_requests_get.side_effect = Exception("API error")

        with pytest.raises(expected_exception=Exception, match="API error"):
            scheduled_holidays_ingestion()


class TestScheduledBondAuctionIngestion(TestCase):
    """Test cases for scheduled bond-auction calendar and results tasks."""

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.ingest_bond_auctions")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    @patch(target="market_overview.tasks.release_redis_lock")
    def test_scheduled_bond_auction_calendar_uses_calendar_lock(
        self,
        mock_release: MagicMock,
        mock_lock: MagicMock,
        mock_ingest: MagicMock,
    ) -> None:
        """
        GIVEN the calendar ingest lock is free
        WHEN scheduled_bond_auction_calendar_ingestion runs
        THEN it acquires the calendar-specific lock, not the results/manual lock
        """
        mock_lock.return_value = _mock_ingestion_lock()
        mock_ingest.return_value = BondAuctionIngestionRunResult(
            start_date="2025-12-15",
            end_date="2026-03-15",
            results=[],
        )

        result: _CeleryTaskResult = scheduled_bond_auction_calendar_ingestion()

        mock_lock.assert_called_once_with(key="lock:bond_auction_calendar_ingestion")
        assert result == _CeleryTaskResult(
            status="success",
            message="Bond auction calendars ingested successfully (0 locations).",
            date="2025-12-15",
        )
        mock_release.assert_called_once()

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.ingest_bond_auctions")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    @patch(target="market_overview.tasks.release_redis_lock")
    def test_scheduled_bond_auction_results_uses_date_scoped_lock(
        self,
        mock_release: MagicMock,
        mock_lock: MagicMock,
        mock_ingest: MagicMock,
    ) -> None:
        """
        GIVEN the results ingest lock is free
        WHEN scheduled_bond_auction_results_ingestion runs for T-1
        THEN it acquires a date-scoped results lock ending at the as-of date
        """
        mock_lock.return_value = _mock_ingestion_lock()
        mock_ingest.return_value = BondAuctionIngestionRunResult(
            start_date="2025-10-10",
            end_date="2025-12-12",
            results=[
                BondAuctionIngestionResult(
                    location="US",
                    auctions_upserted=1,
                    start_date="2025-10-10",
                    end_date="2025-12-12",
                )
            ],
        )

        result: _CeleryTaskResult = scheduled_bond_auction_results_ingestion(
            two_bdays_ago=False
        )

        mock_lock.assert_called_once_with(
            key="lock:bond_auction_results_ingestion:2025-12-12"
        )
        assert result == _CeleryTaskResult(
            status="success",
            message="Bond auction results ingested successfully (1 locations).",
            date="2025-12-12",
        )
        mock_release.assert_called_once()

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.ingest_bond_auctions")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    @patch(target="market_overview.tasks.release_redis_lock")
    def test_scheduled_bond_auction_results_two_bdays_ago(
        self,
        mock_release: MagicMock,
        mock_lock: MagicMock,
        mock_ingest: MagicMock,
    ) -> None:
        """
        GIVEN two_bdays_ago=True
        WHEN scheduled_bond_auction_results_ingestion runs
        THEN the lookback window ends on T-2 with a matching date-scoped lock
        """
        mock_lock.return_value = _mock_ingestion_lock()
        mock_ingest.return_value = BondAuctionIngestionRunResult(
            start_date="2025-10-09",
            end_date="2025-12-11",
            results=[],
        )

        result: _CeleryTaskResult = scheduled_bond_auction_results_ingestion(
            two_bdays_ago=True
        )

        mock_lock.assert_called_once_with(
            key="lock:bond_auction_results_ingestion:2025-12-11"
        )
        mock_ingest.assert_called_once_with(
            start_date=date(year=2025, month=10, day=10),
            end_date=date(year=2025, month=12, day=11),
        )
        assert result == _CeleryTaskResult(
            status="success",
            message="Bond auction results ingested successfully (0 locations).",
            date="2025-12-11",
        )
        mock_release.assert_called_once()

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    def test_scheduled_bond_auction_calendar_skipped_when_locked(
        self, mock_lock: MagicMock
    ) -> None:
        """
        GIVEN the calendar ingest lock is held
        WHEN scheduled_bond_auction_calendar_ingestion runs
        THEN it skips without touching the results lock message
        """
        mock_lock.return_value = None

        result: _CeleryTaskResult = scheduled_bond_auction_calendar_ingestion()

        assert result == _CeleryTaskResult(
            status="skipped",
            message="Bond auction calendar ingestion already in progress.",
            date="2025-12-15",
        )


class TestScheduledEarningsWatchlistIngestion(TestCase):
    """Test cases for scheduled_earnings_watchlist_ingestion."""

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.ingest_earnings_watchlist")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    @patch(target="market_overview.tasks.release_redis_lock")
    def test_scheduled_earnings_watchlist_ingestion_one_bday_ago(
        self,
        mock_release: MagicMock,
        mock_lock: MagicMock,
        mock_ingest: MagicMock,
    ) -> None:
        """
        GIVEN the earnings ingest lock is free
        WHEN scheduled_earnings_watchlist_ingestion runs for T-1
        THEN it acquires a date-scoped lock and ingests for the as-of date
        """
        mock_lock.return_value = _mock_ingestion_lock()
        mock_ingest.return_value = EarningsWatchlistRunResult(
            as_of="2025-12-12",
            earnings_results=[],
            weight_results=[],
            tickers_failed=[],
        )

        result: _CeleryTaskResult = scheduled_earnings_watchlist_ingestion(
            two_bdays_ago=False
        )

        mock_lock.assert_called_once_with(
            key="lock:earnings_watchlist_ingestion:2025-12-12"
        )
        mock_ingest.assert_called_once_with(as_of=date(year=2025, month=12, day=12))
        assert result == _CeleryTaskResult(
            status="success",
            message="Earnings watchlist ingested and weights refreshed successfully.",
            date="2025-12-12",
            asset_not_updated=[],
        )
        mock_release.assert_called_once()

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.ingest_earnings_watchlist")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    @patch(target="market_overview.tasks.release_redis_lock")
    def test_scheduled_earnings_watchlist_ingestion_two_bdays_ago(
        self,
        mock_release: MagicMock,
        mock_lock: MagicMock,
        mock_ingest: MagicMock,
    ) -> None:
        """
        GIVEN two_bdays_ago=True
        WHEN scheduled_earnings_watchlist_ingestion runs
        THEN it locks and ingests for T-2
        """
        mock_lock.return_value = _mock_ingestion_lock()
        mock_ingest.return_value = EarningsWatchlistRunResult(
            as_of="2025-12-11",
            earnings_results=[],
            weight_results=[],
            tickers_failed=["AAPL"],
        )

        result: _CeleryTaskResult = scheduled_earnings_watchlist_ingestion(
            two_bdays_ago=True
        )

        mock_lock.assert_called_once_with(
            key="lock:earnings_watchlist_ingestion:2025-12-11"
        )
        mock_ingest.assert_called_once_with(as_of=date(year=2025, month=12, day=11))
        assert result == _CeleryTaskResult(
            status="success",
            message="Earnings watchlist ingested and weights refreshed successfully.",
            date="2025-12-11",
            asset_not_updated=["AAPL"],
        )
        mock_release.assert_called_once()

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="market_overview.tasks.try_acquire_redis_lock")
    def test_scheduled_earnings_watchlist_ingestion_skipped_when_locked(
        self, mock_lock: MagicMock
    ) -> None:
        """
        GIVEN the earnings ingest lock for T-1 is held
        WHEN scheduled_earnings_watchlist_ingestion runs for T-1
        THEN it skips without ingesting
        """
        mock_lock.return_value = None

        result: _CeleryTaskResult = scheduled_earnings_watchlist_ingestion(
            two_bdays_ago=False
        )

        assert result == _CeleryTaskResult(
            status="skipped",
            message=(
                "Earnings watchlist ingestion already in progress for 2025-12-12."
            ),
            date="2025-12-12",
        )
