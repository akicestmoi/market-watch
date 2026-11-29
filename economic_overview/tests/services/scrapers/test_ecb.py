"""Tests for the ECB Data Portal QSA and DWA scrapers."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from core.testing import MockResponse, read_file_content
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.international_orgs import (
    ECB_DWA_WEALTH_GINI_TICKER,
)
from economic_overview.services.scrapers.common import ScrapingResult
from economic_overview.services.scrapers.ecb import get_data_from_ecb


class TestEcbDataIngestion(TestCase):
    """Tests for ECB QSA household debt-to-income and DWA wealth scraping."""

    MOCK_ECB_CSV: str = read_file_content(
        file_path="economic_overview/tests/mock_web_data/ecb/data/success.csv"
    ).decode()
    MOCK_ECB_DWA_GINI_CSV: str = read_file_content(
        file_path="economic_overview/tests/mock_web_data/ecb/data/dwa_gini_success.csv"
    ).decode()

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        get_data_from_ecb.cache_clear()

    @patch(target="economic_overview.services.scrapers.ecb.requests.get")
    def test_get_data_from_ecb_success(self, mock_get: MagicMock) -> None:
        """
        GIVEN a successful ECB csvdata response
        WHEN getting household debt-to-income for France
        THEN quarterly ratios are returned newest-first
        """
        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_ECB_CSV.encode(), text=self.MOCK_ECB_CSV
        )

        result: list[ScrapingResult] = get_data_from_ecb(
            ticker="qsa_hh_loans_to_gdi",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            location="FR",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=4, day=1), data_value=90.85, comment=""
            ),
            ScrapingResult(
                period=date(year=2026, month=1, day=1), data_value=90.82, comment=""
            ),
        ]

    @patch(target="economic_overview.services.scrapers.ecb.requests.get")
    def test_get_data_from_ecb_dwa_wealth_gini_keeps_q4_as_annual(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a successful ECB DWA wealth-gini csvdata response
        WHEN getting annual wealth Gini for France
        THEN only Q4 observations are kept as calendar-year points
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            content=self.MOCK_ECB_DWA_GINI_CSV.encode(),
            text=self.MOCK_ECB_DWA_GINI_CSV,
        )

        result: list[ScrapingResult] = get_data_from_ecb(
            ticker=ECB_DWA_WEALTH_GINI_TICKER,
            frequency=EconomicPublicationFrequencyChoices.ANNUAL,
            location="FR",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2025, month=1, day=1), data_value=71.20, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1), data_value=71.01, comment=""
            ),
        ]

    @patch(target="economic_overview.services.scrapers.ecb.requests.get")
    def test_get_data_from_ecb_unsupported_ticker(self, mock_get: MagicMock) -> None:
        """
        GIVEN an unknown ECB ticker
        WHEN getting data
        THEN an unsupported-ticker error result is returned
        """
        result: list[ScrapingResult] = get_data_from_ecb(ticker="not_a_series")
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="Unsupported ECB ticker: not_a_series",
            )
        ]
        mock_get.assert_not_called()
