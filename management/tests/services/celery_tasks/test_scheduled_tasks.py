"""Tests for scheduled-task seed/barrier, run persistence, and decorators."""

from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.test import SimpleTestCase, TestCase, override_settings
from freezegun import freeze_time

from core.models import OperationOutcomeChoices
from management.models.celery_tasks import (
    DelayedJob,
    DelayedJobStatusChoices,
    ScheduledTaskEvent,
    ScheduledTaskRun,
    ScheduledTaskScheduleGroupChoices,
    ScheduledTaskTagChoices,
    ScheduledTaskTypeChoices,
)
from management.services.celery_tasks.decorators import delayed_task, scheduled_task
from management.services.celery_tasks.delayed_jobs import (
    _mark_delayed_job_failure,
    _mark_delayed_job_success,
)
from management.services.celery_tasks.scheduled_tasks import (
    _queue_all_dependent_tasks,
    clear_stale_celery_beat_schedule_file,
    get_retention_cutoff_for_month_minus_two,
    seed_scheduled_task_events_from_json,
)
from management.tasks import scheduled_task_run_history_cleanup


class TestScheduledTaskDecorator(TestCase):
    """Integration tests for '@scheduled_task' persistence."""

    def setUp(self) -> None:
        """Seed a scheduled-task event used by decorator fixtures."""
        self.event: ScheduledTaskEvent = ScheduledTaskEvent.objects.create(
            id=9001,
            task_name="management.tests.fixture_scheduled_success",
            schedule={"hour": "8", "minute": "0"},
            as_of_lag=None,
            depends_on=[],
            display_name="Decorator fixture",
            description="Fixture task used in decorator tests.",
            tag=ScheduledTaskTagChoices.MANAGEMENT,
            task_type=ScheduledTaskTypeChoices.INGESTION,
            schedule_group=ScheduledTaskScheduleGroupChoices.DAILY_INGESTION,
        )

    @patch(
        target="management.services.celery_tasks.scheduled_tasks.get_market_watch_as_of_date"
    )
    def test_scheduled_task_writes_success_run(
        self,
        mock_get_market_watch_as_of_date: MagicMock,
    ) -> None:
        """
        GIVEN a daily no-lag scheduled task that returns success
        WHEN the task runs with event_id
        THEN a ScheduledTaskRun uses Market Watch as-of (not the payload date)
        """
        mock_get_market_watch_as_of_date.return_value = date(year=2026, month=3, day=2)

        @scheduled_task(name="management.tests.fixture_scheduled_success")
        def fixture_scheduled_success() -> dict[str, str]:
            return {"status": "success", "message": "ok", "date": "2026-03-01"}

        fixture_scheduled_success.run(event_id=self.event.id)

        run: ScheduledTaskRun = ScheduledTaskRun.objects.get(event_id=self.event.id)
        assert run.outcome == OperationOutcomeChoices.SUCCESS
        assert run.as_of_date == date(year=2026, month=3, day=2)
        assert run.details == {
            "status": "success",
            "message": "ok",
            "date": "2026-03-01",
        }

    def test_scheduled_task_writes_as_of_from_lagged_result(self) -> None:
        """
        GIVEN a scheduled-task slot with as_of_lag
        WHEN the task returns a date in the payload
        THEN that date is stored as the run as-of
        """
        lagged_event: ScheduledTaskEvent = ScheduledTaskEvent.objects.create(
            id=9003,
            task_name="management.tests.fixture_scheduled_lagged",
            schedule={"hour": "8", "minute": "0"},
            as_of_lag=1,
            depends_on=[],
            display_name="Decorator lagged fixture",
            description="Fixture task used to verify lagged as-of from payload.",
            tag=ScheduledTaskTagChoices.MANAGEMENT,
            task_type=ScheduledTaskTypeChoices.INGESTION,
            schedule_group=ScheduledTaskScheduleGroupChoices.DAILY_INGESTION,
        )

        @scheduled_task(name="management.tests.fixture_scheduled_lagged")
        def fixture_scheduled_lagged() -> dict[str, str]:
            return {"status": "success", "message": "ok", "date": "2026-03-01"}

        fixture_scheduled_lagged.run(event_id=lagged_event.id)

        run: ScheduledTaskRun = ScheduledTaskRun.objects.get(event_id=lagged_event.id)
        assert run.outcome == OperationOutcomeChoices.SUCCESS
        assert run.as_of_date == date(year=2026, month=3, day=1)

    def test_scheduled_task_writes_error_run(self) -> None:
        """
        GIVEN a scheduled task that raises
        WHEN the task runs with event_id
        THEN a ScheduledTaskRun is stored with ERROR and the exception re-raises
        """
        error_event: ScheduledTaskEvent = ScheduledTaskEvent.objects.create(
            id=9002,
            task_name="management.tests.fixture_scheduled_error",
            schedule=None,
            as_of_lag=None,
            depends_on=[],
            display_name="Decorator error fixture",
            description="Fixture task used to verify failed run persistence.",
            tag=ScheduledTaskTagChoices.MANAGEMENT,
            task_type=ScheduledTaskTypeChoices.INGESTION,
            schedule_group=ScheduledTaskScheduleGroupChoices.DAILY_INGESTION,
        )

        @scheduled_task(name="management.tests.fixture_scheduled_error")
        def fixture_scheduled_error() -> dict[str, str]:
            raise RuntimeError("decorator boom")

        try:
            fixture_scheduled_error.run(event_id=error_event.id)
        except RuntimeError as exc:
            assert str(exc) == "decorator boom"
        else:
            raise AssertionError("Expected RuntimeError")

        run: ScheduledTaskRun = ScheduledTaskRun.objects.get(event_id=error_event.id)
        assert run.outcome == OperationOutcomeChoices.ERROR


