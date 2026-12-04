"""LLM market recap — economic context."""

from datetime import UTC, date, datetime, timedelta
from typing import NamedTuple, TypedDict

from dateutil.relativedelta import relativedelta
from django.db.models import Q

from core.services.calendar import convert_to_display_timezone
from data_visualization.services.economic_events.common import (
    ECONOMIC_EVENTS_LOCATION_CODES,
)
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
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
    IndicatorMeasureTypeChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from market_analysis.services.config import (
    INFLATION_CONTEXT_SERIES,
    InflationSeriesKey,
)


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
    """List publication schedules whose release falls near 'as_of'.

    Same country allowlist as the Economic Events calendar and Daily Market
    Recap day-event strip (US / FR / JP / EU — no DE / ES / IT). The UTC
    ±1-day window covers Paris calendar-day edge cases; exact Paris-day
    matching happens in '_get_publication_datetime_on_date'.
    """
    day_start: datetime = datetime.combine(
        date=as_of - timedelta(days=1),
        time=datetime.min.time(),
    ).replace(tzinfo=UTC)
    day_end: datetime = datetime.combine(
        date=as_of + timedelta(days=1),
        time=datetime.max.time(),
    ).replace(tzinfo=UTC)
    return list(
        PublicationScheduleModel.objects.filter(
            indicator__is_hidden=False,
            indicator__location__in=ECONOMIC_EVENTS_LOCATION_CODES,
        )
        .exclude(indicator__measure_type=IndicatorMeasureTypeChoices.DERIVED.value)
        .filter(
            Q(
                current_publication_date__gte=day_start,
                current_publication_date__lte=day_end,
            )
            | Q(
                previous_publication_date__gte=day_start,
                previous_publication_date__lte=day_end,
            )
        )
        .select_related("indicator")
        .order_by("indicator__location", "indicator__full_name")
    )


class _StoredEconomicDataTimeSeries(NamedTuple):
    """Newest-first timed values and the latest stored economic data for one indicator."""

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


class InflationContext(TypedDict):
    """Latest consumer-inflation values always fed for §3g regime-matrix reads."""

    name: str
    location: EconomicDataLocationChoices
    period: str | None
    default_mode: str
    current_value: float | None
    previous_value: float | None
    change_value: float | None


def _get_indicator_for_inflation_series(
    series_key: InflationSeriesKey,
) -> EconomicIndicatorInformationModel:
    """Return the seeded indicator for one inflation series key."""
    indicator: EconomicIndicatorInformationModel | None = (
        EconomicIndicatorInformationModel.objects.filter(
            location=series_key.location.value,
            ticker=series_key.ticker,
            is_hidden=False,
        ).first()
    )
    if indicator is None:
        raise ValueError(
            "Inflation context indicator is missing for "
            f"location={series_key.location.value!r} ticker={series_key.ticker!r}."
        )
    return indicator


def _build_inflation_context_entry_for_indicator(
    indicator: EconomicIndicatorInformationModel,
) -> InflationContext | None:
    """Build one inflation entry from the latest stored values."""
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
    if not stored_time_series.economic_data_time_series:
        return None
    latest_time_series_value: EconomicDataModel | None = (
        stored_time_series.latest_time_series_value
    )
    indicator_value_triplet: IndicatorValueTriplet = change_triplet_values_for_mode(
        economic_data_time_series=stored_time_series.economic_data_time_series,
        frequency=indicator_frequency,
        mode=indicator_default_display_mode,
    )
    return InflationContext(
        name=indicator.full_name,
        location=EconomicDataLocationChoices(value=indicator.location),
        period=(
            latest_time_series_value.period.isoformat()
            if latest_time_series_value and latest_time_series_value.period
            else None
        ),
        default_mode=indicator_default_display_mode.value,
        current_value=indicator_value_triplet.current,
        previous_value=indicator_value_triplet.previous,
        change_value=indicator_value_triplet.change,
    )


def build_inflation_context() -> list[InflationContext]:
    """Latest headline/core consumer inflation for US / EU / FR / JP (§3g)."""
    inflation_context_entries: list[InflationContext] = []
    for series_key in INFLATION_CONTEXT_SERIES:
        indicator: EconomicIndicatorInformationModel = (
            _get_indicator_for_inflation_series(series_key=series_key)
        )
        inflation_context_entry: InflationContext | None = (
            _build_inflation_context_entry_for_indicator(indicator=indicator)
        )
        if inflation_context_entry is not None:
            inflation_context_entries.append(inflation_context_entry)
    return inflation_context_entries


class _RawCurrentAndPreviousValues(NamedTuple):
    """Newest and prior raw levels from a newest-first economic time series."""

    current_value: float | None
    previous_value: float | None


def _get_raw_current_and_previous_values(
    economic_data_time_series: list[TimedEconomicDataValue],
) -> _RawCurrentAndPreviousValues:
    """Return the latest and prior raw levels from a newest-first series."""
    # The series is newest-first, so index 0 is the latest raw level.
    current_value: float | None = (
        economic_data_time_series[0].value if economic_data_time_series else None
    )
    # The series is newest-first, so index 1 is the prior raw level.
    previous_value: float | None = (
        economic_data_time_series[1].value
        if len(economic_data_time_series) > 1
        else None
    )
    return _RawCurrentAndPreviousValues(
        current_value=current_value,
        previous_value=previous_value,
    )


def _list_economic_context_values_by_mode(
    *,
    economic_data_time_series: list[TimedEconomicDataValue],
    frequency: EconomicPublicationFrequencyChoices,
    indicator_default_display_mode: IndicatorDisplayModeChoices,
    base_unit: str,
    base_currency: str,
) -> list[_EconomicContextModeValues]:
    """Build Raw / MoM / QoQ / QoQy / YoY (and other) mode values for one indicator."""
    return [
        _get_economic_context_mode_values(
            economic_data_time_series=economic_data_time_series,
            frequency=frequency,
            mode=mode,
            is_default=mode == indicator_default_display_mode,
            base_unit=base_unit,
            base_currency=base_currency,
        )
        for mode in IndicatorDisplayModeChoices
    ]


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
    raw_current_and_previous_values: _RawCurrentAndPreviousValues = (
        _get_raw_current_and_previous_values(
            economic_data_time_series=economic_data_time_series
        )
    )
    base_unit: str = indicator.base_unit
    base_currency: str = indicator.base_currency
    return _format_economic_context_entry_from_indicator(
        indicator=indicator,
        indicator_frequency=indicator_frequency,
        indicator_default_display_mode=indicator_default_display_mode,
        matched_publication_date=matched_publication_date,
        latest_time_series_value=stored_time_series.latest_time_series_value,
        raw_current_value=raw_current_and_previous_values.current_value,
        raw_previous_value=raw_current_and_previous_values.previous_value,
        values_by_mode=_list_economic_context_values_by_mode(
            economic_data_time_series=economic_data_time_series,
            frequency=indicator_frequency,
            indicator_default_display_mode=indicator_default_display_mode,
            base_unit=base_unit,
            base_currency=base_currency,
        ),
        base_unit=base_unit,
        base_currency=base_currency,
    )


def build_economic_context(as_of: date) -> list[EconomicContextEntry]:
    """Economic indicators scheduled for publication on 'as_of'.

    Matches 'current' or 'previous' publication date (post-ingest roll) on the
    Europe/Paris calendar day. Only US / FR / JP / EU indicators are included
    (same allowlist as the Economic Events calendar / Daily Market Recap
    day-event strip). Includes every display mode so article figures can be
    matched correctly.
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
