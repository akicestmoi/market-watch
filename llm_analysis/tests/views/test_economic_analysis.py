"""Tests for the economic recap GET and POST API."""

from unittest.mock import MagicMock, patch
from uuid import UUID

from django.utils.timezone import localtime
from freezegun import freeze_time
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from core.models import LocationChoices
from llm_analysis.delayed import QueuedAnalysisResponse
from llm_analysis.models import (
    EconomicRecapHorizonChoices,
    EconomicRecapModel,
)
from llm_analysis.services.economic_analysis.economic_recap import (
    EconomicRecapAnalysis,
)
from management.models.celery_tasks import DelayedJob
from management.services.celery_tasks.delayed_jobs import EnqueuedDelayedJob


def _create_recap(
    *,
    year: int,
    quarter: int | None,
    title: str,
    horizon: str = EconomicRecapHorizonChoices.QUARTERLY.value,
) -> EconomicRecapModel:
    """Store one economic recap for the view tests."""
    return EconomicRecapModel.objects.create(
        location=LocationChoices.US.value,
        horizon=horizon,
        year=year,
        quarter=quarter,
        title=title,
        analysis=EconomicRecapAnalysis(
            overview={"subtitle": "", "summary": "", "themes": []},
            macro={"subtitle": "", "summary": "", "themes": []},
            households={"subtitle": "", "summary": "", "themes": []},
            businesses={"subtitle": "", "summary": "", "themes": []},
            government={"subtitle": "", "summary": "", "themes": []},
            risks={"subtitle": "", "summary": "", "themes": []},
        ),
        model_name="gpt-test",
        prompt_version="llm_analysis.economic.v1",
    )


def _expected_payload(*, recap: EconomicRecapModel) -> dict[str, object]:
    """Return the JSON body the economic-recap serializer emits."""
    # Usage of dict: DRF response body for this view test.
    return {
        "id": recap.pk,
        "location": "US",
        "horizon": recap.horizon,
        "year": recap.year,
        "quarter": recap.quarter,
        "title": recap.title,
        "analysis": {
            "overview": {"subtitle": "", "summary": "", "themes": []},
            "macro": {"subtitle": "", "summary": "", "themes": []},
            "households": {"subtitle": "", "summary": "", "themes": []},
            "businesses": {"subtitle": "", "summary": "", "themes": []},
            "government": {"subtitle": "", "summary": "", "themes": []},
            "risks": {"subtitle": "", "summary": "", "themes": []},
        },
        "model_name": "gpt-test",
        "prompt_version": "llm_analysis.economic.v1",
        "date_added": localtime(value=recap.date_added).isoformat(),
    }


@freeze_time(time_to_freeze="2026-12-05")
class GetEconomicRecapViewTests(APITestCase):
    """Tests for GET /analysis/economic-recap."""

    def test_get_latest_and_one_period(self) -> None:
        """
        GIVEN two saved quarterly recaps
        WHEN the latest recap and one named period are requested
        THEN the newest period is the default and the named period matches
        """
        older: EconomicRecapModel = _create_recap(year=2025, quarter=3, title="2025 Q3")
        newer: EconomicRecapModel = _create_recap(year=2026, quarter=2, title="2026 Q2")
        latest: Response = self.client.get(
            path="/analysis/economic-recap",
            data={"location": "US", "horizon": "quarterly"},
        )
        named: Response = self.client.get(
            path="/analysis/economic-recap",
            data={"location": "US", "horizon": "quarterly", "year": 2025, "quarter": 3},
        )
        assert latest.status_code == 200
        assert named.status_code == 200
        assert latest.json() == _expected_payload(recap=newer)
        assert named.json() == _expected_payload(recap=older)

    def test_get_missing_recap_is_not_found(self) -> None:
        """
        GIVEN no saved recap
        WHEN a finished quarter is requested
        THEN the response is 404
        """
        response: Response = self.client.get(
            path="/analysis/economic-recap",
            data={"location": "FR", "horizon": "quarterly", "year": 2025, "quarter": 1},
        )
        assert response.status_code == 404

    def test_get_rejects_a_quarterly_request_without_a_quarter_and_a_future_period(
        self,
    ) -> None:
        """
        GIVEN a quarterly request missing its quarter and a year that has not ended
        WHEN each request is sent
        THEN both responses are 400
        """
        missing_quarter: Response = self.client.get(
            path="/analysis/economic-recap",
            data={"location": "US", "horizon": "quarterly", "year": 2025},
        )
        future_year: Response = self.client.get(
            path="/analysis/economic-recap",
            data={"location": "US", "horizon": "yearly", "year": 2026},
        )
        yearly_with_quarter: Response = self.client.get(
            path="/analysis/economic-recap",
            data={"location": "US", "horizon": "yearly", "year": 2025, "quarter": 1},
        )
        assert missing_quarter.status_code == 400
        assert future_year.status_code == 400
        assert yearly_with_quarter.status_code == 400


