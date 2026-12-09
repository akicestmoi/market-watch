"""Tests for the Bond Market page view."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import Client, TestCase
from django.urls import resolve
from freezegun import freeze_time

from core.models import LocationChoices
from core.testing import DjangoTemplateTestResponse
from data_visualization.services.bond_market.page import (
    BondAuctionPageData,
    BondOwnershipPageData,
)
from data_visualization.views.bond_market import (
    _BondMarketPageContext,
    bond_market_view,
)


def _auction_page_data(location: str, reference_date: str) -> BondAuctionPageData:
    """Return an empty auction payload for one region and target date."""
    return BondAuctionPageData(
        location=location,
        reference_date=reference_date,
        day_results=[],
        latest_by_tenor=[],
        result_series=[],
        tenor_buckets=[],
    )


def _ownership_page_data() -> BondOwnershipPageData:
    """Return an empty ownership payload."""
    return BondOwnershipPageData(
        default_metric="FOREIGN",
        default_pie_reference_date=None,
        instruments=[],
        pie_groups=[],
        metrics=[],
        methodological_note="French domestic central bank is Banque de France only.",
    )


@freeze_time(time_to_freeze="2025-12-16")
class TestBondMarketView(TestCase):
    """Test cases for bond_market_view."""

    def setUp(self) -> None:
        """Set up the test client."""
        self.client: Client = Client()
        self.base_url: str = "/bond-market/"

    @patch(
        target="data_visualization.views.bond_market.get_bond_ownership_page_payload"
    )
    @patch(target="data_visualization.views.bond_market.get_bond_auction_page_payload")
    def test_bond_market_view_defaults_to_us_auction(
        self,
        mock_get_bond_auction_page_payload: MagicMock,
        mock_get_bond_ownership_page_payload: MagicMock,
    ) -> None:
        """
        GIVEN no mode, region, or target date
        WHEN GET /bond-market/ is called
        THEN the page is Auction for the US on the Paris previous business day
        """
        auction_page_data: BondAuctionPageData = _auction_page_data(
            location="US",
            reference_date="2025-12-15",
        )
        mock_get_bond_auction_page_payload.return_value = auction_page_data

        response: DjangoTemplateTestResponse = self.client.get(path=self.base_url)

        assert resolve(path=self.base_url).func is bond_market_view
        assert response.status_code == 200
        assert _BondMarketPageContext(
            mode=response.context["mode"],
            region=response.context["region"],
            reference_date=response.context["reference_date"],
            default_reference_date=response.context["default_reference_date"],
            page_data=response.context["page_data"],
            ownership_page_data=response.context["ownership_page_data"],
        ) == _BondMarketPageContext(
            mode="auction",
            region="US",
            reference_date="2025-12-15",
            default_reference_date="2025-12-15",
            page_data=auction_page_data,
            ownership_page_data=None,
        )
        mock_get_bond_auction_page_payload.assert_called_once_with(
            location=LocationChoices.US,
            reference_date=date(year=2025, month=12, day=15),
        )
        mock_get_bond_ownership_page_payload.assert_not_called()

    @patch(
        target="data_visualization.views.bond_market.get_bond_ownership_page_payload"
    )
    @patch(target="data_visualization.views.bond_market.get_bond_auction_page_payload")
    def test_bond_market_view_ownership_mode(
        self,
        mock_get_bond_auction_page_payload: MagicMock,
        mock_get_bond_ownership_page_payload: MagicMock,
    ) -> None:
        """
        GIVEN an ownership mode request that still carries a region and date
        WHEN GET /bond-market/ is called
        THEN ownership charts load and the auction payload is left out
        """
        ownership_page_data: BondOwnershipPageData = _ownership_page_data()
        mock_get_bond_ownership_page_payload.return_value = ownership_page_data

        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url,
            data={
                "mode": "ownership",
                "region": "FR",
                "reference_date": "2026-01-15",
            },
        )

        assert response.status_code == 200
        assert _BondMarketPageContext(
            mode=response.context["mode"],
            region=response.context["region"],
            reference_date=response.context["reference_date"],
            default_reference_date=response.context["default_reference_date"],
            page_data=response.context["page_data"],
            ownership_page_data=response.context["ownership_page_data"],
        ) == _BondMarketPageContext(
            mode="ownership",
            region="FR",
            reference_date="2026-01-15",
            default_reference_date="2025-12-15",
            page_data=None,
            ownership_page_data=ownership_page_data,
        )
        mock_get_bond_ownership_page_payload.assert_called_once_with()
        mock_get_bond_auction_page_payload.assert_not_called()

    @patch(
        target="data_visualization.views.bond_market.get_bond_ownership_page_payload"
    )
    @patch(target="data_visualization.views.bond_market.get_bond_auction_page_payload")
    def test_bond_market_view_invalid_mode_and_region(
        self,
        mock_get_bond_auction_page_payload: MagicMock,
        mock_get_bond_ownership_page_payload: MagicMock,
    ) -> None:
        """
        GIVEN a mode and region the page does not offer
        WHEN GET /bond-market/ is called
        THEN the page falls back to the US auction
        """
        auction_page_data: BondAuctionPageData = _auction_page_data(
            location="US",
            reference_date="2025-12-15",
        )
        mock_get_bond_auction_page_payload.return_value = auction_page_data

        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url,
            data={"mode": "nope", "region": "DE"},
        )

        assert response.status_code == 200
        assert _BondMarketPageContext(
            mode=response.context["mode"],
            region=response.context["region"],
            reference_date=response.context["reference_date"],
            default_reference_date=response.context["default_reference_date"],
            page_data=response.context["page_data"],
            ownership_page_data=response.context["ownership_page_data"],
        ) == _BondMarketPageContext(
            mode="auction",
            region="US",
            reference_date="2025-12-15",
            default_reference_date="2025-12-15",
            page_data=auction_page_data,
            ownership_page_data=None,
        )
        mock_get_bond_ownership_page_payload.assert_not_called()
