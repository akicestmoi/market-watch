"""Tests for GET /management/scheduled-task-runs and generate-base."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

from rest_framework.response import Response
from rest_framework.test import APITestCase

from core.models import OperationOutcomeChoices
from management.models.celery_tasks import (
    ScheduledTaskEvent,
    ScheduledTaskRun,
)
from management.services.celery_tasks.scheduled_tasks import (
    ScheduledTaskRunRecord,
    seed_scheduled_task_events_from_json,
)


class TestScheduledTaskRunsListView(APITestCase):
    """Test cases for listing stored scheduled task runs by run date."""

    def setUp(self) -> None:
        """Configure the path under test."""
        self.base_url: str = "/management/scheduled-task-runs"

    @patch(target="management.views.scheduled_tasks.get_local_today")
    @patch(
        target="management.views.scheduled_tasks.list_scheduled_task_runs_for_run_date"
    )
    def test_list_scheduled_task_runs_defaults_run_date(
        self,
        mock_list_runs: MagicMock,
        mock_local_today: MagicMock,
    ) -> None:
        """
        GIVEN no date query param
        WHEN GET /management/scheduled-task-runs is called
        THEN today's Paris date is used and stored runs are returned
        """
        mock_local_today.return_value = date(year=2026, month=3, day=3)
        mock_list_runs.return_value = [
            ScheduledTaskRunRecord(
                id=10,
                event_id=1,
                display_name="Morning prices",
                celery_task_id="run-1",
                as_of_date="2026-03-02",
                started_at="2026-03-03T07:00:00+00:00",
                finished_at="2026-03-03T07:05:00+00:00",
                outcome=OperationOutcomeChoices.SUCCESS.value,
                details={"status": "success"},
            )
        ]

        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == 200
        assert response.json() == {
            "date": "2026-03-03",
            "runs": [
                {
                    "id": 10,
                    "event_id": 1,
                    "display_name": "Morning prices",
                    "celery_task_id": "run-1",
                    "as_of_date": "2026-03-02",
                    "started_at": "2026-03-03T07:00:00+00:00",
                    "finished_at": "2026-03-03T07:05:00+00:00",
                    "outcome": "success",
                    "details": {"status": "success"},
                }
            ],
        }
        mock_list_runs.assert_called_once_with(
            run_date=date(year=2026, month=3, day=3),
            event_id=None,
        )

    def test_list_scheduled_task_runs_filters_by_run_date_and_event_id(self) -> None:
        """
        GIVEN stored runs on two Paris days for different slots
        WHEN GET /management/scheduled-task-runs?date=…&event_id=1 is called
        THEN only the matching day's event_id=1 run is returned
        """
        seed_scheduled_task_events_from_json()
        morning_event: ScheduledTaskEvent = ScheduledTaskEvent.objects.get(id=1)
        afternoon_event: ScheduledTaskEvent = ScheduledTaskEvent.objects.get(id=16)
        matched_run: ScheduledTaskRun = ScheduledTaskRun.objects.create(
            event=morning_event,
            celery_task_id="run-match",
            as_of_date=date(year=2026, month=3, day=2),
            started_at=datetime(
                year=2026, month=3, day=3, hour=7, minute=0, tzinfo=UTC
            ),
            finished_at=datetime(
                year=2026, month=3, day=3, hour=7, minute=5, tzinfo=UTC
            ),
            outcome=OperationOutcomeChoices.SKIPPED,
            details={"status": "skipped"},
        )
        ScheduledTaskRun.objects.create(
            event=afternoon_event,
            celery_task_id="run-other-slot",
            as_of_date=date(year=2026, month=3, day=2),
            started_at=datetime(
                year=2026, month=3, day=3, hour=13, minute=0, tzinfo=UTC
            ),
            finished_at=datetime(
                year=2026, month=3, day=3, hour=13, minute=5, tzinfo=UTC
            ),
            outcome=OperationOutcomeChoices.SUCCESS,
            details={"status": "success"},
        )
        ScheduledTaskRun.objects.create(
            event=morning_event,
            celery_task_id="run-other-day",
            as_of_date=date(year=2026, month=3, day=3),
            started_at=datetime(
                year=2026, month=3, day=4, hour=7, minute=0, tzinfo=UTC
            ),
            finished_at=datetime(
                year=2026, month=3, day=4, hour=7, minute=5, tzinfo=UTC
            ),
            outcome=OperationOutcomeChoices.SUCCESS,
            details={"status": "success"},
        )

        response: Response = self.client.get(
            path=self.base_url,
            data={"date": "2026-03-03", "event_id": 1},
        )

        assert response.status_code == 200
        assert response.json() == {
            "date": "2026-03-03",
            "runs": [
                {
                    "id": matched_run.pk,
                    "event_id": 1,
                    "display_name": morning_event.display_name,
                    "celery_task_id": "run-match",
                    "as_of_date": "2026-03-02",
                    "started_at": "2026-03-03T07:00:00+00:00",
                    "finished_at": "2026-03-03T07:05:00+00:00",
                    "outcome": "skipped",
                    "details": {"status": "skipped"},
                }
            ],
        }
