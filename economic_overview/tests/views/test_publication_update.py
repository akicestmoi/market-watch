"""Tests for publication update API views."""

import json
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from freezegun import freeze_time
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from core.models import LocationChoices
from core.testing import MockResponse, load_json_mock
from economic_overview.models.common import (
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    ScheduleSyncStatusChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from economic_overview.services.scrapers.insee import (
    _get_insee_publication_schedule,
    get_publication_dates_from_insee,
)


class TestUpdatePublicationScheduleView(APITestCase):
    """Test cases for UpdatePublicationScheduleView."""

    UPDATE_PUBLICATION_SCHEDULE_URL: str = "/update"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/economics/schedule"
        self.indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=1,
                location=LocationChoices.FR,
                category=EconomicDataCategoryChoices.BUSINESS,
                subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                series_label="Test Indicator",
                full_name="Test Indicator Name",
                technical_name="Foreign trade results",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="001565530",
            )
        )
        self.schedule: PublicationScheduleModel = (
            PublicationScheduleModel.objects.create(indicator=self.indicator)
        )
        loaded_schedule: dict[str, object] | list[object] = load_json_mock(
            file_path="economic_overview/tests/mock_web_data/insee/schedule/success.json"
        )
        assert isinstance(loaded_schedule, dict)
        self.mock_insee_publication_schedule_success: dict[str, object] = (
            loaded_schedule
        )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        _get_insee_publication_schedule.cache_clear()
        get_publication_dates_from_insee.cache_clear()

    @freeze_time(time_to_freeze="2025-11-01")
    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_update_publication_schedule_success(self, mock_post: MagicMock) -> None:
        """
        GIVEN valid indicator names with successful INSEE API response
        WHEN updating publication schedules
        THEN the schedules are successfully updated
        """
        mock_post.return_value = MockResponse(
            status_code=200,
            content=json.dumps(
                obj=self.mock_insee_publication_schedule_success
            ).encode(),
        )

        payload: dict[str, list[str]] = {
            "indicator_names": [self.indicator.full_name],
        }
        response: Response = self.client.post(
            path=f"{self.base_url}{self.UPDATE_PUBLICATION_SCHEDULE_URL}",
            data=payload,
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Publication schedule successfully updated.",
            "status": "success",
            "schedule_not_updated": [],
        }
        self.schedule.refresh_from_db()
        assert self.schedule.convert_to_dict() == {
            "indicator_id": self.indicator.id,
            "previous_publication_date": None,
            "current_publication_date": datetime(
                year=2025, month=12, day=5, hour=7, minute=45, second=0, tzinfo=UTC
            ),
            "next_publication_date": datetime(
                year=2026, month=3, day=10, hour=7, minute=45, second=0, tzinfo=UTC
            ),
        }

    @freeze_time(time_to_freeze="2025-11-01")
    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_update_publication_schedule_empty_list_updates_all(
        self, mock_post: MagicMock
    ) -> None:
        """
        GIVEN an empty indicator_names list
        WHEN updating publication schedules
        THEN all indicators are updated
        """
        mock_post.return_value = MockResponse(
            status_code=200,
            content=json.dumps(
                obj=self.mock_insee_publication_schedule_success
            ).encode(),
        )

        response: Response = self.client.post(
            path=f"{self.base_url}{self.UPDATE_PUBLICATION_SCHEDULE_URL}",
            data={"indicator_names": []},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Publication schedule successfully updated.",
            "status": "success",
            "schedule_not_updated": [],
        }
        self.schedule.refresh_from_db()
        assert self.schedule.current_publication_date is not None

    def test_update_publication_schedule_indicator_not_found(self) -> None:
        """
        GIVEN non-existent indicator names
        WHEN updating publication schedules
        THEN a 404 error is returned
        """
        payload: dict[str, list[str]] = {
            "indicator_names": ["NonExistent"],
        }
        response: Response = self.client.post(
            path=f"{self.base_url}{self.UPDATE_PUBLICATION_SCHEDULE_URL}",
            data=payload,
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert (
            response.json()["message"]
            == "indicators: ['NonExistent'] do not exist in database."
        )

    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_update_publication_schedule_http_error(self, mock_post: MagicMock) -> None:
        """
        GIVEN an HTTP error from INSEE API
        WHEN updating publication schedules
        THEN the schedule is not updated
        """
        mock_post.return_value = MockResponse(status_code=404, content=b"Not Found")

        payload: dict[str, list[str]] = {
            "indicator_names": [self.indicator.full_name],
        }
        response: Response = self.client.post(
            path=f"{self.base_url}{self.UPDATE_PUBLICATION_SCHEDULE_URL}",
            data=payload,
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Publication schedule successfully updated.",
            "status": "partial",
            "schedule_not_updated": [self.indicator.full_name],
        }

    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_update_publication_schedule_empty_documents(
        self, mock_post: MagicMock
    ) -> None:
        """
        GIVEN an INSEE API response with empty documents
        WHEN updating publication schedules
        THEN the schedule is not updated
        """
        mock_data: dict[str, list[object]] = {"documents": []}
        mock_post.return_value = MockResponse(
            status_code=200, content=json.dumps(obj=mock_data).encode()
        )

        payload: dict[str, list[str]] = {
            "indicator_names": [self.indicator.full_name],
        }
        response: Response = self.client.post(
            path=f"{self.base_url}{self.UPDATE_PUBLICATION_SCHEDULE_URL}",
            data=payload,
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Publication schedule successfully updated.",
            "status": "partial",
            "schedule_not_updated": [self.indicator.full_name],
        }

    @patch(
        target="economic_overview.services.publication.PUBLICATION_SOURCE_MAP",
        new=dict[EconomicDataSourceChoices, object](),
    )
    def test_update_publication_schedule_no_publication_function(self) -> None:
        """
        GIVEN an indicator with no publication function in PUBLICATION_SOURCE_MAP
        WHEN updating publication schedules
        THEN the request succeeds and the indicator is listed as not updated
        """
        payload: dict[str, list[str]] = {
            "indicator_names": [self.indicator.full_name],
        }
        response: Response = self.client.post(
            path=f"{self.base_url}{self.UPDATE_PUBLICATION_SCHEDULE_URL}",
            data=payload,
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Publication schedule successfully updated.",
            "status": "partial",
            "schedule_not_updated": [self.indicator.full_name],
        }


class TestListScheduleNotSyncedIndicatorsView(APITestCase):
    """Test cases for ListScheduleNotSyncedIndicatorsView."""

    def setUp(self) -> None:
        """Create not-synced and synced indicators for the list endpoint."""
        self.base_url: str = "/economics/indicator/schedules-not-synced"
        self.not_synced_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=1,
                location=LocationChoices.FR,
                category=EconomicDataCategoryChoices.BUSINESS,
                subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                series_label="Test Indicator",
                full_name="Test Indicator Name",
                technical_name="test_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="001565530",
                schedule_sync_status=ScheduleSyncStatusChoices.NOT_SYNCED,
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=self.not_synced_indicator,
            current_publication_date=datetime(
                year=2026, month=12, day=1, hour=15, minute=0, tzinfo=UTC
            ),
        )
        hidden_not_synced_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=2,
                location=LocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Hidden Indicator",
                full_name="Hidden Indicator Name",
                technical_name="hidden_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="HIDDEN1",
                is_hidden=True,
                schedule_sync_status=ScheduleSyncStatusChoices.NOT_SYNCED,
            )
        )
        PublicationScheduleModel.objects.create(indicator=hidden_not_synced_indicator)
        synced_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=3,
                location=LocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Synced Indicator",
                full_name="Synced Indicator Name",
                technical_name="synced_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="SYNCED1",
                schedule_sync_status=ScheduleSyncStatusChoices.SYNCED,
            )
        )
        PublicationScheduleModel.objects.create(indicator=synced_indicator)

    def test_list_schedule_not_synced_indicators(self) -> None:
        """
        GIVEN visible and hidden not-synced indicators plus one synced indicator
        WHEN GET /economics/indicator/schedules-not-synced is called
        THEN both not-synced indicators are returned
        """
        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "indicators": [
                {
                    "full_name": "Hidden Indicator Name",
                    "location": "US",
                    "source": "FRED",
                    "is_hidden": True,
                    "schedule_sync_status": "NOT_SYNCED",
                    "current_publication_date": None,
                    "next_publication_date": None,
                },
                {
                    "full_name": "Test Indicator Name",
                    "location": "FR",
                    "source": "INSEE",
                    "is_hidden": False,
                    "schedule_sync_status": "NOT_SYNCED",
                    "current_publication_date": "2026-12-01T15:00:00+00:00",
                    "next_publication_date": None,
                },
            ]
        }


