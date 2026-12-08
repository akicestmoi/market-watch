"""Tests for bond-auction ingest and list API views."""

from datetime import date
from unittest.mock import MagicMock, patch, sentinel

from rest_framework.response import Response
from rest_framework.test import APITestCase

from bond_market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionModel,
    BondAuctionStatusChoices,
    BondAuctionTenorBucketChoices,
)
from bond_market_overview.services.bond_auctions import (
    BondAuctionIngestionResult,
    BondAuctionIngestionRunResult,
    BondAuctionRecord,
)
from bond_market_overview.views.bond_auctions import (
    _IngestBondAuctionsResponse,
)
from core.models import LocationChoices

LOCK_ACQUIRED = sentinel.LOCK_ACQUIRED


class TestBondAuctionViews(APITestCase):
    """Test cases for /bond-markets/bond-auctions endpoints."""

    def setUp(self) -> None:
        """Create an API client for each test."""

    @patch(target="bond_market_overview.views.bond_auctions.try_acquire_redis_lock")
    @patch(target="bond_market_overview.views.bond_auctions.release_redis_lock")
    @patch(target="bond_market_overview.views.bond_auctions.ingest_bond_auctions")
    def test_ingest_bond_auctions(
        self,
        mock_ingest: MagicMock,
        mock_release: MagicMock,
        mock_acquire: MagicMock,
    ) -> None:
        """
        GIVEN an unlocked as-of bond-auction ingest request for the US
        WHEN POST /bond-markets/bond-auctions/ingest is called
        THEN the service runs for that single day and returns 201
        """
        mock_acquire.return_value = LOCK_ACQUIRED
        mock_ingest.return_value = BondAuctionIngestionRunResult(
            start_date="2026-01-15",
            end_date="2026-01-15",
            results=[
                BondAuctionIngestionResult(
                    location="US",
                    auctions_upserted=2,
                    start_date="2026-01-15",
                    end_date="2026-01-15",
                    missing_bond_labels=[],
                )
            ],
        )

        response: Response = self.client.post(
            path="/bond-markets/bond-auctions/ingest",
            data={
                "location": "US",
                "date": "2026-01-15",
            },
            format="json",
        )

        assert response.status_code == 201
        assert response.json() == _IngestBondAuctionsResponse(
            message="Bond auctions ingested successfully.",
            start_date="2026-01-15",
            end_date="2026-01-15",
            results=[
                BondAuctionIngestionResult(
                    location="US",
                    auctions_upserted=2,
                    start_date="2026-01-15",
                    end_date="2026-01-15",
                    missing_bond_labels=[],
                )
            ],
        )
        mock_ingest.assert_called_once_with(
            location=LocationChoices.US,
            start_date=date(year=2026, month=1, day=15),
            end_date=date(year=2026, month=1, day=15),
        )
        mock_release.assert_called_once()

    @patch(target="bond_market_overview.views.bond_auctions.try_acquire_redis_lock")
    @patch(target="bond_market_overview.views.bond_auctions.release_redis_lock")
    @patch(target="bond_market_overview.views.bond_auctions.ingest_bond_auctions")
    def test_ingest_historical_bond_auctions(
        self,
        mock_ingest: MagicMock,
        mock_release: MagicMock,
        mock_acquire: MagicMock,
    ) -> None:
        """
        GIVEN an unlocked historical bond-auction window for the US
        WHEN POST /bond-markets/bond-auctions/ingest-historical is called
        THEN the service runs for that window and returns 201
        """
        mock_acquire.return_value = LOCK_ACQUIRED
        mock_ingest.return_value = BondAuctionIngestionRunResult(
            start_date="2026-01-01",
            end_date="2026-01-31",
            results=[
                BondAuctionIngestionResult(
                    location="US",
                    auctions_upserted=2,
                    start_date="2026-01-01",
                    end_date="2026-01-31",
                    missing_bond_labels=[],
                )
            ],
        )

        response: Response = self.client.post(
            path="/bond-markets/bond-auctions/ingest-historical",
            data={
                "location": "US",
                "start_date": "2026-01-01",
                "end_date": "2026-01-31",
            },
            format="json",
        )

        assert response.status_code == 201
        assert response.json() == _IngestBondAuctionsResponse(
            message="Bond auctions ingested successfully.",
            start_date="2026-01-01",
            end_date="2026-01-31",
            results=[
                BondAuctionIngestionResult(
                    location="US",
                    auctions_upserted=2,
                    start_date="2026-01-01",
                    end_date="2026-01-31",
                    missing_bond_labels=[],
                )
            ],
        )
        mock_ingest.assert_called_once_with(
            location=LocationChoices.US,
            start_date=date(year=2026, month=1, day=1),
            end_date=date(year=2026, month=1, day=31),
        )
        mock_release.assert_called_once()

    @patch(target="bond_market_overview.views.bond_auctions.try_acquire_redis_lock")
    def test_ingest_bond_auctions_conflict(self, mock_acquire: MagicMock) -> None:
        """
        GIVEN the bond-auction ingest lock is already held
        WHEN POST /bond-markets/bond-auctions/ingest is called
        THEN a 409 response is returned
        """
        mock_acquire.return_value = None

        response: Response = self.client.post(
            path="/bond-markets/bond-auctions/ingest",
            data={"date": "2026-01-15"},
            format="json",
        )

        assert response.status_code == 409
        assert response.json() == {
            "message": "Bond auction ingestion already in progress."
        }

    def test_get_bond_auctions(self) -> None:
        """
        GIVEN a stored US bond auction
        WHEN GET /bond-markets/bond-auctions is called for that location and day
        THEN the stored auction payload is returned
        """
        BondAuctionModel.objects.create(
            location=LocationChoices.US,
            auction_date=date(year=2026, month=1, day=15),
            maturity_date=date(year=2036, month=1, day=15),
            security_identifier="912810TEST",
            announced_tenor_label="10-Year",
            tenor_bucket=BondAuctionTenorBucketChoices.TEN_YEAR,
            bond_type=BondAuctionBondTypeChoices.BOND,
            status=BondAuctionStatusChoices.COMPLETED,
            announced_amount=40.0,
            amount_bid=90.0,
            amount_allotted=40.0,
            stop_price=99.5,
            average_price=None,
            low_price=None,
            stop_out_rate_pct=4.1,
            realized_rate_pct=4.1,
            low_rate_pct=4.0,
            bid_to_cover=2.2,
            yield_tail_bps=None,
        )

        response: Response = self.client.get(
            path="/bond-markets/bond-auctions",
            data={
                "location": "US",
                "start_date": "2026-01-15",
                "end_date": "2026-01-15",
            },
        )

        assert response.status_code == 200
        assert response.json() == {
            "auctions": [
                BondAuctionRecord(
                    location="US",
                    auction_date="2026-01-15",
                    maturity_date="2036-01-15",
                    security_identifier="912810TEST",
                    announced_tenor_label="10-Year",
                    tenor_bucket="10Y",
                    bond_type="BOND",
                    status="COMPLETED",
                    announced_amount=40.0,
                    amount_bid=90.0,
                    amount_allotted=40.0,
                    stop_price=99.5,
                    average_price=None,
                    low_price=None,
                    stop_out_rate_pct=4.1,
                    realized_rate_pct=4.1,
                    low_rate_pct=4.0,
                    bid_to_cover=2.2,
                    yield_tail_bps=None,
                )
            ]
        }
