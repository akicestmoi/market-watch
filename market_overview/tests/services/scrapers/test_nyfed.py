"""Tests for NY Fed scraper."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from core.testing import MockResponse, read_file_content
from market_overview.services.scrapers.common import ScrapingResult
from market_overview.services.scrapers.nyfed import scrap_rate_from_nyfed_xml


class TestNYFedScraping(TestCase):
    """Test cases for scrap_rate_from_nyfed_xml."""

    MOCK_NYFED_SUCCESS: bytes = read_file_content(
        file_path="market_overview/tests/mock_web_data/nyfed/success.xml"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        scrap_rate_from_nyfed_xml.cache_clear()

    @patch(target="market_overview.services.scrapers.nyfed.requests.get")
    def test_nyfed_success(self, mock_get: MagicMock) -> None:
        """
        GIVEN a NY Fed XML with a success response
        WHEN scraping the rate for a specific date
        THEN the rate should be scraped successfully
        """
        target_date: date = date(year=2025, month=11, day=24)
        ticker: str = "SOFR"

        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_NYFED_SUCCESS, text="Success"
        )

        result: ScrapingResult = scrap_rate_from_nyfed_xml(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(price=3.96, comment="")

    @patch(target="market_overview.services.scrapers.nyfed.requests.get")
    def test_nyfed_not_found(self, mock_get: MagicMock) -> None:
        """
        GIVEN a NY Fed XML with a success response
        WHEN scraping the rate for a specific date not included in the XML
        THEN the rate should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=1, day=20)
        ticker: str = "SOFR"

        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_NYFED_SUCCESS, text="Success"
        )

        result: ScrapingResult = scrap_rate_from_nyfed_xml(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(price=None, comment="Rate not found.")

    @patch(target="market_overview.services.scrapers.nyfed.requests.get")
    def test_nyfed_http_error(self, mock_get: MagicMock) -> None:
        """
        GIVEN a NY Fed XML with a HTTP error response
        WHEN scraping the rate for a specific date
        THEN the rate should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=1, day=15)
        ticker: str = "SOFR"

        mock_get.return_value = MockResponse(
            status_code=404, content=self.MOCK_NYFED_SUCCESS, text="Not Found"
        )

        result: ScrapingResult = scrap_rate_from_nyfed_xml(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(price=None, comment="Not Found")
