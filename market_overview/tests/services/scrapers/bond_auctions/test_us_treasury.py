"""Tests for the US Treasury Fiscal Data / TreasuryDirect bond-auction scrapers."""

from datetime import date
from unittest.mock import patch

from django.test import TestCase

from core.testing import MockResponse, load_json_mock, read_file_content
from market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from market_overview.models.common import LocationChoices
from market_overview.services.config import US_TREASURY_DIRECT_UPCOMING_URL
from market_overview.services.scrapers.bond_auctions.us_treasury import (
    _list_us_treasury_auction_pages,
    _list_us_treasury_direct_upcoming_auctions,
    list_us_treasury_bond_auctions,
)
from market_overview.services.scrapers.common import ScrapedBondAuction


class TestListUsTreasuryBondAuctions(TestCase):
    """Test cases for list_us_treasury_bond_auctions."""

    MOCK_PAYLOAD = load_json_mock(
        "market_overview/tests/mock_web_data/bond_auctions/us_treasury_auctions.json"
    )
    MOCK_UPCOMING_PAYLOAD = load_json_mock(
        "market_overview/tests/mock_web_data/bond_auctions/"
        "us_treasury_direct_upcoming.json"
    )

    def setUp(self):
        """Clear US Treasury HTTP TTL caches so each test hits the mocks."""
        _list_us_treasury_auction_pages.cache_clear()
        _list_us_treasury_direct_upcoming_auctions.cache_clear()

    @patch("market_overview.services.scrapers.bond_auctions.us_treasury.requests.get")
    def test_list_us_treasury_bond_auctions(self, mock_get):
        """
        GIVEN Fiscal Data results and an empty TreasuryDirect upcoming book
        WHEN listing US Treasury bond auctions in the window
        THEN conventional auctions are mapped and inflation-linked rows are skipped
        """

        def _mock_get(url, params=None, timeout=60, headers=None):
            if url == US_TREASURY_DIRECT_UPCOMING_URL:
                return MockResponse(
                    status_code=200,
                    content=b"[]",
                    text="[]",
                    json_data=[],
                )
            return MockResponse(
                status_code=200,
                content=read_file_content(
                    "market_overview/tests/mock_web_data/bond_auctions/"
                    "us_treasury_auctions.json"
                ),
                text="ok",
                json_data=self.MOCK_PAYLOAD,
            )

        mock_get.side_effect = _mock_get

        result = list_us_treasury_bond_auctions(
            start_date=date(2025, 11, 1),
            end_date=date(2025, 11, 30),
        )

        assert result == [
            ScrapedBondAuction(
                location=LocationChoices.US,
                auction_date=date(2025, 11, 10),
                maturity_date=date(2028, 11, 15),
                security_identifier="91282CPK1",
                announced_tenor_label="3-Year",
                bond_type=BondAuctionBondTypeChoices.BOND,
                status=BondAuctionStatusChoices.COMPLETED,
                announced_amount=58000000000.0,
                amount_bid=174306037800.0,
                amount_allotted=67033709400.0,
                stop_price=99.812345,
                average_price=99.82,
                low_price=99.9,
                stop_out_rate_pct=3.579,
                realized_rate_pct=3.565,
                low_rate_pct=3.55,
                bid_to_cover=2.85,
                yield_tail_bps=None,
            ),
            ScrapedBondAuction(
                location=LocationChoices.US,
                auction_date=date(2025, 11, 12),
                maturity_date=date(2035, 11, 15),
                security_identifier="912810FZ8",
                announced_tenor_label="10-Year",
                bond_type=BondAuctionBondTypeChoices.BOND,
                status=BondAuctionStatusChoices.ANNOUNCED,
                announced_amount=42000000000.0,
                amount_bid=None,
                amount_allotted=None,
                stop_price=None,
                average_price=None,
                low_price=None,
                stop_out_rate_pct=None,
                realized_rate_pct=None,
                low_rate_pct=None,
                bid_to_cover=None,
                yield_tail_bps=None,
            ),
            ScrapedBondAuction(
                location=LocationChoices.US,
                auction_date=date(2025, 11, 10),
                maturity_date=date(2026, 2, 12),
                security_identifier="912797NU7",
                announced_tenor_label="13-Week",
                bond_type=BondAuctionBondTypeChoices.ZERO_COUPON,
                status=BondAuctionStatusChoices.COMPLETED,
                announced_amount=86000000000.0,
                amount_bid=248811422700.0,
                amount_allotted=91485924900.0,
                stop_price=99.045,
                average_price=99.048,
                low_price=99.05,
                stop_out_rate_pct=3.78,
                realized_rate_pct=3.77,
                low_rate_pct=3.75,
                bid_to_cover=2.83,
                yield_tail_bps=None,
            ),
        ]

    @patch("market_overview.services.scrapers.bond_auctions.us_treasury.requests.get")
    def test_list_us_treasury_bond_auctions_merges_treasurydirect_upcoming(
        self, mock_get
    ):
        """
        GIVEN an empty Fiscal Data window and TreasuryDirect upcoming rows
        WHEN listing US auctions overlapping those announcement dates
        THEN announced bill/note rows are kept and FRNs are skipped
        """

        def _mock_get(url, params=None, timeout=60, headers=None):
            if url == US_TREASURY_DIRECT_UPCOMING_URL:
                return MockResponse(
                    status_code=200,
                    content=read_file_content(
                        "market_overview/tests/mock_web_data/bond_auctions/"
                        "us_treasury_direct_upcoming.json"
                    ),
                    text="ok",
                    json_data=self.MOCK_UPCOMING_PAYLOAD,
                )
            return MockResponse(
                status_code=200,
                content=b'{"data":[]}',
                text='{"data":[]}',
                json_data={"data": []},
            )

        mock_get.side_effect = _mock_get

        result = list_us_treasury_bond_auctions(
            start_date=date(2026, 11, 25),
            end_date=date(2026, 11, 30),
        )

        assert result == [
            ScrapedBondAuction(
                location=LocationChoices.US,
                auction_date=date(2026, 11, 25),
                maturity_date=date(2033, 11, 30),
                security_identifier="91282CSA0",
                announced_tenor_label="7-Year",
                bond_type=BondAuctionBondTypeChoices.BOND,
                status=BondAuctionStatusChoices.ANNOUNCED,
                announced_amount=44000000000.0,
                amount_bid=None,
                amount_allotted=None,
                stop_price=None,
                average_price=None,
                low_price=None,
                stop_out_rate_pct=None,
                realized_rate_pct=None,
                low_rate_pct=None,
                bid_to_cover=None,
                yield_tail_bps=None,
            ),
            ScrapedBondAuction(
                location=LocationChoices.US,
                auction_date=date(2026, 11, 25),
                maturity_date=date(2027, 3, 30),
                security_identifier="912797XK8",
                announced_tenor_label="17-Week",
                bond_type=BondAuctionBondTypeChoices.ZERO_COUPON,
                status=BondAuctionStatusChoices.ANNOUNCED,
                announced_amount=75000000000.0,
                amount_bid=None,
                amount_allotted=None,
                stop_price=None,
                average_price=None,
                low_price=None,
                stop_out_rate_pct=None,
                realized_rate_pct=None,
                low_rate_pct=None,
                bid_to_cover=None,
                yield_tail_bps=None,
            ),
        ]
