"""Tests for central bank data API views."""

from datetime import date
from unittest.mock import MagicMock, patch

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from central_banks_overview.models import CentralBankChoices, CentralBankDataModel


class TestCentralBankDataViews(APITestCase):
    """Test cases for Central Bank Data API Views."""

    DATA_INGESTION_URL: str = "/ingest"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/central-banks/data"
        self.test_date: date = date(year=2024, month=1, day=15)
        self.test_date_2: date = date(year=2024, month=2, day=15)

        # Create central bank data for FRB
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

        # Create central bank data for ECB
        self.ecb_data_1: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=self.test_date,
            value=4.0,
            comment="",
        )

    @patch(
        "central_banks_overview.services.central_banks_data.ingest_requested_central_bank_data"
    )
    def test_ingest_central_bank_data_success(self, mock_ingest: MagicMock) -> None:
        """
        GIVEN valid central bank data ingestion request
        WHEN ingesting central bank data
        THEN the data is successfully ingested
        """
        mock_ingest.return_value = [
            {
                "data_name": "FRB Target Fed Funds Rate",
                "date": self.test_date,
            }
        ]

        payload: list[dict[str, str]] = [
            {
                "central_bank": CentralBankChoices.FRB.value,
                "date": self.test_date.isoformat(),
            }
        ]
        response: Response = self.client.post(
            path=f"{self.base_url}{self.DATA_INGESTION_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        # Usage of dict: response.json() wire shape (date as ISO str), not the
        # service TypedDict (date as date).
        assert response.json() == {
            "message": "Central Bank Data successfully ingested",
            "updates": [
                {
                    "data_name": "FRB Target Fed Funds Rate",
                    "date": self.test_date.isoformat(),
                }
            ],
        }
        mock_ingest.assert_called_once()

    @patch(
        "central_banks_overview.services.central_banks_data.ingest_requested_central_bank_data"
    )
    def test_ingest_central_bank_data_multiple_central_banks(
        self, mock_ingest: MagicMock
    ) -> None:
        """
        GIVEN request with multiple central banks
        WHEN ingesting central bank data
        THEN data for all central banks is ingested
        """
        mock_ingest.return_value = []

        payload: list[dict[str, str]] = [
            {
                "central_bank": CentralBankChoices.FRB.value,
                "date": self.test_date.isoformat(),
            },
            {
                "central_bank": CentralBankChoices.ECB.value,
                "date": self.test_date.isoformat(),
            },
        ]
        response: Response = self.client.post(
            path=f"{self.base_url}{self.DATA_INGESTION_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Central Bank Data successfully ingested",
            "updates": [],
        }
        mock_ingest.assert_called_once()

    def test_ingest_central_bank_data_invalid_central_bank(self) -> None:
        """
        GIVEN request with invalid central bank value
        WHEN ingesting central bank data
        THEN a validation error is returned
        """
        payload: list[dict[str, str]] = [
            {
                "central_bank": "INVALID",
                "date": self.test_date.isoformat(),
            },
        ]
        response: Response = self.client.post(
            path=f"{self.base_url}{self.DATA_INGESTION_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_ingest_central_bank_data_missing_date(self) -> None:
        """
        GIVEN request without date
        WHEN ingesting central bank data
        THEN a validation error is returned
        """
        payload: list[dict[str, str]] = [
            {
                "central_bank": CentralBankChoices.FRB.value,
            },
        ]
        response: Response = self.client.post(
            path=f"{self.base_url}{self.DATA_INGESTION_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_list_central_bank_data_with_date(self) -> None:
        """
        GIVEN central bank data for a specific date
        WHEN listing central bank data with date parameter
        THEN the correct data for that date is returned
        """
        params: dict[str, str | bool] = {
            "date": self.test_date.isoformat(),
        }
        response: Response = self.client.get(path=f"{self.base_url}", data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.frb_data_1.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "short_name": "FRB_FEDFUNDS",
                "full_name": "FRB Target Fed Funds Rate",
                "date": self.test_date.isoformat(),
                "value": 5.25,
                "comment": "",
            },
            {
                "id": self.ecb_data_1.pk,
                "central_bank": CentralBankChoices.ECB.value,
                "short_name": "ECB_Deposit",
                "full_name": "ECB Deposit Facility Rate",
                "date": self.test_date.isoformat(),
                "value": 4.0,
                "comment": "",
            },
        ]

    def test_list_central_bank_data_with_central_banks_filter(self) -> None:
        """
        GIVEN central bank data for multiple central banks
        WHEN listing central bank data with central_banks filter
        THEN only data for specified central banks is returned
        """
        params: dict[str, str | bool] = {
            "date": self.test_date.isoformat(),
            "central_banks": CentralBankChoices.FRB.value,
        }
        response: Response = self.client.get(path=f"{self.base_url}", data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.frb_data_1.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "short_name": "FRB_FEDFUNDS",
                "full_name": "FRB Target Fed Funds Rate",
                "date": self.test_date.isoformat(),
                "value": 5.25,
                "comment": "",
            },
        ]

    def test_list_central_bank_data_with_multiple_central_banks_filter(self) -> None:
        """
        GIVEN central bank data for multiple central banks
        WHEN listing central bank data with comma-separated central_banks
        THEN data for all specified central banks is returned
        """
        params: dict[str, str | bool] = {
            "date": self.test_date.isoformat(),
            "central_banks": f"{CentralBankChoices.FRB.value},{
                CentralBankChoices.ECB.value
            }",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.frb_data_1.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "short_name": "FRB_FEDFUNDS",
                "full_name": "FRB Target Fed Funds Rate",
                "date": self.test_date.isoformat(),
                "value": 5.25,
                "comment": "",
            },
            {
                "id": self.ecb_data_1.pk,
                "central_bank": CentralBankChoices.ECB.value,
                "short_name": "ECB_Deposit",
                "full_name": "ECB Deposit Facility Rate",
                "date": self.test_date.isoformat(),
                "value": 4.0,
                "comment": "",
            },
        ]

    def test_list_central_bank_data_with_last_value(self) -> None:
        """
        GIVEN central bank data for multiple dates
        WHEN listing central bank data with last_value=True
        THEN only the latest data for each short_name is returned
        """
        params: dict[str, str | bool] = {
            "last_value": True,
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.ecb_data_1.pk,
                "central_bank": CentralBankChoices.ECB.value,
                "short_name": "ECB_Deposit",
                "full_name": "ECB Deposit Facility Rate",
                "date": self.test_date.isoformat(),
                "value": 4.0,
                "comment": "",
            },
            {
                "id": self.frb_data_2.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "short_name": "FRB_FEDFUNDS",
                "full_name": "FRB Target Fed Funds Rate",
                "date": self.test_date_2.isoformat(),
                "value": 5.50,
                "comment": "",
            },
        ]

    def test_list_central_bank_data_no_filters(self) -> None:
        """
        GIVEN central bank data in the database
        WHEN listing central bank data without filters
        THEN all data is returned
        """
        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.frb_data_1.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "short_name": "FRB_FEDFUNDS",
                "full_name": "FRB Target Fed Funds Rate",
                "date": self.test_date.isoformat(),
                "value": 5.25,
                "comment": "",
            },
            {
                "id": self.frb_data_2.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "short_name": "FRB_FEDFUNDS",
                "full_name": "FRB Target Fed Funds Rate",
                "date": self.test_date_2.isoformat(),
                "value": 5.50,
                "comment": "",
            },
            {
                "id": self.ecb_data_1.pk,
                "central_bank": CentralBankChoices.ECB.value,
                "short_name": "ECB_Deposit",
                "full_name": "ECB Deposit Facility Rate",
                "date": self.test_date.isoformat(),
                "value": 4.0,
                "comment": "",
            },
        ]

    def test_list_central_bank_data_empty(self) -> None:
        """
        GIVEN no central bank data for a date
        WHEN listing central bank data for that date
        THEN an empty list is returned
        """
        params: dict[str, str | bool] = {
            "date": date(year=2025, month=1, day=1).isoformat(),
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []

    def test_delete_central_bank_data_no_ids(self) -> None:
        """
        GIVEN no ids provided
        WHEN deleting central bank data
        THEN no data is deleted and deleted_count is 0
        """
        response: Response = self.client.delete(path=self.base_url)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Central Bank Data successfully deleted",
            "deleted_count": 0,
        }
        assert CentralBankDataModel.objects.count() == 3

    def test_delete_central_bank_data_by_ids(self) -> None:
        """
        GIVEN existing central bank data
        WHEN deleting by IDs
        THEN the specified data is deleted
        """
        data1: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
        )
        data2: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=self.test_date_2,
            value=4.0,
        )

        response: Response = self.client.delete(
            path=f"{self.base_url}?ids={data1.pk},{data2.pk}",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Central Bank Data successfully deleted",
            "deleted_count": 2,
        }
        assert not CentralBankDataModel.objects.filter(pk=data1.pk).exists()
        assert not CentralBankDataModel.objects.filter(pk=data2.pk).exists()

    def test_delete_central_bank_data_ids_with_other_parameters(self) -> None:
        """
        GIVEN IDs and other parameters
        WHEN deleting central bank data
        THEN data matching ids is deleted (other params ignored)
        """
        data1: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
        )
        data2: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=self.test_date_2,
            value=4.0,
        )

        response: Response = self.client.delete(
            path=f"{self.base_url}?ids={data1.pk},{data2.pk}&start_date=2024-01-01",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Central Bank Data successfully deleted",
            "deleted_count": 2,
        }
        assert not CentralBankDataModel.objects.filter(pk=data1.pk).exists()
        assert not CentralBankDataModel.objects.filter(pk=data2.pk).exists()
