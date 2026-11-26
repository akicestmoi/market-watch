"""Tests for the Agence France Trésor bond-auction scraper."""

from datetime import date, datetime
from io import BytesIO
from unittest.mock import patch

from django.test import TestCase
from openpyxl import Workbook

from core.testing import read_file_content
from market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from market_overview.models.common import LocationChoices
from market_overview.services.config import (
    AFT_AUCTION_CALENDAR_URL,
    AFT_LATEST_AUCTIONS_URL,
)
from market_overview.services.scrapers.bond_auctions.aft import (
    _download_aft_oat_history_workbook,
    _fetch_aft_page_html,
    _list_aft_oat_history_auctions_from_workbook,
    list_aft_bond_auctions,
)
from market_overview.services.scrapers.common import ScrapedBondAuction


class TestListAftBondAuctions(TestCase):
    """Test cases for list_aft_bond_auctions."""

    def setUp(self):
        """Clear AFT HTTP TTL caches so each test hits the mocks."""
        _fetch_aft_page_html.cache_clear()
        _download_aft_oat_history_workbook.cache_clear()

    @patch("market_overview.services.scrapers.bond_auctions.aft.time.sleep")
    @patch(
        "market_overview.services.scrapers.bond_auctions.aft._list_aft_oat_history_auctions"
    )
    @patch("market_overview.services.scrapers.bond_auctions.aft._fetch_aft_page_html")
    def test_list_aft_bond_auctions(
        self,
        mock_fetch_aft_page_html,
        mock_list_aft_oat_history_auctions,
        mock_sleep,
    ):
        """
        GIVEN AFT latest-results and calendar HTML pages
        WHEN listing French auctions in November 2026
        THEN conventional OAT/BTF rows keep published rates, derive OAT stop-out
        from price, and skip inflation-linked columns
        """
        latest_html = read_file_content(
            "market_overview/tests/mock_web_data/bond_auctions/aft_latest_auctions.html"
        ).decode("utf-8")
        calendar_html = read_file_content(
            "market_overview/tests/mock_web_data/bond_auctions/aft_calendar.html"
        ).decode("utf-8")
        mock_list_aft_oat_history_auctions.return_value = []
        mock_sleep.return_value = None

        def _mock_fetch_aft_page_html(url, form_data_items=()):
            if url == AFT_AUCTION_CALENDAR_URL:
                return calendar_html
            if url == AFT_LATEST_AUCTIONS_URL:
                return latest_html
            return None

        mock_fetch_aft_page_html.side_effect = _mock_fetch_aft_page_html

        result = list_aft_bond_auctions(
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 30),
        )

        oat_stop_out_rate_pct = 4.744755175510031
        assert (
            ScrapedBondAuction(
                location=LocationChoices.FR,
                auction_date=date(2026, 11, 5),
                maturity_date=date(2036, 11, 25),
                security_identifier="FR0014018YR0",
                announced_tenor_label="OAT 25/11/2036 3.70%",
                bond_type=BondAuctionBondTypeChoices.BOND,
                status=BondAuctionStatusChoices.COMPLETED,
                announced_amount=11_000_000_000.0,
                amount_bid=14_917_000_000.0,
                amount_allotted=6_578_000_000.0,
                stop_price=91.8,
                average_price=91.81,
                low_price=None,
                stop_out_rate_pct=oat_stop_out_rate_pct,
                realized_rate_pct=4.74,
                low_rate_pct=None,
                bid_to_cover=2.27,
                yield_tail_bps=(oat_stop_out_rate_pct - 4.74) * 100.0,
            )
            in result
        )

        assert (
            ScrapedBondAuction(
                location=LocationChoices.FR,
                auction_date=date(2026, 11, 2),
                maturity_date=date(2027, 2, 3),
                security_identifier="FR0129886125",
                announced_tenor_label="13 weeks",
                bond_type=BondAuctionBondTypeChoices.ZERO_COUPON,
                status=BondAuctionStatusChoices.COMPLETED,
                announced_amount=3_000_000_000.0,
                amount_bid=5_948_000_000.0,
                amount_allotted=3_401_000_000.0,
                stop_price=99.2984427,
                average_price=99.3001874,
                low_price=None,
                stop_out_rate_pct=2.795,
                realized_rate_pct=2.788,
                low_rate_pct=None,
                bid_to_cover=1.96,
                yield_tail_bps=(2.795 - 2.788) * 100.0,
            )
            in result
        )
        assert all("JI88" not in auction["security_identifier"] for auction in result)

    def test_list_aft_oat_history_auctions_from_workbook(self):
        """
        GIVEN a hist_mlt-style workbook with conventional and inflation-linked rows
        WHEN parsing auctions inside a date window
        THEN only conventional OAT/BTAN rows are mapped with WA rate/price and no stop-out
        """
        workbook = Workbook()
        sheet = workbook.active
        assert sheet is not None
        sheet.title = "MLT"
        sheet.append(
            [
                "type",
                "auction date",
                "settlement",
                "offer min",
                "offer max",
                "isin",
                "line",
                "bid",
                "served",
                "btc",
                "nct",
                "total issued",
                "wa rate",
                "wa price",
                "index",
            ]
        )
        sheet.append(
            [
                "adju_LT",
                datetime(2020, 5, 7),
                datetime(2020, 5, 11),
                8000,
                10000,
                "FR0013516549",
                "OAT 0% 25 novembre 2030",
                18000,
                9000,
                2.0,
                0,
                9000,
                0.04,
                0.85,
                None,
            ]
        )
        sheet.append(
            [
                "adju_I",
                datetime(2020, 5, 7),
                datetime(2020, 5, 11),
                1000,
                1500,
                "FR001400IKW5",
                "OATi 0,55% 1 mars 2039",
                2000,
                500,
                4.0,
                0,
                500,
                0.0287,
                0.7611,
                1.08,
            ]
        )
        buffer = BytesIO()
        workbook.save(buffer)

        result = _list_aft_oat_history_auctions_from_workbook(
            buffer.getvalue(),
            start_date=date(2020, 1, 1),
            end_date=date(2020, 12, 31),
        )

        assert result == [
            ScrapedBondAuction(
                location=LocationChoices.FR,
                auction_date=date(2020, 5, 7),
                maturity_date=date(2030, 11, 25),
                security_identifier="FR0013516549",
                announced_tenor_label="OAT 0% 25 novembre 2030",
                bond_type=BondAuctionBondTypeChoices.BOND,
                status=BondAuctionStatusChoices.COMPLETED,
                announced_amount=9_000_000_000.0,
                amount_bid=18_000_000_000.0,
                amount_allotted=9_000_000_000.0,
                stop_price=None,
                average_price=85.0,
                low_price=None,
                stop_out_rate_pct=None,
                realized_rate_pct=4.0,
                low_rate_pct=None,
                bid_to_cover=2.0,
                yield_tail_bps=None,
            )
        ]
