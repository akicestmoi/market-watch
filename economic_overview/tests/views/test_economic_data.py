"""Tests for economic data API views."""

from datetime import date
from unittest.mock import MagicMock, patch

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    ScheduleSyncStatusChoices,
)
from economic_overview.models.publication import PublicationScheduleModel


def _fr_indicator_response_payload() -> dict[str, object]:
    """Return the nested indicator JSON for the default FR fixture."""
    # Usage of dict: DRF response.json() wire shape.
    return {
        "full_name": "Test Indicator Name",
        "location": EconomicDataLocationChoices.FR.value,
        "category": EconomicDataCategoryChoices.BUSINESS.value,
        "subcategory": EconomicDataSubcategoryChoices.CONFIDENCE.value,
        "series_label": "Test Indicator",
        "technical_name": "test_indicator",
        "frequency": EconomicPublicationFrequencyChoices.MONTHLY.value,
        "source": EconomicDataSourceChoices.INSEE.value,
        "ticker": "001565530",
        "description": "",
        "source_url": "",
        "measure_type": "FLOW",
        "parent_series_label": "",
        "expansion_relation": "",
        "is_hidden": False,
        "publication_schedule_mode": "CALENDAR",
        "schedule_sync_status": "NOT_SYNCED",
    }


def _jp_indicator_response_payload() -> dict[str, object]:
    """Return the nested indicator JSON for the JP fixture."""
    # Usage of dict: DRF response.json() wire shape.
    return {
        "full_name": "Second test indicator name",
        "location": EconomicDataLocationChoices.JP.value,
        "category": EconomicDataCategoryChoices.MACROECONOMICS.value,
        "subcategory": EconomicDataSubcategoryChoices.GROWTH.value,
        "series_label": "Second test indicator",
        "technical_name": "second_test_indicator_name",
        "frequency": EconomicPublicationFrequencyChoices.QUARTERLY.value,
        "source": EconomicDataSourceChoices.JP_CABINET_OFFICE.value,
        "ticker": "001565531",
        "description": "",
        "source_url": "",
        "measure_type": "FLOW",
        "parent_series_label": "",
        "expansion_relation": "",
        "is_hidden": False,
        "publication_schedule_mode": "CALENDAR",
        "schedule_sync_status": "NOT_SYNCED",
    }


def _economic_data_response_item(
    *,
    data_id: int,
    indicator_payload: dict[str, object],
    period: str,
    data_value: float,
    comment: str,
) -> dict[str, object]:
    """Build one economic-data detailed response item."""
    # Usage of dict: DRF response.json() wire shape.
    return {
        "id": data_id,
        "indicator": indicator_payload,
        "period": period,
        "data_value": data_value,
        "comment": comment,
    }


