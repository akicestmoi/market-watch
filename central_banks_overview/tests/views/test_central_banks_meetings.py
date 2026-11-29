"""Tests for central bank meetings API views."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from freezegun import freeze_time
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from central_banks_overview.models import CentralBankChoices, CentralBankMeetingModel


@freeze_time(time_to_freeze="2024-01-01 12:00:00")
class TestCentralBankMeetingsViews(APITestCase):
    """Test cases for Central Bank Meetings API Views."""

    INGEST_MEETING_DATES_URL: str = "/ingest"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/central-banks/meeting-dates"
        self.test_date_1: datetime = datetime(
            year=2024, month=3, day=20, hour=13, minute=0, second=0, tzinfo=UTC
        )
        self.test_date_2: datetime = datetime(
            year=2024, month=5, day=1, hour=13, minute=0, second=0, tzinfo=UTC
        )
        self.test_date_3: datetime = datetime(
            year=2024, month=6, day=12, hour=13, minute=0, second=0, tzinfo=UTC
        )

        # Create FRB meetings
        self.frb_meeting_1: CentralBankMeetingModel = (
            CentralBankMeetingModel.objects.create(
                central_bank=CentralBankChoices.FRB,
                date=self.test_date_1,
            )
        )
        self.frb_meeting_2: CentralBankMeetingModel = (
            CentralBankMeetingModel.objects.create(
                central_bank=CentralBankChoices.FRB,
                date=self.test_date_2,
            )
        )

        # Create ECB meetings
        self.ecb_meeting_1: CentralBankMeetingModel = (
            CentralBankMeetingModel.objects.create(
                central_bank=CentralBankChoices.ECB,
                date=self.test_date_3,
            )
        )

    @patch(
        "central_banks_overview.services.central_banks_meetings.ingest_all_central_bank_meeting_dates"
    )
    def test_ingest_meeting_dates_success(self, mock_ingest: MagicMock) -> None:
        """
        GIVEN a request to ingest meeting dates
        WHEN ingesting central bank meeting dates
        THEN the meeting dates are successfully ingested
        """
        mock_ingest.return_value = None

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_MEETING_DATES_URL}",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Central Bank Meeting Dates successfully ingested"
        }
        mock_ingest.assert_called_once()

    def test_get_central_bank_meeting_dates_all(self) -> None:
        """
        GIVEN central bank meetings in the database
        WHEN getting all central bank meeting dates
        THEN all meeting dates are returned grouped by central bank
        """
        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == status.HTTP_200_OK
        # Usage of dict: response.json() wire shape (enum/date-time as str), not
        # the service TypedDict (CentralBankChoices / datetime).
        assert response.json() == [
            {
                "central_bank": CentralBankChoices.ECB.value,
                "meeting_dates": ["2024-06-12T15:00:00+02:00"],
            },
            {
                "central_bank": CentralBankChoices.FRB.value,
                "meeting_dates": [
                    "2024-03-20T14:00:00+01:00",
                    "2024-05-01T15:00:00+02:00",
                ],
            },
        ]

    def test_get_central_bank_meeting_dates_filtered(self) -> None:
        """
        GIVEN central bank meetings for multiple banks
        WHEN getting meeting dates for specific central banks
        THEN only meeting dates for those banks are returned
        """
        params: dict[str, str] = {
            "central_banks": CentralBankChoices.FRB.value,
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "central_bank": CentralBankChoices.FRB.value,
                "meeting_dates": [
                    "2024-03-20T14:00:00+01:00",
                    "2024-05-01T15:00:00+02:00",
                ],
            },
        ]

    def test_get_central_bank_meeting_dates_multiple_central_banks(self) -> None:
        """
        GIVEN central bank meetings for multiple banks
        WHEN getting meeting dates with comma-separated central_banks
        THEN meeting dates for all specified banks are returned
        """
        params: dict[str, str] = {
            "central_banks": f"{CentralBankChoices.FRB.value},{
                CentralBankChoices.ECB.value
            }",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "central_bank": CentralBankChoices.ECB.value,
                "meeting_dates": ["2024-06-12T15:00:00+02:00"],
            },
            {
                "central_bank": CentralBankChoices.FRB.value,
                "meeting_dates": [
                    "2024-03-20T14:00:00+01:00",
                    "2024-05-01T15:00:00+02:00",
                ],
            },
        ]

    def test_get_central_bank_meeting_dates_empty(self) -> None:
        """
        GIVEN no central bank meetings in the database
        WHEN getting all central bank meeting dates
        THEN an empty list is returned
        """
        CentralBankMeetingModel.objects.all().delete()

        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []
