"""Tests for economic data update logs API views."""

from datetime import date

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
    EconomicDataUpdateLogModel,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
)


class GetEconomicDataUpdateLogsViewTests(APITestCase):
    """Tests for GET economics/indicator/get-data-update-logs."""

    def setUp(self) -> None:
        """Create one indicator observation and update log."""
        self.indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=91050,
                location=EconomicDataLocationChoices.FR,
                category=EconomicDataCategoryChoices.BUSINESS,
                subcategory=EconomicDataSubcategoryChoices.PRODUCTION,
                series_label="Test Series",
                full_name="France Test Series",
                technical_name="Test Series",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="test_ticker_logs",
            )
        )
        self.economic_data: EconomicDataModel = EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(year=2026, month=1, day=1),
            data_value=10.0,
        )
        EconomicDataUpdateLogModel.objects.create(
            economic_data=self.economic_data,
            logs="Updated data_value from 9.0 to 10.0.",
        )
        self.url: str = "/economics/indicator/get-data-update-logs"

    def test_get_economic_data_update_logs_success(self) -> None:
        """
        GIVEN an economic data update log for a ticker
        WHEN GET /economics/indicator/get-data-update-logs is called with that ticker
        THEN the log payload is returned
        """
        response: Response = self.client.get(
            path=self.url,
            data={"ticker": self.indicator.ticker},
        )
        assert response.status_code == status.HTTP_200_OK
        assert response.data == [
            {
                "economic_data_id": self.economic_data.pk,
                "logs": "Updated data_value from 9.0 to 10.0.",
            }
        ]

    def test_get_economic_data_update_logs_indicator_not_found(self) -> None:
        """
        GIVEN no indicator with the requested ticker
        WHEN GET /economics/indicator/get-data-update-logs is called
        THEN a 404 response is returned
        """
        response: Response = self.client.get(
            path=self.url,
            data={"ticker": "missing_ticker"},
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
