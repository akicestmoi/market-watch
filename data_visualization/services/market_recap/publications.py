"""Economic publication day-event cards (including vsGDP / Rel transforms)."""

from datetime import UTC, date, datetime, timedelta
from typing import NamedTuple

from dateutil.relativedelta import relativedelta
from django.db.models import Q

from core.services.calculations.time_series import (
    TimeSeriesPoint,
    build_ratio_percent_time_series,
)
from core.services.calendar import convert_to_display_timezone
from data_visualization.services.config import (
    NOMINAL_GDP_SERIES_LABEL,
    REAL_GDP_SERIES_LABEL,
)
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
    get_indicator_price_basis,
    get_shared_amount_magnitude,
)
from data_visualization.services.market_recap.common import (
    DayEvent,
    DayEventFormattedChange,
    format_day_event_change,
)
from data_visualization.services.time_series import (
    build_vs_gdp_time_series,
    build_year_to_date_cumulative_time_series,
    build_ytd_vs_gdp_time_series,
    build_ytd_yoy_time_series,
    convert_points_to_period_level,
    scale_amount_between_magnitudes,
)
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    IndicatorAmountMagnitudeChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataModel,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
    IndicatorMeasureTypeChoices,
    IndicatorPriceBasisChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from economic_overview.services.config.common import ANNUALIZED_ABS_LEVEL_TICKERS


def _does_publication_schedule_match_event_date(
    publication_schedule: PublicationScheduleModel, event_date: date
) -> bool:
    """True when current or previous publication falls on 'event_date' (display TZ).

    After ingest, a just-released value often moves from 'current' to
    'previous' while 'current' advances to the next slot — both must count.
    """
    for publication_date in (
        publication_schedule.current_publication_date,
        publication_schedule.previous_publication_date,
    ):
        if publication_date is None:
            continue
        if convert_to_display_timezone(value=publication_date).date() == event_date:
            return True
    return False


def _list_publication_schedules_near_event_date(
    event_date: date,
) -> list[PublicationScheduleModel]:
    """Return schedules whose current or previous slot is near 'event_date'.

    Same country allowlist as the Economic Events calendar and LLM economic
    context (US / FR / JP / EU — no DE / ES / IT).
    """
    day_start: datetime = datetime.combine(
        date=event_date - timedelta(days=1),
        time=datetime.min.time(),
    ).replace(tzinfo=UTC)
    day_end: datetime = datetime.combine(
        date=event_date + timedelta(days=1),
        time=datetime.max.time(),
    ).replace(tzinfo=UTC)
    return list(
        PublicationScheduleModel.objects.filter(
            indicator__is_hidden=False,
            indicator__location__in=ECONOMIC_EVENTS_LOCATION_CODES,
        )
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
        .order_by("indicator__location", "indicator__series_label")
    )


def _get_economic_data_time_series_for_day_event(
    indicator: EconomicIndicatorInformationModel,
    *,
    indicator_default_display_mode: IndicatorDisplayModeChoices,
    indicator_frequency: EconomicPublicationFrequencyChoices,
) -> list[TimedEconomicDataValue]:
    """
    Load enough history to format current / previous / change for a day-event
    card.
    """
    latest_economic_data: EconomicDataModel | None = (
        EconomicDataModel.objects.filter(
            indicator=indicator,
            data_value__isnull=False,
            period__isnull=False,
        )
        .order_by("-period", "-last_modified")
        .first()
    )
    if latest_economic_data is None or latest_economic_data.period is None:
        return []
    history_start_period: date = latest_economic_data.period - relativedelta(
        months=get_number_of_months_to_calculate_mode_change(
            frequency=indicator_frequency,
            mode=indicator_default_display_mode,
        )
    )
    return [
        TimedEconomicDataValue(
            period=time_series_point.period,
            value=float(time_series_point.data_value),
        )
        for time_series_point in EconomicDataModel.objects.filter(
            indicator=indicator,
            data_value__isnull=False,
            period__gte=history_start_period,
        ).order_by("-period", "-last_modified")
        if time_series_point.period is not None
        and time_series_point.data_value is not None
    ]


class _DayEventGdpSeries(NamedTuple):
    """GDP points and meta for one location used by day-event vsGDP transforms."""

    points: list[TimeSeriesPoint]
    ticker: str
    base_unit: IndicatorBaseUnitChoices


