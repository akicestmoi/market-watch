"""Tests for central_banks_overview Celery tasks."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

import pytest
from django.test import TestCase
from freezegun import freeze_time

from central_banks_overview.models import (
    CentralBankChoices,
    CentralBankMeetingModel,
    StirFuturesModel,
    StirFuturesNameChoices,
    StirFuturesPriceUpdateLogModel,
    StirFuturesSourceChoices,
)
from central_banks_overview.services.scrapers.boj_meetings import (
    extract_boj_meeting_dates,
)
from central_banks_overview.services.scrapers.common import (
    StirFutures,
)
from central_banks_overview.services.scrapers.ecb_meetings import (
    extract_ecb_meeting_dates,
)
from central_banks_overview.services.scrapers.fedfunds_futures import (
    _get_fedfunds_futures_price,
)
from central_banks_overview.services.scrapers.fomc_meetings import (
    extract_fomc_meeting_dates,
)
from central_banks_overview.services.scrapers.tfx_mutan_futures import (
    _get_mutan_futures_accrual_dates,
    _get_mutan_futures_prices_from_tfx,
)
from central_banks_overview.tasks import (
    _CeleryTaskResult,
    scheduled_stir_futures_price_update_logs_cleanup,
    scheduled_stir_prices_ingestion,
    scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings,
)
from core.testing import MockResponse, parse_query_for_testing, read_file_content
from market_overview.services.scrapers.common import ScrapingResult


class TestScheduledStirPricesIngestion(TestCase):
    """Test cases for scheduled_stir_prices_ingestion task."""

    MOCK_MUTAN_CSV_SUCCESS: bytes = read_file_content(
        file_path="central_banks_overview/tests/mock_web_data/mutan_stir_futures/success.csv"
    )
    MOCK_MUTAN_REFERENCE_DATES_SUCCESS: bytes = read_file_content(
        file_path="central_banks_overview/tests/mock_web_data/mutan_stir_futures/reference_date_success.html"
    )

    def setUp(self) -> None:
        """Set up test fixtures and clear scraper TTL caches."""
        self.price_date: date = date(year=2025, month=12, day=12)
        _get_fedfunds_futures_price.cache_clear()
        _get_mutan_futures_accrual_dates.cache_clear()
        _get_mutan_futures_prices_from_tfx.cache_clear()

    def tearDown(self) -> None:
        """Clear caches to prevent test interference."""
        _get_fedfunds_futures_price.cache_clear()
        _get_mutan_futures_accrual_dates.cache_clear()
        _get_mutan_futures_prices_from_tfx.cache_clear()

    @freeze_time(time_to_freeze="2025-12-06")
    @patch(
        "central_banks_overview.services.scrapers.fedfunds_futures.get_yahoo_finance_closing_prices"
    )
    @patch(
        "central_banks_overview.services.scrapers.fedfunds_futures.get_central_bank_next_meeting_date"
    )
    @patch("central_banks_overview.services.scrapers.tfx_mutan_futures.requests.get")
    def test_scheduled_stir_prices_ingestion_success_one_bday_ago(
        self,
        mock_requests_get: MagicMock,
        mock_next_meeting: MagicMock,
        mock_yahoo_finance: MagicMock,
    ) -> None:
        """
        GIVEN valid STIR futures prices data from scraping
        WHEN scheduled_stir_prices_ingestion is called with as_of_lag=1
        THEN the task should successfully ingest prices for one business day ago
        """
        price_date: date = date(year=2025, month=12, day=5)  # One business day before
        mock_next_meeting.return_value = datetime(
            year=2026, month=1, day=15, hour=13, minute=0, tzinfo=UTC
        )

        def yahoo_finance_side_effect(target_date: date, ticker: str) -> ScrapingResult:
            """Return a price for ZQH26.CBT and no price for other tickers."""
            # ZQH26.CBT corresponds to March 2026 (H = Mar, 26 = 2026)
            if ticker == "ZQH26.CBT":
                return ScrapingResult(price=96.5, comment=None)
            return ScrapingResult(price=None, comment="No price")

        mock_yahoo_finance.side_effect = yahoo_finance_side_effect

        # Mock TFX requests (for BOJ futures) - use mock CSV and HTML data
        def requests_get_side_effect(url: str, **kwargs: object) -> MockResponse:
            """Return mock TFX calendar HTML or mutan futures CSV by URL."""
            if "tradingcalendar.html" in url:
                # Return mock HTML for accrual dates
                return MockResponse(
                    status_code=200, content=self.MOCK_MUTAN_REFERENCE_DATES_SUCCESS
                )
            else:
                # Return mock CSV for prices
                return MockResponse(
                    status_code=200, content=self.MOCK_MUTAN_CSV_SUCCESS
                )

        mock_requests_get.side_effect = requests_get_side_effect

        # Verify no STIR futures prices exist before
        assert StirFuturesModel.objects.filter(date=price_date).count() == 0

        result: _CeleryTaskResult = scheduled_stir_prices_ingestion(as_of_lag=1)
        assert result == _CeleryTaskResult(
            status="partial",
            message="STIR Futures prices successfully ingested for 2025-12-05",
            date=price_date.isoformat(),
            stir_futures_updated=[
                "FF1M.26.03",
                "MUTAN3M.25.09",
                "MUTAN3M.25.12",
                "MUTAN3M.26.03",
                "MUTAN3M.26.06",
                "MUTAN3M.26.09",
                "MUTAN3M.26.12",
                "MUTAN3M.27.03",
                "MUTAN3M.27.06",
                "MUTAN3M.27.09",
                "MUTAN3M.27.12",
                "MUTAN3M.28.03",
                "MUTAN3M.28.06",
                "MUTAN3M.28.09",
                "MUTAN3M.28.12",
                "MUTAN3M.29.03",
                "MUTAN3M.29.06",
                "MUTAN3M.29.09",
                "MUTAN3M.29.12",
                "MUTAN3M.30.03",
                "MUTAN3M.30.06",
            ],
            scraped_count=35,
            ingested_count=21,
        )
        stir_futures: list[dict[str, object]] = parse_query_for_testing(
            queryset=StirFuturesModel.objects.all().order_by(
                "maturity", "date", "central_bank", "short_name"
            )
        )
        assert stir_futures[:5] == [
            StirFutures(
                central_bank=CentralBankChoices.BOJ,
                comment="",
                date=date(year=2025, month=12, day=5),
                first_accrual_date=date(year=2025, month=9, day=17),
                full_name="3 Month Mutan STIR Futures",
                last_accrual_date=date(year=2025, month=12, day=16),
                maturity="25.09",
                price=99.521,
                short_name=StirFuturesNameChoices.MUTAN3M,
                source=StirFuturesSourceChoices.TFX,
            ),
            StirFutures(
                central_bank=CentralBankChoices.BOJ,
                comment="",
                date=date(year=2025, month=12, day=5),
                first_accrual_date=date(year=2025, month=12, day=17),
                full_name="3 Month Mutan STIR Futures",
                last_accrual_date=date(year=2026, month=3, day=17),
                maturity="25.12",
                price=99.311,
                short_name=StirFuturesNameChoices.MUTAN3M,
                source=StirFuturesSourceChoices.TFX,
            ),
            StirFutures(
                central_bank=CentralBankChoices.FRB,
                comment="Yahoo Finance: No prices found.",
                date=date(year=2025, month=12, day=5),
                first_accrual_date=date(year=2025, month=12, day=1),
                full_name="1 Month Fed Funds STIR Futures",
                last_accrual_date=date(year=2025, month=12, day=31),
                maturity="25.12",
                price=None,
                short_name=StirFuturesNameChoices.FF1M,
                source=StirFuturesSourceChoices.YAHOO,
            ),
            StirFutures(
                central_bank=CentralBankChoices.FRB,
                comment="Yahoo Finance: No prices found.",
                date=date(year=2025, month=12, day=5),
                first_accrual_date=date(year=2026, month=1, day=1),
                full_name="1 Month Fed Funds STIR Futures",
                last_accrual_date=date(year=2026, month=1, day=31),
                maturity="26.01",
                price=None,
                short_name=StirFuturesNameChoices.FF1M,
                source=StirFuturesSourceChoices.YAHOO,
            ),
            StirFutures(
                central_bank=CentralBankChoices.FRB,
                comment="Yahoo Finance: No prices found.",
                date=date(year=2025, month=12, day=5),
                first_accrual_date=date(year=2026, month=2, day=1),
                full_name="1 Month Fed Funds STIR Futures",
                last_accrual_date=date(year=2026, month=2, day=28),
                maturity="26.02",
                price=None,
                short_name=StirFuturesNameChoices.FF1M,
                source=StirFuturesSourceChoices.YAHOO,
            ),
        ]

    @freeze_time(time_to_freeze="2025-12-06")
    @patch(
        "central_banks_overview.services.scrapers.fedfunds_futures.get_yahoo_finance_closing_prices"
    )
    @patch(
        "central_banks_overview.services.scrapers.fedfunds_futures.get_central_bank_next_meeting_date"
    )
    @patch("central_banks_overview.services.scrapers.tfx_mutan_futures.requests.get")
    def test_scheduled_stir_prices_ingestion_success_as_of_lag(
        self,
        mock_requests_get: MagicMock,
        mock_next_meeting: MagicMock,
        mock_yahoo_finance: MagicMock,
    ) -> None:
        """
        GIVEN valid STIR futures prices data from scraping
        WHEN scheduled_stir_prices_ingestion is called with as_of_lag=2
        THEN the task should successfully ingest prices for two business days ago
        """
        price_date: date = date(
            year=2025, month=12, day=4
        )  # Two business days before 2025-12-06
        mock_next_meeting.return_value = datetime(
            year=2026, month=1, day=15, hour=13, minute=0, tzinfo=UTC
        )

        def yahoo_finance_side_effect(target_date: date, ticker: str) -> ScrapingResult:
            """Return a price for ZQH26.CBT and no price for other tickers."""
            if ticker == "ZQH26.CBT":
                return ScrapingResult(price=96.5, comment=None)
            return ScrapingResult(price=None, comment="No price")

        mock_yahoo_finance.side_effect = yahoo_finance_side_effect

        # Mock TFX requests (for BOJ futures) - use mock CSV data
        def requests_get_side_effect(url: str, **kwargs: object) -> MockResponse:
            """Return mock TFX calendar HTML or mutan futures CSV by URL."""
            if "tradingcalendar.html" in url:
                return MockResponse(
                    status_code=200, content=self.MOCK_MUTAN_REFERENCE_DATES_SUCCESS
                )
            else:
                return MockResponse(
                    status_code=200, content=self.MOCK_MUTAN_CSV_SUCCESS
                )

        mock_requests_get.side_effect = requests_get_side_effect

        # Verify no STIR futures prices exist before
        StirFuturesModel.objects.filter(date=price_date).count()

        result: _CeleryTaskResult = scheduled_stir_prices_ingestion(as_of_lag=2)
        assert result == _CeleryTaskResult(
            status="partial",
            message="STIR Futures prices successfully ingested for 2025-12-04",
            date=price_date.isoformat(),
            stir_futures_updated=[
                "FF1M.26.03",
                "MUTAN3M.25.09",
                "MUTAN3M.25.12",
                "MUTAN3M.26.03",
                "MUTAN3M.26.06",
                "MUTAN3M.26.09",
                "MUTAN3M.26.12",
                "MUTAN3M.27.03",
                "MUTAN3M.27.06",
                "MUTAN3M.27.09",
                "MUTAN3M.27.12",
                "MUTAN3M.28.03",
                "MUTAN3M.28.06",
                "MUTAN3M.28.09",
                "MUTAN3M.28.12",
                "MUTAN3M.29.03",
                "MUTAN3M.29.06",
                "MUTAN3M.29.09",
                "MUTAN3M.29.12",
                "MUTAN3M.30.03",
                "MUTAN3M.30.06",
            ],
            scraped_count=35,
            ingested_count=21,
        )
        stir_futures: list[dict[str, object]] = parse_query_for_testing(
            queryset=StirFuturesModel.objects.all().order_by(
                "maturity", "date", "central_bank", "short_name"
            )
        )
        assert stir_futures[:5] == [
            StirFutures(
                central_bank=CentralBankChoices.BOJ,
                comment="",
                date=date(year=2025, month=12, day=4),
                first_accrual_date=date(year=2025, month=9, day=17),
                full_name="3 Month Mutan STIR Futures",
                last_accrual_date=date(year=2025, month=12, day=16),
                maturity="25.09",
                price=99.52,
                short_name=StirFuturesNameChoices.MUTAN3M,
                source=StirFuturesSourceChoices.TFX,
            ),
            StirFutures(
                central_bank=CentralBankChoices.BOJ,
                comment="",
                date=date(year=2025, month=12, day=4),
                first_accrual_date=date(year=2025, month=12, day=17),
                full_name="3 Month Mutan STIR Futures",
                last_accrual_date=date(year=2026, month=3, day=17),
                maturity="25.12",
                price=99.31,
                short_name=StirFuturesNameChoices.MUTAN3M,
                source=StirFuturesSourceChoices.TFX,
            ),
            StirFutures(
                central_bank=CentralBankChoices.FRB,
                comment="Yahoo Finance: No prices found.",
                date=date(year=2025, month=12, day=4),
                first_accrual_date=date(year=2025, month=12, day=1),
                full_name="1 Month Fed Funds STIR Futures",
                last_accrual_date=date(year=2025, month=12, day=31),
                maturity="25.12",
                price=None,
                short_name=StirFuturesNameChoices.FF1M,
                source=StirFuturesSourceChoices.YAHOO,
            ),
            StirFutures(
                central_bank=CentralBankChoices.FRB,
                comment="Yahoo Finance: No prices found.",
                date=date(year=2025, month=12, day=4),
                first_accrual_date=date(year=2026, month=1, day=1),
                full_name="1 Month Fed Funds STIR Futures",
                last_accrual_date=date(year=2026, month=1, day=31),
                maturity="26.01",
                price=None,
                short_name=StirFuturesNameChoices.FF1M,
                source=StirFuturesSourceChoices.YAHOO,
            ),
            StirFutures(
                central_bank=CentralBankChoices.FRB,
                comment="Yahoo Finance: No prices found.",
                date=date(year=2025, month=12, day=4),
                first_accrual_date=date(year=2026, month=2, day=1),
                full_name="1 Month Fed Funds STIR Futures",
                last_accrual_date=date(year=2026, month=2, day=28),
                maturity="26.02",
                price=None,
                short_name=StirFuturesNameChoices.FF1M,
                source=StirFuturesSourceChoices.YAHOO,
            ),
        ]

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(
        "central_banks_overview.services.scrapers.fedfunds_futures.get_yahoo_finance_closing_prices"
    )
    def test_scheduled_stir_prices_ingestion_error(
        self, mock_yahoo_finance: MagicMock
    ) -> None:
        """
        GIVEN an error occurs during scraping
        WHEN scheduled_stir_prices_ingestion is called
        THEN the exception is re-raised so Celery marks the task as FAILURE
        """
        mock_yahoo_finance.side_effect = Exception("Network error")

        with pytest.raises(Exception, match="Network error"):
            scheduled_stir_prices_ingestion(as_of_lag=1)


class TestScheduledStirFuturesPriceUpdateLogsCleanup(TestCase):
    """Test cases for scheduled_stir_futures_price_update_logs_cleanup task."""

    @freeze_time(time_to_freeze="2025-12-15")
    def test_scheduled_stir_futures_price_update_logs_cleanup_success_not_january(
        self,
    ) -> None:
        """
        GIVEN it's not January
        WHEN scheduled_stir_futures_price_update_logs_cleanup is called
        THEN the task should clean up logs from the previous month
        """
        logs_date: date = date(year=2025, month=11, day=1)  # Previous month
        # Create test logs before cutoff date
        stir_future: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            maturity="2026-03",
            date=date(year=2025, month=12, day=15),
            price=96.5,
            source=StirFuturesSourceChoices.YAHOO,
        )
        log_before: StirFuturesPriceUpdateLogModel = (
            StirFuturesPriceUpdateLogModel.objects.create(
                stir_futures=stir_future,
                logs="Test log before cutoff",
            )
        )
        log_before.date_added = datetime(
            year=2025,
            month=10,
            day=15,
            hour=12,
            minute=0,
            second=0,
            tzinfo=UTC,
        )
        log_before.save()

        log_after: StirFuturesPriceUpdateLogModel = (
            StirFuturesPriceUpdateLogModel.objects.create(
                stir_futures=stir_future,
                logs="Test log after cutoff",
            )
        )
        log_after.date_added = datetime(
            year=2025, month=12, day=1, hour=12, minute=0, second=0, tzinfo=UTC
        )
        log_after.save()

        # Verify logs exist before cleanup
        assert parse_query_for_testing(
            queryset=StirFuturesPriceUpdateLogModel.objects.all()
        ) == [
            {
                "stir_futures_id": stir_future.pk,
                "logs": "Test log after cutoff",
            },
            {
                "stir_futures_id": stir_future.pk,
                "logs": "Test log before cutoff",
            },
        ]

        result: _CeleryTaskResult = scheduled_stir_futures_price_update_logs_cleanup()
        assert result == _CeleryTaskResult(
            status="success",
            message="Stir futures price update logs deleted successfully for 2025-11-01",
            date=logs_date.isoformat(),
        )
        assert parse_query_for_testing(
            queryset=StirFuturesPriceUpdateLogModel.objects.all()
        ) == [
            {
                "stir_futures_id": stir_future.pk,
                "logs": "Test log after cutoff",
            }
        ]

    @freeze_time(time_to_freeze="2025-01-15")
    def test_scheduled_stir_futures_price_update_logs_cleanup_success_january(
        self,
    ) -> None:
        """
        GIVEN it's January
        WHEN scheduled_stir_futures_price_update_logs_cleanup is called
        THEN the task should clean up logs from December of the previous year
        """
        logs_date: date = date(year=2024, month=12, day=1)  # Previous year December
        # Create test logs before cutoff date
        stir_future: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            maturity="2026-03",
            date=date(year=2025, month=1, day=15),
            price=96.5,
            source=StirFuturesSourceChoices.YAHOO,
        )
        log_before: StirFuturesPriceUpdateLogModel = (
            StirFuturesPriceUpdateLogModel.objects.create(
                stir_futures=stir_future,
                logs="Test log before cutoff",
            )
        )
        log_before.date_added = datetime(
            year=2024,
            month=11,
            day=15,
            hour=12,
            minute=0,
            second=0,
            tzinfo=UTC,
        )
        log_before.save()

        log_after: StirFuturesPriceUpdateLogModel = (
            StirFuturesPriceUpdateLogModel.objects.create(
                stir_futures=stir_future,
                logs="Test log after cutoff",
            )
        )
        log_after.date_added = datetime(
            year=2025, month=1, day=1, hour=12, minute=0, second=0, tzinfo=UTC
        )
        log_after.save()

        # Verify logs exist before cleanup
        assert parse_query_for_testing(
            queryset=StirFuturesPriceUpdateLogModel.objects.all()
        ) == [
            {
                "stir_futures_id": stir_future.pk,
                "logs": "Test log after cutoff",
            },
            {
                "stir_futures_id": stir_future.pk,
                "logs": "Test log before cutoff",
            },
        ]

        result: _CeleryTaskResult = scheduled_stir_futures_price_update_logs_cleanup()
        assert result == _CeleryTaskResult(
            status="success",
            message="Stir futures price update logs deleted successfully for 2024-12-01",
            date=logs_date.isoformat(),
        )
        assert parse_query_for_testing(
            queryset=StirFuturesPriceUpdateLogModel.objects.all()
        ) == [
            {
                "stir_futures_id": stir_future.pk,
                "logs": "Test log after cutoff",
            }
        ]

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(
        "central_banks_overview.tasks.delete_stir_futures_price_update_logs_before_date"
    )
    def test_scheduled_stir_futures_price_update_logs_cleanup_error(
        self, mock_delete: MagicMock
    ) -> None:
        """
        GIVEN an error occurs during log cleanup
        WHEN scheduled_stir_futures_price_update_logs_cleanup is called
        THEN the exception is re-raised so Celery marks the task as FAILURE
        """
        mock_delete.side_effect = Exception("Database error")

        with pytest.raises(Exception, match="Database error"):
            scheduled_stir_futures_price_update_logs_cleanup()


class TestScheduledUpdateCbInfoAndStirFuturesPricesCleanupAfterMeetings(TestCase):
    """Test cases for scheduled update cb info and cleanup after meetings task."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.past_meeting_date: datetime = datetime(
            year=2025, month=12, day=10, hour=13, minute=0, tzinfo=UTC
        )
        self.future_meeting_date: datetime = datetime(
            year=2026, month=1, day=15, hour=13, minute=0, tzinfo=UTC
        )
        # With freeze_time("2025-12-15"), price_date = 2025-12-15 - 7 days = 2025-12-08
        self.expected_price_date: date = date(year=2025, month=12, day=8)
        # Key-rate ingestion uses the past meeting's display calendar date.
        self.expected_date_to_ingest: date = date(year=2025, month=12, day=10)

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        extract_fomc_meeting_dates.cache_clear()
        extract_ecb_meeting_dates.cache_clear()
        extract_boj_meeting_dates.cache_clear()

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(
        "central_banks_overview.services.central_banks_meetings.ingest_central_bank_data"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_fomc_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_ecb_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_boj_meeting_dates"
    )
    def test_scheduled_update_cb_info_cleanup_success(
        self,
        mock_extract_boj: MagicMock,
        mock_extract_ecb: MagicMock,
        mock_extract_fomc: MagicMock,
        mock_ingest_data: MagicMock,
    ) -> None:
        """
        GIVEN multiple central banks with past-only meeting dates
        WHEN the scheduled function is called
        THEN key rates are ingested for each bank and old STIR prices are deleted
        """
        # Create meeting records: All central banks have past meetings
        CentralBankMeetingModel.objects.bulk_create(
            objs=[
                CentralBankMeetingModel(
                    central_bank=CentralBankChoices.FRB,
                    date=self.past_meeting_date,
                ),
                CentralBankMeetingModel(
                    central_bank=CentralBankChoices.ECB,
                    date=self.past_meeting_date,
                ),
                CentralBankMeetingModel(
                    central_bank=CentralBankChoices.BOJ,
                    date=self.past_meeting_date,
                ),
            ]
        )

        # Create prices for each central bank
        StirFuturesModel.objects.bulk_create(
            objs=[
                StirFuturesModel(
                    central_bank=CentralBankChoices.FRB,
                    short_name=StirFuturesNameChoices.FF1M,
                    maturity="26.03",
                    date=date(year=2025, month=12, day=5),  # Before cutoff
                    price=96.5,
                    source=StirFuturesSourceChoices.YAHOO,
                ),
                StirFuturesModel(
                    central_bank=CentralBankChoices.ECB,
                    short_name=StirFuturesNameChoices.ESTR3M,
                    maturity="26.03",
                    date=date(year=2025, month=12, day=5),  # Before cutoff
                    price=96.5,
                    source=StirFuturesSourceChoices.PDF,
                ),
                StirFuturesModel(
                    central_bank=CentralBankChoices.BOJ,
                    short_name=StirFuturesNameChoices.MUTAN3M,
                    maturity="26.03",
                    date=date(year=2025, month=12, day=5),  # Before cutoff
                    price=96.5,
                    source=StirFuturesSourceChoices.TFX,
                ),
                StirFuturesModel(
                    central_bank=CentralBankChoices.FRB,
                    short_name=StirFuturesNameChoices.FF1M,
                    maturity="26.04",
                    date=date(
                        year=2025, month=12, day=10
                    ),  # After cutoff - should be kept
                    price=96.6,
                    source=StirFuturesSourceChoices.YAHOO,
                ),
            ]
        )

        mock_ingest_data.return_value = []
        mock_extract_fomc.return_value = []
        mock_extract_ecb.return_value = []
        mock_extract_boj.return_value = []

        assert StirFuturesModel.objects.count() == 4
        assert CentralBankMeetingModel.objects.count() == 3

        result: _CeleryTaskResult = (
            scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings()
        )
        assert result == {
            "status": "success",
            "message": (
                "Past-meeting cleanup completed for "
                "['FRB - 2025-12-08', 'BOJ - 2025-12-08', 'ECB - 2025-12-08']"
            ),
        }
        assert parse_query_for_testing(StirFuturesModel.objects.all()) == [
            StirFutures(
                central_bank=CentralBankChoices.FRB,
                comment="",
                date=date(year=2025, month=12, day=10),
                first_accrual_date=None,
                full_name="",
                last_accrual_date=None,
                maturity="26.04",
                price=96.6,
                short_name=StirFuturesNameChoices.FF1M,
                source=StirFuturesSourceChoices.YAHOO,
            ),
        ]
        assert mock_ingest_data.call_count == 3
        mock_ingest_data.assert_any_call(
            central_bank=CentralBankChoices.FRB,
            date_to_ingest=self.expected_date_to_ingest,
        )
        mock_ingest_data.assert_any_call(
            central_bank=CentralBankChoices.ECB,
            date_to_ingest=self.expected_date_to_ingest,
        )
        mock_ingest_data.assert_any_call(
            central_bank=CentralBankChoices.BOJ,
            date_to_ingest=self.expected_date_to_ingest,
        )
        assert parse_query_for_testing(
            CentralBankMeetingModel.objects.all().order_by("central_bank", "date")
        ) == [
            {
                "central_bank": CentralBankChoices.BOJ.value,
                "status": "RATES_INGESTED",
                "date": "2025-12-10 13:00:00+0000",
            },
            {
                "central_bank": CentralBankChoices.ECB.value,
                "status": "RATES_INGESTED",
                "date": "2025-12-10 13:00:00+0000",
            },
            {
                "central_bank": CentralBankChoices.FRB.value,
                "status": "RATES_INGESTED",
                "date": "2025-12-10 13:00:00+0000",
            },
        ]

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(
        "central_banks_overview.services.central_banks_meetings.ingest_central_bank_data"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_fomc_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_ecb_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_boj_meeting_dates"
    )
    @patch("central_banks_overview.services.central_banks_data.get_webstat_rates")
    @patch("central_banks_overview.services.central_banks_data.scrap_from_global_rates")
    def test_scheduled_update_cb_info_cleanup_success_mixed_scenario(
        self,
        mock_scrap_global_rates: MagicMock,
        mock_get_webstat_rates: MagicMock,
        mock_extract_boj_meeting_dates: MagicMock,
        mock_extract_ecb_meeting_dates: MagicMock,
        mock_extract_fomc_meeting_dates: MagicMock,
        mock_ingest_data: MagicMock,
    ) -> None:
        """
        GIVEN one past FRB meeting and one future ECB meeting
        WHEN the scheduled function is called
        THEN only FRB is cleaned up and stamped; ECB is skipped
        """
        # Create meeting records
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            date=self.past_meeting_date,
        )
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            date=self.future_meeting_date,
        )

        # Create prices for FRB (should be deleted)
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            maturity="26.03",
            date=date(year=2025, month=12, day=5),  # Before cutoff
            price=96.5,
            source=StirFuturesSourceChoices.YAHOO,
        )
        # Create prices for ECB (should NOT be deleted - no past meeting)
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            short_name=StirFuturesNameChoices.ESTR3M,
            maturity="26.03",
            date=date(year=2025, month=12, day=5),  # Before cutoff
            price=96.5,
            source=StirFuturesSourceChoices.PDF,
        )

        mock_get_webstat_rates.return_value = ScrapingResult(
            price=None, comment="No data"
        )
        mock_scrap_global_rates.return_value = ScrapingResult(
            price=None, comment="No data"
        )
        mock_ingest_data.return_value = []
        # Note: ECB extraction adds default time (13:15 UTC), so we need to match that
        ecb_future_meeting: datetime = datetime(
            year=2026, month=1, day=15, hour=13, minute=15, tzinfo=UTC
        )
        mock_extract_fomc_meeting_dates.return_value = [self.past_meeting_date]
        mock_extract_ecb_meeting_dates.return_value = [ecb_future_meeting]
        mock_extract_boj_meeting_dates.return_value = []

        assert parse_query_for_testing(StirFuturesModel.objects.all()) == [
            StirFutures(
                central_bank=CentralBankChoices.FRB,
                comment="",
                date=date(year=2025, month=12, day=5),
                first_accrual_date=None,
                full_name="",
                last_accrual_date=None,
                maturity="26.03",
                price=96.5,
                short_name=StirFuturesNameChoices.FF1M,
                source=StirFuturesSourceChoices.YAHOO,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="",
                date=date(year=2025, month=12, day=5),
                first_accrual_date=None,
                full_name="",
                last_accrual_date=None,
                maturity="26.03",
                price=96.5,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
        ]
        assert parse_query_for_testing(CentralBankMeetingModel.objects.all()) == [
            {
                "central_bank": CentralBankChoices.FRB.value,
                "status": "UPCOMING",
                "date": "2025-12-10 13:00:00+0000",
            },
            {
                "central_bank": CentralBankChoices.ECB.value,
                "status": "UPCOMING",
                "date": "2026-01-15 13:00:00+0000",
            },
        ]

        result: _CeleryTaskResult = (
            scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings()
        )
        assert result == {
            "status": "success",
            "message": "Past-meeting cleanup completed for ['FRB - 2025-12-08']",
        }
        assert parse_query_for_testing(StirFuturesModel.objects.all()) == [
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="",
                date=date(year=2025, month=12, day=5),
                first_accrual_date=None,
                full_name="",
                last_accrual_date=None,
                maturity="26.03",
                price=96.5,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
        ]
        mock_ingest_data.assert_called_once_with(
            central_bank=CentralBankChoices.FRB,
            date_to_ingest=self.expected_date_to_ingest,
        )
        assert parse_query_for_testing(
            CentralBankMeetingModel.objects.all().order_by("central_bank", "date")
        ) == [
            {
                "central_bank": CentralBankChoices.ECB.value,
                "status": "UPCOMING",
                "date": "2026-01-15 13:00:00+0000",
            },
            {
                "central_bank": CentralBankChoices.FRB.value,
                "status": "RATES_INGESTED",
                "date": "2025-12-10 13:00:00+0000",
            },
        ]

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_fomc_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_ecb_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_boj_meeting_dates"
    )
    @patch("central_banks_overview.services.central_banks_data.get_webstat_rates")
    @patch("central_banks_overview.services.central_banks_data.scrap_from_global_rates")
    def test_scheduled_update_cb_info_cleanup_no_past_meetings_all_future(
        self,
        mock_scrap_global_rates: MagicMock,
        mock_get_webstat_rates: MagicMock,
        mock_extract_boj_meeting_dates: MagicMock,
        mock_extract_ecb_meeting_dates: MagicMock,
        mock_extract_fomc_meeting_dates: MagicMock,
    ) -> None:
        """
        GIVEN all central banks have future meeting dates
        WHEN the scheduled function is called
        THEN the task should skip cleanup and return success
        """
        # Create meeting records: All have future meetings
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            date=self.future_meeting_date,
        )
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            date=self.future_meeting_date,
        )
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.BOJ,
            date=self.future_meeting_date,
        )

        # Create prices (should NOT be deleted - no past meetings)
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            maturity="26.03",
            date=date(year=2025, month=12, day=5),  # Before cutoff
            price=96.5,
            source=StirFuturesSourceChoices.YAHOO,
        )

        # Mock scraping functions
        mock_get_webstat_rates.return_value = ScrapingResult(
            price=None, comment="No data"
        )
        mock_scrap_global_rates.return_value = ScrapingResult(
            price=None, comment="No data"
        )
        # Mock extraction functions - all return future meetings
        mock_extract_fomc_meeting_dates.return_value = [self.future_meeting_date]
        mock_extract_ecb_meeting_dates.return_value = [self.future_meeting_date]
        mock_extract_boj_meeting_dates.return_value = [self.future_meeting_date]

        # Verify initial state - prices and meetings exist
        initial_prices: list[dict[str, object]] = [
            {
                "central_bank": CentralBankChoices.FRB.value,
                "comment": "",
                "date": date(year=2025, month=12, day=5),
                "first_accrual_date": None,
                "full_name": "",
                "last_accrual_date": None,
                "maturity": "26.03",
                "price": 96.5,
                "short_name": StirFuturesNameChoices.FF1M.value,
                "source": StirFuturesSourceChoices.YAHOO.value,
            },
        ]
        initial_meetings: list[dict[str, object]] = [
            {
                "central_bank": CentralBankChoices.FRB.value,
                "status": "UPCOMING",
                "date": "2026-01-15 13:00:00+0000",
            },
            {
                "central_bank": CentralBankChoices.ECB.value,
                "status": "UPCOMING",
                "date": "2026-01-15 13:00:00+0000",
            },
            {
                "central_bank": CentralBankChoices.BOJ.value,
                "status": "UPCOMING",
                "date": "2026-01-15 13:00:00+0000",
            },
        ]
        assert parse_query_for_testing(StirFuturesModel.objects.all()) == initial_prices
        assert (
            parse_query_for_testing(CentralBankMeetingModel.objects.all())
            == initial_meetings
        )

        result: _CeleryTaskResult = (
            scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings()
        )
        assert result == {
            "status": "success",
            "message": "No central banks with past meetings to process",
        }
        assert parse_query_for_testing(StirFuturesModel.objects.all()) == initial_prices
        assert (
            parse_query_for_testing(CentralBankMeetingModel.objects.all())
            == initial_meetings
        )

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_fomc_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_ecb_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_boj_meeting_dates"
    )
    @patch("central_banks_overview.services.central_banks_data.get_webstat_rates")
    @patch("central_banks_overview.services.central_banks_data.scrap_from_global_rates")
    def test_scheduled_update_cb_info_cleanup_no_past_meetings_all_none(
        self,
        mock_scrap_global_rates: MagicMock,
        mock_get_webstat_rates: MagicMock,
        mock_extract_boj_meeting_dates: MagicMock,
        mock_extract_ecb_meeting_dates: MagicMock,
        mock_extract_fomc_meeting_dates: MagicMock,
    ) -> None:
        """
        GIVEN all central banks have no meeting dates
        WHEN the scheduled function is called
        THEN the task should skip cleanup and return success
        """
        # No meeting records created
        # Create prices (should NOT be deleted - no meetings)
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            maturity="26.03",
            date=date(year=2025, month=12, day=5),  # Before cutoff
            price=96.5,
            source=StirFuturesSourceChoices.YAHOO,
        )

        # Mock scraping functions
        mock_get_webstat_rates.return_value = ScrapingResult(
            price=None, comment="No data"
        )
        mock_scrap_global_rates.return_value = ScrapingResult(
            price=None, comment="No data"
        )
        # Mock extraction functions - all return empty lists (no meetings)
        mock_extract_fomc_meeting_dates.return_value = []
        mock_extract_ecb_meeting_dates.return_value = []
        mock_extract_boj_meeting_dates.return_value = []

        initial_prices: list[dict[str, object]] = [
            {
                "central_bank": CentralBankChoices.FRB.value,
                "comment": "",
                "date": date(year=2025, month=12, day=5),
                "first_accrual_date": None,
                "full_name": "",
                "last_accrual_date": None,
                "maturity": "26.03",
                "price": 96.5,
                "short_name": StirFuturesNameChoices.FF1M.value,
                "source": StirFuturesSourceChoices.YAHOO.value,
            },
        ]
        assert parse_query_for_testing(StirFuturesModel.objects.all()) == initial_prices
        assert CentralBankMeetingModel.objects.all().count() == 0

        result: _CeleryTaskResult = (
            scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings()
        )
        assert result == {
            "status": "success",
            "message": "No central banks with past meetings to process",
        }
        assert CentralBankMeetingModel.objects.all().count() == 0
        # Verify price was NOT deleted (no meetings)
        assert parse_query_for_testing(StirFuturesModel.objects.all()) == initial_prices

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(
        "central_banks_overview.services.central_banks_meetings.ingest_central_bank_data"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_fomc_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_ecb_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_boj_meeting_dates"
    )
    @patch("central_banks_overview.services.central_banks_data.get_webstat_rates")
    @patch("central_banks_overview.services.central_banks_data.scrap_from_global_rates")
    def test_scheduled_update_cb_info_cleanup_error_during_data_ingestion(
        self,
        mock_scrap_global_rates: MagicMock,
        mock_get_webstat_rates: MagicMock,
        mock_extract_boj_meeting_dates: MagicMock,
        mock_extract_ecb_meeting_dates: MagicMock,
        mock_extract_fomc_meeting_dates: MagicMock,
        mock_ingest_data: MagicMock,
    ) -> None:
        """
        GIVEN a past FRB meeting and key-rate ingestion that raises
        WHEN the scheduled function is called
        THEN the exception is re-raised and STIR cleanup does not run
        """
        # Create meeting record: FRB has past meeting
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            date=self.past_meeting_date,
        )

        # Create price that would be deleted only after successful key-rate ingest.
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            maturity="26.03",
            date=date(year=2025, month=12, day=5),  # Before cutoff
            price=96.5,
            source=StirFuturesSourceChoices.YAHOO,
        )

        mock_get_webstat_rates.return_value = ScrapingResult(
            price=None, comment="No data"
        )
        mock_scrap_global_rates.return_value = ScrapingResult(
            price=None, comment="No data"
        )
        mock_extract_fomc_meeting_dates.return_value = []
        mock_extract_ecb_meeting_dates.return_value = []
        mock_extract_boj_meeting_dates.return_value = []
        mock_ingest_data.side_effect = Exception("Ingestion error")

        assert StirFuturesModel.objects.count() == 1

        with pytest.raises(Exception, match="Ingestion error"):
            scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings()
        # Key-rate ingest runs before STIR cleanup, so the price remains on error.
        assert StirFuturesModel.objects.count() == 1
        mock_ingest_data.assert_called_once_with(
            central_bank=CentralBankChoices.FRB,
            date_to_ingest=self.expected_date_to_ingest,
        )

    @freeze_time(time_to_freeze="2025-12-15")
    @patch("central_banks_overview.tasks.ingest_central_bank_meeting_dates")
    @patch(
        "central_banks_overview.services.central_banks_meetings.ingest_central_bank_data"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_fomc_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_ecb_meeting_dates"
    )
    @patch(
        "central_banks_overview.services.central_banks_meetings.extract_boj_meeting_dates"
    )
    @patch("central_banks_overview.services.central_banks_data.get_webstat_rates")
    @patch("central_banks_overview.services.central_banks_data.scrap_from_global_rates")
    def test_scheduled_update_cb_info_cleanup_error_during_meetings_ingestion(
        self,
        mock_scrap_global_rates: MagicMock,
        mock_get_webstat_rates: MagicMock,
        mock_extract_boj_meeting_dates: MagicMock,
        mock_extract_ecb_meeting_dates: MagicMock,
        mock_extract_fomc_meeting_dates: MagicMock,
        mock_ingest_data: MagicMock,
        mock_ingest_meetings: MagicMock,
    ) -> None:
        """
        GIVEN a past FRB meeting and meetings ingestion that raises
        WHEN the scheduled function is called
        THEN the exception is re-raised after key rates were stamped
        """
        # Create meeting record: FRB has past meeting
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            date=self.past_meeting_date,
        )

        # Create price that would be deleted only after meetings ingest succeeds.
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            maturity="26.03",
            date=date(year=2025, month=12, day=5),  # Before cutoff
            price=96.5,
            source=StirFuturesSourceChoices.YAHOO,
        )

        mock_get_webstat_rates.return_value = ScrapingResult(
            price=None, comment="No data"
        )
        mock_scrap_global_rates.return_value = ScrapingResult(
            price=None, comment="No data"
        )
        mock_extract_fomc_meeting_dates.return_value = []
        mock_extract_ecb_meeting_dates.return_value = []
        mock_extract_boj_meeting_dates.return_value = []
        mock_ingest_data.return_value = []
        mock_ingest_meetings.side_effect = Exception("Meetings ingestion error")

        assert StirFuturesModel.objects.count() == 1

        with pytest.raises(Exception, match="Meetings ingestion error"):
            scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings()
        # Meetings ingest runs before STIR cleanup, so the price remains on error.
        assert StirFuturesModel.objects.count() == 1
        mock_ingest_data.assert_called_once_with(
            central_bank=CentralBankChoices.FRB,
            date_to_ingest=self.expected_date_to_ingest,
        )
        mock_ingest_meetings.assert_called_once_with(
            central_bank=CentralBankChoices.FRB
        )
