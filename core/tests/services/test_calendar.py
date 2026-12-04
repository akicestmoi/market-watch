"""Tests for shared calendar helpers in 'core.services.calendar'."""

from datetime import UTC, date, datetime

from django.test import TestCase
from freezegun import freeze_time

from core.services.calendar import (
    convert_local_wall_time_to_utc,
    convert_to_display_timezone,
    format_iso_week_label,
    get_first_business_day_of_month,
    get_iso_week_friday,
    get_local_today,
    get_market_watch_as_of_date,
    get_market_watch_ingest_as_of_date,
    get_month_end_date,
    get_previous_business_day,
    get_source_timezone,
    is_weekly_recap_calendar_unlocked,
    list_iso_week_session_dates,
)


class TestSourceTimezone(TestCase):
    """Test cases for source local-time → UTC helpers."""

    def test_get_source_timezone_us_is_new_york(self) -> None:
        """
        GIVEN the US location code
        WHEN get_source_timezone is called
        THEN America/New_York is returned
        """
        assert str(get_source_timezone(location_code="US")) == "America/New_York"

    def test_convert_local_wall_time_to_utc_fomc_winter(self) -> None:
        """
        GIVEN a 14:00 America/New_York local announcement time in January
        WHEN converting to UTC
        THEN 19:00 UTC (EST) is returned
        """
        utc_datetime: datetime = convert_local_wall_time_to_utc(
            year=2025,
            month=1,
            day=29,
            hour=14,
            source_timezone="America/New_York",
        )
        assert utc_datetime == datetime(
            year=2025, month=1, day=29, hour=19, minute=0, second=0, tzinfo=UTC
        )

    def test_convert_local_wall_time_to_utc_fomc_summer(self) -> None:
        """
        GIVEN a 14:00 America/New_York local announcement time in June
        WHEN converting to UTC
        THEN 18:00 UTC (EDT) is returned
        """
        utc_datetime: datetime = convert_local_wall_time_to_utc(
            year=2025,
            month=6,
            day=18,
            hour=14,
            source_timezone="America/New_York",
        )
        assert utc_datetime == datetime(
            year=2025, month=6, day=18, hour=18, minute=0, second=0, tzinfo=UTC
        )

    def test_fomc_new_york_displays_as_paris_20_00(self) -> None:
        """
        GIVEN an FOMC announcement stored from 14:00 New York time
        WHEN converting for display
        THEN Paris shows 20:00 in both winter and summer
        """
        winter_utc: datetime = convert_local_wall_time_to_utc(
            year=2025,
            month=1,
            day=29,
            hour=14,
            source_timezone="America/New_York",
        )
        summer_utc: datetime = convert_local_wall_time_to_utc(
            year=2025,
            month=6,
            day=18,
            hour=14,
            source_timezone="America/New_York",
        )
        assert (
            convert_to_display_timezone(value=winter_utc).strftime(format="%H:%M")
            == "20:00"
        )
        assert (
            convert_to_display_timezone(value=summer_utc).strftime(format="%H:%M")
            == "20:00"
        )


class TestDisplayTimezone(TestCase):
    """Test cases for display timezone helpers."""

    def test_convert_to_display_timezone_paris_winter(self) -> None:
        """
        GIVEN a UTC datetime in winter
        WHEN converting for display
        THEN Europe/Paris CET (+01:00) is applied
        """
        utc_datetime: datetime = datetime(
            year=2025, month=12, day=5, hour=7, minute=45, second=0, tzinfo=UTC
        )
        paris: datetime = convert_to_display_timezone(value=utc_datetime)
        assert paris.strftime(format="%H:%M") == "08:45"
        assert str(paris.tzinfo) == "Europe/Paris"