def _get_required_indicator_base_unit(
    indicator: EconomicIndicatorInformationModel,
) -> IndicatorBaseUnitChoices:
    """Return the indicator unit, or raise when it is missing."""
    if not indicator.base_unit:
        raise ValueError(
            f"Indicator base_unit is missing (ticker={indicator.ticker!r})."
        )
    return IndicatorBaseUnitChoices(value=indicator.base_unit)


def _get_gdp_series_for_day_event_vs_gdp(
    indicator: EconomicIndicatorInformationModel,
    *,
    history_start_period: date,
) -> _DayEventGdpSeries:
    """Load Nominal or Real GDP for the indicator location and price basis."""
    price_basis: IndicatorPriceBasisChoices | None = get_indicator_price_basis(
        series_label=indicator.series_label
    )
    gdp_series_label: str = (
        REAL_GDP_SERIES_LABEL
        if price_basis == IndicatorPriceBasisChoices.REAL
        else NOMINAL_GDP_SERIES_LABEL
    )
    gdp_indicator: EconomicIndicatorInformationModel | None = (
        EconomicIndicatorInformationModel.objects.filter(
            location=indicator.location,
            series_label=gdp_series_label,
            is_hidden=(gdp_series_label == NOMINAL_GDP_SERIES_LABEL),
        ).first()
    )
    if gdp_indicator is None:
        raise ValueError(
            f"GDP series {gdp_series_label!r} is missing for location "
            f"{indicator.location!r}."
        )
    gdp_unit: IndicatorBaseUnitChoices = _get_required_indicator_base_unit(
        indicator=gdp_indicator
    )
    return _DayEventGdpSeries(
        points=[
            TimeSeriesPoint(
                period=time_series_point.period,
                value=float(time_series_point.data_value),
            )
            for time_series_point in EconomicDataModel.objects.filter(
                indicator=gdp_indicator,
                data_value__isnull=False,
                period__gte=history_start_period,
            ).order_by("period", "-last_modified")
            if time_series_point.period is not None
            and time_series_point.data_value is not None
        ],
        ticker=gdp_indicator.ticker,
        base_unit=gdp_unit,
    )


def _list_timed_values_for_day_event_vs_gdp(
    economic_data_time_series: list[TimedEconomicDataValue],
    *,
    indicator: EconomicIndicatorInformationModel,
    indicator_default_display_mode: IndicatorDisplayModeChoices,
    indicator_frequency: EconomicPublicationFrequencyChoices,
) -> list[TimedEconomicDataValue]:
    """Scale outstanding levels to % of GDP for day-event vsGDP / YTDvsGDP cards."""
    if not economic_data_time_series:
        return []
    # The series is newest-first; GDP math needs the oldest period as the floor.
    history_start_period: date = economic_data_time_series[-1].period
    outstanding_points: list[TimeSeriesPoint] = [
        TimeSeriesPoint(period=timed_value.period, value=timed_value.value)
        for timed_value in economic_data_time_series
    ]
    outstanding_unit: IndicatorBaseUnitChoices = _get_required_indicator_base_unit(
        indicator=indicator
    )
    gdp_series: _DayEventGdpSeries = _get_gdp_series_for_day_event_vs_gdp(
        indicator=indicator,
        history_start_period=history_start_period,
    )
    # Annual YTD is the annual print itself; use calendar-year GDP matching.
    scaled_points: list[TimeSeriesPoint]
    if (
        indicator_default_display_mode == IndicatorDisplayModeChoices.YTD_VS_GDP
        and indicator_frequency != EconomicPublicationFrequencyChoices.ANNUAL
    ):
        scaled_points = build_ytd_vs_gdp_time_series(
            outstanding_points=outstanding_points,
            outstanding_ticker=indicator.ticker,
            outstanding_unit=outstanding_unit.value,
            outstanding_frequency=indicator_frequency,
            gdp_points=gdp_series.points,
            gdp_ticker=gdp_series.ticker,
            gdp_unit=gdp_series.base_unit.value,
        )
    else:
        scaled_points = build_vs_gdp_time_series(
            outstanding_points=outstanding_points,
            outstanding_ticker=indicator.ticker,
            outstanding_unit=outstanding_unit,
            outstanding_measure_type=IndicatorMeasureTypeChoices(
                value=indicator.measure_type,
            ),
            outstanding_frequency=indicator_frequency,
            gdp_points=gdp_series.points,
            gdp_ticker=gdp_series.ticker,
            gdp_unit=gdp_series.base_unit,
        )
    return [
        TimedEconomicDataValue(period=point.period, value=point.value)
        for point in sorted(scaled_points, key=lambda point: point.period, reverse=True)
    ]