class TestSyncNotSyncedIndicatorsView(APITestCase):
    """Test cases for SyncNotSyncedIndicatorsView."""

    def setUp(self) -> None:
        """Create not-synced and synced indicators for the sync endpoint."""
        self.base_url: str = "/economics/indicator/sync-not-synced"
        self.not_synced_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=1,
                location=LocationChoices.FR,
                category=EconomicDataCategoryChoices.BUSINESS,
                subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                series_label="Test Indicator",
                full_name="Test Indicator Name",
                technical_name="test_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="001565530",
                schedule_sync_status=ScheduleSyncStatusChoices.NOT_SYNCED,
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=self.not_synced_indicator,
            current_publication_date=datetime(
                year=2026, month=12, day=1, hour=15, minute=0, tzinfo=UTC
            ),
        )
        hidden_not_synced_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=2,
                location=LocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Hidden Indicator",
                full_name="Hidden Indicator Name",
                technical_name="hidden_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="HIDDEN1",
                is_hidden=True,
                schedule_sync_status=ScheduleSyncStatusChoices.NOT_SYNCED,
            )
        )
        PublicationScheduleModel.objects.create(indicator=hidden_not_synced_indicator)
        synced_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=3,
                location=LocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Synced Indicator",
                full_name="Synced Indicator Name",
                technical_name="synced_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="SYNCED1",
                schedule_sync_status=ScheduleSyncStatusChoices.SYNCED,
            )
        )
        PublicationScheduleModel.objects.create(indicator=synced_indicator)

    @patch(
        target=(
            "economic_overview.services.economic_data.indicators."
            "update_publication_schedules"
        )
    )
    def test_sync_not_synced_indicators(
        self, mock_update_publication_schedules: MagicMock
    ) -> None:
        """
        GIVEN not-synced indicators and one already synced indicator
        WHEN POST /economics/indicator/sync-not-synced is called with no dates
        THEN only the not-synced indicators are rolled
        """
        mock_update_publication_schedules.return_value = []

        response: Response = self.client.post(
            path=self.base_url,
            data={},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Not-synced indicator calendars were rolled.",
            "status": "success",
            "indicators": [
                {
                    "full_name": "Hidden Indicator Name",
                    "location": "US",
                    "source": "FRED",
                    "is_hidden": True,
                    "schedule_sync_status": "NOT_SYNCED",
                    "current_publication_date": None,
                    "next_publication_date": None,
                },
                {
                    "full_name": "Test Indicator Name",
                    "location": "FR",
                    "source": "INSEE",
                    "is_hidden": False,
                    "schedule_sync_status": "NOT_SYNCED",
                    "current_publication_date": "2026-12-01T15:00:00+00:00",
                    "next_publication_date": None,
                },
            ],
            "schedule_not_updated": [],
        }
        mock_update_publication_schedules.assert_called_once()
        rolled_names: list[str] = sorted(
            indicator.full_name
            for indicator in mock_update_publication_schedules.call_args.kwargs[
                "indicators"
            ]
        )
        assert rolled_names == ["Hidden Indicator Name", "Test Indicator Name"]

    @patch(
        target=(
            "economic_overview.services.economic_data.indicators."
            "update_publication_schedules"
        )
    )
    def test_sync_not_synced_indicators_date_range_excludes_others(
        self, mock_update_publication_schedules: MagicMock
    ) -> None:
        """
        GIVEN not-synced indicators whose publication dates miss the window
        WHEN POST /economics/indicator/sync-not-synced is called with that window
        THEN nothing is rolled
        """
        response: Response = self.client.post(
            path=self.base_url,
            data={"start_date": "2026-12-10", "end_date": "2026-12-20"},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "No indicators are waiting on a calendar roll.",
            "status": "success",
            "indicators": [],
            "schedule_not_updated": [],
        }
        mock_update_publication_schedules.assert_not_called()

    def test_sync_not_synced_indicators_rejects_inverted_dates(self) -> None:
        """
        GIVEN an end date before the start date
        WHEN POST /economics/indicator/sync-not-synced is called
        THEN a 400 response is returned
        """
        response: Response = self.client.post(
            path=self.base_url,
            data={"start_date": "2026-12-20", "end_date": "2026-12-10"},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "non_field_errors": [
                    "end_date must be greater than or equal to start_date.",
                ],
            },
        }
