"""Tests for bond-holder ingest and list API views."""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from rest_framework.response import Response
from rest_framework.test import APITestCase

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderModel,
    BondHolderTypeChoices,
)
from bond_market_overview.services.bond_holders import (
    BondHolderIngestionResult,
    BondHolderIngestionRunResult,
    BondHolderRecord,
)
from bond_market_overview.views.bond_holders import _IngestBondHoldersResponse
from core.services.locks import ResourceLocked
from market_overview.models.common import LocationChoices


class TestBondHolderViews(APITestCase):
    """Test cases for /bond-markets/bond-holders endpoints."""

    @patch(target="bond_market_overview.views.bond_holders.ingest_bond_holders")
    def test_ingest_bond_holders(self, mock_ingest: MagicMock) -> None:
        """
        GIVEN an unlocked quarter ingest request for the US
        WHEN POST /bond-markets/bond-holders/ingest is called
        THEN the service runs for that quarter and returns 201
        """
        mock_ingest.return_value = BondHolderIngestionRunResult(
            start_date="2026-04-01",
            end_date="2026-06-30",
            results=[
                BondHolderIngestionResult(
                    location="US",
                    holders_upserted=2,
                    start_date="2026-04-01",
                    end_date="2026-06-30",
                )
            ],
        )

        response: Response = self.client.post(
            path="/bond-markets/bond-holders/ingest",
            data={
                "location": "US",
                "date": "2026-05-15",
            },
            format="json",
        )

        assert response.status_code == 201
        assert response.json() == _IngestBondHoldersResponse(
            message="Bond holders ingested successfully.",
            start_date="2026-04-01",
            end_date="2026-06-30",
            results=[
                BondHolderIngestionResult(
                    location="US",
                    holders_upserted=2,
                    start_date="2026-04-01",
                    end_date="2026-06-30",
                )
            ],
        )
        mock_ingest.assert_called_once_with(
            location=LocationChoices.US,
            start_date=date(year=2026, month=4, day=1),
            end_date=date(year=2026, month=6, day=30),
        )

    @patch(target="bond_market_overview.views.bond_holders.ingest_bond_holders")
    def test_ingest_bond_holders_conflict(self, mock_ingest: MagicMock) -> None:
        """
        GIVEN the bond-holder ingest lock is already held
        WHEN POST /bond-markets/bond-holders/ingest is called
        THEN a 409 response is returned
        """
        mock_ingest.side_effect = ResourceLocked(
            detail="Bond holder ingestion already in progress."
        )

        response: Response = self.client.post(
            path="/bond-markets/bond-holders/ingest",
            data={"date": "2026-05-15"},
            format="json",
        )

        assert response.status_code == 409
        assert response.json() == {
            "message": "Bond holder ingestion already in progress."
        }

    def test_get_bond_holders(self) -> None:
        """
        GIVEN stored US bond holders
        WHEN GET /bond-markets/bond-holders is called with filters
        THEN the matching stored amounts are returned
        """
        BondHolderModel.objects.create(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=6, day=30),
            holder_type=BondHolderTypeChoices.US_FEDERAL_RESERVE,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="30.00"),
        )
        BondHolderModel.objects.create(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=6, day=30),
            holder_type=BondHolderTypeChoices.US_REST_OF_WORLD,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="20.50"),
        )
        BondHolderModel.objects.create(
            location=LocationChoices.FR,
            reference_date=date(year=2026, month=6, day=30),
            holder_type=BondHolderTypeChoices.FR_BANQUE_DE_FRANCE,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="40.00"),
        )

        response: Response = self.client.get(
            path="/bond-markets/bond-holders",
            data={
                "location": "US",
                "instrument_type": "ALL",
                "start_date": "2026-04-01",
                "end_date": "2026-06-30",
            },
        )

        assert response.status_code == 200
        assert response.json() == {
            "holders": [
                BondHolderRecord(
                    location="US",
                    reference_date="2026-06-30",
                    holder_type="US_FEDERAL_RESERVE",
                    instrument_type="ALL",
                    amount="30.00",
                ),
                BondHolderRecord(
                    location="US",
                    reference_date="2026-06-30",
                    holder_type="US_REST_OF_WORLD",
                    instrument_type="ALL",
                    amount="20.50",
                ),
            ]
        }

    def test_get_bond_holders_rejects_inverted_date_window(self) -> None:
        """
        GIVEN end_date before start_date
        WHEN GET /bond-markets/bond-holders is called
        THEN a 400 response is returned
        """
        response: Response = self.client.get(
            path="/bond-markets/bond-holders",
            data={
                "start_date": "2026-06-30",
                "end_date": "2026-04-01",
            },
        )

        assert response.status_code == 400
        assert response.json() == {"message": "end_date is before start_date"}
