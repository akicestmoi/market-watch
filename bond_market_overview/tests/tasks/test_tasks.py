"""Tests for bond auction Celery tasks."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase
from freezegun import freeze_time

from bond_market_overview.services.bond_auctions import (
    BondAuctionIngestionResult,
    BondAuctionIngestionRunResult,
)
from bond_market_overview.tasks import (
    _CeleryTaskResult,
    scheduled_bond_auction_calendar_ingestion,
    scheduled_bond_auction_results_ingestion,
)


def _mock_ingestion_lock() -> MagicMock:
    """Return a MagicMock Redis lock with a no-op release method."""
    lock: MagicMock = MagicMock()
    lock.release = MagicMock()
    return lock


class TestScheduledBondAuctionIngestion(TestCase):
    """Test cases for scheduled bond-auction calendar and results tasks."""

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="bond_market_overview.tasks.ingest_bond_auctions")
    @patch(target="bond_market_overview.tasks.try_acquire_redis_lock")
    @patch(target="bond_market_overview.tasks.release_redis_lock")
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
    @patch(target="bond_market_overview.tasks.ingest_bond_auctions")
    @patch(target="bond_market_overview.tasks.try_acquire_redis_lock")
    @patch(target="bond_market_overview.tasks.release_redis_lock")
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
                    missing_bond_labels=[],
                )
            ],
        )

        result: _CeleryTaskResult = scheduled_bond_auction_results_ingestion(
            as_of_lag=1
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
    @patch(target="bond_market_overview.tasks.ingest_bond_auctions")
    @patch(target="bond_market_overview.tasks.try_acquire_redis_lock")
    @patch(target="bond_market_overview.tasks.release_redis_lock")
    def test_scheduled_bond_auction_results_as_of_lag(
        self,
        mock_release: MagicMock,
        mock_lock: MagicMock,
        mock_ingest: MagicMock,
    ) -> None:
        """
        GIVEN as_of_lag=2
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
            as_of_lag=2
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
    @patch(target="bond_market_overview.tasks.ingest_bond_auctions")
    @patch(target="bond_market_overview.tasks.try_acquire_redis_lock")
    @patch(target="bond_market_overview.tasks.release_redis_lock")
    def test_scheduled_bond_auction_results_partial_when_results_missing(
        self,
        mock_release: MagicMock,
        mock_lock: MagicMock,
        mock_ingest: MagicMock,
    ) -> None:
        """
        GIVEN ingest reports a scraped auction still missing results
        WHEN scheduled_bond_auction_results_ingestion runs
        THEN the task returns PARTIAL naming that auction
        """
        mock_lock.return_value = _mock_ingestion_lock()
        mock_ingest.return_value = BondAuctionIngestionRunResult(
            start_date="2025-10-10",
            end_date="2025-12-12",
            results=[
                BondAuctionIngestionResult(
                    location="US",
                    auctions_upserted=0,
                    start_date="2025-10-10",
                    end_date="2025-12-12",
                    missing_bond_labels=["US 2025-11-18 912828ABC"],
                )
            ],
        )

        result: _CeleryTaskResult = scheduled_bond_auction_results_ingestion(
            as_of_lag=1
        )

        assert result == _CeleryTaskResult(
            status="partial",
            message=(
                "Bond auction results partially ingested "
                "(missing results: US 2025-11-18 912828ABC)."
            ),
            date="2025-12-12",
        )
        mock_release.assert_called_once()

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="bond_market_overview.tasks.try_acquire_redis_lock")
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
