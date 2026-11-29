"""Publication-schedule rows for the Economic Events calendar."""

from datetime import date, datetime

from dateutil.relativedelta import relativedelta
from django.db.models import Max, Q

from core.services.calendar import convert_to_display_timezone
from data_visualization.services.economic_events.common import (
    ECONOMIC_EVENTS_LOCATION_CODES,
    UpcomingEvent,
    UpcomingEventType,
    append_upcoming_event,
    get_lookback_start_in_utc,
)
from economic_overview.models.common import EconomicDataLocationChoices
from economic_overview.models.economic_indicators import (
    EconomicDataModel,
    EconomicPublicationFrequencyChoices,
)
from economic_overview.models.publication import PublicationScheduleModel

_PERIOD_STEP_BY_FREQUENCY: dict[EconomicPublicationFrequencyChoices, relativedelta] = {
    EconomicPublicationFrequencyChoices.MONTHLY: relativedelta(months=1),
    EconomicPublicationFrequencyChoices.QUARTERLY: relativedelta(months=3),
    EconomicPublicationFrequencyChoices.ANNUAL: relativedelta(years=1),
}


def _advance_period(
    period: date,
    frequency: EconomicPublicationFrequencyChoices,
    steps: int = 1,
) -> date:
    """Move 'period' forward by 'steps' publication frequencies."""
    if steps == 0:
        return period
    delta: relativedelta = _PERIOD_STEP_BY_FREQUENCY[frequency]
    advanced_period: date = period
    for _ in range(steps):
        advanced_period += delta
    return advanced_period


def _format_covered_period_label(
    period: date,
    frequency: EconomicPublicationFrequencyChoices,
) -> str:
    """Format a covered observation period the same way as economic-data displays."""
    match frequency:
        case EconomicPublicationFrequencyChoices.MONTHLY:
            month_str: str = period.strftime(format="%b")
            year_short: str = period.strftime(format="%y")
            return f"{month_str}.{year_short}"
        case EconomicPublicationFrequencyChoices.QUARTERLY:
            quarter: int = (period.month - 1) // 3 + 1
            year_mod: int = period.year % 100
            return f"{year_mod:02d}Q{quarter}"
        case EconomicPublicationFrequencyChoices.ANNUAL:
            return period.strftime(format="%Y")


def _get_latest_period_by_indicator_id(
    indicator_ids: list[int],
    # Usage of dict: keys are indicator primary keys; values are latest publication/period dates.
) -> dict[int, date]:
    """Map each indicator id to the newest stored observation period start date."""
    # Usage of dict: indicator id → latest stored observation period start date.
    return {
        indicator_period["indicator_id"]: indicator_period["latest_period"]
        for indicator_period in EconomicDataModel.objects.filter(
            indicator_id__in=indicator_ids,
            period__isnull=False,
        )
        .values("indicator_id")
        .annotate(latest_period=Max("period"))
    }


def _append_upcoming_events_for_publication_schedule(
    # Usage of dict: keys are ISO date strings; values are lists of UpcomingEvent.
    events_by_date: dict[str, list[UpcomingEvent]],
    schedule: PublicationScheduleModel,
    *,
    latest_period: date | None,
    start_date: date,
    end_date: date,
) -> None:
    """Append upcoming events for one publication schedule within the display window."""
    frequency: EconomicPublicationFrequencyChoices = (
        EconomicPublicationFrequencyChoices(value=schedule.indicator.frequency)
    )
    location_label: str = str(
        EconomicDataLocationChoices(value=schedule.indicator.location).label
    )
    dated_slots: list[datetime] = []
    for publication_date in (
        schedule.previous_publication_date,
        schedule.current_publication_date,
    ):
        if publication_date is None:
            continue
        display_day: date = convert_to_display_timezone(value=publication_date).date()
        if display_day < start_date or display_day > end_date:
            continue
        dated_slots.append(publication_date)
    dated_slots.sort()
    for slot_index, publication_date in enumerate(dated_slots):
        display_dt: datetime = convert_to_display_timezone(value=publication_date)
        period_label: str = ""
        if latest_period is not None:
            covered_period: date = _advance_period(
                period=latest_period, frequency=frequency, steps=slot_index + 1
            )
            period_label = _format_covered_period_label(
                period=covered_period, frequency=frequency
            )
        append_upcoming_event(
            events_by_date=events_by_date,
            event=UpcomingEvent(
                name=schedule.indicator.series_label,
                location=location_label,
                publication_date=publication_date,
                time_str=display_dt.strftime(format="%H:%M"),
                is_holiday=False,
                event_type=UpcomingEventType.ECONOMIC,
                period=period_label,
            ),
        )


def get_upcoming_events_from_publication_schedules(
    start_date: date,
    end_date: date,
    # Usage of dict: keys are ISO date strings; values are lists of UpcomingEvent.
) -> dict[str, list[UpcomingEvent]]:
    """Return publication events from 'start_date' through 'end_date' (inclusive).

    After ingest, a just-released value often lives only on
    'previous_publication_date' while 'current' advances — both must count
    when their Europe/Paris display day is on or after 'start_date'.
    Only US / FR / JP / EU indicators are included (no DE / ES / IT).

    Each release is labeled with the observation period it covers: the next period
    after the latest stored value, then one more step for each later slot of
    the same indicator.
    """
    # Usage of dict: keys are runtime YYYY-MM-DD display dates; values are events.
    events_by_date: dict[str, list[UpcomingEvent]] = {}
    # UTC day-before buffer: Paris calendar start_date can still be prior-day UTC
    # (e.g. Mon 08:45 CET = Sun 23:45 UTC). Exact Paris day filter is below.
    lookback_utc: datetime = get_lookback_start_in_utc(start_date=start_date)
    publication_schedules: list[PublicationScheduleModel] = list(
        PublicationScheduleModel.objects.filter(
            indicator__is_hidden=False,
            indicator__location__in=ECONOMIC_EVENTS_LOCATION_CODES,
        )
        .filter(
            Q(current_publication_date__gte=lookback_utc)
            | Q(previous_publication_date__gte=lookback_utc)
        )
        .select_related("indicator")
    )
    indicator_ids: list[int] = [
        schedule.indicator.pk for schedule in publication_schedules
    ]
    # Usage of dict: keys are indicator primary keys; values are latest observation periods.
    latest_period_by_indicator_id: dict[int, date] = _get_latest_period_by_indicator_id(
        indicator_ids=indicator_ids
    )

    for schedule in publication_schedules:
        _append_upcoming_events_for_publication_schedule(
            events_by_date=events_by_date,
            schedule=schedule,
            latest_period=latest_period_by_indicator_id.get(schedule.indicator.pk),
            start_date=start_date,
            end_date=end_date,
        )

    return events_by_date
