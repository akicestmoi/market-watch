"""Tests for bond-holder list and ingest services."""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.test import TestCase

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderModel,
    BondHolderTypeChoices,
    BondHolderUpdateLogModel,
)
from bond_market_overview.services.bond_holders import (
    BondHolderRecord,
    ingest_bond_holders,
    list_bond_holders,
)
from bond_market_overview.services.scrapers.bond_holders.common import (
    ScrapedBondHolder,
)
from core.services.locks import ResourceLocked
from market_overview.models.common import LocationChoices


class TestListBondHolders(TestCase):
    """Tests for listing stored bond-holder amounts."""

    def test_list_bond_holders_filters_and_orders(self) -> None:
        """
        GIVEN stored holders across locations, instruments, and quarters
        WHEN list_bond_holders runs with location, instrument, and date filters
        THEN only the matching amounts are returned in stable order
        """
        BondHolderModel.objects.create(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=3, day=31),
            holder_type=BondHolderTypeChoices.US_FEDERAL_RESERVE,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="10.00"),
        )
        BondHolderModel.objects.create(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=6, day=30),
            holder_type=BondHolderTypeChoices.US_REST_OF_WORLD,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="20.50"),
        )
        BondHolderModel.objects.create(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=6, day=30),
            holder_type=BondHolderTypeChoices.US_FEDERAL_RESERVE,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="30.00"),
        )
        BondHolderModel.objects.create(
            location=LocationChoices.FR,
            reference_date=date(year=2026, month=6, day=30),
            holder_type=BondHolderTypeChoices.FR_BANQUE_DE_FRANCE,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="40.00"),
        )
        BondHolderModel.objects.create(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=6, day=30),
            holder_type=BondHolderTypeChoices.US_FEDERAL_RESERVE,
            instrument_type=BondHolderInstrumentTypeChoices.BILL,
            amount=Decimal(value="50.00"),
        )

        holders: list[BondHolderRecord] = list_bond_holders(
            location=LocationChoices.US,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            start_date=date(year=2026, month=4, day=1),
            end_date=date(year=2026, month=6, day=30),
        )

        assert holders == [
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


class TestIngestBondHolders(TestCase):
    """Tests for locked and repeated bond-holder ingests."""

    @patch(
        target="bond_market_overview.services.bond_holders.bump_versioned_redis_cache"
    )
    @patch(target="bond_market_overview.services.bond_holders.acquire_redis_lock")
    def test_ingest_bond_holders_when_locked(
        self,
        mock_acquire: MagicMock,
        mock_bump_bond_market_page_cache: MagicMock,
    ) -> None:
        """
        GIVEN the bond-holder ingest lock is already held
        WHEN ingest_bond_holders runs
        THEN ResourceLocked is raised and nothing is stored
        """
        mock_acquire.side_effect = ResourceLocked(
            detail="Bond holder ingestion already in progress."
        )

        try:
            ingest_bond_holders(
                location=LocationChoices.US,
                start_date=date(year=2026, month=4, day=1),
                end_date=date(year=2026, month=6, day=30),
            )
        except ResourceLocked as error:
            assert str(error.detail) == "Bond holder ingestion already in progress."
        else:
            raise AssertionError("ResourceLocked was not raised.")
        assert BondHolderModel.objects.count() == 0
        mock_bump_bond_market_page_cache.assert_not_called()

    @patch(
        target="bond_market_overview.services.bond_holders.bump_versioned_redis_cache"
    )
    @patch(
        target=(
            "bond_market_overview.services.bond_holders."
            "_list_scraped_bond_holders_for_location"
        )
    )
    @patch(target="bond_market_overview.services.bond_holders.acquire_redis_lock")
    def test_ingest_bond_holders_overwrites_revisions(
        self,
        mock_acquire: MagicMock,
        mock_scrape: MagicMock,
        mock_bump_bond_market_page_cache: MagicMock,
    ) -> None:
        """
        GIVEN the same holder amount scraped three times, with one revision
        WHEN ingest_bond_holders runs each time
        THEN one stored amount remains and only the changed amount is logged
        """
        mock_acquire.return_value.__enter__.return_value = True
        first_amount: ScrapedBondHolder = ScrapedBondHolder(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=6, day=30),
            holder_type=BondHolderTypeChoices.US_FEDERAL_RESERVE,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="10.00"),
        )
        revised_amount: ScrapedBondHolder = ScrapedBondHolder(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=6, day=30),
            holder_type=BondHolderTypeChoices.US_FEDERAL_RESERVE,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="20.00"),
        )
        mock_scrape.side_effect = [
            [first_amount],
            [revised_amount],
            [revised_amount],
        ]
        ingest_bond_holders(
            location=LocationChoices.US,
            start_date=date(year=2026, month=4, day=1),
            end_date=date(year=2026, month=6, day=30),
        )
        ingest_bond_holders(
            location=LocationChoices.US,
            start_date=date(year=2026, month=4, day=1),
            end_date=date(year=2026, month=6, day=30),
        )
        ingest_bond_holders(
            location=LocationChoices.US,
            start_date=date(year=2026, month=4, day=1),
            end_date=date(year=2026, month=6, day=30),
        )

        stored_holders: list[BondHolderModel] = list(BondHolderModel.objects.all())
        assert len(stored_holders) == 1
        # The ingest stored one holder, so index 0 is that revised amount.
        stored_holder: BondHolderModel = stored_holders[0]
        assert stored_holder.amount == Decimal(value="20.00")
        log_texts: list[str] = [
            update_log.logs for update_log in BondHolderUpdateLogModel.objects.all()
        ]
        assert log_texts == [
            "Automated bond holder update. Updated amount from 10.00 to 20.00."
        ]
        assert mock_bump_bond_market_page_cache.call_count == 3
