"""Tests for Bundesbank scraper."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from core.testing import MockResponse, read_file_content
from market_overview.services.scrapers.bundesbank import get_bund_yield_from_bundesbank
from market_overview.services.scrapers.common import ScrapingResult


class TestBundesbankScraping(TestCase):
    """Test cases for get_bund_yield_from_bundesbank."""

    MOCK_BUNDESBANK_SUCCESS: bytes = read_file_content(
        file_path="market_overview/tests/mock_web_data/bundesbank/success.xml"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        get_bund_yield_from_bundesbank.cache_clear()

    @patch(target="market_overview.services.scrapers.bundesbank.requests.get")
    def test_bundesbank_success(self, mock_get: MagicMock) -> None:
        """
        GIVEN a successful Bundesbank XML response with yield data
        WHEN scraping the yield for a specific date
        THEN the yield should be returned successfully
        """
        target_date: date = date(year=2020, month=5, day=27)
        ticker: str = "D.REN.EUR.A607.000000WT7070.A"

        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_BUNDESBANK_SUCCESS, text="Success"
        )

        result: ScrapingResult = get_bund_yield_from_bundesbank(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(price=-0.56, comment="")

    @patch(target="market_overview.services.scrapers.bundesbank.requests.get")
    def test_bundesbank_not_found(self, mock_get: MagicMock) -> None:
        """
        GIVEN a Bundesbank XML response without data for the target date
        WHEN scraping the yield for a specific date
        THEN the yield should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=1, day=20)
        ticker: str = "D.REN.EUR.A607.000000WT7070.A"

        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_BUNDESBANK_SUCCESS, text="Success"
        )

        result: ScrapingResult = get_bund_yield_from_bundesbank(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(price=None, comment="Bunds rate not found.")

    @patch(target="market_overview.services.scrapers.bundesbank.requests.get")
    def test_bundesbank_http_error(self, mock_get: MagicMock) -> None:
        """
        GIVEN a Bundesbank HTTP error response
        WHEN scraping the yield for a specific date
        THEN the yield should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=1, day=15)
        ticker: str = "D.REN.EUR.A607.000000WT7070.A"

        mock_get.return_value = MockResponse(
            status_code=500, content=b"", text="Internal Server Error"
        )

        result: ScrapingResult = get_bund_yield_from_bundesbank(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(price=None, comment="Internal Server Error")
