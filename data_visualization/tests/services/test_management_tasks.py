"""Tests for Management Tasks panel assembly."""

from datetime import UTC, date, datetime

from django.test import SimpleTestCase, TestCase

from core.models import OperationOutcomeChoices
from data_visualization.services.management_tasks import (
    ScheduledTaskCallKwargs,
    ScheduledTaskRunGroup,
    ScheduledTaskRunRow,
    ScheduledTaskScheduleLabel,
    does_scheduled_task_schedule_match_run_date,
    get_scheduled_task_schedule_label,
    list_scheduled_task_run_groups_for_run_date,
)
from management.models.celery_tasks import (
    ScheduledTaskEvent,
    ScheduledTaskRun,
    ScheduledTaskScheduleGroupChoices,
)
from management.services.celery_tasks.scheduled_tasks import (
    ScheduledTaskScheduleParts,
    seed_scheduled_task_events_from_json,
)


class TestGetScheduledTaskScheduleLabel(SimpleTestCase):
    """Unit tests for cadence + clock formatting."""

    def test_get_scheduled_task_schedule_label_everyday(self) -> None:
        """
        GIVEN a daily hour/minute schedule
        WHEN get_scheduled_task_schedule_label is called
        THEN cadence is Everyday and clock is HH:MM
        """
        schedule: ScheduledTaskScheduleParts = {"hour": "8", "minute": "0"}
        assert get_scheduled_task_schedule_label(schedule=schedule) == (
            ScheduledTaskScheduleLabel(cadence="Everyday", clock_time="08:00")
        )

    def test_get_scheduled_task_schedule_label_weekly_monday(self) -> None:
        """
        GIVEN Celery day_of_week 1 (Monday)
        WHEN get_scheduled_task_schedule_label is called
        THEN cadence is Every Monday
        """
        schedule: ScheduledTaskScheduleParts = {
            "day_of_week": "1",
            "hour": "8",
            "minute": "30",
        }
        assert get_scheduled_task_schedule_label(schedule=schedule) == (
            ScheduledTaskScheduleLabel(cadence="Every Monday", clock_time="08:30")
        )

    def test_get_scheduled_task_schedule_label_monthly_first(self) -> None:
        """
        GIVEN day_of_month 1
        WHEN get_scheduled_task_schedule_label is called
        THEN cadence is Every Month (1st day)
        """
        schedule: ScheduledTaskScheduleParts = {
            "day_of_month": "1",
            "hour": "8",
            "minute": "30",
        }
        assert get_scheduled_task_schedule_label(schedule=schedule) == (
            ScheduledTaskScheduleLabel(
                cadence="Every Month (1st day)",
                clock_time="08:30",
            )
        )

    def test_get_scheduled_task_schedule_label_none(self) -> None:
        """
        GIVEN no schedule
        WHEN get_scheduled_task_schedule_label is called
        THEN both cadence and clock are None
        """
        assert get_scheduled_task_schedule_label(schedule=None) == (
            ScheduledTaskScheduleLabel(cadence=None, clock_time=None)
        )


class TestDoesScheduledTaskScheduleMatchRunDate(SimpleTestCase):
    """Unit tests for cron day matching against a Paris run date."""

    def test_does_scheduled_task_schedule_match_run_date_monday(self) -> None:
        """
        GIVEN a Monday-only schedule
        WHEN matching a Monday and a Tuesday
        THEN only Monday matches
        """
        schedule: ScheduledTaskScheduleParts = {
            "day_of_week": "1",
            "hour": "8",
            "minute": "30",
        }
        assert (
            does_scheduled_task_schedule_match_run_date(
                schedule=schedule,
                run_date=date(year=2026, month=3, day=2),
            )
            is True
        )
        assert (
            does_scheduled_task_schedule_match_run_date(
                schedule=schedule,
                run_date=date(year=2026, month=3, day=3),
            )
            is False
        )

    def test_does_scheduled_task_schedule_match_run_date_month_day(self) -> None:
        """
        GIVEN a day-of-month 1 schedule
        WHEN matching the 1st and the 2nd
        THEN only the 1st matches
        """
        schedule: ScheduledTaskScheduleParts = {
            "day_of_month": "1",
            "hour": "8",
            "minute": "30",
        }
        assert (
            does_scheduled_task_schedule_match_run_date(
                schedule=schedule,
                run_date=date(year=2026, month=3, day=1),
            )
            is True
        )
        assert (
            does_scheduled_task_schedule_match_run_date(
                schedule=schedule,
                run_date=date(year=2026, month=3, day=2),
            )
            is False
        )


