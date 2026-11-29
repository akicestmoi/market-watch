"""Tests for Yahoo Finance scraper."""

from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd
from django.test import TestCase

from market_overview.services.scrapers.common import ScrapingResult
from market_overview.services.scrapers.yahoo import get_yahoo_finance_closing_prices


def _read_yfinance_mock(file_path: str) -> pd.DataFrame:
    """Read Yahoo Finance mock data from CSV file."""
    mock_df: pd.DataFrame = pd.read_csv(filepath_or_buffer=file_path)
    mock_df["Date"] = pd.to_datetime(arg=mock_df["Date"])
    return mock_df


class TestYahooFinanceScraping(TestCase):
    """Test cases for get_yahoo_finance_closing_prices."""

    MOCK_YAHOO_FINANCE_SUCCESS: pd.DataFrame = _read_yfinance_mock(
        file_path="market_overview/tests/mock_web_data/yfinance/success.csv"
    )
    MOCK_YAHOO_FINANCE_EMPTY: pd.DataFrame = _read_yfinance_mock(
        file_path="market_overview/tests/mock_web_data/yfinance/empty.csv"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        get_yahoo_finance_closing_prices.cache_clear()

    @patch(target="market_overview.services.scrapers.yahoo.yf.Ticker")
    def test_yahoo_finance_success(self, mock_ticker: MagicMock) -> None:
        """
        GIVEN a successful yfinance API response
        WHEN getting the closing prices for a specific date
        THEN the closing prices of this date should be returned
        """
        target_date: date = date(year=2024, month=1, day=15)
        ticker: str = "^DJI"

        mock_ticker_instance: MagicMock = MagicMock()
        mock_ticker_instance.history.return_value.reset_index.return_value = (
            self.MOCK_YAHOO_FINANCE_SUCCESS
        )
        mock_ticker.return_value = mock_ticker_instance

        result: ScrapingResult = get_yahoo_finance_closing_prices(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(price=110.0, comment="")

    @patch(target="market_overview.services.scrapers.yahoo.yf.Ticker")
    def test_yahoo_finance_empty_dataframe(self, mock_ticker: MagicMock) -> None:
        """
        GIVEN a yfinance API with empty DataFrame
        WHEN getting the closing prices for a specific date
        THEN the closing prices should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=1, day=15)
        ticker: str = "^DJI"

        mock_ticker_instance: MagicMock = MagicMock()
        mock_ticker_instance.history.return_value.reset_index.return_value = (
            self.MOCK_YAHOO_FINANCE_EMPTY
        )
        mock_ticker.return_value = mock_ticker_instance

        result: ScrapingResult = get_yahoo_finance_closing_prices(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(
            price=None, comment="Yahoo Finance: No prices found."
        )

    @patch(target="market_overview.services.scrapers.yahoo.yf.Ticker")
    def test_yahoo_finance_date_not_found(self, mock_ticker: MagicMock) -> None:
        """
        GIVEN a yfinance API with a DataFrame but no data for the target date
        WHEN getting the closing prices for a specific date
        THEN the closing prices should be None and commented accordingly
        """
        target_date: date = date(year=2024, month=2, day=20)
        ticker: str = "^DJI"

        mock_ticker_instance: MagicMock = MagicMock()
        mock_ticker_instance.history.return_value.reset_index.return_value = (
            self.MOCK_YAHOO_FINANCE_SUCCESS
        )
        mock_ticker.return_value = mock_ticker_instance

        result: ScrapingResult = get_yahoo_finance_closing_prices(
            target_date=target_date, ticker=ticker
        )

        assert result == ScrapingResult(
            price=None, comment="Yahoo Finance: No prices found."
        )
