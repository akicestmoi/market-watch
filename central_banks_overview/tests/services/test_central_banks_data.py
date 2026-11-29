"""Tests for central bank data services."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

import pytest
from django.db.models.query import QuerySet
from django.test import TestCase

from central_banks_overview.models import (
    CentralBankChoices,
    CentralBankDataModel,
    CentralBankMeetingModel,
)
from central_banks_overview.services.central_banks_data import (
    CentralBankDataDate,
    CentralBankDataIngestionResponseItem,
    _CentralBankData,
    _CentralBankDataBaseInfo,
    _DecisionDayKeyRate,
    _get_specific_central_bank_data,
    delete_central_bank_data,
    get_central_bank_data,
    get_decision_day_key_rates,
    ingest_central_bank_data,
    ingest_requested_central_bank_data,
    list_central_banks_with_meetings_at_date,
)
from core.testing import parse_query_for_testing
from market_overview.models.market_prices import PriceSourceChoices
from market_overview.services.scrapers.common import ScrapingResult


class TestCentralBankDataServices(TestCase):
    """Test cases for central_banks_data functions."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.test_date: date = date(year=2024, month=1, day=15)
        self.test_date_2: date = date(year=2024, month=2, day=15)
        self.frb_data_1: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
            comment="",
        )
        self.frb_data_2: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date_2,
            value=5.50,
            comment="",
        )
        self.ecb_data_1: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=self.test_date,
            value=4.0,
            comment="",
        )

    def test_get_central_bank_data_with_target_date(self) -> None:
        """
        GIVEN central bank data for a specific date
        WHEN getting central bank data with target_date
        THEN the correct data for that date is returned
        """
        result: list[CentralBankDataModel] = list(
            get_central_bank_data(target_date=self.test_date)
        )
        assert result == [self.frb_data_1, self.ecb_data_1]

    def test_get_central_bank_data_with_central_banks_filter(self) -> None:
        """
        GIVEN central bank data for multiple central banks
        WHEN getting central bank data with central_banks filter
        THEN only data for specified central banks is returned
        """
        result: list[CentralBankDataModel] = list(
            get_central_bank_data(
                target_date=self.test_date, central_banks=[CentralBankChoices.FRB]
            )
        )
        assert result == [self.frb_data_1]

    def test_get_central_bank_data_last_value(self) -> None:
        """
        GIVEN central bank data for multiple dates
        WHEN getting central bank data with last_value=True
        THEN only the latest data for each short_name is returned
        """
        result: list[CentralBankDataModel] = list(
            get_central_bank_data(last_value=True)
        )
        assert result == [self.ecb_data_1, self.frb_data_2]

    def test_get_central_bank_data_last_value_and_target_date_error(self) -> None:
        """
        GIVEN both last_value and target_date are provided
        WHEN getting central bank data
        THEN a ValueError is raised
        """
        with pytest.raises(ValueError) as exc_info:
            get_central_bank_data(target_date=self.test_date, last_value=True)
        assert (
            str(exc_info.value)
            == "Last value is not supported when target date is provided."
        )

    def test_get_central_bank_data_all_data(self) -> None:
        """
        GIVEN central bank data in the database
        WHEN getting central bank data without filters
        THEN all data is returned
        """
        result: list[CentralBankDataModel] = list(get_central_bank_data())
        assert result == [self.frb_data_1, self.frb_data_2, self.ecb_data_1]

    def test_get_central_bank_data_no_data_for_date(self) -> None:
        """
        GIVEN no central bank data for a specific date
        WHEN getting central bank data with that date
        THEN an empty queryset is returned
        """
        result: list[CentralBankDataModel] = list(
            get_central_bank_data(target_date=date(year=2025, month=1, day=1))
        )
        assert result == []

    def test_get_central_bank_data_with_none_value(self) -> None:
        """
        GIVEN central bank data with None value
        WHEN getting central bank data
        THEN the data with None value is correctly included
        """
        data_with_none: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=3,
            central_bank=CentralBankChoices.BOJ,
            short_name="BOJ_MUTAN",
            full_name="BOJ Target Uncollateralized Overnight Rate",
            date=self.test_date,
            value=None,
            comment="No data available",
        )
        result: list[CentralBankDataModel] = list(
            get_central_bank_data(target_date=self.test_date)
        )
        assert result == [self.frb_data_1, self.ecb_data_1, data_with_none]

    def test_get_central_bank_data_last_value_with_multiple_short_names(self) -> None:
        """
        GIVEN central bank data with multiple short_names
        WHEN getting last value for each
        THEN the latest value for each short_name is returned
        """
        ecb_data_2: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=3,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Refinancing",
            full_name="ECB Main Refinancing Operation Rate",
            date=self.test_date_2,
            value=4.25,
            comment="",
        )

        result: list[CentralBankDataModel] = list(
            get_central_bank_data(last_value=True)
        )
        assert result == [self.ecb_data_1, ecb_data_2, self.frb_data_2]

    def test_get_central_bank_data_last_value_no_data(self) -> None:
        """
        GIVEN no central bank data in the database
        WHEN getting central bank data with last_value=True
        THEN an empty queryset is returned
        """
        CentralBankDataModel.objects.all().delete()

        result: list[CentralBankDataModel] = list(
            get_central_bank_data(last_value=True)
        )
        assert result == []

    @patch(
        "central_banks_overview.services.central_banks_data._get_specific_central_bank_data"
    )
    def test_ingest_central_bank_data_success(
        self, mock_get_specific_data: MagicMock
    ) -> None:
        """
        GIVEN central bank, date, and base info
        WHEN ingesting central bank data
        THEN data is created in the database
        """
        mock_get_specific_data.return_value = _CentralBankData(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
            comment="",
        )
        all_data_info: list[_CentralBankDataBaseInfo] = [
            _CentralBankDataBaseInfo(
                cb_data_id=1,
                central_bank=CentralBankChoices.FRB,
                short_name="FRB_FEDFUNDS",
                full_name="FRB Target Fed Funds Rate",
                ticker="test_ticker",
                source=PriceSourceChoices.GLOBAL_RATES,
            )
        ]

        result: list[CentralBankDataIngestionResponseItem] = ingest_central_bank_data(
            central_bank=CentralBankChoices.FRB,
            date_to_ingest=self.test_date,
            all_series_info=all_data_info,
        )
        assert result == [
            CentralBankDataIngestionResponseItem(
                data_name="FRB Target Fed Funds Rate",
                date=date(year=2024, month=1, day=15),
            ),
        ]
        assert CentralBankDataModel.objects.filter(
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
            comment="",
        ).exists()

    @patch(
        "central_banks_overview.services.central_banks_data._get_specific_central_bank_data"
    )
    def test_ingest_central_bank_data_updates_existing(
        self, mock_get_specific_data: MagicMock
    ) -> None:
        """
        GIVEN existing central bank data
        WHEN ingesting central bank data for the same date
        THEN existing data is updated
        """
        CentralBankDataModel.objects.all().delete()
        existing_data: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.0,
            comment="Old comment",
        )
        mock_get_specific_data.return_value = _CentralBankData(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
            comment="",
        )
        all_data_info: list[_CentralBankDataBaseInfo] = [
            _CentralBankDataBaseInfo(
                cb_data_id=1,
                central_bank=CentralBankChoices.FRB,
                short_name="FRB_FEDFUNDS",
                full_name="FRB Target Fed Funds Rate",
                ticker="test_ticker",
                source=PriceSourceChoices.GLOBAL_RATES,
            )
        ]

        result: list[CentralBankDataIngestionResponseItem] = ingest_central_bank_data(
            central_bank=CentralBankChoices.FRB,
            date_to_ingest=self.test_date,
            all_series_info=all_data_info,
        )
        assert result == [
            CentralBankDataIngestionResponseItem(
                data_name="FRB Target Fed Funds Rate",
                date=date(year=2024, month=1, day=15),
            ),
        ]
        existing_data.refresh_from_db()
        assert CentralBankDataModel.objects.filter(
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
            comment="",
        ).exists()

    @patch(
        "central_banks_overview.services.central_banks_data._get_specific_central_bank_data"
    )
    def test_ingest_central_bank_data_no_matching_central_bank(
        self, mock_get_specific_data: MagicMock
    ) -> None:
        """
        GIVEN base info without matching central bank
        WHEN ingesting central bank data
        THEN that central bank is skipped
        """
        all_data_info: list[_CentralBankDataBaseInfo] = [
            _CentralBankDataBaseInfo(
                cb_data_id=1,
                central_bank=CentralBankChoices.FRB,
                short_name="FRB_FEDFUNDS",
                full_name="FRB Target Fed Funds Rate",
                ticker="test_ticker",
                source=PriceSourceChoices.GLOBAL_RATES,
            )
        ]

        # Request ECB but base info has FRB
        result: list[CentralBankDataIngestionResponseItem] = ingest_central_bank_data(
            central_bank=CentralBankChoices.ECB,
            date_to_ingest=self.test_date,
            all_series_info=all_data_info,
        )
        assert result == []
        mock_get_specific_data.assert_not_called()

    @patch(
        "central_banks_overview.services.central_banks_data._get_specific_central_bank_data"
    )
    @patch(
        "central_banks_overview.services.central_banks_data._get_central_bank_base_info"
    )
    def test_ingest_central_bank_data_with_default_all_data_info(
        self, mock_get_base_info: MagicMock, mock_get_specific_data: MagicMock
    ) -> None:
        """
        GIVEN central bank and date without providing all_data_info
        WHEN ingesting central bank data
        THEN _get_central_bank_base_info is called and data is ingested
        """
        CentralBankDataModel.objects.all().delete()
        mock_get_base_info.return_value = [
            _CentralBankDataBaseInfo(
                cb_data_id=1,
                central_bank=CentralBankChoices.FRB,
                short_name="FRB_FEDFUNDS",
                full_name="FRB Target Fed Funds Rate",
                ticker="test_ticker",
                source=PriceSourceChoices.GLOBAL_RATES,
            ),
            _CentralBankDataBaseInfo(
                cb_data_id=2,
                central_bank=CentralBankChoices.ECB,
                short_name="ECB_Deposit",
                full_name="ECB Deposit Facility Rate",
                ticker="test_ticker2",
                source=PriceSourceChoices.WEBSTAT,
            ),
        ]
        mock_get_specific_data.return_value = _CentralBankData(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
            comment="",
        )

        result: list[CentralBankDataIngestionResponseItem] = ingest_central_bank_data(
            central_bank=CentralBankChoices.FRB,
            date_to_ingest=self.test_date,
        )
        mock_get_base_info.assert_called_once()
        assert result == [
            CentralBankDataIngestionResponseItem(
                data_name="FRB Target Fed Funds Rate",
                date=date(year=2024, month=1, day=15),
            ),
        ]
        assert CentralBankDataModel.objects.filter(
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
            comment="",
        ).exists()
        assert not CentralBankDataModel.objects.filter(
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=self.test_date,
            value=4.0,
            comment="",
        ).exists()

    @patch(
        "central_banks_overview.services.central_banks_data._get_specific_central_bank_data"
    )
    def test_ingest_central_bank_data_with_none_value(
        self, mock_get_specific_data: MagicMock
    ) -> None:
        """
        GIVEN central bank data with None value
        WHEN ingesting central bank data
        THEN data with None value is saved
        """
        all_data_info: list[_CentralBankDataBaseInfo] = [
            _CentralBankDataBaseInfo(
                cb_data_id=1,
                central_bank=CentralBankChoices.FRB,
                short_name="FRB_FEDFUNDS",
                full_name="FRB Target Fed Funds Rate",
                ticker="test_ticker",
                source=PriceSourceChoices.GLOBAL_RATES,
            )
        ]
        mock_get_specific_data.return_value = _CentralBankData(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=None,
            comment="No data available",
        )

        result: list[CentralBankDataIngestionResponseItem] = ingest_central_bank_data(
            central_bank=CentralBankChoices.FRB,
            date_to_ingest=self.test_date,
            all_series_info=all_data_info,
        )
        assert result == [
            CentralBankDataIngestionResponseItem(
                data_name="FRB Target Fed Funds Rate",
                date=date(year=2024, month=1, day=15),
            ),
        ]
        assert CentralBankDataModel.objects.filter(
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=None,
            comment="No data available",
        ).exists()

    @patch(
        "central_banks_overview.services.central_banks_data._get_specific_central_bank_data"
    )
    @patch(
        "central_banks_overview.services.central_banks_data._get_central_bank_base_info"
    )
    def test_ingest_requested_central_bank_data(
        self, mock_get_base_info: MagicMock, mock_get_specific_data: MagicMock
    ) -> None:
        """
        GIVEN specified dates for central banks
        WHEN ingesting requested central bank data
        THEN only the specified central banks are processed
        """
        CentralBankDataModel.objects.all().delete()
        mock_get_base_info.return_value = [
            _CentralBankDataBaseInfo(
                cb_data_id=1,
                central_bank=CentralBankChoices.FRB,
                short_name="FRB_FEDFUNDS",
                full_name="FRB Target Fed Funds Rate",
                ticker="test_ticker",
                source=PriceSourceChoices.GLOBAL_RATES,
            ),
            _CentralBankDataBaseInfo(
                cb_data_id=2,
                central_bank=CentralBankChoices.ECB,
                short_name="ECB_Deposit",
                full_name="ECB Deposit Facility Rate",
                ticker="test_ticker2",
                source=PriceSourceChoices.WEBSTAT,
            ),
            _CentralBankDataBaseInfo(
                cb_data_id=3,
                central_bank=CentralBankChoices.BOJ,
                short_name="BOJ_MUTAN",
                full_name="BOJ Target Uncollateralized Overnight Rate",
                ticker="test_ticker3",
                source=PriceSourceChoices.GLOBAL_RATES,
            ),
        ]

        def mock_get_specific_data_side_effect(
            target_date: date, central_bank_series: _CentralBankDataBaseInfo
        ) -> _CentralBankData:
            """Return mock data based on the central bank."""
            values: dict[CentralBankChoices, float] = {
                CentralBankChoices.FRB: 5.25,
                CentralBankChoices.ECB: 4.0,
                CentralBankChoices.BOJ: 5.0,
            }
            return _CentralBankData(
                cb_data_id=central_bank_series["cb_data_id"],
                central_bank=central_bank_series["central_bank"],
                short_name=central_bank_series["short_name"],
                full_name=central_bank_series["full_name"],
                date=target_date,
                value=values.get(central_bank_series["central_bank"]),
                comment="",
            )

        mock_get_specific_data.side_effect = mock_get_specific_data_side_effect

        dates_to_ingest_by_central_bank: list[CentralBankDataDate] = [
            CentralBankDataDate(
                central_bank=CentralBankChoices.FRB, date=self.test_date
            ),
            CentralBankDataDate(
                central_bank=CentralBankChoices.ECB, date=self.test_date_2
            ),
        ]

        result: list[CentralBankDataIngestionResponseItem] = (
            ingest_requested_central_bank_data(
                dates_to_ingest_by_central_bank=dates_to_ingest_by_central_bank
            )
        )
        assert result == [
            CentralBankDataIngestionResponseItem(
                data_name="FRB Target Fed Funds Rate",
                date=self.test_date,
            ),
            CentralBankDataIngestionResponseItem(
                data_name="ECB Deposit Facility Rate",
                date=self.test_date_2,
            ),
        ]
        data_in_db: QuerySet[CentralBankDataModel] = CentralBankDataModel.objects.all()
        assert parse_query_for_testing(
            queryset=data_in_db, sort_keys=["cb_data_id"]
        ) == [
            _CentralBankData(
                cb_data_id=1,
                central_bank=CentralBankChoices.FRB,
                short_name="FRB_FEDFUNDS",
                full_name="FRB Target Fed Funds Rate",
                date=self.test_date,
                value=5.25,
                comment="",
            ),
            _CentralBankData(
                cb_data_id=2,
                central_bank=CentralBankChoices.ECB,
                short_name="ECB_Deposit",
                full_name="ECB Deposit Facility Rate",
                date=self.test_date_2,
                value=4.0,
                comment="",
            ),
        ]

    @patch("central_banks_overview.services.central_banks_data.scrap_from_global_rates")
    def test_get_specific_central_bank_data_success_with_global_rates(
        self, mock_scrap_function: MagicMock
    ) -> None:
        """
        GIVEN central bank base info with GLOBAL_RATES source
        WHEN getting specific central bank data
        THEN the scraping function is called and data is returned
        """
        mock_scrap_function.return_value = ScrapingResult(price=5.25, comment="Success")

        central_bank_data: _CentralBankDataBaseInfo = _CentralBankDataBaseInfo(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            ticker="test_ticker",
            source=PriceSourceChoices.GLOBAL_RATES,
        )

        result: _CentralBankData = _get_specific_central_bank_data(
            target_date=self.test_date, central_bank_series=central_bank_data
        )
        assert result == _CentralBankData(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
            comment="Success",
        )
        mock_scrap_function.assert_called_once_with(
            target_date=self.test_date, ticker="test_ticker"
        )

    @patch("central_banks_overview.services.central_banks_data.get_webstat_rates")
    def test_get_specific_central_bank_data_success_with_webstat(
        self, mock_scrap_function: MagicMock
    ) -> None:
        """
        GIVEN central bank base info with WEBSTAT source
        WHEN getting specific central bank data
        THEN the scraping function is called and data is returned
        """
        mock_scrap_function.return_value = ScrapingResult(price=4.0, comment="ECB data")

        central_bank_data: _CentralBankDataBaseInfo = _CentralBankDataBaseInfo(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            ticker="test_ticker_ecb",
            source=PriceSourceChoices.WEBSTAT,
        )

        result: _CentralBankData = _get_specific_central_bank_data(
            target_date=self.test_date, central_bank_series=central_bank_data
        )
        assert result == _CentralBankData(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=self.test_date,
            value=4.0,
            comment="ECB data",
        )
        mock_scrap_function.assert_called_once_with(
            target_date=self.test_date, ticker="test_ticker_ecb"
        )

    @patch.dict(
        "central_banks_overview.services.central_banks_data.CENTRAL_BANK_DATA_MAP",
        clear=True,
    )
    def test_get_specific_central_bank_data_no_scraping_function(self) -> None:
        """
        GIVEN central bank base info whose source has no scraping function
        WHEN getting specific central bank data
        THEN a ValueError is raised
        """
        central_bank_data: _CentralBankDataBaseInfo = _CentralBankDataBaseInfo(
            cb_data_id=3,
            central_bank=CentralBankChoices.BOJ,
            short_name="BOJ_MUTAN",
            full_name="BOJ Target Uncollateralized Overnight Rate",
            ticker="test_ticker_boj",
            source=PriceSourceChoices.YAHOO,
        )

        with self.assertRaises(ValueError) as raised_error:
            _get_specific_central_bank_data(
                target_date=self.test_date, central_bank_series=central_bank_data
            )
        assert "No scraping function found" in str(raised_error.exception)

    @patch("central_banks_overview.services.central_banks_data.scrap_from_global_rates")
    def test_get_specific_central_bank_data_no_price(
        self, mock_scrap_function: MagicMock
    ) -> None:
        """
        GIVEN scraping function returns None price
        WHEN getting specific central bank data
        THEN data with None price is returned
        """
        mock_scrap_function.return_value = ScrapingResult(
            price=None, comment="No data available"
        )

        central_bank_data: _CentralBankDataBaseInfo = _CentralBankDataBaseInfo(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            ticker="test_ticker",
            source=PriceSourceChoices.GLOBAL_RATES,
        )

        result: _CentralBankData = _get_specific_central_bank_data(
            target_date=self.test_date, central_bank_series=central_bank_data
        )
        assert result == _CentralBankData(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=None,
            comment="No data available",
        )

    @patch("central_banks_overview.services.central_banks_data.scrap_from_global_rates")
    def test_get_specific_central_bank_data_empty_comment(
        self, mock_scrap_function: MagicMock
    ) -> None:
        """
        GIVEN scraping function returns empty comment
        WHEN getting specific central bank data
        THEN data with empty comment is returned
        """
        mock_scrap_function.return_value = ScrapingResult(price=5.50, comment="")

        central_bank_data: _CentralBankDataBaseInfo = _CentralBankDataBaseInfo(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            ticker="test_ticker",
            source=PriceSourceChoices.GLOBAL_RATES,
        )

        result: _CentralBankData = _get_specific_central_bank_data(
            target_date=self.test_date, central_bank_series=central_bank_data
        )
        assert result == _CentralBankData(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.50,
            comment="",
        )

    def test_delete_central_bank_data_by_ids(self) -> None:
        """
        GIVEN existing central bank data
        WHEN deleting by IDs
        THEN the specified data is deleted
        """
        deleted_count: int = delete_central_bank_data(
            ids=[self.frb_data_1.pk, self.frb_data_2.pk]
        )

        assert deleted_count == 2
        assert (
            CentralBankDataModel.objects.filter(
                central_bank=CentralBankChoices.FRB
            ).count()
            == 0
        )
        assert (
            CentralBankDataModel.objects.filter(
                central_bank=CentralBankChoices.ECB
            ).count()
            == 1
        )

    def test_delete_central_bank_data_by_ids_empty(self) -> None:
        """
        GIVEN existing central bank data
        WHEN deleting with empty IDs list
        THEN no data is deleted
        """
        deleted_count: int = delete_central_bank_data(ids=[])

        assert deleted_count == 0
        assert CentralBankDataModel.objects.count() == 3

    def test_get_decision_day_key_rates_with_previous_change(self) -> None:
        """
        GIVEN a CB meeting and key rates on that calendar date
        WHEN getting decision-day key rates
        THEN current, previous, and absolute change are returned per series
        """
        event_date: date = date(year=2025, month=12, day=15)
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            date=datetime(
                year=2025,
                month=12,
                day=15,
                hour=12,
                minute=15,
                second=0,
                tzinfo=UTC,
            ),
        )
        CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=date(year=2025, month=10, day=30),
            value=2.0,
        )
        CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=event_date,
            value=1.75,
        )

        assert list_central_banks_with_meetings_at_date(event_date=event_date) == [
            CentralBankChoices.ECB
        ]
        assert get_decision_day_key_rates(event_date=event_date) == [
            _DecisionDayKeyRate(
                central_bank=CentralBankChoices.ECB,
                short_name="ECB_Deposit",
                full_name="ECB Deposit Facility Rate",
                current_value=1.75,
                previous_value=2.0,
                change_value=-0.25,
            )
        ]

    def test_get_decision_day_key_rates_empty_without_meeting(self) -> None:
        """
        GIVEN key rates but no CB meeting on that date
        WHEN getting decision-day key rates
        THEN an empty list is returned
        """
        assert get_decision_day_key_rates(event_date=self.test_date) == []
        assert list_central_banks_with_meetings_at_date(event_date=self.test_date) == []