class TestListScheduledTaskRunsForRunDate(TestCase):
    """Tests for scheduled-task Tasks panel listing."""

    def setUp(self) -> None:
        """Seed the full scheduled-tasks set from JSON."""
        seed_scheduled_task_events_from_json()

    def test_list_scheduled_task_run_groups_for_run_date_lists_scheduled_task_slots(
        self,
    ) -> None:
        """
        GIVEN a seeded scheduled tasks
        WHEN list_scheduled_task_run_groups_for_run_date is called
        THEN daily slots include Market prices (T-1) morning and analysis
        """
        groups: list[ScheduledTaskRunGroup] = (
            list_scheduled_task_run_groups_for_run_date(
                run_date=date(year=2026, month=3, day=3)
            )
        )
        daily: ScheduledTaskRunGroup = next(
            group
            for group in groups
            if group["schedule_group"]
            == ScheduledTaskScheduleGroupChoices.DAILY_INGESTION.value
        )
        weekly: ScheduledTaskRunGroup = next(
            group
            for group in groups
            if group["schedule_group"]
            == ScheduledTaskScheduleGroupChoices.WEEKLY_UPDATE.value
        )
        monthly: ScheduledTaskRunGroup = next(
            group
            for group in groups
            if group["schedule_group"]
            == ScheduledTaskScheduleGroupChoices.MONTHLY_CLEANUP_AND_UPDATE.value
        )
        # Seeded JSON currently has 24 daily / 1 weekly / 13 monthly slots.
        assert len(daily["rows"]) == 24
        assert len(weekly["rows"]) == 1
        assert len(monthly["rows"]) == 13
        # Scheduled-task id order: Market prices (T-1) is first.
        assert daily["rows"][0] == ScheduledTaskRunRow(
            event_id=1,
            task_name="market_overview.tasks.scheduled_market_prices_ingestion",
            display_name="Market prices (T-1)",
            description="Ingest daily FX, rates and equity prices.",
            tag="market_prices",
            task_type="ingestion",
            depends_on=[],
            schedule_cadence="Everyday",
            scheduled_for="08:00",
            started_at=None,
            ran_at=None,
            run_time_seconds=None,
            outcome=None,
            call_kwargs=ScheduledTaskCallKwargs(event_id=1, as_of_lag=1),
            result=None,
        )
        # Morning T-1 analysis sits after central bank meetings (id 15).
        morning_t1_analysis: ScheduledTaskRunRow = next(
            slot for slot in daily["rows"] if slot["event_id"] == 15
        )
        assert morning_t1_analysis == ScheduledTaskRunRow(
            event_id=15,
            task_name="llm_analysis.tasks.scheduled_daily_market_analysis_pipeline",
            display_name="Market analysis pipeline (T-1)",
            description="Collect news and publish daily market recap.",
            tag="market_analysis",
            task_type="update",
            depends_on=[1, 3, 6, 7, 9, 13],
            schedule_cadence="Everyday",
            scheduled_for=None,
            started_at=None,
            ran_at=None,
            run_time_seconds=None,
            outcome=None,
            call_kwargs=ScheduledTaskCallKwargs(event_id=15),
            result=None,
        )
        # Afternoon weekly recap is the last daily slot (id 24).
        assert daily["rows"][-1] == ScheduledTaskRunRow(
            event_id=24,
            task_name="llm_analysis.tasks.scheduled_weekly_market_recap",
            display_name="Weekly market recap (T-1)",
            description=(
                "Write the Mon–Fri weekly market recap after the afternoon T-1 "
                "market analysis. Skips unless the session is Friday and all "
                "required daily recaps exist."
            ),
            tag="market_analysis",
            task_type="update",
            depends_on=[23],
            schedule_cadence="Everyday",
            scheduled_for=None,
            started_at=None,
            ran_at=None,
            run_time_seconds=None,
            outcome=None,
            call_kwargs=ScheduledTaskCallKwargs(event_id=24),
            result=None,
        )
        lookback: ScheduledTaskRunRow = next(
            slot for slot in weekly["rows"] if slot["event_id"] == 25
        )
        assert lookback == ScheduledTaskRunRow(
            event_id=25,
            task_name=(
                "economic_overview.tasks.scheduled_economic_data_lookback_reingest"
            ),
            display_name="Economic data lookback (6M / 2Q / 2Y)",
            description=(
                "Re-upsert recent periods for revisions (monthly 6, quarterly 2, "
                "annual 2)."
            ),
            tag="economic_data",
            task_type="update",
            depends_on=[],
            schedule_cadence="Every Monday",
            scheduled_for="08:30",
            started_at=None,
            ran_at=None,
            run_time_seconds=None,
            outcome=None,
            call_kwargs=ScheduledTaskCallKwargs(event_id=25),
            result=None,
        )
        # 2026-03-03 is a Tuesday, so weekly/monthly groups are off-day.
        assert daily["is_expected_run_day"] is True
        assert weekly["is_expected_run_day"] is False
        assert monthly["is_expected_run_day"] is False
        monthly_cleanup: ScheduledTaskRunRow = next(
            slot for slot in monthly["rows"] if slot["event_id"] == 26
        )
        assert monthly_cleanup == ScheduledTaskRunRow(
            event_id=26,
            task_name="market_overview.tasks.scheduled_holidays_ingestion",
            display_name="Holidays",
            description="Refresh holidays and clean past ones.",
            tag="holidays",
            task_type="ingestion",
            depends_on=[],
            schedule_cadence="Every Month (1st day)",
            scheduled_for="08:30",
            started_at=None,
            ran_at=None,
            run_time_seconds=None,
            outcome=None,
            call_kwargs=ScheduledTaskCallKwargs(event_id=26),
            result=None,
        )

    def test_list_scheduled_task_run_groups_for_run_date_marks_expected_weekly_day(
        self,
    ) -> None:
        """
        GIVEN a seeded scheduled tasks
        WHEN listing for a Monday run date
        THEN the weekly group is expected and monthly stays off unless day 1
        """
        groups: list[ScheduledTaskRunGroup] = (
            list_scheduled_task_run_groups_for_run_date(
                run_date=date(year=2026, month=3, day=2)
            )
        )
        weekly = next(
            group
            for group in groups
            if group["schedule_group"]
            == ScheduledTaskScheduleGroupChoices.WEEKLY_UPDATE.value
        )
        monthly = next(
            group
            for group in groups
            if group["schedule_group"]
            == ScheduledTaskScheduleGroupChoices.MONTHLY_CLEANUP_AND_UPDATE.value
        )
        assert weekly["is_expected_run_day"] is True
        assert monthly["is_expected_run_day"] is False

    def test_list_scheduled_task_run_groups_for_run_date_marks_expected_monthly_day(
        self,
    ) -> None:
        """
        GIVEN a seeded scheduled tasks
        WHEN listing for the 1st of the month
        THEN the monthly group is expected
        """
        groups: list[ScheduledTaskRunGroup] = (
            list_scheduled_task_run_groups_for_run_date(
                run_date=date(year=2026, month=3, day=1)
            )
        )
        monthly = next(
            group
            for group in groups
            if group["schedule_group"]
            == ScheduledTaskScheduleGroupChoices.MONTHLY_CLEANUP_AND_UPDATE.value
        )
        assert monthly["is_expected_run_day"] is True

    def test_list_scheduled_task_run_groups_for_run_date_attaches_run_by_event(
        self,
    ) -> None:
        """
        GIVEN a finished run for scheduled-task event 1
        WHEN listing for that Paris run date
        THEN that slot shows the run outcome
        """
        run_date: date = date(year=2026, month=3, day=3)
        event: ScheduledTaskEvent = ScheduledTaskEvent.objects.get(id=1)
        ScheduledTaskRun.objects.create(
            event=event,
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
        groups: list[ScheduledTaskRunGroup] = (
            list_scheduled_task_run_groups_for_run_date(run_date=run_date)
        )
        daily_rows: list[ScheduledTaskRunRow] = next(
            group["rows"]
            for group in groups
            if group["schedule_group"] == "daily_ingestion"
        )
        morning: ScheduledTaskRunRow = next(
            slot for slot in daily_rows if slot["event_id"] == 1
        )
        afternoon: ScheduledTaskRunRow = next(
            slot for slot in daily_rows if slot["event_id"] == 17
        )
        assert morning == ScheduledTaskRunRow(
            event_id=1,
            task_name="market_overview.tasks.scheduled_market_prices_ingestion",
            display_name="Market prices (T-1)",
            description="Ingest daily FX, rates and equity prices.",
            tag="market_prices",
            task_type="ingestion",
            depends_on=[],
            schedule_cadence="Everyday",
            scheduled_for="08:00",
            started_at="2026-03-03T07:00:00+00:00",
            ran_at="2026-03-03T07:05:00+00:00",
            run_time_seconds=300.0,
            outcome=OperationOutcomeChoices.SKIPPED.value,
            call_kwargs=ScheduledTaskCallKwargs(event_id=1, as_of_lag=1),
            result={"status": "skipped"},
        )
        assert afternoon == ScheduledTaskRunRow(
            event_id=17,
            task_name="market_overview.tasks.scheduled_market_prices_ingestion",
            display_name="Market prices (T-1)",
            description="Ingest daily FX, rates and equity prices.",
            tag="market_prices",
            task_type="ingestion",
            depends_on=[],
            schedule_cadence="Everyday",
            scheduled_for="14:00",
            started_at=None,
            ran_at=None,
            run_time_seconds=None,
            outcome=None,
            call_kwargs=ScheduledTaskCallKwargs(event_id=17, as_of_lag=1),
            result=None,
        )