class TestMarketWatchAsOfDate(TestCase):
    """Project T-1 business-day perspective helpers."""

    @freeze_time(time_to_freeze="2026-10-30 16:00:00")
    def test_get_market_watch_as_of_date_is_previous_business_day(self) -> None:
        """
        GIVEN a Friday system calendar day
        WHEN resolving the Market Watch as-of date
        THEN the previous business day (Thursday) is returned
        """
        assert get_local_today() == date(year=2026, month=10, day=30)
        assert get_market_watch_as_of_date() == date(year=2026, month=10, day=29)
        assert get_previous_business_day(
            as_of=date(year=2026, month=10, day=30)
        ) == date(year=2026, month=10, day=29)

    @freeze_time(time_to_freeze="2026-10-26 12:00:00")
    def test_get_market_watch_as_of_date_skips_weekend(self) -> None:
        """
        GIVEN a Monday
        WHEN resolving the Market Watch as-of date
        THEN Friday (not Sunday) is returned
        """
        assert get_market_watch_as_of_date() == date(year=2026, month=10, day=23)

    @freeze_time(time_to_freeze="2025-12-15")
    def test_get_market_watch_ingest_as_of_date_one_and_two_bdays(self) -> None:
        """
        GIVEN a Monday Paris calendar day
        WHEN resolving ingest as-of dates
        THEN T-1 and T-2 previous business days are returned
        """
        assert get_market_watch_ingest_as_of_date(as_of_lag=1) == date(
            year=2025, month=12, day=12
        )
        assert get_market_watch_ingest_as_of_date(as_of_lag=2) == date(
            year=2025, month=12, day=11
        )

    def test_get_market_watch_ingest_as_of_date_rejects_non_positive_lag(
        self,
    ) -> None:
        """
        GIVEN as_of_lag below 1
        WHEN get_market_watch_ingest_as_of_date is called
        THEN ValueError is raised
        """
        with self.assertRaises(ValueError):
            get_market_watch_ingest_as_of_date(as_of_lag=0)

    def test_get_first_business_day_of_month_rolls_weekend_start(self) -> None:
        """
        GIVEN a month that begins on Saturday
        WHEN resolving the first business day
        THEN the following Monday is returned
        """
        # November 2026 starts on Sunday; first Mon–Fri is Monday 2nd.
        assert get_first_business_day_of_month(
            as_of=date(year=2026, month=11, day=15)
        ) == date(year=2026, month=11, day=2)

    def test_get_first_business_day_of_month_keeps_weekday_start(self) -> None:
        """
        GIVEN a month that begins on a weekday
        WHEN resolving the first business day
        THEN the 1st is returned
        """
        # December 2026 starts on Tuesday.
        assert get_first_business_day_of_month(
            as_of=date(year=2026, month=12, day=20)
        ) == date(year=2026, month=12, day=1)


class TestIsoWeekCalendar(TestCase):
    """ISO Mon–Fri week helpers used by weekly recaps and the recap UI."""

    def test_get_iso_week_friday_from_midweek(self) -> None:
        """
        GIVEN a Wednesday
        WHEN getting the ISO week Friday
        THEN that week's Friday is returned
        """
        assert get_iso_week_friday(day=date(year=2025, month=12, day=10)) == date(
            year=2025, month=12, day=12
        )

    def test_list_iso_week_session_dates(self) -> None:
        """
        GIVEN a Friday
        WHEN listing session dates
        THEN Mon–Fri of that week are returned
        """
        assert list_iso_week_session_dates(
            week_friday=date(year=2025, month=12, day=12)
        ) == [
            date(year=2025, month=12, day=8),
            date(year=2025, month=12, day=9),
            date(year=2025, month=12, day=10),
            date(year=2025, month=12, day=11),
            date(year=2025, month=12, day=12),
        ]

    def test_is_weekly_recap_calendar_unlocked_on_saturday(self) -> None:
        """
        GIVEN calendar Saturday after the week's Friday
        WHEN checking unlock
        THEN the weekly recap is unlocked
        """
        assert (
            is_weekly_recap_calendar_unlocked(
                week_friday=date(year=2025, month=12, day=12),
                today=date(year=2025, month=12, day=13),
            )
            is True
        )
        assert (
            is_weekly_recap_calendar_unlocked(
                week_friday=date(year=2025, month=12, day=12),
                today=date(year=2025, month=12, day=12),
            )
            is False
        )

    def test_format_iso_week_label(self) -> None:
        """
        GIVEN a Friday
        WHEN formatting the week label
        THEN Mon–Fri dates are shown
        """
        assert (
            format_iso_week_label(week_friday=date(year=2025, month=12, day=12))
            == "08 Dec 2025 - 12 Dec 2025"
        )

    def test_get_month_end_date(self) -> None:
        """
        GIVEN February in a leap year and a 31-day month
        WHEN get_month_end_date is called
        THEN the last calendar day of that month is returned
        """
        assert get_month_end_date(year=2024, month=2) == date(
            year=2024, month=2, day=29
        )
        assert get_month_end_date(year=2025, month=3) == date(
            year=2025, month=3, day=31
        )
