"""Tests for GET /management/delayed-jobs/<request_id>/."""

from uuid import uuid4

from rest_framework.response import Response
from rest_framework.test import APITestCase

from management.models.celery_tasks import DelayedJob, DelayedJobStatusChoices
from management.services.celery_tasks.delayed_jobs import (
    _mark_delayed_job_failure,
    _mark_delayed_job_success,
)
from management.views.delayed_jobs import _DelayedJobStatusPayload


class TestDelayedJobStatusView(APITestCase):
    """Test cases for delayed-job status polling."""

    def setUp(self) -> None:
        """Create a pending delayed job for poll tests."""
        self.request_id = uuid4()
        DelayedJob.objects.create(
            task_name="management.tests.poll_job",
            request_payload={"kwargs": {"start_date": "2026-01-01"}},
            request_id=self.request_id,
        )
        self.base_url: str = f"/management/delayed-jobs/{self.request_id}/"

    def test_get_delayed_job_pending_returns_202(self) -> None:
        """
        GIVEN a PENDING delayed job
        WHEN GET /management/delayed-jobs/<request_id>/ is called
        THEN a 202 response with status pending is returned
        """
        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == 202
        assert response.json() == _DelayedJobStatusPayload(
            request_id=str(self.request_id),
            status=DelayedJobStatusChoices.PENDING,
            task_name="management.tests.poll_job",
            result=None,
            error_message=None,
        )

    def test_get_delayed_job_success_returns_200(self) -> None:
        """
        GIVEN a SUCCESS delayed job
        WHEN GET /management/delayed-jobs/<request_id>/ is called
        THEN a 200 response with the result payload is returned
        """
        _mark_delayed_job_success(
            request_id=self.request_id,
            result_payload={
                "status": "success",
                "day_count": 2,
            },
        )

        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == 200
        assert response.json() == _DelayedJobStatusPayload(
            request_id=str(self.request_id),
            status=DelayedJobStatusChoices.SUCCESS,
            task_name="management.tests.poll_job",
            result={"status": "success", "day_count": 2},
            error_message=None,
        )

    def test_get_delayed_job_failure_returns_200(self) -> None:
        """
        GIVEN a FAILED delayed job
        WHEN GET /management/delayed-jobs/<request_id>/ is called
        THEN a 200 response with status failed is returned
        """
        _mark_delayed_job_failure(
            request_id=self.request_id,
            error_message="worker boom",
        )

        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == 200
        assert response.json() == _DelayedJobStatusPayload(
            request_id=str(self.request_id),
            status=DelayedJobStatusChoices.FAILED,
            task_name="management.tests.poll_job",
            result=None,
            error_message="worker boom",
        )

    def test_get_delayed_job_unknown_returns_404(self) -> None:
        """
        GIVEN an unknown request_id
        WHEN GET /management/delayed-jobs/<request_id>/ is called
        THEN a 404 response is returned
        """
        response: Response = self.client.get(
            path=f"/management/delayed-jobs/{uuid4()}/"
        )

        assert response.status_code == 404
