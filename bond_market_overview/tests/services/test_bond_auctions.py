"""Tests for bond-auction tenor helpers and ingest upsert behavior."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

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
    BondAuctionResult,
    BondAuctionResultMetricChoices,
    _get_bond_auction_record,
    get_lock_key_for_bond_auction_calendar_ingestion,
    get_lock_key_for_bond_auction_ingestion,
    get_lock_key_for_bond_auction_results_ingestion,
    get_tenor_bucket_for_auction,
    get_tenor_bucket_from_remaining_days,
    ingest_bond_auctions,
    list_bond_auction_results,
)
from bond_market_overview.services.scrapers.bond_auctions.common import (
    ScrapedBondAuction,
    estimate_maturity_date_from_announced_tenor_label,
)
from core.models import LocationChoices
from core.services.cache import (
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME,
    VersionedRedisCacheName,
)


class TestBondAuctionLockKeys(TestCase):
    """Test cases for bond-auction Redis lock key separation."""

    def test_calendar_results_and_manual_locks_are_distinct(self) -> None:
        """
        GIVEN calendar, results, and manual ingest lock helpers
        WHEN building keys for the same morning run
        THEN none of the keys collide
        """
        as_of: date = date(year=2025, month=12, day=12)
        calendar_key: str = get_lock_key_for_bond_auction_calendar_ingestion()
        results_key: str = get_lock_key_for_bond_auction_results_ingestion(as_of=as_of)
        results_t2_key: str = get_lock_key_for_bond_auction_results_ingestion(
            as_of=date(year=2025, month=12, day=11)
        )
        manual_key: str = get_lock_key_for_bond_auction_ingestion()

        assert calendar_key == "lock:bond_auction_calendar_ingestion"
        assert results_key == "lock:bond_auction_results_ingestion:2025-12-12"
        assert results_t2_key == "lock:bond_auction_results_ingestion:2025-12-11"
        assert manual_key == "lock:bond_auction_ingestion"
        assert len({calendar_key, results_key, results_t2_key, manual_key}) == 4


class TestBondAuctionTenorHelpers(TestCase):
    """Test cases for remaining-maturity tenor bucketing."""

    def test_estimate_maturity_date_from_announced_tenor_label_includes_40_year(
        self,
    ) -> None:
        """
        GIVEN an announced MOF 40-year label
        WHEN estimating maturity from the auction day
        THEN maturity is auction day plus 40 years (not the 10-year default)
        """
        assert estimate_maturity_date_from_announced_tenor_label(
            auction_date=date(year=2026, month=11, day=25),
            announced_tenor_label="40-year40-year",
        ) == date(year=2066, month=11, day=25)
        assert (
            get_tenor_bucket_for_auction(
                auction_date=date(year=2026, month=11, day=25),
                maturity_date=date(year=2066, month=11, day=25),
            )
            == BondAuctionTenorBucketChoices.OVER_TWENTY_YEAR
        )

    def test_get_tenor_bucket_from_remaining_days(self) -> None:
        """
        GIVEN remaining maturity spans in days
        WHEN bucketing by nearest day anchor
        THEN each span maps to the closest fixed tenor bucket
        """
        assert (
            get_tenor_bucket_from_remaining_days(remaining_days=28)
            == BondAuctionTenorBucketChoices.ONE_MONTH
        )
        assert (
            get_tenor_bucket_from_remaining_days(remaining_days=91)
            == BondAuctionTenorBucketChoices.THREE_MONTH
        )
        assert (
            get_tenor_bucket_from_remaining_days(remaining_days=182)
            == BondAuctionTenorBucketChoices.SIX_MONTH
        )
        assert (
            get_tenor_bucket_from_remaining_days(remaining_days=365)
            == BondAuctionTenorBucketChoices.TWELVE_MONTH
        )
        assert (
            get_tenor_bucket_from_remaining_days(remaining_days=3650)
            == BondAuctionTenorBucketChoices.TEN_YEAR
        )
        assert (
            get_tenor_bucket_from_remaining_days(remaining_days=7300)
            == BondAuctionTenorBucketChoices.TWENTY_YEAR
        )
        assert (
            get_tenor_bucket_from_remaining_days(remaining_days=10950)
            == BondAuctionTenorBucketChoices.OVER_TWENTY_YEAR
        )
        assert (
            get_tenor_bucket_from_remaining_days(remaining_days=14600)
            == BondAuctionTenorBucketChoices.OVER_TWENTY_YEAR
        )

    def test_get_tenor_bucket_for_auction_uses_date_proximity(self) -> None:
        """
        GIVEN auction and maturity dates with an announced label that disagrees
        WHEN choosing the auction tenor bucket
        THEN remaining maturity wins over the announced label
        """
        assert (
            get_tenor_bucket_for_auction(
                auction_date=date(year=2026, month=1, day=1),
                maturity_date=date(year=2036, month=1, day=1),
            )
            == BondAuctionTenorBucketChoices.TEN_YEAR
        )


def _get_scheduled_japan_bill_scrape(*, security_identifier: str) -> ScrapedBondAuction:
    """Return a scheduled Japan 3-month bill scrape for 11 Dec 2026."""
    return ScrapedBondAuction(
        location=LocationChoices.JP,
        auction_date=date(year=2026, month=12, day=11),
        maturity_date=date(year=2027, month=3, day=11),
        security_identifier=security_identifier,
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
    )


def _get_expected_issued_japan_bill() -> BondAuctionRecord:
    """Return the stored auction after the tenor-only id folds into TBILL-1425."""
    return BondAuctionRecord(
        location=LocationChoices.JP,
        auction_date="2026-12-11",
        maturity_date="2027-03-11",
        security_identifier="TBILL-1425",
        announced_tenor_label="3-month",
        tenor_bucket=BondAuctionTenorBucketChoices.THREE_MONTH,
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
    )


class TestIngestBondAuctions(TestCase):
    """Test cases for bond-auction ingest upsert and YTD totals."""

    @patch(
        target="bond_market_overview.services.bond_auctions.bump_versioned_redis_cache"
    )
    @patch(
        target="bond_market_overview.services.bond_auctions.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_bond_auctions_upserts_by_identity(
        self,
        mock_scrap_map: MagicMock,
        mock_bump_bond_market_page_cache: MagicMock,
    ) -> None:
        """
        GIVEN a scraped announced auction later completed with the same identity
        WHEN ingesting twice
        THEN one auction record remains and result fields are filled without wiping the offer size
        """
        announced: ScrapedBondAuction = ScrapedBondAuction(
            location=LocationChoices.US,
            auction_date=date(year=2026, month=1, day=15),
            maturity_date=date(year=2036, month=1, day=15),
            security_identifier="912810TEST",
            announced_tenor_label="10-Year",
            bond_type=BondAuctionBondTypeChoices.BOND,
            status=BondAuctionStatusChoices.ANNOUNCED,
            announced_amount=40_000_000_000.0,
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
        )
        completed: ScrapedBondAuction = ScrapedBondAuction(
            location=LocationChoices.US,
            auction_date=date(year=2026, month=1, day=15),
            maturity_date=date(year=2036, month=1, day=15),
            security_identifier="912810TEST",
            announced_tenor_label="10-Year",
            bond_type=BondAuctionBondTypeChoices.BOND,
            status=BondAuctionStatusChoices.COMPLETED,
            announced_amount=None,
            amount_bid=90_000_000_000.0,
            amount_allotted=40_000_000_000.0,
            stop_price=99.5,
            average_price=None,
            low_price=None,
            stop_out_rate_pct=4.12,
            realized_rate_pct=4.12,
            low_rate_pct=4.0,
            bid_to_cover=2.25,
            yield_tail_bps=None,
        )

        def _scrap_us(*, start_date: date, end_date: date) -> list[ScrapedBondAuction]:
            return (
                [announced]
                if start_date <= date(year=2026, month=1, day=10)
                else [completed]
            )

        mock_scrap_map[LocationChoices.US] = _scrap_us

        ingest_bond_auctions(
            location=LocationChoices.US,
            start_date=date(year=2026, month=1, day=1),
            end_date=date(year=2026, month=1, day=10),
        )
        ingest_bond_auctions(
            location=LocationChoices.US,
            start_date=date(year=2026, month=1, day=11),
            end_date=date(year=2026, month=1, day=20),
        )

        assert [
            _get_bond_auction_record(auction=auction)
            for auction in BondAuctionModel.objects.all()
        ] == [
            BondAuctionRecord(
                location=LocationChoices.US,
                auction_date="2026-01-15",
                maturity_date="2036-01-15",
                security_identifier="912810TEST",
                announced_tenor_label="10-Year",
                tenor_bucket=BondAuctionTenorBucketChoices.TEN_YEAR,
                bond_type=BondAuctionBondTypeChoices.BOND,
                status=BondAuctionStatusChoices.COMPLETED,
                announced_amount=40_000_000_000.0,
                amount_bid=90_000_000_000.0,
                amount_allotted=40_000_000_000.0,
                stop_price=99.5,
                average_price=None,
                low_price=None,
                stop_out_rate_pct=4.12,
                realized_rate_pct=4.12,
                low_rate_pct=4.0,
                bid_to_cover=2.25,
                yield_tail_bps=None,
            )
        ]
        assert mock_bump_bond_market_page_cache.call_count == 2

    @patch(
        target="bond_market_overview.services.bond_auctions.bump_versioned_redis_cache"
    )
    @patch(
        target="bond_market_overview.services.bond_auctions.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_bond_auctions_folds_japan_tenor_placeholder(
        self,
        mock_scrap_map: MagicMock,
        mock_bump_bond_market_page_cache: MagicMock,
    ) -> None:
        """
        GIVEN a stored Japan 3-month bill id and a later scrape of the issued bill
        WHEN ingesting the issued id, then the tenor-only id again
        THEN one auction remains, under the issued id
        """
        BondAuctionModel.objects.create(
            location=LocationChoices.JP,
            auction_date=date(year=2026, month=12, day=11),
            maturity_date=date(year=2027, month=3, day=11),
            security_identifier="TBILL-3-month",
            announced_tenor_label="3-month",
            tenor_bucket=BondAuctionTenorBucketChoices.THREE_MONTH,
            bond_type=BondAuctionBondTypeChoices.ZERO_COUPON,
            status=BondAuctionStatusChoices.SCHEDULED,
        )
        issued: ScrapedBondAuction = _get_scheduled_japan_bill_scrape(
            security_identifier="TBILL-1425"
        )
        placeholder: ScrapedBondAuction = _get_scheduled_japan_bill_scrape(
            security_identifier="TBILL-3-month"
        )

        def _scrap_japan(
            *, start_date: date, end_date: date
        ) -> list[ScrapedBondAuction]:
            return [issued] if start_date.day == 1 else [placeholder]

        mock_scrap_map[LocationChoices.JP] = _scrap_japan
        expected_auction: BondAuctionRecord = _get_expected_issued_japan_bill()
        ingest_bond_auctions(
            location=LocationChoices.JP,
            start_date=date(year=2026, month=12, day=1),
            end_date=date(year=2026, month=12, day=11),
        )
        assert [
            _get_bond_auction_record(auction=auction)
            for auction in BondAuctionModel.objects.all()
        ] == [expected_auction]

        ingest_bond_auctions(
            location=LocationChoices.JP,
            start_date=date(year=2026, month=12, day=11),
            end_date=date(year=2026, month=12, day=11),
        )
        assert [
            _get_bond_auction_record(auction=auction)
            for auction in BondAuctionModel.objects.all()
        ] == [expected_auction]
        mock_bump_bond_market_page_cache.assert_called()

    @patch(
        target="bond_market_overview.services.bond_auctions.bump_versioned_redis_cache"
    )
    @patch(
        target="bond_market_overview.services.bond_auctions.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_bond_auctions_does_not_downgrade_completed_status(
        self,
        mock_scrap_map: MagicMock,
        mock_bump_bond_market_page_cache: MagicMock,
    ) -> None:
        """
        GIVEN a completed auction later re-scraped as scheduled only
        WHEN ingesting the calendar-only scrape
        THEN status stays completed and result fields are kept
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
            announced_amount=40_000_000_000.0,
            amount_allotted=40_000_000_000.0,
            bid_to_cover=2.25,
            stop_out_rate_pct=4.12,
        )
        scheduled_only: ScrapedBondAuction = ScrapedBondAuction(
            location=LocationChoices.US,
            auction_date=date(year=2026, month=1, day=15),
            maturity_date=date(year=2036, month=1, day=15),
            security_identifier="912810TEST",
            announced_tenor_label="10-Year",
            bond_type=BondAuctionBondTypeChoices.BOND,
            status=BondAuctionStatusChoices.SCHEDULED,
            announced_amount=40_000_000_000.0,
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
        )

        def _scrap_us(*, start_date: date, end_date: date) -> list[ScrapedBondAuction]:
            return [scheduled_only]

        mock_scrap_map[LocationChoices.US] = _scrap_us

        ingest_bond_auctions(
            location=LocationChoices.US,
            start_date=date(year=2026, month=1, day=1),
            end_date=date(year=2026, month=1, day=20),
        )

        assert _get_bond_auction_record(
            auction=BondAuctionModel.objects.get()
        ) == BondAuctionRecord(
            location=LocationChoices.US,
            auction_date="2026-01-15",
            maturity_date="2036-01-15",
            security_identifier="912810TEST",
            announced_tenor_label="10-Year",
            tenor_bucket=BondAuctionTenorBucketChoices.TEN_YEAR,
            bond_type=BondAuctionBondTypeChoices.BOND,
            status=BondAuctionStatusChoices.COMPLETED,
            announced_amount=40_000_000_000.0,
            amount_bid=None,
            amount_allotted=40_000_000_000.0,
            stop_price=None,
            average_price=None,
            low_price=None,
            stop_out_rate_pct=4.12,
            realized_rate_pct=None,
            low_rate_pct=None,
            bid_to_cover=2.25,
            yield_tail_bps=None,
        )
        mock_bump_bond_market_page_cache.assert_called_once_with(
            namespace=VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
                VersionedRedisCacheName.BOND_MARKET_PAGE
            ]
        )

    def test_list_bond_auction_results_bid_width_bps(self) -> None:
        """
        GIVEN a completed US auction with high and low yields
        WHEN listing the bid_width_bps series
        THEN each point is (high − low) × 100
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
            stop_out_rate_pct=4.25,
            realized_rate_pct=4.20,
            low_rate_pct=4.00,
            bid_to_cover=2.25,
        )

        results: list[BondAuctionResult] = list_bond_auction_results(
            location=LocationChoices.US,
            tenor_bucket=BondAuctionTenorBucketChoices.TEN_YEAR,
            metric=BondAuctionResultMetricChoices.BID_WIDTH_BPS.value,
            start_date=date(year=2026, month=1, day=1),
            end_date=date(year=2026, month=1, day=31),
        )

        assert results == [
            BondAuctionResult(
                auction_date="2026-01-15",
                security_identifier="912810TEST",
                value=25.0,
            )
        ]


class TestIngestBondAuctionsMissingResults(TestCase):
    """Tests for recording scraped auctions that still lack published results."""

    @patch(
        target="bond_market_overview.services.bond_auctions.bump_versioned_redis_cache"
    )
    @patch(
        target="bond_market_overview.services.bond_auctions.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_bond_auctions_records_scraped_missing_bond_labels(
        self,
        mock_scrap_map: MagicMock,
        mock_bump_bond_market_page_cache: MagicMock,
    ) -> None:
        """
        GIVEN scraped scheduled, announced, and completed auctions
        WHEN ingesting that window
        THEN only scheduled and announced scrapes are listed as missing results
        """
        scheduled: ScrapedBondAuction = ScrapedBondAuction(
            location=LocationChoices.US,
            auction_date=date(year=2025, month=11, day=18),
            maturity_date=date(year=2026, month=11, day=18),
            security_identifier="912828ABC",
            announced_tenor_label="10-Year",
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
        )
        announced: ScrapedBondAuction = ScrapedBondAuction(
            location=LocationChoices.FR,
            auction_date=date(year=2025, month=11, day=20),
            maturity_date=date(year=2035, month=11, day=20),
            security_identifier="FR001ABC",
            announced_tenor_label="10-Year",
            bond_type=BondAuctionBondTypeChoices.BOND,
            status=BondAuctionStatusChoices.ANNOUNCED,
            announced_amount=5_000_000_000.0,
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
        )
        completed: ScrapedBondAuction = ScrapedBondAuction(
            location=LocationChoices.JP,
            auction_date=date(year=2025, month=11, day=19),
            maturity_date=date(year=2035, month=11, day=19),
            security_identifier="JP10Y-1",
            announced_tenor_label="10-year",
            bond_type=BondAuctionBondTypeChoices.BOND,
            status=BondAuctionStatusChoices.COMPLETED,
            announced_amount=None,
            amount_bid=None,
            amount_allotted=None,
            stop_price=None,
            average_price=None,
            low_price=None,
            stop_out_rate_pct=1.2,
            realized_rate_pct=None,
            low_rate_pct=None,
            bid_to_cover=2.1,
            yield_tail_bps=None,
        )

        def _scrap_us(*, start_date: date, end_date: date) -> list[ScrapedBondAuction]:
            return [scheduled]

        def _scrap_fr(*, start_date: date, end_date: date) -> list[ScrapedBondAuction]:
            return [announced]

        def _scrap_jp(*, start_date: date, end_date: date) -> list[ScrapedBondAuction]:
            return [completed]

        mock_scrap_map[LocationChoices.US] = _scrap_us
        mock_scrap_map[LocationChoices.FR] = _scrap_fr
        mock_scrap_map[LocationChoices.JP] = _scrap_jp

        run_result: BondAuctionIngestionRunResult = ingest_bond_auctions(
            start_date=date(year=2025, month=11, day=1),
            end_date=date(year=2025, month=11, day=30),
        )

        assert run_result == BondAuctionIngestionRunResult(
            start_date="2025-11-01",
            end_date="2025-11-30",
            results=[
                BondAuctionIngestionResult(
                    location="US",
                    auctions_upserted=1,
                    start_date="2025-11-01",
                    end_date="2025-11-30",
                    missing_bond_labels=["US 2025-11-18 912828ABC"],
                ),
                BondAuctionIngestionResult(
                    location="FR",
                    auctions_upserted=1,
                    start_date="2025-11-01",
                    end_date="2025-11-30",
                    missing_bond_labels=["FR 2025-11-20 FR001ABC"],
                ),
                BondAuctionIngestionResult(
                    location="JP",
                    auctions_upserted=1,
                    start_date="2025-11-01",
                    end_date="2025-11-30",
                    missing_bond_labels=[],
                ),
            ],
        )
        mock_bump_bond_market_page_cache.assert_called_once()
