"""Tests for Treasury department scraper."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from core.testing import MockResponse, read_file_content
from market_overview.services.scrapers.common import ScrapingResult
from market_overview.services.scrapers.dept_treasury import (
    _get_treasury_yield_curve_from_dep_treasury,
    get_treasury_yield_from_dep_treasury,
)


class TestTreasuryDeptScraping(TestCase):
    """Test cases for get_treasury_yield_from_dep_treasury."""

    MOCK_TREASURY_DEPT_SUCCESS: bytes = read_file_content(
        file_path="market_overview/tests/mock_web_data/treasury_dept/success.xml"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        _get_treasury_yield_curve_from_dep_treasury.cache_clear()

    @patch(target="market_overview.services.scrapers.dept_treasury.requests.get")
    def test_treasury_yield_success(self, mock_get: MagicMock) -> None:
        """
        GIVEN a Treasury department XML with a success response
        WHEN scraping the yield for a specific date
        THEN the yield should be scraped successfully
        """
        target_date: date = date(year=2025, month=1, day=6)
        ticker: str = "UST10Y"

        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_TREASURY_DEPT_SUCCESS, text="Success"
        )

        result: ScrapingResult = get_treasury_yield_from_dep_treasury(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(price=4.62, comment="")

    @patch(target="market_overview.services.scrapers.dept_treasury.requests.get")
    def test_treasury_yield_not_found(self, mock_get: MagicMock) -> None:
        """
        GIVEN a Treasury department XML with a success response
        WHEN scraping the yield for a specific date not included in the XML
        THEN the yield should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=1, day=20)
        ticker: str = "UST10Y"

        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_TREASURY_DEPT_SUCCESS, text="Success"
        )

        result: ScrapingResult = get_treasury_yield_from_dep_treasury(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(price=None, comment="Yield curve not found.")

    @patch(target="market_overview.services.scrapers.dept_treasury.requests.get")
    def test_treasury_yield_invalid_ticker(self, mock_get: MagicMock) -> None:
        """
        GIVEN a Treasury department XML with a success response
        WHEN scraping the yield for a specific date with an invalid ticker
        THEN the yield should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=1, day=15)
        ticker: str = "INVALID"

        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_TREASURY_DEPT_SUCCESS, text="Success"
        )

        result: ScrapingResult = get_treasury_yield_from_dep_treasury(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(
            price=None, comment="Ticker not found in mapping."
        )

    @patch(target="market_overview.services.scrapers.dept_treasury.requests.get")
    def test_treasury_yield_http_error(self, mock_get: MagicMock) -> None:
        """
        GIVEN a Treasury department XML with an HTTP error response
        WHEN scraping the yield for a specific date
        THEN the yield should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=1, day=15)
        ticker: str = "UST10Y"

        mock_get.return_value = MockResponse(
            status_code=500,
            content=self.MOCK_TREASURY_DEPT_SUCCESS,
            text="Internal Server Error",
        )

        result: ScrapingResult = get_treasury_yield_from_dep_treasury(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(price=None, comment="Internal Server Error")
