"""Tests for GET/POST /analysis/weekly-recap."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.utils.timezone import localtime
from freezegun import freeze_time
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from market_analysis.models import DailyRecapModel, WeeklyRecapModel


@freeze_time(time_to_freeze="2025-12-13")
class TestWeeklyRecapViews(APITestCase):
    """API tests for weekly recap fetch and generate."""

    def setUp(self) -> None:
        """Configure paths and seed Mon–Fri daily recaps for the week."""
        self.week_friday: date = date(year=2025, month=12, day=12)
        self.get_url: str = "/analysis/weekly-recap"
        self.generate_url: str = "/analysis/weekly-recap/generate"
        for session_date in (
            date(year=2025, month=12, day=8),
            date(year=2025, month=12, day=9),
            date(year=2025, month=12, day=10),
            date(year=2025, month=12, day=11),
            date(year=2025, month=12, day=12),
        ):
            DailyRecapModel.objects.create(
                reporting_date=session_date,
                title=f"Daily {session_date.isoformat()}",
                main_summary="Main",
                model_name="test",
            )

    def test_get_weekly_recap_not_found_when_complete_but_missing(self) -> None:
        """
        GIVEN all daily recaps exist but no weekly recap
        WHEN GET /analysis/weekly-recap is called
        THEN 404 is returned
        """
        response: Response = self.client.get(
            path=self.get_url,
            data={"week_friday": self.week_friday.isoformat()},
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == {
            "error": "NotFound",
            "message": "Weekly recap not found",
            "status_code": 404,
        }

    def test_get_weekly_recap_conflict_lists_missing_days(self) -> None:
        """
        GIVEN Friday daily recap is missing
        WHEN GET /analysis/weekly-recap is called
        THEN 409 lists the missing session date
        """
        DailyRecapModel.objects.filter(
            reporting_date=date(year=2025, month=12, day=12)
        ).delete()

        response: Response = self.client.get(
            path=self.get_url,
            data={"week_friday": self.week_friday.isoformat()},
        )

        assert response.status_code == status.HTTP_409_CONFLICT
        assert response.json() == {
            "week_friday": "2025-12-12",
            "week_label": "08 Dec 2025 - 12 Dec 2025",
            "session_dates": [
                "2025-12-08",
                "2025-12-09",
                "2025-12-10",
                "2025-12-11",
                "2025-12-12",
            ],
            "full_holiday_dates": [],
            "missing_session_dates": ["2025-12-12"],
            "is_complete": False,
            "unlocked": True,
            "has_weekly_recap": False,
        }

    @patch(target="market_analysis.views.weekly_recap.generate_weekly_recap")
    def test_generate_weekly_recap_success(
        self, mock_generate_weekly_recap: MagicMock
    ) -> None:
        """
        GIVEN all daily recaps exist
        WHEN POST /analysis/weekly-recap/generate is called
        THEN the weekly recap is returned
        """
        weekly: WeeklyRecapModel = WeeklyRecapModel.objects.create(
            week_friday=self.week_friday,
            title="08 Dec 2025 - 12 Dec 2025\nTest week headline",
            main_summary="Weekly main",
            us_summary="US",
            eur_summary="EUR",
            jp_summary="JP",
            additional_summary="More",
            model_name="test",
        )
        mock_generate_weekly_recap.return_value = weekly

        response: Response = self.client.post(
            path=self.generate_url,
            data={"week_friday": self.week_friday.isoformat()},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "id": weekly.pk,
            "week_friday": "2025-12-12",
            "title": "08 Dec 2025 - 12 Dec 2025\nTest week headline",
            "main_summary": "Weekly main",
            "us_summary": "US",
            "eur_summary": "EUR",
            "jp_summary": "JP",
            "additional_summary": "More",
            "source_urls": [],
            "model_name": "test",
            "prompt_version": "",
            "date_added": localtime(value=weekly.date_added).isoformat(),
        }
        mock_generate_weekly_recap.assert_called_once_with(week_friday=self.week_friday)
