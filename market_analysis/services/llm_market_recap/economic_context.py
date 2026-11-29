"""LLM market recap — economic context."""

from datetime import date, datetime
from typing import NamedTuple, TypedDict

from dateutil.relativedelta import relativedelta
from django.db.models import Q

from core.services.calendar import convert_to_display_timezone
from data_visualization.services.economic_recap.display_modes import (
    IndicatorValueTriplet,
    TimedEconomicDataValue,
    change_triplet_values_for_mode,
    get_number_of_months_to_calculate_mode_change,
)
from data_visualization.services.economic_recap.table_content.display_values import (
    format_indicator_value,
    get_shared_amount_magnitude,
)
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    IndicatorAmountMagnitudeChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
)
from economic_overview.models.publication import PublicationScheduleModel


class _EconomicContextModeValues(TypedDict):
    """One display-mode triplet for an economic indicator in LLM context."""

    mode: IndicatorDisplayModeChoices
    is_default: bool  # True for the indicator's seeded main/default mode
    current_value: float | None
    previous_value: float | None
    change_value: float | None
    display_current_value: str
    display_previous_value: str
    display_change_value: str


class EconomicContextEntry(TypedDict):
    """Economic indicator context for LLM prompts.

    'values_by_mode' carries Raw / QoQ / QoQy / YoY so article figures can be
    matched to the correct convention. 'default_mode' / 'is_default' mark the
    indicator's main mode from 'EconomicIndicatorInformationModel.default_mode'
    (seeded from 'economic_data.json').
    """

    name: str
    location: EconomicDataLocationChoices
    category: EconomicDataCategoryChoices
    subcategory: EconomicDataSubcategoryChoices
    frequency: EconomicPublicationFrequencyChoices
    period: str | None  # ISO date string for the LLM/JSON boundary
    period_display: str | None  # Display period label for the LLM
    # Main mode from the indicator model / economic_data.json seed.
    default_mode: str  # IndicatorDisplayModeChoices value
    base_unit: str
    base_currency: str
    # Raw stored values (before display-mode change).
    raw_current_value: float | None
    raw_previous_value: float | None
    values_by_mode: list[_EconomicContextModeValues]
    comment: str | None
    publication_date: str | None  # ISO datetime/date string for the LLM/JSON boundary


def _get_publication_datetime_on_date(
    publication_schedule: PublicationScheduleModel, as_of: date
) -> datetime | None:
    """Return the publication datetime that falls on 'as_of', if any.

    Prefers 'current' when both current and previous land on the same date.
    After ingest, the just-released value is often on 'previous' only.
    Compare in Europe/Paris so the calendar day matches market recap.
    """
    for publication_date in (
        publication_schedule.current_publication_date,
        publication_schedule.previous_publication_date,
    ):
        if publication_date is None:
            continue
        if convert_to_display_timezone(value=publication_date).date() == as_of:
            return publication_date
    return None


def _get_required_indicator_base_unit_for_display(
    indicator: EconomicIndicatorInformationModel,
) -> str:
    """Return the indicator base unit, or raise when it is missing."""
    base_unit: str = indicator.base_unit
    if not base_unit:
        raise ValueError(
            f"base_unit is missing for indicator {indicator.full_name!r} "
            f"(ticker={indicator.ticker!r})."
        )
    return base_unit


def _get_indicator_base_currency_for_display(
    indicator: EconomicIndicatorInformationModel,
    *,
    base_unit: str,
) -> str:
    """Return base currency when required for amount display; else empty string."""
    if base_unit not in {
        IndicatorBaseUnitChoices.K,
        IndicatorBaseUnitChoices.M,
        IndicatorBaseUnitChoices.B,
    }:
        return indicator.base_currency or ""
    base_currency: str = indicator.base_currency
    if not base_currency:
        raise ValueError(
            f"base_currency is required for amount unit {base_unit!r} on "
            f"indicator {indicator.full_name!r} (ticker={indicator.ticker!r})."
        )
    return base_currency


