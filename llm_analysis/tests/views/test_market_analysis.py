"""Tests for market_analysis views (daily and weekly recap APIs)."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.utils.timezone import localtime
from freezegun import freeze_time
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from llm_analysis.delayed import QueuedAnalysisResponse
from llm_analysis.models import DailyRecapModel
from management.services.celery_tasks.delayed_jobs import EnqueuedDelayedJob


class GetDailyRecapViewTests(APITestCase):
    """Tests for the daily recap GET API."""

    def setUp(self) -> None:
        """Create a sample DailyRecap for view tests."""
        DailyRecapModel.objects.create(
            reporting_date=date(year=2024, month=1, day=2),
            title="2 January 2024: Quiet session",
            main_summary="Worldwide quiet session.",
            us_summary="- Stocks: US mixed.\n- Uncertainties: None.",
            eur_summary="- Rates: EUR yields steady.\n- Uncertainties: None.",
            jp_summary="- Stocks: Nikkei soft.\n- Uncertainties: None.",
            additional_summary="- Commodities: Oil soft.\n- Uncertainties: None.",
            source_urls=["https://example.com/a"],
            model_name="gpt-6-luna",
            prompt_version="llm_analysis.v1",
        )

    def test_get_latest_recap(self) -> None:
        """
        GIVEN a DailyRecap stored in the database
        WHEN GET /analysis/daily-recap is called without filters
        THEN the latest recap is returned with title and zone summaries
        """
        response: Response = self.client.get(path="/analysis/daily-recap")
        assert response.status_code == 200
        recap: DailyRecapModel = DailyRecapModel.objects.get(
            reporting_date=date(year=2024, month=1, day=2)
        )
        assert response.json() == {
            "id": recap.pk,
            "reporting_date": "2024-01-02",
            "title": "2 January 2024: Quiet session",
            "main_summary": "Worldwide quiet session.",
            "us_summary": "- Stocks: US mixed.\n- Uncertainties: None.",
            "eur_summary": "- Rates: EUR yields steady.\n- Uncertainties: None.",
            "jp_summary": "- Stocks: Nikkei soft.\n- Uncertainties: None.",
            "additional_summary": "- Commodities: Oil soft.\n- Uncertainties: None.",
            "source_urls": ["https://example.com/a"],
            "model_name": "gpt-6-luna",
            "prompt_version": "llm_analysis.v1",
            "date_added": localtime(value=recap.date_added).isoformat(),
        }

    def test_get_recap_by_date(self) -> None:
        """
        GIVEN a DailyRecap for a specific reporting date
        WHEN GET /analysis/daily-recap is called with that reporting_date
        THEN the matching recap is returned
        """
        response: Response = self.client.get(
            path="/analysis/daily-recap", data={"reporting_date": "2024-01-02"}
        )
        assert response.status_code == 200
        assert response.json()["title"].startswith("2 January 2024")

    def test_get_recap_not_found(self) -> None:
        """
        GIVEN no DailyRecap for a future reporting date
        WHEN GET /analysis/daily-recap is called with that date
        THEN a 404 response is returned
        """
        response: Response = self.client.get(
            path="/analysis/daily-recap", data={"reporting_date": "2099-01-01"}
        )
        assert response.status_code == 404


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

    @patch(target="llm_analysis.delayed.enqueue_delayed_task")
    def test_generate_weekly_recap_success(
        self, mock_enqueue_delayed_task: MagicMock
    ) -> None:
        """
        GIVEN all daily recaps exist
        WHEN POST /analysis/weekly-recap/generate is called
        THEN the weekly recap job is queued
        """
        mock_enqueue_delayed_task.return_value = EnqueuedDelayedJob(
            request_id="12345678-1234-5678-1234-567812345678",
            task_id="task-weekly-1",
        )

        response: Response = self.client.post(
            path=self.generate_url,
            data={"week_friday": self.week_friday.isoformat()},
            format="json",
        )

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert response.json() == QueuedAnalysisResponse(
            message="Weekly recap queued",
            request_id="12345678-1234-5678-1234-567812345678",
            task_id="task-weekly-1",
            already_running=False,
        )
        mock_enqueue_delayed_task.assert_called_once_with(
            task_name="llm_analysis.delayed.generate_weekly_recap_task",
            kwargs={"week_friday": self.week_friday.isoformat()},
        )
