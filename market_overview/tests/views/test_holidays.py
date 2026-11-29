"""Tests for holiday API views."""

from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from freezegun import freeze_time
from pydantic import TypeAdapter
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from core.testing import load_json_mock
from market_overview.models.common import LocationChoices
from market_overview.models.holidays import HolidayModel
from market_overview.services.holidays import (
    _HolidayApiItem,
)

_HOLIDAY_API_ITEMS_ADAPTER: TypeAdapter[list[_HolidayApiItem]] = TypeAdapter[
    list[_HolidayApiItem]
](type=list[_HolidayApiItem])

_HOLIDAY_API_RESPONSE_FR_RAW: dict[str, object] | list[object] = load_json_mock(
    file_path="market_overview/tests/mock_web_data/holidays/api_response_fr.json"
)
HOLIDAY_API_RESPONSE_FR: list[_HolidayApiItem] = (
    _HOLIDAY_API_ITEMS_ADAPTER.validate_python(_HOLIDAY_API_RESPONSE_FR_RAW)
)
_HOLIDAY_API_RESPONSE_US_RAW: dict[str, object] | list[object] = load_json_mock(
    file_path="market_overview/tests/mock_web_data/holidays/api_response_us.json"
)
HOLIDAY_API_RESPONSE_US: list[_HolidayApiItem] = (
    _HOLIDAY_API_ITEMS_ADAPTER.validate_python(_HOLIDAY_API_RESPONSE_US_RAW)
)
HOLIDAY_API_RESPONSE_JP: list[_HolidayApiItem] = []
HOLIDAY_API_RESPONSE_ALL: list[list[_HolidayApiItem]] = [
    HOLIDAY_API_RESPONSE_US,
    HOLIDAY_API_RESPONSE_FR,
    HOLIDAY_API_RESPONSE_JP,
]


class TestHolidaysIngestionViews(APITestCase):
    """Test cases for Holidays Ingestion Views."""

    INGEST_HOLIDAYS_URL: str = "/ingest"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/markets/holidays"

    @freeze_time(time_to_freeze="2025-01-01")
    @patch(target="market_overview.services.holidays._call_holiday_api")
    def test_ingest_holidays_success(self, mock_call_holiday_api: MagicMock) -> None:
        """
        GIVEN a holiday API response
        WHEN ingesting holidays
        THEN the holidays should be ingested successfully
        """
        mock_call_holiday_api.side_effect = HOLIDAY_API_RESPONSE_ALL
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_HOLIDAYS_URL}",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {"message": "Holidays successfully ingested."}
        assert mock_call_holiday_api.call_count == 3
        assert HolidayModel.objects.all().count() == sum(
            len(response) for response in HOLIDAY_API_RESPONSE_ALL
        )

    @freeze_time(time_to_freeze="2025-01-01")
    @patch(target="market_overview.services.holidays._call_holiday_api")
    def test_ingest_holidays_with_location(
        self, mock_call_holiday_api: MagicMock
    ) -> None:
        """
        GIVEN a holiday API response
        WHEN ingesting holidays with a specific location
        THEN the holidays should be ingested successfully for the specific location
        """
        mock_call_holiday_api.return_value = HOLIDAY_API_RESPONSE_FR
        payload: dict[str, str] = {"location": LocationChoices.US.value}
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_HOLIDAYS_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {"message": "Holidays successfully ingested."}
        assert HolidayModel.objects.filter().count() == len(HOLIDAY_API_RESPONSE_FR)
        other_holidays_nb: int = HolidayModel.objects.exclude(
            location=LocationChoices.FR.value
        ).count()
        assert other_holidays_nb == 0

    @freeze_time(time_to_freeze="2025-01-01")
    @patch(target="market_overview.services.holidays._call_holiday_api")
    def test_ingest_holidays_with_date_parameter(
        self, mock_call_holiday_api: MagicMock
    ) -> None:
        """
        GIVEN a holiday API response
        WHEN ingesting holidays with a date parameter
        THEN the holidays should be ingested successfully for the specific date
        """
        mock_call_holiday_api.return_value = HOLIDAY_API_RESPONSE_FR
        test_date: date = date(year=2025, month=11, day=1)
        payload: dict[str, str] = {"date": test_date.isoformat()}
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_HOLIDAYS_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {"message": "Holidays successfully ingested."}
        assert HolidayModel.objects.all().count() == len(
            [
                data
                for data in HOLIDAY_API_RESPONSE_FR
                if data["date"] >= test_date.isoformat()
            ]
        )
        assert HolidayModel.objects.filter(date__lt=test_date).count() == 0

    @freeze_time(time_to_freeze="2025-11-01")
    @patch(target="market_overview.services.holidays._call_holiday_api")
    def test_ingest_holidays_over_year(self, mock_call_holiday_api: MagicMock) -> None:
        """
        GIVEN a holiday API response
        WHEN ingesting holidays without a date parameter
        THEN API should be called twice (over the year), starting from the current date
        """
        mock_call_holiday_api.side_effect = [HOLIDAY_API_RESPONSE_FR, []]
        payload: dict[str, str] = {"location": LocationChoices.FR.value}
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_HOLIDAYS_URL}",
            data=payload,
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {"message": "Holidays successfully ingested."}
        assert mock_call_holiday_api.call_count == 2