def _get_economic_context_mode_values(
    economic_data_time_series: list[TimedEconomicDataValue],
    *,
    frequency: EconomicPublicationFrequencyChoices,
    mode: IndicatorDisplayModeChoices,
    is_default: bool,
    base_unit: str,
    base_currency: str,
) -> _EconomicContextModeValues:
    """Build current / previous / change for one indicator display mode."""
    indicator_value_triplet: IndicatorValueTriplet = change_triplet_values_for_mode(
        economic_data_time_series=economic_data_time_series,
        frequency=frequency,
        mode=mode,
    )
    shared_amount_magnitude: IndicatorAmountMagnitudeChoices | None = (
        get_shared_amount_magnitude(
            current=indicator_value_triplet.current,
            previous=indicator_value_triplet.previous,
            change=indicator_value_triplet.change,
            base_unit=base_unit,
        )
        if mode == IndicatorDisplayModeChoices.RAW
        else None
    )
    return _EconomicContextModeValues(
        mode=mode,
        is_default=is_default,
        current_value=indicator_value_triplet.current,
        previous_value=indicator_value_triplet.previous,
        change_value=indicator_value_triplet.change,
        display_current_value=format_indicator_value(
            value=indicator_value_triplet.current,
            base_unit=base_unit,
            base_currency=base_currency,
            mode=mode,
            amount_magnitude=shared_amount_magnitude,
        ),
        display_previous_value=format_indicator_value(
            value=indicator_value_triplet.previous,
            base_unit=base_unit,
            base_currency=base_currency,
            mode=mode,
            amount_magnitude=shared_amount_magnitude,
        ),
        display_change_value=format_indicator_value(
            value=indicator_value_triplet.change,
            base_unit=base_unit,
            base_currency=base_currency,
            mode=mode,
            amount_magnitude=shared_amount_magnitude,
        ),
    )


def _list_publication_schedules_on_date(as_of: date) -> list[PublicationScheduleModel]:
    """List publication schedules whose release falls on 'as_of'."""
    return list(
        PublicationScheduleModel.objects.filter(indicator__is_hidden=False)
        .filter(
            Q(current_publication_date__date=as_of)
            | Q(previous_publication_date__date=as_of)
        )
        .select_related("indicator")
        .order_by("indicator__location", "indicator__full_name")
    )


class _StoredEconomicDataTimeSeries(NamedTuple):
    """Newest-first timed values and the latest ORM row for one indicator."""

    economic_data_time_series: list[TimedEconomicDataValue]
    latest_time_series_value: EconomicDataModel | None


def _fetch_stored_economic_data_time_series_for_indicator(
    indicator: EconomicIndicatorInformationModel,
    indicator_frequency: EconomicPublicationFrequencyChoices,
) -> _StoredEconomicDataTimeSeries:
    """Load newest-first stored economic data for indicator display-mode math."""
    latest_time_series_value: EconomicDataModel | None = (
        EconomicDataModel.objects.filter(
            indicator=indicator,
            data_value__isnull=False,
            period__isnull=False,
        )
        .order_by("-period", "-last_modified")
        .first()
    )
    if (
        latest_time_series_value is not None
        and latest_time_series_value.period is not None
    ):
        history_fetch_months: int = max(
            get_number_of_months_to_calculate_mode_change(
                frequency=indicator_frequency, mode=mode
            )
            for mode in IndicatorDisplayModeChoices
        )
        history_start_period: date = latest_time_series_value.period - relativedelta(
            months=history_fetch_months
        )
        stored_economic_data_time_series: list[EconomicDataModel] = list(
            EconomicDataModel.objects.filter(
                indicator=indicator,
                data_value__isnull=False,
                period__gte=history_start_period,
            ).order_by("-period", "-last_modified")
        )
    else:
        stored_economic_data_time_series = []
    # The series is newest-first by period, so index 0 is the latest value.
    if stored_economic_data_time_series:
        latest_time_series_value = stored_economic_data_time_series[0]
    economic_data_time_series: list[TimedEconomicDataValue] = [
        TimedEconomicDataValue(
            period=time_series_value.period,
            value=float(time_series_value.data_value),
        )
        for time_series_value in stored_economic_data_time_series
        if time_series_value.period is not None
        and time_series_value.data_value is not None
    ]
    return _StoredEconomicDataTimeSeries(
        economic_data_time_series=economic_data_time_series,
        latest_time_series_value=latest_time_series_value,
    )


