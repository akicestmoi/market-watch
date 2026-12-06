"""Query and catalog economic indicators, schedules, and stored series."""

import json
import logging
from datetime import date, datetime
from typing import NotRequired, TypedDict

from django.db.models import QuerySet
from pydantic import TypeAdapter
from pydantic import ValidationError as PydanticValidationError

from core.models import LocationChoices, OperationOutcomeChoices
from economic_overview.models.common import (
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicDataUpdateLogModel,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
    PublicationScheduleModeChoices,
    ScheduleSyncStatusChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from economic_overview.services.config.common import ECONOMIC_DATA_JSON
from economic_overview.services.publication import update_publication_schedules

logger: logging.Logger = logging.getLogger(name=__name__)


def get_economic_indicators_by_names(
    indicator_names: list[str] | None = None,
) -> QuerySet[EconomicIndicatorInformationModel]:
    """Get economic indicators by names."""
    if not indicator_names:
        return EconomicIndicatorInformationModel.objects.all()
    return EconomicIndicatorInformationModel.objects.filter(
        full_name__in=indicator_names
    )


def get_publication_schedules_for_dates(
    start_date: date | None = None,
    due_before: date | None = None,
) -> QuerySet[PublicationScheduleModel]:
    """Get publication schedules in an optional half-open date window.

    'start_date' is inclusive ('current_publication_date >= start_date').
    'due_before' is exclusive ('current_publication_date < due_before'), so
    'due_before=today' selects schedules due through T-1 (T+1 ingest).
    """
    queryset: QuerySet[PublicationScheduleModel] = (
        PublicationScheduleModel.objects.filter(indicator__is_hidden=False)
    )
    if start_date:
        queryset = queryset.filter(current_publication_date__gte=start_date)
    if due_before:
        queryset = queryset.filter(current_publication_date__lt=due_before)
    return queryset.all()


def _get_indicators_with_no_publication_date() -> list[PublicationScheduleModel]:
    """Get calendar-mode indicators that still lack a current publication date.

    Monthly-update indicators are excluded: they are checked on the first
    calendar day of each month instead of the daily no-date backfill path.
    """
    return list(
        PublicationScheduleModel.objects.filter(
            current_publication_date__isnull=True,
        ).exclude(
            indicator__publication_schedule_mode=(
                PublicationScheduleModeChoices.MONTHLY_UPDATE
            )
        )
    )


def get_economic_indicators_to_update(
    start_date: date | None = None,
    due_before: date | None = None,
    indicator_names: list[str] | None = None,
) -> QuerySet[EconomicIndicatorInformationModel]:
    """Get economic indicators due for data ingest in an optional date window.

    'start_date' is inclusive; 'due_before' is exclusive. Passing
    'due_before=today' is the daily T+1 path (schedules dated before today).
    Calendar retries for 'NOT_SYNCED' indicators are handled separately by
    schedule-update callers, not by this ingest selection.
    """
    indicators_to_update: QuerySet[EconomicIndicatorInformationModel] = (
        get_economic_indicators_by_names(indicator_names=indicator_names)
    )
    publication_schedules: list[PublicationScheduleModel] = (
        _get_indicators_with_no_publication_date()
    )

    target_date_schedules: QuerySet[PublicationScheduleModel] = (
        get_publication_schedules_for_dates(
            start_date=start_date,
            due_before=due_before,
        )
    )
    publication_schedules.extend(list(target_date_schedules))

    indicator_ids: set[int] = {
        schedule.indicator.id for schedule in publication_schedules
    }
    return indicators_to_update.filter(id__in=indicator_ids)


def get_schedule_not_synced_indicators() -> QuerySet[EconomicIndicatorInformationModel]:
    """Return indicators whose release calendar is still marked not synced."""
    return EconomicIndicatorInformationModel.objects.filter(
        schedule_sync_status=ScheduleSyncStatusChoices.NOT_SYNCED,
    )


class ScheduleNotSyncedIndicator(TypedDict):
    """One calendar-mode indicator whose release calendar is still not synced."""

    full_name: str
    location: str
    source: str
    is_hidden: bool
    schedule_sync_status: str
    current_publication_date: str | None
    next_publication_date: str | None


def list_schedule_not_synced_indicators() -> list[ScheduleNotSyncedIndicator]:
    """Return indicators whose release calendar is still not synced."""
    indicators: list[EconomicIndicatorInformationModel] = list(
        get_schedule_not_synced_indicators().order_by("full_name")
    )
    indicator_ids: list[int] = [indicator.id for indicator in indicators]
    # Usage of dict: keys are indicator ids for O(1) schedule lookup while listing.
    publication_schedules_by_indicator_id: dict[int, PublicationScheduleModel] = {
        publication_schedule.indicator.id: publication_schedule
        for publication_schedule in PublicationScheduleModel.objects.filter(
            indicator_id__in=indicator_ids
        ).select_related("indicator")
    }
    schedule_not_synced_indicators: list[ScheduleNotSyncedIndicator] = []
    indicator: EconomicIndicatorInformationModel
    for indicator in indicators:
        publication_schedule: PublicationScheduleModel | None = (
            publication_schedules_by_indicator_id.get(indicator.id)
        )
        current_publication_date: str | None = None
        next_publication_date: str | None = None
        if publication_schedule is not None:
            if publication_schedule.current_publication_date is not None:
                current_publication_date = (
                    publication_schedule.current_publication_date.isoformat()
                )
            if publication_schedule.next_publication_date is not None:
                next_publication_date = (
                    publication_schedule.next_publication_date.isoformat()
                )
        schedule_not_synced_indicators.append(
            ScheduleNotSyncedIndicator(
                full_name=indicator.full_name,
                location=indicator.location,
                source=indicator.source,
                is_hidden=indicator.is_hidden,
                schedule_sync_status=indicator.schedule_sync_status,
                current_publication_date=current_publication_date,
                next_publication_date=next_publication_date,
            )
        )
    return schedule_not_synced_indicators


def _does_publication_date_fall_in_range(
    publication_date: str | None,
    start_date: date | None,
    end_date: date | None,
) -> bool:
    """True when a publication date is inside the optional inclusive window."""
    if publication_date is None:
        return False
    publication_day: date = datetime.fromisoformat(publication_date).date()
    if start_date is not None and publication_day < start_date:
        return False
    if end_date is not None and publication_day > end_date:
        return False
    return True


def list_schedule_not_synced_indicators_for_date_range(
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[ScheduleNotSyncedIndicator]:
    """Return not-synced indicators, optionally limited to a publication window.

    An indicator matches when its current or next publication date falls in the
    window. With no dates, every not-synced indicator is returned.
    """
    indicators: list[ScheduleNotSyncedIndicator] = list_schedule_not_synced_indicators()
    if start_date is None and end_date is None:
        return indicators
    return [
        indicator
        for indicator in indicators
        if _does_publication_date_fall_in_range(
            publication_date=indicator["current_publication_date"],
            start_date=start_date,
            end_date=end_date,
        )
        or _does_publication_date_fall_in_range(
            publication_date=indicator["next_publication_date"],
            start_date=start_date,
            end_date=end_date,
        )
    ]


class SyncNotSyncedIndicatorsResult(TypedDict):
    """Not-synced indicators that were rolled, and any that still failed."""

    message: str
    status: str
    indicators: list[ScheduleNotSyncedIndicator]
    schedule_not_updated: list[str]


def sync_not_synced_indicators(
    start_date: date | None = None,
    end_date: date | None = None,
) -> SyncNotSyncedIndicatorsResult:
    """Roll release calendars that are still marked not synced.

    When dates are passed, only indicators whose current or next publication
    date falls in that window are rolled. An empty list does not touch the
    others.
    """
    indicators: list[ScheduleNotSyncedIndicator] = (
        list_schedule_not_synced_indicators_for_date_range(
            start_date=start_date,
            end_date=end_date,
        )
    )
    if not indicators:
        return SyncNotSyncedIndicatorsResult(
            message="No indicators are waiting on a calendar roll.",
            status=OperationOutcomeChoices.SUCCESS.value,
            indicators=[],
            schedule_not_updated=[],
        )
    indicator_names: list[str] = [indicator["full_name"] for indicator in indicators]
    schedule_not_updated: list[str] = update_publication_schedules(
        indicators=get_schedule_not_synced_indicators().filter(
            full_name__in=indicator_names
        )
    )
    return SyncNotSyncedIndicatorsResult(
        message="Not-synced indicator calendars were rolled.",
        status=(
            OperationOutcomeChoices.PARTIAL.value
            if schedule_not_updated
            else OperationOutcomeChoices.SUCCESS.value
        ),
        indicators=indicators,
        schedule_not_updated=schedule_not_updated,
    )


def check_economic_indicator_existence(indicator_name: str) -> bool:
    """Check economic indicator existence in database."""
    return EconomicIndicatorInformationModel.objects.filter(
        full_name=indicator_name
    ).exists()


def identify_not_existing_indicators(indicator_names: list[str]) -> list[str]:
    """Identify not existing indicators."""
    return [
        name
        for name in indicator_names
        if not check_economic_indicator_existence(indicator_name=name)
    ]


def get_economic_data(
    indicator_names: list[str] | None = None, period: str | None = None
) -> QuerySet[EconomicDataModel]:
    """Get economic data for a specific indicator and period."""
    query: QuerySet[EconomicDataModel] = EconomicDataModel.objects.select_related(
        "indicator"
    ).all()
    if indicator_names:
        query = query.filter(indicator__full_name__in=indicator_names)
    if period:
        query = query.filter(period=period)
    return query


def delete_economic_data(ids: list[int]) -> int:
    """Delete economic data by IDs."""
    queryset: QuerySet[EconomicDataModel] = EconomicDataModel.objects.filter(pk__in=ids)
    deleted_count: int = queryset.count()
    queryset.delete()
    return deleted_count


def delete_economic_data_update_logs_before_date(logs_date: date) -> None:
    """Delete economic data update logs before a given date."""
    EconomicDataUpdateLogModel.objects.filter(date_added__lt=logs_date).delete()


def get_economic_data_update_logs(
    period: date | None = None,
    ticker: str | None = None,
) -> list[EconomicDataUpdateLogModel]:
    """Get economic data update logs with optional period and ticker filters."""
    logs_queryset: QuerySet[EconomicDataUpdateLogModel] = (
        EconomicDataUpdateLogModel.objects.select_related(
            "economic_data__indicator"
        ).all()
    )
    if period is not None:
        logs_queryset = logs_queryset.filter(economic_data__period=period)
    if ticker is not None:
        logs_queryset = logs_queryset.filter(economic_data__indicator__ticker=ticker)
    # Tie-break on pk so same-second inserts stay newest-first under freezegun.
    return list(logs_queryset.order_by("-date_added", "-pk"))


def get_lock_key_for_economic_data_ingestion() -> str:
    """Return Redis lock key for economic data ingestion."""
    return "lock:economic_data_ingestion"


class _EconomicIndicatorJsonRecord(TypedDict):
    """One indicator record from 'economic_data.json'."""

    id: int
    location: LocationChoices
    category: EconomicDataCategoryChoices
    subcategory: EconomicDataSubcategoryChoices
    series_label: str
    full_name: str
    technical_name: str
    frequency: EconomicPublicationFrequencyChoices
    source: EconomicDataSourceChoices
    ticker: str
    base_unit: str
    base_currency: str
    default_mode: IndicatorDisplayModeChoices
    description: str
    source_url: str
    measure_type: str
    parent_series_label: str
    expansion_relation: str
    is_hidden: bool
    publication_schedule_mode: NotRequired[str]
    base_year: NotRequired[int]


class _EconomicIndicatorDefaults(TypedDict):
    """ORM defaults for 'EconomicIndicatorInformationModel.update_or_create'."""

    location: LocationChoices
    category: EconomicDataCategoryChoices
    subcategory: EconomicDataSubcategoryChoices
    series_label: str
    full_name: str
    technical_name: str
    frequency: EconomicPublicationFrequencyChoices
    source: EconomicDataSourceChoices
    ticker: str
    base_unit: str
    base_currency: str
    default_mode: IndicatorDisplayModeChoices
    description: str
    source_url: str
    measure_type: str
    parent_series_label: str
    expansion_relation: str
    is_hidden: bool
    publication_schedule_mode: str
    base_year: NotRequired[int]


_ECONOMIC_INDICATOR_JSON_ADAPTER: TypeAdapter[list[_EconomicIndicatorJsonRecord]] = (
    TypeAdapter[list[_EconomicIndicatorJsonRecord]](
        type=list[_EconomicIndicatorJsonRecord]
    )
)


def _get_initial_schedule_sync_status(*, publication_schedule_mode: str) -> str:
    """Return the starting sync status for a newly created indicator."""
    if publication_schedule_mode == PublicationScheduleModeChoices.MONTHLY_UPDATE.value:
        return ScheduleSyncStatusChoices.NOT_SCHEDULED.value
    return ScheduleSyncStatusChoices.NOT_SYNCED.value


def _get_schedule_sync_status_after_mode_change(
    *,
    previous_publication_schedule_mode: str,
    publication_schedule_mode: str,
) -> str | None:
    """Return a new sync status when schedule mode flips, else None to keep it."""
    if previous_publication_schedule_mode == publication_schedule_mode:
        return None
    if publication_schedule_mode == PublicationScheduleModeChoices.MONTHLY_UPDATE.value:
        return ScheduleSyncStatusChoices.NOT_SCHEDULED.value
    return ScheduleSyncStatusChoices.NOT_SYNCED.value


def _get_economic_indicator_defaults_from_json(
    *,
    indicator_json_entry: _EconomicIndicatorJsonRecord,
    publication_schedule_mode: str,
) -> _EconomicIndicatorDefaults:
    """Build ORM defaults for one JSON catalog record."""
    indicator_defaults: _EconomicIndicatorDefaults = _EconomicIndicatorDefaults(
        location=indicator_json_entry["location"],
        category=indicator_json_entry["category"],
        subcategory=indicator_json_entry["subcategory"],
        series_label=indicator_json_entry["series_label"],
        full_name=indicator_json_entry["full_name"],
        technical_name=indicator_json_entry["technical_name"],
        frequency=indicator_json_entry["frequency"],
        source=indicator_json_entry["source"],
        ticker=indicator_json_entry["ticker"],
        base_unit=indicator_json_entry["base_unit"],
        base_currency=indicator_json_entry["base_currency"],
        default_mode=indicator_json_entry["default_mode"],
        description=indicator_json_entry["description"],
        source_url=indicator_json_entry["source_url"],
        measure_type=indicator_json_entry["measure_type"],
        parent_series_label=indicator_json_entry["parent_series_label"],
        expansion_relation=indicator_json_entry["expansion_relation"],
        is_hidden=indicator_json_entry["is_hidden"],
        publication_schedule_mode=publication_schedule_mode,
    )
    if "base_year" in indicator_json_entry:
        indicator_defaults["base_year"] = indicator_json_entry["base_year"]
    return indicator_defaults


def _upsert_economic_indicator_from_json(
    *,
    indicator_json_entry: _EconomicIndicatorJsonRecord,
) -> EconomicIndicatorInformationModel:
    """Create or update one indicator from a JSON catalog record."""
    publication_schedule_mode: str = indicator_json_entry.get(
        "publication_schedule_mode",
        PublicationScheduleModeChoices.CALENDAR.value,
    )
    previous_publication_schedule_mode: str | None = (
        EconomicIndicatorInformationModel.objects.filter(id=indicator_json_entry["id"])
        .values_list("publication_schedule_mode", flat=True)
        .first()
    )
    indicator, created = EconomicIndicatorInformationModel.objects.update_or_create(
        id=indicator_json_entry["id"],
        defaults=_get_economic_indicator_defaults_from_json(
            indicator_json_entry=indicator_json_entry,
            publication_schedule_mode=publication_schedule_mode,
        ),
    )
    if created:
        indicator.schedule_sync_status = _get_initial_schedule_sync_status(
            publication_schedule_mode=publication_schedule_mode
        )
        indicator.save(update_fields=["schedule_sync_status"])
    elif previous_publication_schedule_mode is not None:
        schedule_sync_status: str | None = _get_schedule_sync_status_after_mode_change(
            previous_publication_schedule_mode=previous_publication_schedule_mode,
            publication_schedule_mode=publication_schedule_mode,
        )
        if schedule_sync_status is not None:
            indicator.schedule_sync_status = schedule_sync_status
            indicator.save(update_fields=["schedule_sync_status"])
    # Lookup by indicator only — including null date fields in the
    # lookup creates a second empty schedule whenever dates are filled.
    PublicationScheduleModel.objects.get_or_create(indicator=indicator)
    return indicator


def generate_base_economic_indicator_information() -> None:
    """Upsert every indicator from 'economic_data.json' into the database."""
    with open(file=ECONOMIC_DATA_JSON) as catalog_file:
        indicator_records: object = json.load(fp=catalog_file)
    try:
        indicator_json_entries: list[_EconomicIndicatorJsonRecord] = (
            _ECONOMIC_INDICATOR_JSON_ADAPTER.validate_python(indicator_records)
        )
    except PydanticValidationError as exc:
        raise ValueError(f"Invalid economic_data.json: {exc}") from exc

    for indicator_json_entry in indicator_json_entries:
        logger.info(
            "Generating economic indicator information: %s",
            indicator_json_entry["full_name"],
        )
        _upsert_economic_indicator_from_json(indicator_json_entry=indicator_json_entry)
