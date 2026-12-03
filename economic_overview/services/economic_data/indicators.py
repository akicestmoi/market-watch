"""Query economic indicators, schedules, and stored series."""

from datetime import date

from django.db.models import QuerySet

from economic_overview.models.economic_indicators import (
    EconomicDataModel,
    EconomicDataUpdateLogModel,
    EconomicIndicatorInformationModel,
    PublicationScheduleModeChoices,
)
from economic_overview.models.publication import PublicationScheduleModel


def get_economic_indicators_by_names(
    indicator_names: list[str] | None = None,
) -> QuerySet[EconomicIndicatorInformationModel]:
    """Get economic indicators by names."""
    if not indicator_names:
        return EconomicIndicatorInformationModel.objects.all()
    return EconomicIndicatorInformationModel.objects.filter(
        full_name__in=indicator_names
    )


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


def get_economic_indicators_to_update(
    start_date: date | None = None,
    due_before: date | None = None,
    indicator_names: list[str] | None = None,
) -> QuerySet[EconomicIndicatorInformationModel]:
    """Get economic indicators whose publication slot is due for ingest.

    'start_date' is inclusive; 'due_before' is exclusive. Passing
    'due_before=today' is the daily T+1 path (schedules dated before today).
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

    indicator_ids: list[int] = [
        schedule.indicator.id for schedule in publication_schedules
    ]
    return indicators_to_update.filter(id__in=indicator_ids)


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
