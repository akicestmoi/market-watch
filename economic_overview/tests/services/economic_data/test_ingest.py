"""Tests for economic data ingest helpers."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.db.models.query import QuerySet
from django.test import TestCase

from core.services.orm import convert_query_to_dictionary_list
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicDataUpdateLogModel,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.economic_data.ingest import (
    SpecificEconomicDataNotUpdatedItem,
    ingest_economic_data,
    ingest_historical_economic_data,
    ingest_specific_economic_data,
)
from economic_overview.services.scrapers.common import ScrapingResult


def _scraper_side_effect(
    ticker: str,
    period: str | None,
    frequency: EconomicPublicationFrequencyChoices | None = None,
    location: str | None = None,
) -> list[ScrapingResult]:
    """Return a success ScrapingResult for ticker TEST, otherwise a miss."""
    if ticker == "TEST":
        return [
            ScrapingResult(
                period=date(year=2024, month=1, day=15),
                data_value=100.0,
                comment="",
            )
        ]
    return [ScrapingResult(period=None, data_value=None, comment="No data")]


def _scraper_multiple_periods_side_effect(
    ticker: str,
    period: str | None,
    frequency: EconomicPublicationFrequencyChoices | None = None,
    location: str | None = None,
) -> list[ScrapingResult]:
    """Return a ScrapingResult matching the requested period string."""
    if period == "2024-01":
        return [
            ScrapingResult(
                period=date(year=2024, month=1, day=15),
                data_value=100.0,
                comment="",
            )
        ]
    return [
        ScrapingResult(
            period=date(year=2024, month=2, day=15),
            data_value=200.0,
            comment="",
        )
    ]


def _success_scraping_result(
    *, period: date, data_value: float, comment: str = ""
) -> ScrapingResult:
    """Build a successful ScrapingResult for ingest mocks."""
    return ScrapingResult(period=period, data_value=data_value, comment=comment)


def _miss_scraping_result(*, comment: str = "No data") -> ScrapingResult:
    """Build a miss ScrapingResult for ingest mocks."""
    return ScrapingResult(period=None, data_value=None, comment=comment)


class TestEconomicDataIngest(TestCase):
    """Test cases for economic data ingest functions."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=1,
                location=EconomicDataLocationChoices.FR,
                category=EconomicDataCategoryChoices.BUSINESS,
                subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                series_label="Test Indicator",
                full_name="Test Indicator Name",
                technical_name="test_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="TEST",
            )
        )
        self.target_period: str = "2024-01"

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_economic_data_success(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN an indicator with a successful scraper
        WHEN ingesting economic data
        THEN the data is successfully ingested
        """
        mock_scraper: MagicMock = MagicMock()
        mock_scraper.return_value = [
            _success_scraping_result(
                period=date(year=2024, month=1, day=15), data_value=100.0
            )
        ]
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        result: list[str] = ingest_economic_data(
            indicators=[self.indicator], use_frequency_lookback=False
        )

        assert result == []
        economic_data: QuerySet[EconomicDataModel] = EconomicDataModel.objects.filter(
            indicator=self.indicator
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=economic_data
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": date(year=2024, month=1, day=15),
                "data_value": 100.0,
                "comment": "",
            }
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_economic_data_no_value(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN an indicator with a scraper that returns no value
        WHEN ingesting economic data
        THEN the indicator is listed as not updated
        """
        mock_scraper: MagicMock = MagicMock()
        mock_scraper.return_value = [_miss_scraping_result()]
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        result: list[str] = ingest_economic_data(
            indicators=[self.indicator], use_frequency_lookback=False
        )

        assert result == [self.indicator.full_name]
        economic_data: QuerySet[EconomicDataModel] = EconomicDataModel.objects.filter(
            indicator=self.indicator
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=economic_data
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": None,
                "data_value": None,
                "comment": "No data",
            }
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_economic_data_multiple_indicators(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN multiple indicators
        WHEN ingesting economic data
        THEN all indicators are processed
        """
        other_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=2,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Other test Indicator",
                full_name="Other test Indicator Name",
                technical_name="other_test_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="OTHER_TEST",
            )
        )

        mock_scraper: MagicMock = MagicMock()
        mock_scraper.side_effect = _scraper_side_effect
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        result: list[str] = ingest_economic_data(
            indicators=[self.indicator, other_indicator],
            use_frequency_lookback=False,
        )

        assert result == [other_indicator.full_name]
        economic_data: QuerySet[EconomicDataModel] = EconomicDataModel.objects.all()
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=economic_data
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": date(year=2024, month=1, day=15),
                "data_value": 100.0,
                "comment": "",
            },
            {
                "indicator_id": other_indicator.id,
                "period": None,
                "data_value": None,
                "comment": "No data",
            },
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_specific_economic_data_success(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN an indicator and specific periods
        WHEN ingesting specific economic data
        THEN the data for those periods is ingested
        """
        mock_scraper: MagicMock = MagicMock()
        mock_scraper.return_value = [
            _success_scraping_result(
                period=date(year=2024, month=1, day=15), data_value=100.0
            )
        ]
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        result: list[SpecificEconomicDataNotUpdatedItem] = (
            ingest_specific_economic_data(
                indicators=[self.indicator], periods=[[self.target_period]]
            )
        )

        assert result == []
        economic_data: QuerySet[EconomicDataModel] = EconomicDataModel.objects.filter(
            indicator=self.indicator
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=economic_data
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": date(year=2024, month=1, day=15),
                "data_value": 100.0,
                "comment": "",
            }
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_specific_economic_data_no_value(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN an indicator and specific periods with no value
        WHEN ingesting specific economic data
        THEN the indicator and period are listed as not updated
        """
        mock_scraper: MagicMock = MagicMock()
        mock_scraper.return_value = [_miss_scraping_result()]
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        result: list[SpecificEconomicDataNotUpdatedItem] = (
            ingest_specific_economic_data(
                indicators=[self.indicator], periods=[[self.target_period]]
            )
        )

        assert result == [
            SpecificEconomicDataNotUpdatedItem(
                indicator=self.indicator.full_name,
                period=self.target_period,
            )
        ]
        economic_data: QuerySet[EconomicDataModel] = EconomicDataModel.objects.all()
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=economic_data
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": None,
                "data_value": None,
                "comment": "No data",
            }
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_specific_economic_data_multiple_periods(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN an indicator and multiple periods
        WHEN ingesting specific economic data
        THEN all periods are processed
        """
        period1: str = "2024-01"
        period2: str = "2024-02"

        mock_scraper: MagicMock = MagicMock()
        mock_scraper.side_effect = _scraper_multiple_periods_side_effect
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        result: list[SpecificEconomicDataNotUpdatedItem] = (
            ingest_specific_economic_data(
                indicators=[self.indicator], periods=[[period1, period2]]
            )
        )

        assert result == []
        economic_data: QuerySet[EconomicDataModel] = EconomicDataModel.objects.all()
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=economic_data
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": date(year=2024, month=1, day=15),
                "data_value": 100.0,
                "comment": "",
            },
            {
                "indicator_id": self.indicator.id,
                "period": date(year=2024, month=2, day=15),
                "data_value": 200.0,
                "comment": "",
            },
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_specific_economic_data_update_to_none_skip(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN an existing data value for an indicator and a period
        WHEN updating the data value to None
        THEN the data for the period is not updated
        """
        period: str = "2024-01"
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(year=2024, month=1, day=15),
            data_value=100.0,
            comment="",
        )
        economic_data: QuerySet[EconomicDataModel] = EconomicDataModel.objects.all()
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=economic_data
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": date(year=2024, month=1, day=15),
                "data_value": 100.0,
                "comment": "",
            }
        ]

        mock_scraper: MagicMock = MagicMock()
        mock_scraper.return_value = [
            ScrapingResult(
                period=date(year=2024, month=1, day=15),
                data_value=None,
                comment="No data",
            )
        ]
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        result: list[SpecificEconomicDataNotUpdatedItem] = (
            ingest_specific_economic_data(
                indicators=[self.indicator], periods=[[period]]
            )
        )

        assert result == [
            SpecificEconomicDataNotUpdatedItem(
                indicator=self.indicator.full_name,
                period=period,
            )
        ]
        economic_data = EconomicDataModel.objects.all()
        result_dict = convert_query_to_dictionary_list(queryset=economic_data)
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": date(year=2024, month=1, day=15),
                "data_value": 100.0,
                "comment": "",
            },
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_specific_economic_data_no_scraper(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN an indicator with no scraper function
        WHEN ingesting specific economic data
        THEN the indicator and period are listed as not updated
        """
        indicator_no_source: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=3,
                location=EconomicDataLocationChoices.JP,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Test Indicator 3",
                full_name="Test Indicator Name 3",
                technical_name="test_indicator_3",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.JP_CABINET_OFFICE,
                ticker="001565532",
            )
        )

        result: list[SpecificEconomicDataNotUpdatedItem] = (
            ingest_specific_economic_data(
                indicators=[indicator_no_source], periods=[[self.target_period]]
            )
        )
        assert result == [
            SpecificEconomicDataNotUpdatedItem(
                indicator=indicator_no_source.full_name,
                period=self.target_period,
            )
        ]
        economic_data: QuerySet[EconomicDataModel] = EconomicDataModel.objects.all()
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=economic_data
        )
        assert result_dict == [
            {
                "indicator_id": indicator_no_source.id,
                "period": None,
                "data_value": None,
                "comment": "No scraping function found.",
            }
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_economic_data_creates_data_update_log(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN an existing economic data
        WHEN ingesting economic data to update it
        THEN an economic data update log is created
        """
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(year=2024, month=1, day=15),
            data_value=90.0,
            comment="",
        )
        mock_scraper: MagicMock = MagicMock()
        mock_scraper.return_value = [
            _success_scraping_result(
                period=date(year=2024, month=1, day=15), data_value=100.0
            )
        ]
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        ingest_economic_data(indicators=[self.indicator], use_frequency_lookback=False)

        economic_data: EconomicDataModel = EconomicDataModel.objects.get(
            indicator=self.indicator, period=date(year=2024, month=1, day=15)
        )
        queryset: QuerySet[EconomicDataUpdateLogModel] = (
            EconomicDataUpdateLogModel.objects.filter(economic_data=economic_data)
        )
        logs: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset, remove_foreign_key=True
        )
        assert logs == [
            {
                "logs": "Automated data update on TEST. Updated data_value from 90.0 to 100.0.",
            },
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_specific_economic_data_creates_data_update_log(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN an existing economic data
        WHEN ingesting specific economic data to update it
        THEN an economic data update log is created
        """
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(year=2024, month=1, day=15),
            data_value=90.0,
            comment="",
        )
        mock_scraper: MagicMock = MagicMock()
        mock_scraper.return_value = [
            _success_scraping_result(
                period=date(year=2024, month=1, day=15), data_value=100.0
            )
        ]
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        ingest_specific_economic_data(
            indicators=[self.indicator], periods=[[self.target_period]]
        )

        economic_data: EconomicDataModel = EconomicDataModel.objects.get(
            indicator=self.indicator, period=date(year=2024, month=1, day=15)
        )
        queryset: QuerySet[EconomicDataUpdateLogModel] = (
            EconomicDataUpdateLogModel.objects.filter(economic_data=economic_data)
        )
        logs: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset, remove_foreign_key=True
        )
        assert logs == [
            {
                "logs": "Automated data update on TEST. Updated data_value from 90.0 to 100.0.",
            },
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_historical_economic_data_success(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN a scraper returning multiple values
        WHEN ingesting historical economic data for a date window
        THEN only values within the date range are stored
        """
        mock_scraper: MagicMock = MagicMock()
        mock_scraper.return_value = [
            _success_scraping_result(
                period=date(year=2023, month=12, day=1), data_value=99.0
            ),
            _success_scraping_result(
                period=date(year=2024, month=1, day=1), data_value=100.0
            ),
            _success_scraping_result(
                period=date(year=2024, month=2, day=1), data_value=101.5
            ),
            _success_scraping_result(
                period=date(year=2025, month=1, day=1), data_value=110.0
            ),
        ]
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        result: list[SpecificEconomicDataNotUpdatedItem] = (
            ingest_historical_economic_data(
                indicators=[self.indicator],
                start_date=date(year=2024, month=1, day=1),
                end_date=date(year=2024, month=12, day=31),
            )
        )

        assert result == []
        mock_scraper.assert_called_once_with(
            self.indicator.ticker,
            None,
            self.indicator.frequency,
            self.indicator.location,
        )
        economic_data: QuerySet[EconomicDataModel] = EconomicDataModel.objects.filter(
            indicator=self.indicator
        ).order_by("period")
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=economic_data
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": date(year=2024, month=1, day=1),
                "data_value": 100.0,
                "comment": "",
            },
            {
                "indicator_id": self.indicator.id,
                "period": date(year=2024, month=2, day=1),
                "data_value": 101.5,
                "comment": "",
            },
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_historical_economic_data_no_values(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN a historical scraper that returns no usable values
        WHEN ingesting historical economic data
        THEN the indicator is listed as not updated
        """
        mock_scraper: MagicMock = MagicMock()
        mock_scraper.return_value = []
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        result: list[SpecificEconomicDataNotUpdatedItem] = (
            ingest_historical_economic_data(
                indicators=[self.indicator],
                start_date=date(year=2024, month=1, day=1),
                end_date=date(year=2024, month=12, day=31),
            )
        )

        assert result == [
            SpecificEconomicDataNotUpdatedItem(
                indicator=self.indicator.full_name,
                period="2024-01-01/2024-12-31",
            )
        ]

    @patch(
        target="economic_overview.services.economic_data.ingest.SOURCE_SCRAP_MAP",
        new_callable=dict,
    )
    def test_ingest_historical_economic_data_updates_existing(
        self, mock_source_scrap_map: MagicMock
    ) -> None:
        """
        GIVEN an existing observation for a period in the historical window
        WHEN ingesting historical economic data with a new value
        THEN the observation is updated without creating a change log
        """
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(year=2024, month=1, day=1),
            data_value=90.0,
            comment="old",
        )
        mock_scraper: MagicMock = MagicMock()
        mock_scraper.return_value = [
            _success_scraping_result(
                period=date(year=2024, month=1, day=1),
                data_value=100.0,
                comment="new",
            ),
        ]
        mock_source_scrap_map[EconomicDataSourceChoices.INSEE] = mock_scraper

        result: list[SpecificEconomicDataNotUpdatedItem] = (
            ingest_historical_economic_data(
                indicators=[self.indicator],
                start_date=date(year=2024, month=1, day=1),
                end_date=date(year=2024, month=12, day=31),
            )
        )

        assert result == []
        economic_data: QuerySet[EconomicDataModel] = EconomicDataModel.objects.filter(
            indicator=self.indicator
        ).order_by("period")
        assert convert_query_to_dictionary_list(queryset=economic_data) == [
            {
                "indicator_id": self.indicator.id,
                "period": date(year=2024, month=1, day=1),
                "data_value": 100.0,
                "comment": "new",
            },
        ]
        assert (
            EconomicDataUpdateLogModel.objects.filter(
                economic_data__indicator=self.indicator
            ).count()
            == 0
        )