@freeze_time(time_to_freeze="2026-12-05")
class GenerateEconomicRecapViewTests(APITestCase):
    """Tests for POST /analysis/economic-recap/generate."""

    @patch(target="llm_analysis.delayed.enqueue_delayed_task")
    def test_generate_economic_recap_queues_job(
        self, mock_enqueue_delayed_task: MagicMock
    ) -> None:
        """
        GIVEN a finished quarter and no pending job
        WHEN POST /analysis/economic-recap/generate is called
        THEN the job is queued and already_running is false
        """
        mock_enqueue_delayed_task.return_value = EnqueuedDelayedJob(
            request_id="12345678-1234-5678-1234-567812345678",
            task_id="task-econ-1",
        )

        response: Response = self.client.post(
            path="/analysis/economic-recap/generate",
            data={
                "location": "US",
                "horizon": "quarterly",
                "year": 2026,
                "quarter": 2,
            },
            format="json",
        )

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert response.json() == QueuedAnalysisResponse(
            message="Economic recap queued",
            request_id="12345678-1234-5678-1234-567812345678",
            task_id="task-econ-1",
            already_running=False,
        )
        mock_enqueue_delayed_task.assert_called_once_with(
            task_name="llm_analysis.delayed.generate_economic_recap_task",
            kwargs={
                "location": "US",
                "horizon": "quarterly",
                "year": 2026,
                "quarter": 2,
            },
        )

    @patch(target="llm_analysis.delayed.enqueue_delayed_task")
    def test_generate_economic_recap_returns_pending_job(
        self, mock_enqueue_delayed_task: MagicMock
    ) -> None:
        """
        GIVEN a matching economic-recap job is already pending
        WHEN POST /analysis/economic-recap/generate is called again
        THEN the existing request_id is returned with already_running true
        """
        pending_request_id: UUID = UUID(hex="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
        # Usage of dict: delayed-job payload snapshot matching the generate kwargs.
        request_payload: dict[str, object] = {
            "args": None,
            "kwargs": {
                "location": "US",
                "horizon": "quarterly",
                "year": 2026,
                "quarter": 2,
            },
        }
        pending_job: DelayedJob = DelayedJob.objects.create(
            task_name="llm_analysis.delayed.generate_economic_recap_task",
            request_payload=request_payload,
            request_id=pending_request_id,
        )
        pending_job.celery_task_id = "task-econ-pending"
        pending_job.save(update_fields=["celery_task_id", "last_modified"])

        response: Response = self.client.post(
            path="/analysis/economic-recap/generate",
            data={
                "location": "US",
                "horizon": "quarterly",
                "year": 2026,
                "quarter": 2,
            },
            format="json",
        )

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert response.json() == QueuedAnalysisResponse(
            message="Economic recap already running",
            request_id=str(pending_request_id),
            task_id="task-econ-pending",
            already_running=True,
        )
        mock_enqueue_delayed_task.assert_not_called()
