"""Tests for the Bank of Japan Flow of Funds bond-holder scraper."""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.test import TestCase

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderTypeChoices,
)
from bond_market_overview.services.config import BojBondHolderCodes
from bond_market_overview.services.scrapers.bond_holders.boj import (
    list_boj_ff_bond_holders,
)
from bond_market_overview.services.scrapers.bond_holders.common import (
    ScrapedBondHolder,
)
from core.testing import MockResponse, load_json_mock
from market_overview.models.common import LocationChoices


class TestBojFlowOfFundsBondHolders(TestCase):
    """Tests for Japanese holder parsing from the BoJ getDataCode API."""

    @patch.dict(
        in_dict=(
            "bond_market_overview.services.scrapers.bond_holders.boj."
            "BOJ_CODES_BY_HOLDER_TYPE"
        ),
        values={
            BondHolderTypeChoices.JP_BANK_OF_JAPAN: BojBondHolderCodes(
                bond_code="FOF_FFAS110A311",
                bill_code="FOF_FFAS110A310",
            ),
            BondHolderTypeChoices.JP_GENERAL_GOVERNMENT: BojBondHolderCodes(
                bond_code="FOF_FFAS420A311",
                bill_code="FOF_FFAS420A310",
            ),
            BondHolderTypeChoices.JP_SOCIAL_SECURITY_FUNDS: BojBondHolderCodes(
                bond_code="FOF_FFAS423A311",
                bill_code="FOF_FFAS423A310",
            ),
            BondHolderTypeChoices.JP_HOUSEHOLDS: BojBondHolderCodes(
                bond_code="FOF_FFAS430A311",
                bill_code=None,
            ),
        },
        clear=True,
    )
    @patch(
        target=("bond_market_overview.services.scrapers.bond_holders.boj.requests.get")
    )
    def test_list_boj_ff_bond_holders(self, mock_get: MagicMock) -> None:
        """
        GIVEN BoJ bond and bill stocks in 100 million yen, with social security nested in general government
        WHEN Japanese holder amounts are scraped from 2000 through 2000-Q1
        THEN amounts are absolute yen, bills and bonds stay separate, all is their sum, and general government excludes social security
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data=load_json_mock(
                file_path=(
                    "bond_market_overview/tests/mock_web_data/bond_holders/boj_ff.json"
                )
            ),
        ).mock

        scraped_bond_holders: list[ScrapedBondHolder] = list_boj_ff_bond_holders(
            start_date=date(year=2000, month=1, day=1),
            end_date=date(year=2000, month=3, day=31),
        )

        assert scraped_bond_holders == [
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_BANK_OF_JAPAN,
                instrument_type=BondHolderInstrumentTypeChoices.ALL,
                amount=Decimal(value="1200000000.00"),
            ),
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_BANK_OF_JAPAN,
                instrument_type=BondHolderInstrumentTypeChoices.BILL,
                amount=Decimal(value="200000000.00"),
            ),
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_BANK_OF_JAPAN,
                instrument_type=BondHolderInstrumentTypeChoices.BOND,
                amount=Decimal(value="1000000000.00"),
            ),
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_GENERAL_GOVERNMENT,
                instrument_type=BondHolderInstrumentTypeChoices.ALL,
                amount=Decimal(value="1500000000.00"),
            ),
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_GENERAL_GOVERNMENT,
                instrument_type=BondHolderInstrumentTypeChoices.BILL,
                amount=Decimal(value="300000000.00"),
            ),
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_GENERAL_GOVERNMENT,
                instrument_type=BondHolderInstrumentTypeChoices.BOND,
                amount=Decimal(value="1200000000.00"),
            ),
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_HOUSEHOLDS,
                instrument_type=BondHolderInstrumentTypeChoices.ALL,
                amount=Decimal(value="500000000.00"),
            ),
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_HOUSEHOLDS,
                instrument_type=BondHolderInstrumentTypeChoices.BOND,
                amount=Decimal(value="500000000.00"),
            ),
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_SOCIAL_SECURITY_FUNDS,
                instrument_type=BondHolderInstrumentTypeChoices.ALL,
                amount=Decimal(value="900000000.00"),
            ),
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_SOCIAL_SECURITY_FUNDS,
                instrument_type=BondHolderInstrumentTypeChoices.BILL,
                amount=Decimal(value="100000000.00"),
            ),
            ScrapedBondHolder(
                location=LocationChoices.JP,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.JP_SOCIAL_SECURITY_FUNDS,
                instrument_type=BondHolderInstrumentTypeChoices.BOND,
                amount=Decimal(value="800000000.00"),
            ),
        ]
