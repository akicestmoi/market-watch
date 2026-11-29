"""Tests for the METI retail sales value index scraper."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from core.testing import MockResponse, read_file_content
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.scrapers.common import ScrapingResult
from economic_overview.services.scrapers.meti import (
    _parse_meti_operating_ratio_workbook,
    _parse_meti_retail_sales_index_workbook,
    get_data_from_meti,
)


class TestMetiDataIngestion(TestCase):
    """Tests for METI Current Survey of Commerce retail sales index scraping."""

    MOCK_RETAIL_INDEX_XLSX: bytes = read_file_content(
        file_path="economic_overview/tests/mock_web_data/meti/data/retail_sales_index_sa.xlsx"
    )
    MOCK_OPERATING_RATIO_XLSX: bytes = read_file_content(
        file_path="economic_overview/tests/mock_web_data/meti/data/operating_ratio_mfg_sa.xlsx"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        get_data_from_meti.cache_clear()

    def test_parse_meti_retail_sales_index_workbook(self) -> None:
        """
        GIVEN a METI SA monthly retail sales index workbook fixture
        WHEN parsing values
        THEN monthly index levels are returned newest-first
        """
        result: list[ScrapingResult] = _parse_meti_retail_sales_index_workbook(
            workbook_bytes=self.MOCK_RETAIL_INDEX_XLSX
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=9, day=1), data_value=116.6, comment=""
            ),
            ScrapingResult(
                period=date(year=2026, month=8, day=1), data_value=117.4, comment=""
            ),
            ScrapingResult(
                period=date(year=2026, month=5, day=1), data_value=120.8, comment=""
            ),
        ]

    @patch(target="economic_overview.services.scrapers.meti.requests.get")
    def test_get_data_from_meti_success(self, mock_get: MagicMock) -> None:
        """
        GIVEN the METI retail sales index Excel download
        WHEN getting retail sales index levels
        THEN parsed index levels are returned
        """
        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_RETAIL_INDEX_XLSX, text=""
        )

        result: list[ScrapingResult] = get_data_from_meti(
            ticker="retail_sales_index_sa",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        )
        assert result[0] == ScrapingResult(
            period=date(year=2026, month=9, day=1), data_value=116.6, comment=""
        )

    def test_parse_meti_operating_ratio_workbook(self) -> None:
        """
        GIVEN a METI monthly SA manufacturing operating-ratio workbook fixture
        WHEN parsing the Manufacturing total row
        THEN monthly index levels are returned newest-first
        """
        result: list[ScrapingResult] = _parse_meti_operating_ratio_workbook(
            workbook_bytes=self.MOCK_OPERATING_RATIO_XLSX
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=9, day=1), data_value=100.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2026, month=8, day=1), data_value=99.7, comment=""
            ),
            ScrapingResult(
                period=date(year=2026, month=7, day=1), data_value=102.0, comment=""
            ),
        ]

    @patch(target="economic_overview.services.scrapers.meti.requests.get")
    def test_get_data_from_meti_operating_ratio_success(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN the METI operating-ratio Excel download
        WHEN getting operating_ratio_mfg_sa
        THEN parsed index levels are returned
        """
        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_OPERATING_RATIO_XLSX, text=""
        )

        result: list[ScrapingResult] = get_data_from_meti(
            ticker="operating_ratio_mfg_sa",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        )
        assert result[0] == ScrapingResult(
            period=date(year=2026, month=9, day=1), data_value=100.0, comment=""
        )