_DAY_EVENT_REL_SHARE_MODES: frozenset[IndicatorDisplayModeChoices] = frozenset(
    {
        IndicatorDisplayModeChoices.REL_QOQ,
        IndicatorDisplayModeChoices.REL_YOY,
        IndicatorDisplayModeChoices.YTD_REL_QOQ,
        IndicatorDisplayModeChoices.YTD_REL_YOY,
    }
)
_DAY_EVENT_YTD_REL_SHARE_MODES: frozenset[IndicatorDisplayModeChoices] = frozenset(
    {
        IndicatorDisplayModeChoices.YTD_REL_QOQ,
        IndicatorDisplayModeChoices.YTD_REL_YOY,
    }
)


def _scale_day_event_amount_series_to_unit(
    points: list[TimeSeriesPoint],
    *,
    from_unit: str,
    to_unit: str,
) -> list[TimeSeriesPoint]:
    """Scale K / M / B amount series onto the parent unit when both are amounts."""
    amount_units: set[str] = {
        IndicatorBaseUnitChoices.K.value,
        IndicatorBaseUnitChoices.M.value,
        IndicatorBaseUnitChoices.B.value,
    }
    if from_unit not in amount_units or to_unit not in amount_units:
        return points
    if from_unit == to_unit:
        return points
    return [
        TimeSeriesPoint(
            period=point.period,
            value=scale_amount_between_magnitudes(
                value=point.value,
                from_magnitude=IndicatorAmountMagnitudeChoices(value=from_unit),
                to_magnitude=IndicatorAmountMagnitudeChoices(value=to_unit),
            ),
        )
        for point in points
    ]


def _get_parent_indicator_for_day_event_rel_share(
    indicator: EconomicIndicatorInformationModel,
) -> EconomicIndicatorInformationModel:
    """Return the parent indicator used for Rel / YTDRel share cards."""
    parent_series_label: str = (indicator.parent_series_label or "").strip()
    if not parent_series_label:
        raise ValueError(
            f"parent_series_label is missing for Rel mode "
            f"(ticker={indicator.ticker!r})."
        )
    parent_indicator: EconomicIndicatorInformationModel | None = (
        EconomicIndicatorInformationModel.objects.filter(
            location=indicator.location,
            series_label=parent_series_label,
            is_hidden=False,
        )
        .order_by("id")
        .first()
    )
    if parent_indicator is None:
        raise ValueError(
            f"Parent series {parent_series_label!r} is missing for location "
            f"{indicator.location!r} (child ticker={indicator.ticker!r})."
        )
    return parent_indicator


def _list_parent_points_for_day_event_rel_share(
    parent_indicator: EconomicIndicatorInformationModel,
    *,
    history_start_period: date,
) -> list[TimeSeriesPoint]:
    """Load parent levels on or after 'history_start_period' for Rel share math."""
    parent_frequency: EconomicPublicationFrequencyChoices = (
        EconomicPublicationFrequencyChoices(value=parent_indicator.frequency)
    )
    return [
        TimeSeriesPoint(period=timed_value.period, value=timed_value.value)
        for timed_value in _get_economic_data_time_series_for_day_event(
            indicator=parent_indicator,
            indicator_default_display_mode=IndicatorDisplayModeChoices.RAW,
            indicator_frequency=parent_frequency,
        )
        if timed_value.period >= history_start_period
    ]


def _list_ytd_points_for_day_event_rel_share(
    points: list[TimeSeriesPoint],
    *,
    ticker: str,
    frequency: EconomicPublicationFrequencyChoices,
) -> list[TimeSeriesPoint]:
    """Convert SAAR prints to period amounts, then build calendar YTD totals."""
    return build_year_to_date_cumulative_time_series(
        points=convert_points_to_period_level(
            points=points,
            is_annualized=ticker in ANNUALIZED_ABS_LEVEL_TICKERS,
        ),
        frequency=frequency,
    )


