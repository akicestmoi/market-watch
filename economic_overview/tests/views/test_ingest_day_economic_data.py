"""Tests for publication-day economic data ingest."""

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
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
)
from economic_overview.services.economic_data.ingest import (
    EconomicPublicationDayIngestResult,
)
from economic_overview.views.economic_data import _DayEconomicDataIngestionResponseBody


class TestIngestDayEconomicDataView(APITestCase):
    """Test cases for POST /economics/indicator/ingest-for-day."""

    def setUp(self) -> None:
        """Create one indicator for response assertions."""
        self.base_url: str = "/economics/indicator/ingest-for-day"
        self.indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=91001,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="GDP Day Test",
                full_name="US GDP Day Test",
                technical_name="us_gdp_day_test",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="GDP_DAY_TEST",
                base_unit="B",
                base_currency="USD",
                default_mode=IndicatorDisplayModeChoices.RAW,
            )
        )

    @patch(
        target=(
            "economic_overview.services.economic_data.ingest."
            "ingest_economic_data_for_publication_day"
        )
    )
    def test_ingest_day_economic_data_success(
        self, mock_ingest_for_day: MagicMock
    ) -> None:
        """
        GIVEN a publication day with scheduled indicators
        WHEN POST /economics/indicator/ingest-for-day is called
        THEN the day ingest service runs and returns 201
        """
        mock_ingest_for_day.return_value = EconomicPublicationDayIngestResult(
            date="2025-12-15",
            updated_indicators=[self.indicator.full_name],
            indicator_not_updated=[],
            schedule_not_updated=[],
        )

        response: Response = self.client.post(
            path=self.base_url,
            data={"date": "2025-12-15", "update_schedule": True},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == _DayEconomicDataIngestionResponseBody(
            message="Economic data for publication day successfully ingested",
            date="2025-12-15",
            updated_indicators=[self.indicator.full_name],
            indicator_not_updated=[],
            schedule_not_updated=[],
        )
        mock_ingest_for_day.assert_called_once_with(
            publication_day=date(year=2025, month=12, day=15),
            update_schedule=True,
        )