def _format_economic_context_entry_from_indicator(
    indicator: EconomicIndicatorInformationModel,
    *,
    indicator_frequency: EconomicPublicationFrequencyChoices,
    indicator_default_display_mode: IndicatorDisplayModeChoices,
    matched_publication_date: datetime,
    latest_time_series_value: EconomicDataModel | None,
    raw_current_value: float | None,
    raw_previous_value: float | None,
    values_by_mode: list[_EconomicContextModeValues],
    base_unit: str,
    base_currency: str,
) -> EconomicContextEntry:
    """Format one economic-context entry from indicator metadata and mode values."""
    return EconomicContextEntry(
        name=indicator.full_name,
        location=EconomicDataLocationChoices(value=indicator.location),
        category=EconomicDataCategoryChoices(value=indicator.category),
        subcategory=EconomicDataSubcategoryChoices(value=indicator.subcategory),
        frequency=indicator_frequency,
        period=(
            latest_time_series_value.period.isoformat()
            if latest_time_series_value and latest_time_series_value.period
            else None
        ),
        period_display=(
            latest_time_series_value.get_period_display()
            if latest_time_series_value
            else None
        ),
        default_mode=indicator_default_display_mode.value,
        base_unit=base_unit,
        base_currency=base_currency,
        raw_current_value=raw_current_value,
        raw_previous_value=raw_previous_value,
        values_by_mode=values_by_mode,
        comment=(
            latest_time_series_value.comment if latest_time_series_value else None
        ),
        publication_date=matched_publication_date.isoformat(),
    )


def _build_economic_context_entry_for_schedule(
    publication_schedule: PublicationScheduleModel,
    as_of: date,
) -> EconomicContextEntry | None:
    """Build one economic-context entry when the schedule matches 'as_of'."""
    matched_publication_date: datetime | None = _get_publication_datetime_on_date(
        publication_schedule=publication_schedule, as_of=as_of
    )
    if matched_publication_date is None:
        return None
    indicator: EconomicIndicatorInformationModel = publication_schedule.indicator
    indicator_default_display_mode: IndicatorDisplayModeChoices = (
        IndicatorDisplayModeChoices(value=indicator.default_mode)
    )
    indicator_frequency: EconomicPublicationFrequencyChoices = (
        EconomicPublicationFrequencyChoices(value=indicator.frequency)
    )
    stored_time_series: _StoredEconomicDataTimeSeries = (
        _fetch_stored_economic_data_time_series_for_indicator(
            indicator=indicator, indicator_frequency=indicator_frequency
        )
    )
    economic_data_time_series: list[TimedEconomicDataValue] = (
        stored_time_series.economic_data_time_series
    )
    latest_time_series_value: EconomicDataModel | None = (
        stored_time_series.latest_time_series_value
    )
    # The value list stays newest-first, so index 0 is the latest raw level.
    raw_current_value: float | None = (
        economic_data_time_series[0].value if economic_data_time_series else None
    )
    # The series is newest-first, so index 1 is the prior raw level.
    raw_previous_value: float | None = (
        economic_data_time_series[1].value
        if len(economic_data_time_series) > 1
        else None
    )
    base_unit: str = _get_required_indicator_base_unit_for_display(indicator=indicator)
    base_currency: str = _get_indicator_base_currency_for_display(
        indicator=indicator, base_unit=base_unit
    )
    values_by_mode: list[_EconomicContextModeValues] = [
        _get_economic_context_mode_values(
            economic_data_time_series=economic_data_time_series,
            frequency=indicator_frequency,
            mode=mode,
            is_default=mode == indicator_default_display_mode,
            base_unit=base_unit,
            base_currency=base_currency,
        )
        for mode in IndicatorDisplayModeChoices
    ]
    return _format_economic_context_entry_from_indicator(
        indicator=indicator,
        indicator_frequency=indicator_frequency,
        indicator_default_display_mode=indicator_default_display_mode,
        matched_publication_date=matched_publication_date,
        latest_time_series_value=latest_time_series_value,
        raw_current_value=raw_current_value,
        raw_previous_value=raw_previous_value,
        values_by_mode=values_by_mode,
        base_unit=base_unit,
        base_currency=base_currency,
    )


def build_economic_context(as_of: date) -> list[EconomicContextEntry]:
    """Economic indicators scheduled for publication on 'as_of'.

    Matches 'current' or 'previous' publication date (post-ingest roll).
    Includes every display mode so article figures can be matched correctly.
    """
    economic_context_entries: list[EconomicContextEntry] = []
    for publication_schedule in _list_publication_schedules_on_date(as_of=as_of):
        economic_context_entry: EconomicContextEntry | None = (
            _build_economic_context_entry_for_schedule(
                publication_schedule=publication_schedule, as_of=as_of
            )
        )
        if economic_context_entry is not None:
            economic_context_entries.append(economic_context_entry)
    return economic_context_entries
