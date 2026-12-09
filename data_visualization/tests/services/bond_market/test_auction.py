"""Tests for Bond Auction page payload assembly."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from bond_market_overview.models.bond_auctions import BondAuctionTenorBucketChoices
from bond_market_overview.services.bond_auctions import (
    BondAuctionRecord,
    BondAuctionResult,
)
from core.models import LocationChoices
from data_visualization.services.bond_market.auction import (
    BondAuctionPageData,
    _BondAuctionDayResult,
    _BondAuctionLatestByTenor,
    _BondAuctionResultSeries,
    _BondAuctionResultSeriesPoint,
    _BondAuctionResultValues,
)
from data_visualization.services.bond_market.page import get_bond_auction_page_payload


class TestGetBondAuctionPageData(TestCase):
    """Test cases for get_bond_auction_page_payload."""

    @patch(
        target="data_visualization.services.bond_market.page.set_cached_visualization_page"
    )
    @patch(
        target="data_visualization.services.bond_market.page.get_cached_visualization_page"
    )
    @patch(
        target="data_visualization.services.bond_market.auction.list_bond_auction_results"
    )
    @patch(
        target="data_visualization.services.bond_market.auction.list_latest_completed_bond_auctions_by_tenor"
    )
    @patch(
        target="data_visualization.services.bond_market.auction.get_previous_completed_bond_auction_for_tenor"
    )
    @patch(
        target="data_visualization.services.bond_market.auction.list_bond_auctions_on_date"
    )
    def test_get_bond_auction_page_payload(
        self,
        mock_day_results: MagicMock,
        mock_previous_for_tenor: MagicMock,
        mock_latest_by_tenor: MagicMock,
        mock_results: MagicMock,
        mock_get_cached_visualization_page: MagicMock,
        mock_set_cached_visualization_page: MagicMock,
    ) -> None:
        """
        GIVEN domain day results with a same-tenor prior, tenor cards, and series points
        WHEN assembling the Bond Auction page payload
        THEN each day row carries its prior and BTC / bid-width series cover every tenor
        """
        mock_get_cached_visualization_page.return_value = None
        sample_record: BondAuctionRecord = BondAuctionRecord(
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
            average_price=99.5,
            low_price=None,
            stop_out_rate_pct=4.1,
            realized_rate_pct=4.1,
            low_rate_pct=4.0,
            bid_to_cover=2.2,
            yield_tail_bps=None,
        )
        prior_record: BondAuctionRecord = BondAuctionRecord(
            location="US",
            auction_date="2026-01-08",
            maturity_date="2036-01-15",
            security_identifier="912810PRIOR",
            announced_tenor_label="10-Year",
            tenor_bucket="10Y",
            bond_type="BOND",
            status="COMPLETED",
            announced_amount=38.0,
            amount_bid=80.0,
            amount_allotted=38.0,
            stop_price=99.4,
            average_price=99.4,
            low_price=None,
            stop_out_rate_pct=4.0,
            realized_rate_pct=4.0,
            low_rate_pct=3.9,
            bid_to_cover=2.1,
            yield_tail_bps=None,
        )
        mock_day_results.return_value = [sample_record]
        mock_previous_for_tenor.return_value = prior_record
        mock_latest_by_tenor.return_value = [sample_record]
        mock_results.return_value = [
            BondAuctionResult(
                auction_date="2026-01-15",
                security_identifier="912810TEST",
                value=2.2,
            )
        ]

        result: BondAuctionPageData = get_bond_auction_page_payload(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=1, day=15),
        )

        assert result == BondAuctionPageData(
            location="US",
            reference_date="2026-01-15",
            day_results=[
                _BondAuctionDayResult(
                    auction_date="2026-01-15",
                    security_identifier="912810TEST",
                    announced_tenor_label="10-Year",
                    tenor_bucket="10Y",
                    bond_type="BOND",
                    status="COMPLETED",
                    announced_amount=40.0,
                    amount_bid=90.0,
                    amount_allotted=40.0,
                    bid_to_cover=2.2,
                    stop_price=99.5,
                    average_price=99.5,
                    low_price=None,
                    stop_out_rate_pct=4.1,
                    realized_rate_pct=4.1,
                    low_rate_pct=4.0,
                    yield_tail_bps=None,
                    maturity_date="2036-01-15",
                    prior=_BondAuctionResultValues(
                        auction_date="2026-01-08",
                        security_identifier="912810PRIOR",
                        announced_tenor_label="10-Year",
                        tenor_bucket="10Y",
                        bond_type="BOND",
                        status="COMPLETED",
                        announced_amount=38.0,
                        amount_bid=80.0,
                        amount_allotted=38.0,
                        bid_to_cover=2.1,
                        stop_price=99.4,
                        average_price=99.4,
                        low_price=None,
                        stop_out_rate_pct=4.0,
                        realized_rate_pct=4.0,
                        low_rate_pct=3.9,
                        yield_tail_bps=None,
                        maturity_date="2036-01-15",
                    ),
                )
            ],
            latest_by_tenor=[
                _BondAuctionLatestByTenor(
                    auction_date="2026-01-15",
                    security_identifier="912810TEST",
                    announced_tenor_label="10-Year",
                    tenor_bucket="10Y",
                    bond_type="BOND",
                    announced_amount=40.0,
                    amount_bid=90.0,
                    amount_allotted=40.0,
                    bid_to_cover=2.2,
                    stop_price=99.5,
                    average_price=99.5,
                    stop_out_rate_pct=4.1,
                    realized_rate_pct=4.1,
                    low_rate_pct=4.0,
                    yield_tail_bps=None,
                    maturity_date="2036-01-15",
                )
            ],
            result_series=[
                _BondAuctionResultSeries(
                    metric=metric,
                    tenor_bucket=tenor,
                    points=[
                        _BondAuctionResultSeriesPoint(
                            auction_date="2026-01-15",
                            security_identifier="912810TEST",
                            value=2.2,
                        )
                    ],
                )
                for tenor, _label in BondAuctionTenorBucketChoices.choices
                for metric in ("bid_to_cover", "bid_width_bps")
            ],
            tenor_buckets=[
                "1M",
                "3M",
                "6M",
                "12M",
                "2Y",
                "3Y",
                "5Y",
                "7Y",
                "10Y",
                "20Y",
                ">20Y",
            ],
        )
        mock_previous_for_tenor.assert_called_once_with(
            location=LocationChoices.US,
            tenor_bucket="10Y",
            before=date(year=2026, month=1, day=15),
        )
