"""Tests for weekly market recap readiness."""

from datetime import date

from django.test import SimpleTestCase, TestCase
from freezegun import freeze_time

from core.services.calendar import is_weekly_recap_calendar_unlocked
from market_analysis.models import DailyRecapModel
from market_analysis.services.llm_market_recap.weekly_recap import (
    WeeklyRecapReadiness,
    get_weekly_recap_readiness,
)
from market_overview.models.common import LocationChoices
from market_overview.models.holidays import HolidayModel


class TestWeeklyRecapReadiness(TestCase):
    """Tests for required daily sessions before weekly generation."""

    def test_get_weekly_recap_readiness_lists_missing_days(self) -> None:
        """
        GIVEN only Monday has a daily recap
        WHEN checking weekly readiness
        THEN Tue–Fri are listed as missing
        """
        DailyRecapModel.objects.create(
            reporting_date=date(year=2025, month=12, day=8),
            title="Monday",
            main_summary="Main",
            model_name="test",
        )

        result: WeeklyRecapReadiness = get_weekly_recap_readiness(
            week_friday=date(year=2025, month=12, day=12)
        )

        assert result == WeeklyRecapReadiness(
            week_friday="2025-12-12",
            week_label="08 Dec 2025 - 12 Dec 2025",
            session_dates=[
                "2025-12-08",
                "2025-12-09",
                "2025-12-10",
                "2025-12-11",
                "2025-12-12",
            ],
            full_holiday_dates=[],
            missing_session_dates=[
                "2025-12-09",
                "2025-12-10",
                "2025-12-11",
                "2025-12-12",
            ],
            is_complete=False,
        )

    def test_get_weekly_recap_readiness_skips_full_region_holiday(self) -> None:
        """
        GIVEN Wednesday is a US+FR+JP holiday and other days have daily recaps
        WHEN checking weekly readiness
        THEN the week is complete without a Wednesday daily
        """
        for session_date in (
            date(year=2025, month=12, day=8),
            date(year=2025, month=12, day=9),
            date(year=2025, month=12, day=11),
            date(year=2025, month=12, day=12),
        ):
            DailyRecapModel.objects.create(
                reporting_date=session_date,
                title=session_date.isoformat(),
                main_summary="Main",
                model_name="test",
            )
        for location in (
            LocationChoices.US,
            LocationChoices.FR,
            LocationChoices.JP,
        ):
            HolidayModel.objects.create(
                date=date(year=2025, month=12, day=10),
                name="Test holiday",
                location=location,
            )

        result: WeeklyRecapReadiness = get_weekly_recap_readiness(
            week_friday=date(year=2025, month=12, day=12)
        )

        assert result == WeeklyRecapReadiness(
            week_friday="2025-12-12",
            week_label="08 Dec 2025 - 12 Dec 2025",
            session_dates=[
                "2025-12-08",
                "2025-12-09",
                "2025-12-10",
                "2025-12-11",
                "2025-12-12",
            ],
            full_holiday_dates=["2025-12-10"],
            missing_session_dates=[],
            is_complete=True,
        )


@freeze_time(time_to_freeze="2025-12-13")
class TestWeeklyRecapUnlockFreeze(SimpleTestCase):
    """Calendar unlock under a fixed Paris-like calendar day."""

    def test_saturday_unlocks_prior_friday_week(self) -> None:
        """
        GIVEN today is Saturday 13 Dec 2025
        WHEN checking the week ending Friday 12 Dec
        THEN the weekly recap is unlocked
        """
        assert (
            is_weekly_recap_calendar_unlocked(
                week_friday=date(year=2025, month=12, day=12),
                today=date(year=2025, month=12, day=13),
            )
            is True
        )