def _list_timed_values_for_day_event_rel_share(
    economic_data_time_series: list[TimedEconomicDataValue],
    *,
    indicator: EconomicIndicatorInformationModel,
    indicator_default_display_mode: IndicatorDisplayModeChoices,
    indicator_frequency: EconomicPublicationFrequencyChoices,
) -> list[TimedEconomicDataValue]:
    """Build child / parent share percents for Rel / YTDRel day-event cards."""
    if not economic_data_time_series:
        return []
    # The series is newest-first; parent history needs the same floor period.
    history_start_period: date = economic_data_time_series[-1].period
    parent_indicator: EconomicIndicatorInformationModel = (
        _get_parent_indicator_for_day_event_rel_share(indicator=indicator)
    )
    child_points: list[TimeSeriesPoint] = [
        TimeSeriesPoint(period=timed_value.period, value=timed_value.value)
        for timed_value in economic_data_time_series
    ]
    parent_points: list[TimeSeriesPoint] = _list_parent_points_for_day_event_rel_share(
        parent_indicator=parent_indicator,
        history_start_period=history_start_period,
    )
    if indicator_default_display_mode in _DAY_EVENT_YTD_REL_SHARE_MODES:
        child_points = _list_ytd_points_for_day_event_rel_share(
            points=child_points,
            ticker=indicator.ticker,
            frequency=indicator_frequency,
        )
        parent_points = _list_ytd_points_for_day_event_rel_share(
            points=parent_points,
            ticker=parent_indicator.ticker,
            frequency=EconomicPublicationFrequencyChoices(
                value=parent_indicator.frequency
            ),
        )
    child_unit: str = _get_required_indicator_base_unit(indicator=indicator).value
    parent_unit: str = _get_required_indicator_base_unit(
        indicator=parent_indicator
    ).value
    share_points: list[TimeSeriesPoint] = build_ratio_percent_time_series(
        numerator_points=_scale_day_event_amount_series_to_unit(
            points=child_points,
            from_unit=child_unit,
            to_unit=parent_unit,
        ),
        denominator_points=parent_points,
    )
    return [
        TimedEconomicDataValue(period=point.period, value=point.value)
        for point in sorted(share_points, key=lambda point: point.period, reverse=True)
    ]


def _list_timed_values_for_day_event_display_mode(
    economic_data_time_series: list[TimedEconomicDataValue],
    *,
    indicator: EconomicIndicatorInformationModel,
    indicator_default_display_mode: IndicatorDisplayModeChoices,
    indicator_frequency: EconomicPublicationFrequencyChoices,
) -> list[TimedEconomicDataValue]:
    """Apply YTD / vsGDP / Rel transforms so day-event cards match the default mode."""
    if indicator_default_display_mode in {
        IndicatorDisplayModeChoices.VS_GDP,
        IndicatorDisplayModeChoices.YTD_VS_GDP,
    }:
        return _list_timed_values_for_day_event_vs_gdp(
            economic_data_time_series=economic_data_time_series,
            indicator=indicator,
            indicator_default_display_mode=indicator_default_display_mode,
            indicator_frequency=indicator_frequency,
        )
    if indicator_default_display_mode in _DAY_EVENT_REL_SHARE_MODES:
        return _list_timed_values_for_day_event_rel_share(
            economic_data_time_series=economic_data_time_series,
            indicator=indicator,
            indicator_default_display_mode=indicator_default_display_mode,
            indicator_frequency=indicator_frequency,
        )
    if indicator_default_display_mode not in {
        IndicatorDisplayModeChoices.YTD_RAW,
        IndicatorDisplayModeChoices.YTD_YOY,
    }:
        return economic_data_time_series
    ytd_points: list[TimeSeriesPoint] = build_year_to_date_cumulative_time_series(
        points=[
            TimeSeriesPoint(period=timed_value.period, value=timed_value.value)
            for timed_value in economic_data_time_series
        ],
        frequency=indicator_frequency,
    )
    if indicator_default_display_mode == IndicatorDisplayModeChoices.YTD_YOY:
        ytd_points = build_ytd_yoy_time_series(ytd_points=ytd_points)
    return [
        TimedEconomicDataValue(period=point.period, value=point.value)
        for point in sorted(ytd_points, key=lambda point: point.period, reverse=True)
    ]


def _get_day_event_triplet_mode(
    indicator_default_display_mode: IndicatorDisplayModeChoices,
) -> IndicatorDisplayModeChoices:
    """Return the triplet mode after any YTD / vsGDP / Rel pre-transform."""
    # Pre-transform helpers already return display-ready levels or share percents.
    if indicator_default_display_mode in {
        IndicatorDisplayModeChoices.YTD_RAW,
        IndicatorDisplayModeChoices.YTD_YOY,
        IndicatorDisplayModeChoices.VS_GDP,
        IndicatorDisplayModeChoices.YTD_VS_GDP,
        *_DAY_EVENT_REL_SHARE_MODES,
    }:
        return IndicatorDisplayModeChoices.RAW
    return indicator_default_display_mode


class _DayEventValueTriplet(NamedTuple):
    """Current / previous / change values for one day-event card."""

    current: float | None
    previous: float | None
    change: float | None