class TestMaybeQueueDependentScheduledTasks(TestCase):
    """Tests for the scheduled-task dependency barrier."""

    def setUp(self) -> None:
        """Seed scheduled-task events."""
        seed_scheduled_task_events_from_json()
        self.run_date: date = date(year=2026, month=3, day=3)
        self.t1_as_of: date = date(year=2026, month=3, day=2)
        self.t2_as_of: date = date(year=2026, month=2, day=27)

    def _finish_dependency(
        self,
        *,
        event_id: int,
        outcome: OperationOutcomeChoices,
        as_of_date: date | None = None,
    ) -> None:
        """Create a finished run for one dependency event on the test run day."""
        ScheduledTaskRun.objects.create(
            event_id=event_id,
            celery_task_id=f"dep-{event_id}-{uuid4()}",
            as_of_date=as_of_date if as_of_date is not None else self.t1_as_of,
            started_at=datetime(
                year=2026, month=3, day=3, hour=7, minute=0, tzinfo=UTC
            ),
            finished_at=datetime(
                year=2026, month=3, day=3, hour=7, minute=1, tzinfo=UTC
            ),
            outcome=outcome,
            details={"status": outcome.value},
        )

    @patch(
        target="management.services.celery_tasks.scheduled_tasks.current_app.send_task"
    )
    @patch(target="management.services.celery_tasks.scheduled_tasks.get_redis_client")
    def test_queue_all_dependent_tasks_waits_until_all_finished(
        self,
        mock_get_redis: MagicMock,
        mock_send_task: MagicMock,
    ) -> None:
        """
        GIVEN analysis depends_on morning T-1 ids
        WHEN only some deps have finished
        THEN analysis is not queued yet
        """
        mock_redis: MagicMock = MagicMock()
        mock_redis.set.return_value = True
        mock_get_redis.return_value = mock_redis
        self._finish_dependency(
            event_id=1,
            outcome=OperationOutcomeChoices.SUCCESS,
        )
        _queue_all_dependent_tasks(
            run_date=self.run_date,
            finished_event_id=1,
        )
        mock_send_task.assert_not_called()

    @patch(
        target="management.services.celery_tasks.scheduled_tasks.current_app.send_task"
    )
    @patch(target="management.services.celery_tasks.scheduled_tasks.get_redis_client")
    def test_queue_all_dependent_tasks_queues_on_any_outcome(
        self,
        mock_get_redis: MagicMock,
        mock_send_task: MagicMock,
    ) -> None:
        """
        GIVEN every depends_on id has a finished run including an error
        WHEN the last dependency finishes
        THEN analysis is queued once via SETNX
        """
        mock_redis: MagicMock = MagicMock()
        mock_redis.set.return_value = True
        mock_get_redis.return_value = mock_redis
        dependency_ids: list[int] = [1, 3, 6, 7, 9, 13]
        for dependency_id in dependency_ids[:-1]:
            self._finish_dependency(
                event_id=dependency_id,
                outcome=OperationOutcomeChoices.SUCCESS,
            )
        # The last dependency finishes with ERROR — still an event-bus finish.
        # dependency_ids[-1] is the final gate before analysis can queue.
        last_dependency_id: int = dependency_ids[-1]
        self._finish_dependency(
            event_id=last_dependency_id,
            outcome=OperationOutcomeChoices.ERROR,
        )
        _queue_all_dependent_tasks(
            run_date=self.run_date,
            finished_event_id=last_dependency_id,
        )
        mock_send_task.assert_called_once_with(
            name="llm_analysis.tasks.scheduled_daily_market_analysis_pipeline",
            kwargs={
                "event_id": 15,
                "reporting_date": self.t1_as_of.isoformat(),
            },
        )

    @patch(
        target="management.services.celery_tasks.scheduled_tasks.current_app.send_task"
    )
    @patch(target="management.services.celery_tasks.scheduled_tasks.get_redis_client")
    def test_queue_all_dependent_tasks_queues_afternoon_analysis(
        self,
        mock_get_redis: MagicMock,
        mock_send_task: MagicMock,
    ) -> None:
        """
        GIVEN analysis depends_on afternoon T-1 ids
        WHEN the last afternoon dependency finishes
        THEN afternoon analysis is queued with event_id 23
        """
        mock_redis: MagicMock = MagicMock()
        mock_redis.set.return_value = True
        mock_get_redis.return_value = mock_redis
        dependency_ids: list[int] = [17, 18, 19, 20, 21, 22]
        for dependency_id in dependency_ids:
            self._finish_dependency(
                event_id=dependency_id,
                outcome=OperationOutcomeChoices.SUCCESS,
            )
        # dependency_ids[-1] is the final afternoon gate before analysis can queue.
        last_dependency_id: int = dependency_ids[-1]
        _queue_all_dependent_tasks(
            run_date=self.run_date,
            finished_event_id=last_dependency_id,
        )
        mock_send_task.assert_called_once_with(
            name="llm_analysis.tasks.scheduled_daily_market_analysis_pipeline",
            kwargs={
                "event_id": 23,
                "reporting_date": self.t1_as_of.isoformat(),
            },
        )

    @patch(
        target="management.services.celery_tasks.scheduled_tasks.current_app.send_task"
    )
    @patch(target="management.services.celery_tasks.scheduled_tasks.get_redis_client")
    def test_queue_all_dependent_tasks_queues_t2_analysis(
        self,
        mock_get_redis: MagicMock,
        mock_send_task: MagicMock,
    ) -> None:
        """
        GIVEN analysis depends_on morning T-2 ingest ids plus bond results T-1
        WHEN the last of those dependencies finishes on the same run_date
        THEN T-2 analysis is queued with event_id 11 and T-2 reporting_date
        """
        mock_redis: MagicMock = MagicMock()
        mock_redis.set.return_value = True
        mock_get_redis.return_value = mock_redis
        dependency_as_of_by_event_id: dict[int, date] = {
            2: self.t2_as_of,
            4: self.t2_as_of,
            6: self.t1_as_of,
            8: self.t2_as_of,
            10: self.t2_as_of,
        }
        for dependency_id, as_of_date in dependency_as_of_by_event_id.items():
            self._finish_dependency(
                event_id=dependency_id,
                outcome=OperationOutcomeChoices.SUCCESS,
                as_of_date=as_of_date,
            )
        # dependency ids end with earnings T-2; that finish opens the run_date gate.
        last_dependency_id: int = 10
        _queue_all_dependent_tasks(
            run_date=self.run_date,
            finished_event_id=last_dependency_id,
        )
        mock_send_task.assert_called_once_with(
            name="llm_analysis.tasks.scheduled_daily_market_analysis_pipeline",
            kwargs={
                "event_id": 11,
                "reporting_date": self.t2_as_of.isoformat(),
            },
        )


