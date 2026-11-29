"""Tests for BoJ Mutan rate scraper."""

from datetime import date
from io import BytesIO
from unittest.mock import MagicMock, patch

from django.test import TestCase
from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from core.testing import MockResponse, read_file_content
from market_overview.services.scrapers.boj_mutan import get_mutan_rate_from_boj
from market_overview.services.scrapers.common import ScrapingResult


class TestBOJScraping(TestCase):
    """Test cases for get_mutan_rate_from_boj."""

    MOCK_BOJ_CERTIFIED_SUCCESS: bytes = read_file_content(
        file_path="market_overview/tests/mock_web_data/boj/certified_success.xlsx"
    )
    MOCK_BOJ_PREVISION_SUCCESS: bytes = read_file_content(
        file_path="market_overview/tests/mock_web_data/boj/previsional_success.xlsx"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        get_mutan_rate_from_boj.cache_clear()

    @patch(target="market_overview.services.scrapers.boj_mutan.requests.get")
    def test_boj_certified_success(self, mock_get: MagicMock) -> None:
        """
        GIVEN a successful BOJ Excel file response (certified) with Mutan rate data
        WHEN scraping the Mutan rate for a specific date
        THEN the Mutan rate should be returned successfully
        """
        target_date: date = date(year=2024, month=1, day=15)

        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_BOJ_CERTIFIED_SUCCESS, text="Success"
        )

        result: ScrapingResult = get_mutan_rate_from_boj(target_date=target_date)

        assert result == ScrapingResult(price=0.478, comment="")

    @patch(target="market_overview.services.scrapers.boj_mutan.requests.get")
    def test_boj_prevision_fallback(self, mock_get: MagicMock) -> None:
        """
        GIVEN a BOJ certified file request that fails and a successful prevision file
        WHEN scraping the Mutan rate for a specific date
        THEN the Mutan rate should be returned from the prevision file
        """
        target_date: date = date(year=2024, month=1, day=15)

        mock_get.side_effect = [
            MockResponse(status_code=404, content=b"", text="Not Found"),
            MockResponse(
                status_code=200, content=self.MOCK_BOJ_PREVISION_SUCCESS, text="Success"
            ),
        ]

        result: ScrapingResult = get_mutan_rate_from_boj(target_date=target_date)

        assert result == ScrapingResult(price=0.477, comment="")

    @patch(target="market_overview.services.scrapers.boj_mutan.requests.get")
    def test_boj_both_fail(self, mock_get: MagicMock) -> None:
        """
        GIVEN BOJ certified and prevision file requests that both fail
        WHEN scraping the Mutan rate for a specific date
        THEN the rate should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=1, day=15)

        mock_get.side_effect = [
            MockResponse(status_code=404, content=b"", text="Not Found"),
            MockResponse(status_code=404, content=b"", text="Not Found"),
        ]

        result: ScrapingResult = get_mutan_rate_from_boj(target_date=target_date)

        assert result == ScrapingResult(price=None, comment="Not Found")

    @patch(target="market_overview.services.scrapers.boj_mutan.requests.get")
    def test_boj_multiple_averages(self, mock_get: MagicMock) -> None:
        """
        GIVEN a BOJ Excel file with multiple 'Average' cells
        WHEN scraping the Mutan rate for a specific date
        THEN the rate should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=1, day=15)

        workbook: Workbook = Workbook()
        worksheet: Worksheet | None = workbook.active
        assert worksheet is not None
        worksheet.append(["A", "B"])
        worksheet.append(["", ""])
        worksheet.append(["Average", "0.25"])
        worksheet.append(["Average", "0.30"])
        worksheet.append(["", ""])
        excel_buffer: BytesIO = BytesIO()
        workbook.save(excel_buffer)
        excel_buffer.seek(0)

        mock_get.return_value = MockResponse(
            status_code=200, content=excel_buffer.read(), text="Success"
        )

        result: ScrapingResult = get_mutan_rate_from_boj(target_date=target_date)

        assert result == ScrapingResult(
            price=None, comment="BoJ file has likely changed. Review of code is needed."
        )