class TestHolidaysViews(APITestCase):
    """Test cases for Holidays Views."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_date: date = date(year=2025, month=11, day=1)
        self.base_url: str = "/markets/holidays"
        HolidayModel.objects.create(
            date=self.base_date,
            name="Test US Holiday",
            location=LocationChoices.US.value,
        )
        HolidayModel.objects.create(
            date=date(year=2025, month=1, day=1),
            name="Test FR Holiday",
            location=LocationChoices.FR.value,
        )
        HolidayModel.objects.create(
            date=date(year=2026, month=5, day=1),
            name="Test JP Holiday",
            location=LocationChoices.JP.value,
        )
        HolidayModel.objects.create(
            date=self.base_date,
            name="Other Test JP Holiday",
            location=LocationChoices.JP.value,
        )

    def test_list_holidays_success(self) -> None:
        """
        GIVEN holidays in the database
        WHEN listing holidays
        THEN all holidays should be listed successfully
        """
        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": self.base_date.isoformat(),
                "location": "US",
                "name": "Test US Holiday",
            },
            {
                "date": "2025-01-01",
                "location": "FR",
                "name": "Test FR Holiday",
            },
            {
                "date": "2026-05-01",
                "location": "JP",
                "name": "Test JP Holiday",
            },
            {
                "date": self.base_date.isoformat(),
                "location": "JP",
                "name": "Other Test JP Holiday",
            },
        ]

    def test_list_holidays_with_filters_success(self) -> None:
        """
        GIVEN holidays in the database
        WHEN listing holidays with filters
        THEN the holidays should be listed successfully for the specific filters
        """
        params: dict[str, str | int] = {
            "location": LocationChoices.JP.value,
            "year": 2026,
            "months": 5,
        }
        response: Response = self.client.get(path=self.base_url, data=params)
        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": "2026-05-01",
                "location": "JP",
                "name": "Test JP Holiday",
            }
        ]

    def test_list_holidays_with_location_only(self) -> None:
        """
        GIVEN holidays stored for a location
        WHEN GET holidays is called with only a location filter
        THEN holidays for that location are returned
        """
        params: dict[str, str] = {
            "location": LocationChoices.JP.value,
        }
        response: Response = self.client.get(path=self.base_url, data=params)
        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": "2026-05-01",
                "location": "JP",
                "name": "Test JP Holiday",
            },
            {
                "date": self.base_date.isoformat(),
                "location": "JP",
                "name": "Other Test JP Holiday",
            },
        ]

    def test_list_holidays_with_year_only(self) -> None:
        """
        GIVEN holidays in the database
        WHEN listing holidays with year filter only
        THEN the holidays should be listed successfully for the specific year
        """
        params: dict[str, int] = {
            "year": 2025,
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": self.base_date.isoformat(),
                "location": "US",
                "name": "Test US Holiday",
            },
            {
                "date": "2025-01-01",
                "location": "FR",
                "name": "Test FR Holiday",
            },
            {
                "date": self.base_date.isoformat(),
                "location": "JP",
                "name": "Other Test JP Holiday",
            },
        ]

    def test_list_holidays_with_months_only(self) -> None:
        """
        GIVEN holidays in the database
        WHEN listing holidays with months filter only
        THEN the holidays should be listed successfully for the specific months
        """
        params: dict[str, str] = {
            "months": "1,2,3,4,5",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": "2025-01-01",
                "location": "FR",
                "name": "Test FR Holiday",
            },
            {
                "date": "2026-05-01",
                "location": "JP",
                "name": "Test JP Holiday",
            },
        ]

    def test_list_holidays_with_filters_empty(self) -> None:
        """
        GIVEN holidays in the database
        WHEN listing holidays with filters
        THEN the holidays should be listed successfully for the specific filters
        """
        params: dict[str, str | int] = {
            "location": LocationChoices.US.value,
            "year": 2025,
            "months": "1,2,3",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []

    def test_list_holidays_with_invalid_months_format(self) -> None:
        """
        GIVEN holidays in the database
        WHEN listing holidays with invalid months format
        THEN a 400 Bad Request should be returned
        """
        params = {
            "months": "invalid,format",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {"error_message": {"months": ["Invalid month."]}}

    def test_list_holidays_with_invalid_location(self) -> None:
        """
        GIVEN holidays in the database
        WHEN listing holidays with invalid location
        THEN a 400 Bad Request should be returned
        """
        params: dict[str, str] = {
            "location": "INVALID",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"location": ['"INVALID" is not a valid choice.']}
        }

    def test_delete_holidays_success(self) -> None:
        """
        GIVEN holidays in the database
        WHEN deleting holidays for a given dates
        THEN all holidays before the given date should be deleted successfully
        """
        assert HolidayModel.objects.all().count() == 4
        query_params: str = f"date={(self.base_date + timedelta(days=1)).isoformat()}"
        response: Response = self.client.delete(path=f"{self.base_url}?{query_params}")

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"message": "Holidays successfully deleted."}
        assert HolidayModel.objects.all().count() == 1

    def test_delete_holidays_missing_date(self) -> None:
        """
        GIVEN holidays in the database
        WHEN deleting holidays with missing date parameter
        THEN a 400 Bad Request should be returned
        """
        response: Response = self.client.delete(path=self.base_url)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"date": ["This field is required."]}
        }

    def test_delete_holidays_invalid_date_format(self) -> None:
        """
        GIVEN holidays in the database
        WHEN deleting holidays with invalid date format
        THEN a 400 Bad Request should be returned
        """
        response: Response = self.client.delete(
            path=f"{self.base_url}?date=invalid-date"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "date": [
                    "Date has wrong format. Use one of these formats instead: "
                    "YYYY-MM-DD."
                ]
            }
        }
