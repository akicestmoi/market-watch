"""Tests for the Banque de France DET2 bond-holder scraper."""

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.test import TestCase

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderTypeChoices,
)
from bond_market_overview.services.config import (
    DET2_HOLDER_SERIES_BY_HOLDER_TYPE,
    Det2HolderSeries,
)
from bond_market_overview.services.scrapers.bond_holders.bdf import (
    list_bdf_det2_bond_holders,
)
from bond_market_overview.services.scrapers.bond_holders.common import (
    ScrapedBondHolder,
)
from core.testing import MockResponse, read_file_content
from market_overview.models.common import LocationChoices

_FIXTURE_DIRECTORY: str = "bond_market_overview/tests/mock_web_data/bond_holders"


def _read_fixture(*, file_name: str) -> str:
    """Read one DET2 fixture as text."""
    return read_file_content(file_path=f"{_FIXTURE_DIRECTORY}/{file_name}").decode(
        encoding="utf-8"
    )


def _csv_for_det2_url(
    *,
    url: str,
    headers: dict[str, str],
    timeout: int,
) -> MagicMock:
    """Return the fixture that matches the DET2 series key in the URL."""
    # Usage of dict: HTTP header names passed to requests.get.
    bill_csv: str = _read_fixture(file_name="det2_bill.csv")
    bond_csv: str = _read_fixture(file_name="det2_bond.csv")
    all_csv: str = _read_fixture(file_name="det2_all.csv")
    missing_csv: str = _read_fixture(file_name="det2_missing.txt")
    csv_by_series_suffix: dict[str, str] = {
        ".S121.N.L.LE.F3.S._Z.XDC._T.M.V.N._T": bill_csv,
        ".S121.N.L.LE.F3.L._Z.XDC._T.M.V.N._T": bond_csv,
        ".S121.N.L.LE.F3.T._Z.XDC._T.M.V.N._T": missing_csv,
        ".S1.N.L.LE.F3.S._Z.XDC._T.M.V.N._T": bill_csv,
        ".S1.N.L.LE.F3.L._Z.XDC._T.M.V.N._T": bond_csv,
        ".S1.N.L.LE.F3.T._Z.XDC._T.M.V.N._T": all_csv,
    }
    # Usage of dict: keys are DET2 series-key suffixes; values are fixture CSV text.
    series_suffix: str
    csv_text: str
    for series_suffix, csv_text in csv_by_series_suffix.items():
        if url.endswith(series_suffix):
            return MockResponse(status_code=200, text=csv_text).mock
    return MockResponse(status_code=404, text="missing").mock


def _get_expected_det2_bond_holders() -> list[ScrapedBondHolder]:
    """Return the scaled 2026-Q2 amounts the DET2 fixtures should produce."""
    reference_date: date = date(year=2026, month=6, day=30)
    return [
        ScrapedBondHolder(
            location=LocationChoices.FR,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.FR_BANQUE_DE_FRANCE,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="400000.00"),
        ),
        ScrapedBondHolder(
            location=LocationChoices.FR,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.FR_BANQUE_DE_FRANCE,
            instrument_type=BondHolderInstrumentTypeChoices.BILL,
            amount=Decimal(value="100000.00"),
        ),
        ScrapedBondHolder(
            location=LocationChoices.FR,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.FR_BANQUE_DE_FRANCE,
            instrument_type=BondHolderInstrumentTypeChoices.BOND,
            amount=Decimal(value="300000.00"),
        ),
        ScrapedBondHolder(
            location=LocationChoices.FR,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.FR_NON_RESIDENTS,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=Decimal(value="50000.00"),
        ),
        ScrapedBondHolder(
            location=LocationChoices.FR,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.FR_NON_RESIDENTS,
            instrument_type=BondHolderInstrumentTypeChoices.BILL,
            amount=Decimal(value="100000.00"),
        ),
        ScrapedBondHolder(
            location=LocationChoices.FR,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.FR_NON_RESIDENTS,
            instrument_type=BondHolderInstrumentTypeChoices.BOND,
            amount=Decimal(value="300000.00"),
        ),
    ]


class TestDet2BondHolders(TestCase):
    """Tests for French holder parsing from DET2 CSV exports."""

    def test_det2_series_map_skips_aggregates(self) -> None:
        """
        GIVEN the DET2 holder series map
        WHEN the stored French sectors are checked
        THEN aggregate sectors are absent and non-residents use area W1
        """
        sectors: set[str] = {
            holder_series.sector
            for holder_series in DET2_HOLDER_SERIES_BY_HOLDER_TYPE.values()
        }
        resident_sectors: set[str] = {
            holder_series.sector
            for holder_series in DET2_HOLDER_SERIES_BY_HOLDER_TYPE.values()
            if holder_series.area == "W2"
        }
        assert sectors.isdisjoint({"S12K", "S12P", "S12Q", "S12"})
        assert "S1" not in resident_sectors
        assert DET2_HOLDER_SERIES_BY_HOLDER_TYPE[
            BondHolderTypeChoices.FR_NON_RESIDENTS
        ] == Det2HolderSeries(area="W1", sector="S1")
        assert DET2_HOLDER_SERIES_BY_HOLDER_TYPE[
            BondHolderTypeChoices.FR_BANQUE_DE_FRANCE
        ] == Det2HolderSeries(area="W2", sector="S121")

    @patch.dict(
        in_dict=(
            "bond_market_overview.services.scrapers.bond_holders.bdf."
            "DET2_HOLDER_SERIES_BY_HOLDER_TYPE"
        ),
        values={
            BondHolderTypeChoices.FR_BANQUE_DE_FRANCE: Det2HolderSeries(
                area="W2",
                sector="S121",
            ),
            BondHolderTypeChoices.FR_NON_RESIDENTS: Det2HolderSeries(
                area="W1",
                sector="S1",
            ),
        },
        clear=True,
    )
    @patch(
        target=("bond_market_overview.services.scrapers.bond_holders.bdf.requests.get")
    )
    def test_list_bdf_det2_bond_holders(self, mock_get: MagicMock) -> None:
        """
        GIVEN DET2 bill, bond, and all-securities CSVs scaled in thousands of euros
        WHEN French holder amounts are scraped from 2000 through 2026-Q2
        THEN UNIT_MULT 3 is applied, missing totals are summed, and published totals win
        """
        mock_get.side_effect = _csv_for_det2_url
        scraped_bond_holders: list[ScrapedBondHolder] = list_bdf_det2_bond_holders(
            start_date=date(year=2000, month=1, day=1),
            end_date=date(year=2026, month=6, day=30),
        )

        assert scraped_bond_holders == _get_expected_det2_bond_holders()