def _format_indicator_as_day_event(
    indicator: EconomicIndicatorInformationModel,
    *,
    indicator_default_display_mode: IndicatorDisplayModeChoices,
    indicator_value_triplet: _DayEventValueTriplet,
) -> DayEvent:
    """Build one publication day-event card from a formatted value triplet."""
    shared_amount_magnitude: IndicatorAmountMagnitudeChoices | None = (
        get_shared_amount_magnitude(
            current=indicator_value_triplet.current,
            previous=indicator_value_triplet.previous,
            change=indicator_value_triplet.change,
            base_unit=indicator.base_unit,
        )
        if indicator_default_display_mode
        in {
            IndicatorDisplayModeChoices.RAW,
            IndicatorDisplayModeChoices.YTD_RAW,
        }
        else None
    )
    formatted_value_change: DayEventFormattedChange = format_day_event_change(
        change=indicator_value_triplet.change,
        base_unit=indicator.base_unit,
        base_currency=indicator.base_currency,
        mode=indicator_default_display_mode,
        amount_magnitude=shared_amount_magnitude,
    )
    return DayEvent(
        name=indicator.series_label,
        location=str(EconomicDataLocationChoices(value=indicator.location).label),
        mode=indicator_default_display_mode.value,
        value=format_indicator_value(
            value=indicator_value_triplet.current,
            base_unit=indicator.base_unit,
            base_currency=indicator.base_currency,
            mode=indicator_default_display_mode,
            include_unit_label=True,
            digits=2,
            amount_magnitude=shared_amount_magnitude,
        ),
        previous=format_indicator_value(
            value=indicator_value_triplet.previous,
            base_unit=indicator.base_unit,
            base_currency=indicator.base_currency,
            mode=indicator_default_display_mode,
            include_unit_label=True,
            digits=2,
            amount_magnitude=shared_amount_magnitude,
        ),
        change=formatted_value_change.change,
        change_class=formatted_value_change.change_class,
        is_holiday=False,
    )


def _format_publication_schedule_as_day_event(
    publication_schedule: PublicationScheduleModel,
) -> DayEvent:
    """Format one publication schedule as a market-recap day-event card."""
    indicator: EconomicIndicatorInformationModel = publication_schedule.indicator
    indicator_default_display_mode: IndicatorDisplayModeChoices = (
        IndicatorDisplayModeChoices(value=indicator.default_mode)
    )
    indicator_frequency: EconomicPublicationFrequencyChoices = (
        EconomicPublicationFrequencyChoices(value=indicator.frequency)
    )
    economic_data_time_series: list[TimedEconomicDataValue] = (
        _list_timed_values_for_day_event_display_mode(
            economic_data_time_series=_get_economic_data_time_series_for_day_event(
                indicator=indicator,
                indicator_default_display_mode=indicator_default_display_mode,
                indicator_frequency=indicator_frequency,
            ),
            indicator=indicator,
            indicator_default_display_mode=indicator_default_display_mode,
            indicator_frequency=indicator_frequency,
        )
    )
    indicator_value_triplet: IndicatorValueTriplet = change_triplet_values_for_mode(
        economic_data_time_series=economic_data_time_series,
        frequency=indicator_frequency,
        mode=_get_day_event_triplet_mode(
            indicator_default_display_mode=indicator_default_display_mode
        ),
    )
    return _format_indicator_as_day_event(
        indicator=indicator,
        indicator_default_display_mode=indicator_default_display_mode,
        indicator_value_triplet=_DayEventValueTriplet(
            current=indicator_value_triplet.current,
            previous=indicator_value_triplet.previous,
            change=indicator_value_triplet.change,
        ),
    )


def get_day_publication_events(event_date: date) -> list[DayEvent]:
    """Return economic releases scheduled for 'event_date' (display TZ).

    Only US / FR / JP / EU indicators are included (same allowlist as the
    Economic Events calendar and LLM daily-recap economic context). Derived
    indicators (for example Estimated Annual GDP Growth) mirror an input
    release on the calendar but are not themselves published prints, so they
    stay off the day-event strip.
    """
    day_events: list[DayEvent] = []
    for publication_schedule in _list_publication_schedules_near_event_date(
        event_date=event_date
    ):
        if (
            publication_schedule.indicator.measure_type
            == IndicatorMeasureTypeChoices.DERIVED.value
        ):
            continue
        if not _does_publication_schedule_match_event_date(
            publication_schedule=publication_schedule, event_date=event_date
        ):
            continue
        day_events.append(
            _format_publication_schedule_as_day_event(
                publication_schedule=publication_schedule
            )
        )
    return day_events