class TestGenerateBaseEconomicIndicatorInformationView(APITestCase):
    """Test cases for GenerateBaseEconomicIndicatorInformationView."""

    GENERATE_INDICATOR_URL: str = "/generate-base-information"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/economics/indicator"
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
                ticker="001565530",
            )
        )
        self.indicator_next: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=2,
                location=EconomicDataLocationChoices.JP,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Second test indicator",
                full_name="Second test indicator name",
                technical_name="second_test_indicator_name",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                source=EconomicDataSourceChoices.JP_CABINET_OFFICE,
                ticker="001565531",
            )
        )
        self.period: date = date(year=2024, month=1, day=15)
        self.next_period: date = date(year=2024, month=2, day=15)
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=self.period,
            data_value=100.0,
            comment="Test comment",
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator_next,
            period=self.period,
            data_value=50.0,
            comment="Second Indicator test comment",
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=self.next_period,
            data_value=101.0,
            comment="Next period test comment",
        )

    @patch(target=("economic_overview.services.economic_data.indicators.json.load"))
    @patch(target="builtins.open")
    def test_generate_base_economic_indicator_information_success(
        self, mock_open: MagicMock, mock_json_load: MagicMock
    ) -> None:
        """
        GIVEN a valid economic_data.json file
        WHEN generating base economic indicator information
        THEN the indicators are successfully created
        """
        mock_open.return_value.__enter__.return_value = MagicMock()
        mock_json_load.return_value = [
            {
                "id": 2,
                "location": "FR",
                "category": "BUSINESS",
                "subcategory": "CONFIDENCE",
                "series_label": "New Test Indicator",
                "full_name": "New Test Indicator Name",
                "technical_name": "new_test_indicator",
                "frequency": "MONTHLY",
                "source": "INSEE",
                "ticker": "001565530",
                "base_unit": "",
                "base_currency": "",
                "default_mode": "Raw",
                "description": "Survey-based confidence index.",
                "source_url": "https://www.insee.fr/en/statistiques/serie/001565530",
                "measure_type": "FLOW",
                "parent_series_label": "",
                "expansion_relation": "",
                "is_hidden": False,
            }
        ]

        response: Response = self.client.post(
            path=f"{self.base_url}{self.GENERATE_INDICATOR_URL}",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Economic indicator information successfully generated."
        }
        assert EconomicIndicatorInformationModel.objects.filter(
            id=2,
            location=EconomicDataLocationChoices.FR,
            category=EconomicDataCategoryChoices.BUSINESS,
            subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
            series_label="New Test Indicator",
            full_name="New Test Indicator Name",
            technical_name="new_test_indicator",
            description="Survey-based confidence index.",
            source_url="https://www.insee.fr/en/statistiques/serie/001565530",
        ).exists()
        assert PublicationScheduleModel.objects.filter(
            indicator=EconomicIndicatorInformationModel.objects.get(id=2),
            previous_publication_date=None,
            current_publication_date=None,
            next_publication_date=None,
        ).exists()

    @patch(target=("economic_overview.services.economic_data.indicators.json.load"))
    @patch(target="builtins.open")
    def test_generate_base_preserves_synced_schedule_sync_status(
        self, mock_open: MagicMock, mock_json_load: MagicMock
    ) -> None:
        """
        GIVEN an existing indicator marked SYNCED
        WHEN generating base economic indicator information again
        THEN schedule_sync_status stays SYNCED
        """
        self.indicator.schedule_sync_status = ScheduleSyncStatusChoices.SYNCED
        self.indicator.save(update_fields=["schedule_sync_status"])
        mock_open.return_value.__enter__.return_value = MagicMock()
        mock_json_load.return_value = [
            {
                "id": 1,
                "location": "FR",
                "category": "BUSINESS",
                "subcategory": "CONFIDENCE",
                "series_label": "Test Indicator",
                "full_name": "Test Indicator Name",
                "technical_name": "test_indicator",
                "frequency": "MONTHLY",
                "source": "INSEE",
                "ticker": "001565530",
                "base_unit": "",
                "base_currency": "",
                "default_mode": "Raw",
                "description": "Survey-based confidence index.",
                "source_url": "https://www.insee.fr/en/statistiques/serie/001565530",
                "measure_type": "FLOW",
                "parent_series_label": "",
                "expansion_relation": "",
                "is_hidden": False,
            }
        ]

        response: Response = self.client.post(
            path=f"{self.base_url}{self.GENERATE_INDICATOR_URL}",
        )

        assert response.status_code == status.HTTP_200_OK
        self.indicator.refresh_from_db()
        assert (
            self.indicator.schedule_sync_status
            == ScheduleSyncStatusChoices.SYNCED.value
        )

    def test_get_economic_data_detailed_no_filters(self) -> None:
        """
        GIVEN existing economic data
        WHEN getting economic data detailed without filters
        THEN all data is returned
        """
        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == status.HTTP_200_OK
        economic_data: list[EconomicDataModel] = list(
            EconomicDataModel.objects.all().order_by("pk")
        )
        assert len(economic_data) == 3
        # economic_data is ordered by pk: FR period, JP period, FR next_period.
        assert response.json() == [
            _economic_data_response_item(
                data_id=economic_data[0].pk,
                indicator_payload=_fr_indicator_response_payload(),
                period=self.period.isoformat(),
                data_value=100.0,
                comment="Test comment",
            ),
            _economic_data_response_item(
                data_id=economic_data[1].pk,
                indicator_payload=_jp_indicator_response_payload(),
                period=self.period.isoformat(),
                data_value=50.0,
                comment="Second Indicator test comment",
            ),
            _economic_data_response_item(
                data_id=economic_data[2].pk,
                indicator_payload=_fr_indicator_response_payload(),
                period=self.next_period.isoformat(),
                data_value=101.0,
                comment="Next period test comment",
            ),
        ]

    def test_get_economic_data_detailed_with_indicator_names(self) -> None:
        """
        GIVEN existing economic data and indicator names
        WHEN getting economic data
        THEN the correct data is returned
        """
        params = {
            "indicator_names": self.indicator.full_name,
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        economic_data: list[EconomicDataModel] = list(
            EconomicDataModel.objects.filter(indicator=self.indicator).order_by(
                "period"
            )
        )
        # Filter keeps FR only; ordered by period so index 0 is self.period.
        assert response.json() == [
            _economic_data_response_item(
                data_id=economic_data[0].pk,
                indicator_payload=_fr_indicator_response_payload(),
                period=self.period.isoformat(),
                data_value=100.0,
                comment="Test comment",
            ),
            _economic_data_response_item(
                data_id=economic_data[1].pk,
                indicator_payload=_fr_indicator_response_payload(),
                period=self.next_period.isoformat(),
                data_value=101.0,
                comment="Next period test comment",
            ),
        ]

    def test_get_economic_data_detailed_with_period(self) -> None:
        """
        GIVEN existing economic data and a period
        WHEN getting economic data detailed
        THEN the correct data for that period is returned
        """
        params = {
            "period": self.period.isoformat(),
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        economic_data: list[EconomicDataModel] = list(
            EconomicDataModel.objects.filter(period=self.period).order_by("pk")
        )
        # Period filter keeps FR then JP at self.period, ordered by pk.
        assert response.json() == [
            _economic_data_response_item(
                data_id=economic_data[0].pk,
                indicator_payload=_fr_indicator_response_payload(),
                period=self.period.isoformat(),
                data_value=100.0,
                comment="Test comment",
            ),
            _economic_data_response_item(
                data_id=economic_data[1].pk,
                indicator_payload=_jp_indicator_response_payload(),
                period=self.period.isoformat(),
                data_value=50.0,
                comment="Second Indicator test comment",
            ),
        ]

    def test_get_economic_data_detailed_with_indicator_names_and_period(self) -> None:
        """
        GIVEN existing economic data, indicator names, and a period
        WHEN getting economic data detailed
        THEN the correct filtered data is returned
        """
        params = {
            "indicator_names": self.indicator.full_name,
            "period": self.period.isoformat(),
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        economic_data: EconomicDataModel = EconomicDataModel.objects.get(
            indicator=self.indicator, period=self.period
        )
        assert response.json() == [
            _economic_data_response_item(
                data_id=economic_data.pk,
                indicator_payload=_fr_indicator_response_payload(),
                period=self.period.isoformat(),
                data_value=100.0,
                comment="Test comment",
            )
        ]

    def test_get_economic_data_detailed_indicator_not_found(self) -> None:
        """
        GIVEN non-existent indicator names
        WHEN getting economic data detailed
        THEN a 404 error is returned
        """
        params = {
            "indicator_names": "NonExistent",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == {
            "error": "NotFound",
            "message": "indicators: ['NonExistent'] do not exist in database.",
            "status_code": 404,
        }

    def test_delete_economic_data_no_ids(self) -> None:
        """
        GIVEN no ids provided
        WHEN deleting economic data
        THEN a 400 error is returned (ids required)
        """
        response: Response = self.client.delete(path=self.base_url)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"ids": ["This field is required."]}
        }

    def test_delete_economic_data_by_ids(self) -> None:
        """
        GIVEN existing economic data
        WHEN deleting by IDs
        THEN the specified data is deleted
        """
        to_delete: list[EconomicDataModel] = list(
            EconomicDataModel.objects.filter(indicator=self.indicator)[:2]
        )
        ids_str: str = ",".join(str(d.pk) for d in to_delete)

        response: Response = self.client.delete(path=f"{self.base_url}?ids={ids_str}")

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Economic data successfully deleted",
            "deleted_count": 2,
        }
        for deleted_economic_data in to_delete:
            assert not EconomicDataModel.objects.filter(
                pk=deleted_economic_data.pk
            ).exists()
        assert EconomicDataModel.objects.count() == 1

    def test_delete_economic_data_ids_with_other_parameters(self) -> None:
        """
        GIVEN IDs and other parameters
        WHEN deleting economic data
        THEN data matching ids is deleted (other params ignored)
        """
        to_delete: list[EconomicDataModel] = list(
            EconomicDataModel.objects.filter(indicator=self.indicator)[:2]
        )
        ids_str: str = ",".join(str(d.pk) for d in to_delete)

        response: Response = self.client.delete(
            path=f"{self.base_url}?ids={ids_str}&start_date=2024-01-01"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Economic data successfully deleted",
            "deleted_count": 2,
        }
        for deleted_economic_data in to_delete:
            assert not EconomicDataModel.objects.filter(
                pk=deleted_economic_data.pk
            ).exists()


class TestIngestLatestEconomicDataView(APITestCase):
    """Test cases for IngestLatestEconomicDataView."""

    INGEST_LATEST_ECONOMIC_DATA_URL: str = "/ingest"
    INGEST_HISTORICAL_ECONOMIC_DATA_URL: str = "/ingest-historical"
    INGEST_SPECIFIC_ECONOMIC_DATA_URL: str = "/ingest-specific"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/economics/indicator"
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
                ticker="001565530",
            )
        )

    @patch(target="economic_overview.views.economic_data.update_publication_schedules")
    @patch(target="economic_overview.views.economic_data.ingest_economic_data")
    @patch(
        target="economic_overview.views.economic_data.get_economic_indicators_by_names"
    )
    def test_ingest_latest_economic_data_success(
        self,
        mock_get_indicators: MagicMock,
        mock_ingest: MagicMock,
        mock_update_schedules: MagicMock,
    ) -> None:
        """
        GIVEN seeded indicators
        WHEN ingesting latest economic data
        THEN the latest value is ingested for each indicator
        """
        mock_get_indicators.return_value = [self.indicator]
        mock_ingest.return_value = []
        mock_update_schedules.return_value = []

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_LATEST_ECONOMIC_DATA_URL}",
            data={},
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Latest economic data successfully ingested",
            "status": "success",
            "updated_indicators": [self.indicator.full_name],
            "indicator_not_updated": [],
            "schedule_not_updated": [],
        }
        mock_get_indicators.assert_called_once_with()

    @patch(target="economic_overview.views.economic_data.ingest_economic_data")
    @patch(
        target="economic_overview.views.economic_data.get_economic_indicators_by_names"
    )
    def test_ingest_latest_economic_data_without_update_schedule(
        self, mock_get_indicators: MagicMock, mock_ingest: MagicMock
    ) -> None:
        """
        GIVEN update_schedule=False
        WHEN ingesting latest economic data
        THEN schedules are not updated
        """
        mock_get_indicators.return_value = [self.indicator]
        mock_ingest.return_value = []

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_LATEST_ECONOMIC_DATA_URL}",
            data={"update_schedule": False},
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Latest economic data successfully ingested",
            "status": "success",
            "updated_indicators": [self.indicator.full_name],
            "indicator_not_updated": [],
            "schedule_not_updated": [],
        }

    @patch(
        target="economic_overview.views.economic_data.ingest_historical_economic_data"
    )
    @patch(
        target="economic_overview.views.economic_data.get_economic_indicators_by_names"
    )
    def test_ingest_historical_economic_data_success(
        self, mock_get_indicators: MagicMock, mock_ingest: MagicMock
    ) -> None:
        """
        GIVEN a date window
        WHEN ingesting historical economic data
        THEN values in the window are ingested
        """
        mock_get_indicators.return_value = [self.indicator]
        mock_ingest.return_value = []
        start_date: date = date(year=2024, month=1, day=1)
        end_date: date = date(year=2024, month=12, day=31)

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_HISTORICAL_ECONOMIC_DATA_URL}",
            data={
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "indicators": [self.indicator.full_name],
            },
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Historical economic data successfully ingested",
            "status": "success",
            "updated_indicators": [self.indicator.full_name],
            "indicator_not_updated": [],
        }
        mock_get_indicators.assert_called_once_with(
            indicator_names=[self.indicator.full_name]
        )
        mock_ingest.assert_called_once_with(
            indicators=[self.indicator], start_date=start_date, end_date=end_date
        )

    @patch(
        target="economic_overview.views.economic_data.ingest_historical_economic_data"
    )
    @patch(
        target="economic_overview.views.economic_data.get_economic_indicators_by_names"
    )
    def test_ingest_historical_economic_data_all_indicators(
        self, mock_get_indicators: MagicMock, mock_ingest: MagicMock
    ) -> None:
        """
        GIVEN an empty indicators list
        WHEN ingesting historical economic data
        THEN all indicators are selected
        """
        mock_get_indicators.return_value = [self.indicator]
        mock_ingest.return_value = []

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_HISTORICAL_ECONOMIC_DATA_URL}",
            data={
                "start_date": "2024-01-01",
                "end_date": "2024-12-31",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        mock_get_indicators.assert_called_once_with(indicator_names=[])

    def test_ingest_historical_economic_data_indicator_not_found(self) -> None:
        """
        GIVEN a non-existent indicator name
        WHEN ingesting historical economic data
        THEN a 404 error is returned
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_HISTORICAL_ECONOMIC_DATA_URL}",
            data={
                "start_date": "2024-01-01",
                "end_date": "2024-12-31",
                "indicators": ["NonExistent"],
            },
            format="json",
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == {
            "error": "NotFound",
            "message": "indicators: ['NonExistent'] do not exist in database.",
            "status_code": 404,
        }

    @patch(target="economic_overview.views.economic_data.ingest_specific_economic_data")
    @patch(
        target="economic_overview.views.economic_data.get_economic_indicators_by_names"
    )
    def test_ingest_specific_economic_data_success(
        self, mock_get_indicators: MagicMock, mock_ingest: MagicMock
    ) -> None:
        """
        GIVEN valid indicator names and periods
        WHEN ingesting specific economic data
        THEN the data is successfully ingested
        """
        mock_get_indicators.return_value = [self.indicator]
        mock_ingest.return_value = []

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ECONOMIC_DATA_URL}",
            data=[
                {
                    "indicator_name": self.indicator.full_name,
                    "periods": ["2024-01"],
                }
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Economic data successfully ingested",
            "status": "success",
            "indicator_not_updated": [],
        }

    def test_ingest_specific_economic_data_indicator_not_found(self) -> None:
        """
        GIVEN non-existent indicator names
        WHEN ingesting specific economic data
        THEN a 404 error is returned
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ECONOMIC_DATA_URL}",
            data=[
                {
                    "indicator_name": "NonExistent",
                    "periods": ["2024-01"],
                }
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == {
            "error": "NotFound",
            "message": "indicators: ['NonExistent'] do not exist in database.",
            "status_code": 404,
        }
