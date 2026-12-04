"""Tests for the Japan MOF bond-auction scraper."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from bond_market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from bond_market_overview.services.config import (
    MOF_JGB_AUCTION_RESULTS_XLS_URL,
    MOF_TBILL_AUCTION_RESULTS_XLS_URL,
)
from bond_market_overview.services.scrapers.bond_auctions.common import (
    ScrapedBondAuction,
)
from bond_market_overview.services.scrapers.bond_auctions.downloads import (
    download_mof_workbook,
    fetch_mof_calendar_page_html,
)
from bond_market_overview.services.scrapers.bond_auctions.mof import (
    list_mof_bond_auctions,
)
from bond_market_overview.services.scrapers.bond_auctions.schedules import (
    _list_mof_calendar_auctions_from_html,
)
from core.testing import MockResponse, read_file_content
from market_overview.models.common import LocationChoices


class TestMofBondAuctions(TestCase):
    """Test cases for MOF calendar HTML and Excel result scraping."""

    def setUp(self) -> None:
        """Clear MOF HTTP TTL caches so each test hits the mocks."""
        download_mof_workbook.cache_clear()
        fetch_mof_calendar_page_html.cache_clear()

    def test_list_mof_calendar_auctions_from_html(self) -> None:
        """
        GIVEN an MOF monthly calendar HTML page
        WHEN parsing scheduled auctions in April 2026
        THEN conventional JGB and T-bill rows are kept, including bare tenor
        labels without an issue number, and skipped types are dropped
        """
        html: str = read_file_content(
            file_path="bond_market_overview/tests/mock_web_data/bond_auctions/mof_calendar_apr_2026.html"
        ).decode(encoding="utf-8")

        result: list[ScrapedBondAuction] = _list_mof_calendar_auctions_from_html(
            html=html,
            start_date=date(year=2026, month=4, day=1),
            end_date=date(year=2026, month=4, day=30),
        )

        assert result == [
            ScrapedBondAuction(
                location=LocationChoices.JP,
                auction_date=date(year=2026, month=4, day=2),
                maturity_date=date(year=2036, month=4, day=2),
                security_identifier="JGB-10-year-382",
                announced_tenor_label="10-year",
                bond_type=BondAuctionBondTypeChoices.BOND,
                status=BondAuctionStatusChoices.SCHEDULED,
                announced_amount=None,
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
                location=LocationChoices.JP,
                auction_date=date(year=2026, month=4, day=3),
                maturity_date=date(year=2026, month=7, day=3),
                security_identifier="TBILL-1372",
                announced_tenor_label="3-month",
                bond_type=BondAuctionBondTypeChoices.ZERO_COUPON,
                status=BondAuctionStatusChoices.SCHEDULED,
                announced_amount=None,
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
                location=LocationChoices.JP,
                auction_date=date(year=2026, month=4, day=30),
                maturity_date=date(year=2028, month=4, day=30),
                security_identifier="JGB-2-year",
                announced_tenor_label="2-year",
                bond_type=BondAuctionBondTypeChoices.BOND,
                status=BondAuctionStatusChoices.SCHEDULED,
                announced_amount=None,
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

    @patch(
        target="bond_market_overview.services.scrapers.bond_auctions.mof.list_mof_calendar_auctions",
        return_value=[],
    )
    @patch(
        target="bond_market_overview.services.scrapers.bond_auctions.downloads.requests.get"
    )
    def test_list_mof_bond_auctions_results(
        self, mock_get: MagicMock, mock_list_calendar: MagicMock
    ) -> None:
        """
        GIVEN MOF JGB and T-bill result workbooks
        WHEN listing auctions for early April 2026
        THEN completed conventional auctions are returned with yen face values
        """
        jgb_bytes: bytes = read_file_content(
            file_path="bond_market_overview/tests/mock_web_data/bond_auctions/mof_jgb_sample.xls"
        )
        tbill_bytes: bytes = read_file_content(
            file_path="bond_market_overview/tests/mock_web_data/bond_auctions/mof_tbill_sample.xls"
        )

        def _mock_get(url: str, timeout: int = 120) -> MockResponse:
            if url == MOF_JGB_AUCTION_RESULTS_XLS_URL:
                return MockResponse(status_code=200, content=jgb_bytes, text="")
            if url == MOF_TBILL_AUCTION_RESULTS_XLS_URL:
                return MockResponse(status_code=200, content=tbill_bytes, text="")
            return MockResponse(status_code=404, content=b"", text="missing")

        mock_get.side_effect = _mock_get

        result: list[ScrapedBondAuction] = list_mof_bond_auctions(
            start_date=date(year=2026, month=4, day=2),
            end_date=date(year=2026, month=4, day=3),
        )

        assert (
            ScrapedBondAuction(
                location=LocationChoices.JP,
                auction_date=date(year=2026, month=4, day=2),
                maturity_date=date(year=2036, month=3, day=20),
                security_identifier="JGB-10-year-382",
                announced_tenor_label="10-year",
                bond_type=BondAuctionBondTypeChoices.BOND,
                status=BondAuctionStatusChoices.COMPLETED,
                announced_amount=26000.0 * 100_000_000.0,
                amount_bid=50460.0 * 100_000_000.0,
                amount_allotted=19672.0 * 100_000_000.0,
                stop_price=100.04,
                average_price=100.4,
                low_price=None,
                stop_out_rate_pct=2.395,
                realized_rate_pct=2.35,
                low_rate_pct=None,
                bid_to_cover=50460.0 / 19672.0,
                yield_tail_bps=(2.395 - 2.35) * 100.0,
            )
            in result
        )
        assert (
            ScrapedBondAuction(
                location=LocationChoices.JP,
                auction_date=date(year=2026, month=4, day=3),
                maturity_date=date(year=2026, month=7, day=6),
                security_identifier="TBILL-1372",
                announced_tenor_label="3-month",
                bond_type=BondAuctionBondTypeChoices.ZERO_COUPON,
                status=BondAuctionStatusChoices.COMPLETED,
                announced_amount=4_599_970_000_000.0,
                amount_bid=14_303_200_000_000.0,
                amount_allotted=3_596_170_000_000.0,
                stop_price=99.7805,
                average_price=99.7826,
                low_price=None,
                stop_out_rate_pct=0.8823,
                realized_rate_pct=0.8738000000000001,
                low_rate_pct=None,
                bid_to_cover=14_303_200_000_000.0 / 3_596_170_000_000.0,
                yield_tail_bps=(0.8823 - 0.8738000000000001) * 100.0,
            )
            in result
        )