class TestDelayedJobHelpers(TestCase):
    """Smoke tests for delayed job create/finish helpers."""

    def test_delayed_job_success_and_failure(self) -> None:
        """
        GIVEN pending delayed jobs
        WHEN marked success or failure
        THEN status fields update
        """
        success_job: DelayedJob = DelayedJob.objects.create(
            task_name="demo.success",
            request_payload={"args": None, "kwargs": {}},
        )
        _mark_delayed_job_success(
            request_id=success_job.request_id,
            result_payload={"ok": True},
        )
        success_job.refresh_from_db()
        assert success_job.status == DelayedJobStatusChoices.SUCCESS

        failure_job: DelayedJob = DelayedJob.objects.create(
            task_name="demo.failure",
            request_payload={"args": None, "kwargs": {}},
        )
        _mark_delayed_job_failure(
            request_id=failure_job.request_id,
            error_message="nope",
        )
        failure_job.refresh_from_db()
        assert failure_job.status == DelayedJobStatusChoices.FAILED

    @override_settings(
        CELERY_TASK_ALWAYS_EAGER=True,
        CELERY_TASK_EAGER_PROPAGATES=True,
    )
    def test_delayed_task_decorator_persists_job(self) -> None:
        """
        GIVEN a '@delayed_task' function
        WHEN apply_async runs eagerly (no shared broker publish)
        THEN a DelayedJob is created and marked success
        """

        @delayed_task
        def fixture_delayed() -> dict[str, bool]:
            return {"ok": True}

        async_result = fixture_delayed.apply_async()
        request_id = getattr(async_result, "delayed_job_request_id")
        job: DelayedJob = DelayedJob.objects.get(request_id=request_id)
        assert job.task_name == fixture_delayed.name
        assert job.status == DelayedJobStatusChoices.SUCCESS

    @override_settings(
        CELERY_TASK_ALWAYS_EAGER=True,
        CELERY_TASK_EAGER_PROPAGATES=True,
    )
    def test_delayed_task_delay_attaches_request_id(self) -> None:
        """
        GIVEN a '@delayed_task' function
        WHEN delay is called with keyword arguments
        THEN the result carries the delayed-job request id and the job succeeds
        """

        @delayed_task
        def fixture_delayed_from_delay(*, label: str) -> dict[str, str]:
            """Return the label passed in so the job payload can be checked."""
            return {"label": label}

        async_result = fixture_delayed_from_delay.delay(label="ready")
        request_id = getattr(async_result, "delayed_job_request_id")
        job: DelayedJob = DelayedJob.objects.get(request_id=request_id)
        assert job.task_name == fixture_delayed_from_delay.name
        assert job.status == DelayedJobStatusChoices.SUCCESS
        assert job.result_payload == {"label": "ready"}


