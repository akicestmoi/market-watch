"""Shared timezone, display-clock, and business-day helpers."""

from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone as dj_timezone
from pandas.tseries.offsets import BDay

# Source local-time zones for location codes (economic / market location choices).
# Naive publish times from a source are interpreted in this zone, then stored as UTC.
SOURCE_TIMEZONE_BY_LOCATION_CODE: dict[str, str] = {
    "US": "America/New_York",
    "EU": "Europe/Berlin",
    "FR": "Europe/Paris",
    "JP": "Asia/Tokyo",
    "DE": "Europe/Berlin",
    "ES": "Europe/Madrid",
    "IT": "Europe/Rome",
}


def get_source_timezone(location_code: str) -> ZoneInfo:
    """Return the source local-time zone for a location code (e.g. US → New York)."""
    timezone_name: str | None = SOURCE_TIMEZONE_BY_LOCATION_CODE.get(location_code)
    if timezone_name is None:
        raise ValueError(f"No source timezone mapped for location {location_code!r}")
    return ZoneInfo(key=timezone_name)


def convert_local_wall_time_to_utc(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int = 0,
    *,
    source_timezone: str | ZoneInfo,
) -> datetime:
    """Interpret a source-local civil time and return the matching UTC instant.

    Use at ingest when a calendar publishes a local announcement time in a known
    zone (e.g. FOMC 14:00 America/New_York) but storage must be UTC-aware.
    """
    source_zone: ZoneInfo = (
        ZoneInfo(key=source_timezone)
        if isinstance(source_timezone, str)
        else source_timezone
    )
    local_datetime: datetime = datetime(
        year=year,
        month=month,
        day=day,
        hour=hour,
        minute=minute,
        tzinfo=source_zone,
    )
    return local_datetime.astimezone(UTC)


def _get_display_timezone() -> ZoneInfo:
    """Return the display zone ('TIME_ZONE', Europe/Paris).

    Use when you need the zone object itself. For a datetime or calendar date,
    prefer 'convert_to_display_timezone' / 'get_local_today'.
    """
    return ZoneInfo(key=settings.TIME_ZONE)


def convert_to_display_timezone(value: datetime) -> datetime:
    """Convert a datetime instant to Europe/Paris (keeps the same moment).

    Use for UI clocks ('strftime' times/date chips). Naive values are assumed
    UTC. Prefer storing UTC-aware datetimes; this is a display-edge helper only.
    """
    aware_value: datetime = value
    if aware_value.tzinfo is None:
        aware_value = aware_value.replace(tzinfo=UTC)
    return aware_value.astimezone(tz=_get_display_timezone())


def get_local_today() -> date:
    """Return today's calendar date in Europe/Paris (no clock time).

    Use for filters and week focus ('DateField' / date comparisons). Distinct
    from 'convert_to_display_timezone', which returns a full datetime.
    """
    return dj_timezone.localdate()


def get_previous_business_day(as_of: date) -> date:
    """Return the previous weekday on the business calendar before 'as_of'."""
    return (as_of - BDay(n=1)).date()


def get_first_business_day_of_month(as_of: date) -> date:
    """Return the first Mon–Fri calendar day of the month containing 'as_of'."""
    first_of_month: date = as_of.replace(day=1)
    return (first_of_month + BDay(n=0)).date()


def get_month_end_date(*, year: int, month: int) -> date:
    """Return the last calendar day of 'year'-'month'."""
    return date(year=year, month=month, day=monthrange(year=year, month=month)[1])


def get_market_watch_as_of_date() -> date:
    """Return the project's default data perspective: Paris T-1 business day.

    Market Watch analyses, recaps, and calendars are at most previous-business-day
    (never live 'today'). Prefer this over 'date.today() - BDay(1)'.
    """
    return get_previous_business_day(as_of=get_local_today())


def get_market_watch_ingest_as_of_date(*, as_of_lag: int = 1) -> date:
    """Return Market Watch as-of stepped back by 'as_of_lag' business days.

    'as_of_lag=1' is the default Market Watch as-of (T-1). 'as_of_lag=2' is T-2.
    """
    if as_of_lag < 1:
        raise ValueError(f"as_of_lag must be >= 1, got {as_of_lag}.")
    as_of: date = get_market_watch_as_of_date()
    lagged_as_of: date = as_of
    for _ in range(as_of_lag - 1):
        lagged_as_of = get_previous_business_day(as_of=lagged_as_of)
    return lagged_as_of


def get_iso_week_monday(day: date) -> date:
    """Return the Monday of the ISO week that contains 'day'."""
    return day - timedelta(days=day.weekday())


def get_iso_week_friday(day: date) -> date:
    """Return the Friday of the ISO week that contains 'day'."""
    return get_iso_week_monday(day=day) + timedelta(days=4)


def format_iso_week_label(week_friday: date) -> str:
    """Return a Mon–Fri week label ending on 'week_friday'."""
    week_monday: date = get_iso_week_monday(day=week_friday)
    return (
        f"{week_monday.strftime(format='%d %b %Y')} - "
        f"{week_friday.strftime(format='%d %b %Y')}"
    )


def list_iso_week_session_dates(week_friday: date) -> list[date]:
    """Return Mon–Fri dates for the week ending on 'week_friday'."""
    if week_friday.weekday() != 4:
        raise ValueError(
            f"week_friday must be a Friday, got {week_friday.isoformat()} "
            f"(weekday={week_friday.weekday()})."
        )
    week_monday: date = get_iso_week_monday(day=week_friday)
    return [week_monday + timedelta(days=day_offset) for day_offset in range(5)]


def is_weekly_recap_calendar_unlocked(*, week_friday: date, today: date) -> bool:
    """Return whether calendar Saturday after 'week_friday' has been reached.

    Unlock is planet-wide calendar Saturday (Friday + 1 day), not a business day.
    """
    if week_friday.weekday() != 4:
        raise ValueError(
            f"week_friday must be a Friday, got {week_friday.isoformat()}."
        )
    return today >= week_friday + timedelta(days=1)
