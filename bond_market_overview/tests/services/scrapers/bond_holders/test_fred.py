"""Tests for the FRED Z.1 bond-holder scraper."""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderTypeChoices,
)
from bond_market_overview.services.config import FRED_SERIES_ID_BY_HOLDER_TYPE
from bond_market_overview.services.scrapers.bond_holders.common import (
    ScrapedBondHolder,
)
from bond_market_overview.services.scrapers.bond_holders.fred import (
    list_fred_z1_bond_holders,
)
from core.testing import MockResponse, load_json_mock
from market_overview.models.common import LocationChoices


class TestFredZ1BondHolders(TestCase):
    """Tests for US Treasury holder parsing from FRED."""

    def test_fred_series_map_excludes_discrepancy(self) -> None:
        """
        GIVEN the FRED holder series map
        WHEN the stored US leaves are checked
        THEN the statistical discrepancy series is absent and the Fed id is kept
        """
        assert "BOGZ1LM903061103Q" not in set(FRED_SERIES_ID_BY_HOLDER_TYPE.values())
        assert (
            FRED_SERIES_ID_BY_HOLDER_TYPE[BondHolderTypeChoices.US_FEDERAL_RESERVE]
            == "BOGZ1LM713061103Q"
        )
        assert (
            FRED_SERIES_ID_BY_HOLDER_TYPE[BondHolderTypeChoices.US_REST_OF_WORLD]
            == "BOGZ1LM263061105Q"
        )

    @override_settings(FRED_API_KEY="test-key")
    @patch.dict(
        in_dict=(
            "bond_market_overview.services.scrapers.bond_holders.fred."
            "FRED_SERIES_ID_BY_HOLDER_TYPE"
        ),
        values={
            BondHolderTypeChoices.US_FEDERAL_RESERVE: "BOGZ1LM713061103Q",
        },
        clear=True,
    )
    @patch(
        target=("bond_market_overview.services.scrapers.bond_holders.fred.requests.get")
    )
    def test_list_fred_z1_bond_holders(self, mock_get: MagicMock) -> None:
        """
        GIVEN FRED observations in millions of dollars from 1999 and 2000
        WHEN US holder amounts are scraped from 2000 through 2000
        THEN only the 2000-Q1 amount is kept, in absolute dollars, as all securities
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data=load_json_mock(
                file_path=(
                    "bond_market_overview/tests/mock_web_data/bond_holders/"
                    "fred_observations.json"
                )
            ),
        ).mock

        scraped_bond_holders: list[ScrapedBondHolder] = list_fred_z1_bond_holders(
            start_date=date(year=2000, month=1, day=1),
            end_date=date(year=2000, month=12, day=31),
        )

        assert scraped_bond_holders == [
            ScrapedBondHolder(
                location=LocationChoices.US,
                reference_date=date(year=2000, month=3, day=31),
                holder_type=BondHolderTypeChoices.US_FEDERAL_RESERVE,
                instrument_type=BondHolderInstrumentTypeChoices.ALL,
                amount=Decimal(value="2500000.00"),
            )
        ]