class TestClearStaleCeleryBeatScheduleFile(SimpleTestCase):
    """Tests for clearing Beat's on-disk schedule after JSON reshuffles."""

    def test_clear_stale_celery_beat_schedule_file(self) -> None:
        """
        GIVEN a Beat schedule fingerprint that differs from the stamp file
        WHEN clear_stale_celery_beat_schedule_file runs twice
        THEN the schedule file is removed on the first call and stays gone
        """
        with TemporaryDirectory() as temporary_directory:
            runtime_dir: Path = Path(temporary_directory)
            schedule_path: Path = runtime_dir / "celerybeat-schedule"
            fingerprint_path: Path = Path(f"{schedule_path}.fingerprint")
            schedule_path.write_text(data="stale-schedule", encoding="utf-8")
            fingerprint_path.write_text(data="old-fingerprint", encoding="utf-8")
            # Usage of dict: minimal Beat entry used only for fingerprinting.
            beat_schedule: dict[str, dict[str, object]] = {
                "scheduled-task-event-1": {
                    "task": "app.tasks.example",
                    "kwargs": {"event_id": 1},
                    "schedule": object(),
                }
            }
            with override_settings(CELERY_BEAT_SCHEDULE_FILENAME=str(schedule_path)):
                clear_stale_celery_beat_schedule_file(beat_schedule=beat_schedule)
                assert schedule_path.exists() is False
                assert fingerprint_path.exists() is True
                clear_stale_celery_beat_schedule_file(beat_schedule=beat_schedule)
                assert schedule_path.exists() is False
                assert fingerprint_path.exists() is True


class TestScheduledTaskRunHistoryCleanup(TestCase):
    """Tests for retention cutoff and cleanup task."""

    @freeze_time("2026-03-15 12:00:00")
    def test_get_retention_cutoff_for_month_minus_two(self) -> None:
        """
        GIVEN mid-March 2026
        WHEN get_retention_cutoff_for_month_minus_two is called
        THEN January 1 Paris midnight as UTC is returned
        """
        cutoff: datetime = get_retention_cutoff_for_month_minus_two()
        # Paris midnight on 1 Jan is 23:00 UTC the previous evening in winter.
        assert cutoff == datetime(
            year=2025, month=12, day=31, hour=23, minute=0, tzinfo=UTC
        )

    def test_scheduled_task_run_history_cleanup_deletes_old_runs(self) -> None:
        """
        GIVEN an old finished scheduled run
        WHEN scheduled_task_run_history_cleanup runs
        THEN the old run is deleted
        """
        seed_scheduled_task_events_from_json()
        event: ScheduledTaskEvent = ScheduledTaskEvent.objects.get(id=1)
        old_run: ScheduledTaskRun = ScheduledTaskRun.objects.create(
            event=event,
            celery_task_id="old-run",
            as_of_date=date(year=2025, month=1, day=1),
            started_at=datetime(
                year=2025, month=1, day=1, hour=8, minute=0, tzinfo=UTC
            ),
            finished_at=datetime(
                year=2025, month=1, day=1, hour=8, minute=5, tzinfo=UTC
            ),
            outcome=OperationOutcomeChoices.SUCCESS,
            details={},
        )
        result: object = scheduled_task_run_history_cleanup.run(event_id=33)
        assert ScheduledTaskRun.objects.filter(pk=old_run.pk).exists() is False
        assert isinstance(result, dict)
