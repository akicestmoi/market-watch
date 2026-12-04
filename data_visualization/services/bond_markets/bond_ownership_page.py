"""Build Bond Market ownership page payloads for the US, France, and Japan."""

from datetime import date
from typing import TypedDict

from pydantic import TypeAdapter

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderMetricChoices,
    BondHolderTypeChoices,
)
from bond_market_overview.services.config import BOND_HOLDER_LOCATIONS
from data_visualization.services.bond_markets.bond_holder_metrics import (
    BondHolderComparison,
    BondHolderComparisonPoint,
    BondHolderHistory,
    BondHolderHistoryPoint,
    BondHolderHistorySeries,
    BondHolderPie,
    BondHolderSlice,
    list_bond_holder_comparison,
    list_bond_holder_history,
    list_bond_holder_pies_by_quarter,
)
from data_visualization.services.cache import (
    BondMarketPageCacheType,
    get_cached_bond_market_page,
    set_cached_bond_market_page,
)
from data_visualization.services.config import (
    BOND_OWNERSHIP_INSTRUMENTS_BY_LOCATION,
    BOND_OWNERSHIP_LOCATION_LABEL_BY_LOCATION,
    BOND_OWNERSHIP_METHODOLOGICAL_NOTE,
    BOND_OWNERSHIP_METRIC_LABEL_BY_METRIC,
    BOND_OWNERSHIP_SHARED_INSTRUMENTS,
)
from market_overview.models.common import LocationChoices

_OWNERSHIP_PAGE_FINGERPRINT: str = "ownership"


class _BondOwnershipInstrumentOption(TypedDict):
    """One choice on the shared pie Instrument dropdown."""

    instrument_type: str
    instrument_label: str


class _BondOwnershipPieSlice(TypedDict):
    """One holder category on a country pie chart."""

    holder_type: str
    label: str
    share_percent: float


class _BondOwnershipPieQuarter(TypedDict):
    """Holder mix for one country, instrument, and quarter."""

    reference_date: str
    reference_quarter: str
    slices: list[_BondOwnershipPieSlice]


class _BondOwnershipInstrumentPies(TypedDict):
    """All stored quarters for one country and instrument."""

    instrument_type: str
    instrument_label: str
    quarters: list[_BondOwnershipPieQuarter]


class _BondOwnershipPieGroup(TypedDict):
    """Instrument pies for one country."""

    location: str
    location_label: str
    instruments: list[_BondOwnershipInstrumentPies]


class _BondOwnershipComparisonPoint(TypedDict):
    """One country's share on the cross-country bar."""

    location: str
    location_label: str
    share_percent: float


class _BondOwnershipComparison(TypedDict):
    """Cross-country bar for one ownership metric."""

    reference_date: str | None
    reference_quarter: str | None
    points: list[_BondOwnershipComparisonPoint]


class _BondOwnershipHistoryPoint(TypedDict):
    """One quarter on a country's ownership line."""

    reference_date: str
    reference_quarter: str
    share_percent: float


class _BondOwnershipHistorySeries(TypedDict):
    """Quarterly history of one ownership metric for one country."""

    location: str
    location_label: str
    points: list[_BondOwnershipHistoryPoint]


class _BondOwnershipMetricCharts(TypedDict):
    """Bar and history that share one ownership metric."""

    metric: str
    label: str
    comparison: _BondOwnershipComparison
    history: list[_BondOwnershipHistorySeries]


class BondOwnershipPageData(TypedDict):
    """Front-end payload for Bond Market ownership charts."""

    default_metric: str
    default_pie_reference_date: str | None
    instruments: list[_BondOwnershipInstrumentOption]
    pie_groups: list[_BondOwnershipPieGroup]
    metrics: list[_BondOwnershipMetricCharts]
    methodological_note: str


_OWNERSHIP_PAGE_ADAPTER: TypeAdapter[BondOwnershipPageData] = TypeAdapter[
    BondOwnershipPageData
](type=BondOwnershipPageData)


def _parse_share_percent(share_percent: str) -> float:
    """Return an ownership share string as a number."""
    return float(share_percent)


def _format_quarter_label(reference_date: str | None) -> str | None:
    """Return a 'YYYY Qn' label for a quarter-end date."""
    if reference_date is None:
        return None
    quarter_end: date = date.fromisoformat(reference_date)
    quarter_number: int = (quarter_end.month - 1) // 3 + 1
    return f"{quarter_end.year} Q{quarter_number}"


def _get_location_label(location_code: str) -> str:
    """Return the country name shown on ownership charts."""
    location: LocationChoices = LocationChoices(value=location_code)
    location_label: str | None = BOND_OWNERSHIP_LOCATION_LABEL_BY_LOCATION.get(location)
    if location_label is None:
        raise ValueError(f"No ownership label for location {location_code}.")
    return location_label


def _get_metric_label(metric: BondHolderMetricChoices) -> str:
    """Return the dropdown label for one ownership metric."""
    metric_label: str | None = BOND_OWNERSHIP_METRIC_LABEL_BY_METRIC.get(metric)
    if metric_label is None:
        raise ValueError(f"No ownership label for metric {metric.value}.")
    return metric_label


def _list_instruments_for_location(
    location: LocationChoices,
) -> list[BondHolderInstrumentTypeChoices]:
    """Return the instruments a country can show on its pie chart."""
    instruments: list[BondHolderInstrumentTypeChoices] | None = (
        BOND_OWNERSHIP_INSTRUMENTS_BY_LOCATION.get(location)
    )
    if instruments is None:
        raise ValueError(f"No ownership instruments for location {location.value}.")
    return instruments


def _list_shared_instrument_options() -> list[_BondOwnershipInstrumentOption]:
    """Return the shared Instrument dropdown choices for all three pies."""
    return [
        _BondOwnershipInstrumentOption(
            instrument_type=instrument_type.value,
            instrument_label=str(instrument_type.label),
        )
        for instrument_type in BOND_OWNERSHIP_SHARED_INSTRUMENTS
    ]


def _get_holder_label(holder_type: str) -> str:
    """Return the everyday name for one stored holder category."""
    return str(BondHolderTypeChoices(value=holder_type).label)


def _get_pie_slice(holder: BondHolderSlice) -> _BondOwnershipPieSlice:
    """Map one stored holder amount onto a pie slice."""
    return _BondOwnershipPieSlice(
        holder_type=holder["holder_type"],
        label=_get_holder_label(holder_type=holder["holder_type"]),
        share_percent=_parse_share_percent(share_percent=holder["share_percent"]),
    )


def _get_pie_quarter(pie: BondHolderPie) -> _BondOwnershipPieQuarter:
    """Map one stored quarter pie onto the ownership payload shape."""
    reference_date: str | None = pie["reference_date"]
    if reference_date is None:
        raise ValueError("Bond holder pie is missing a reference date.")
    reference_quarter: str | None = _format_quarter_label(reference_date=reference_date)
    if reference_quarter is None:
        raise ValueError(f"Bond holder pie has no quarter label for {reference_date}.")
    return _BondOwnershipPieQuarter(
        reference_date=reference_date,
        reference_quarter=reference_quarter,
        slices=[_get_pie_slice(holder=holder) for holder in pie["holders"]],
    )


def _get_instrument_pies(
    *,
    location: LocationChoices,
    instrument_type: BondHolderInstrumentTypeChoices,
) -> _BondOwnershipInstrumentPies:
    """Load every stored quarter for one country and instrument."""
    return _BondOwnershipInstrumentPies(
        instrument_type=instrument_type.value,
        instrument_label=str(instrument_type.label),
        quarters=[
            _get_pie_quarter(pie=pie)
            for pie in list_bond_holder_pies_by_quarter(
                location=location,
                instrument_type=instrument_type,
            )
        ],
    )


def _get_pie_group(location: LocationChoices) -> _BondOwnershipPieGroup:
    """Load every instrument's quarterly pies for one country."""
    instruments: list[BondHolderInstrumentTypeChoices] = _list_instruments_for_location(
        location=location
    )
    return _BondOwnershipPieGroup(
        location=location.value,
        location_label=_get_location_label(location_code=location.value),
        instruments=[
            _get_instrument_pies(location=location, instrument_type=instrument_type)
            for instrument_type in instruments
        ],
    )


def _list_pie_groups() -> list[_BondOwnershipPieGroup]:
    """Load holder pies for the United States, France, and Japan."""
    return [_get_pie_group(location=location) for location in BOND_HOLDER_LOCATIONS]


def _get_default_pie_reference_date(
    pie_groups: list[_BondOwnershipPieGroup],
) -> str | None:
    """Return the newest quarter that appears on any pie."""
    reference_dates: list[str] = [
        quarter["reference_date"]
        for pie_group in pie_groups
        for instrument_pies in pie_group["instruments"]
        for quarter in instrument_pies["quarters"]
    ]
    if not reference_dates:
        return None
    return max(reference_dates)


def _get_comparison_point(
    point: BondHolderComparisonPoint,
) -> _BondOwnershipComparisonPoint:
    """Map one country's metric share onto a bar point."""
    return _BondOwnershipComparisonPoint(
        location=point["location"],
        location_label=_get_location_label(location_code=point["location"]),
        share_percent=_parse_share_percent(share_percent=point["share_percent"]),
    )


def _get_comparison(metric: BondHolderMetricChoices) -> _BondOwnershipComparison:
    """Load the latest cross-country bar for one ownership metric."""
    comparison: BondHolderComparison = list_bond_holder_comparison(metric=metric)
    return _BondOwnershipComparison(
        reference_date=comparison["reference_date"],
        reference_quarter=_format_quarter_label(
            reference_date=comparison["reference_date"]
        ),
        points=[_get_comparison_point(point=point) for point in comparison["points"]],
    )


def _get_history_point(point: BondHolderHistoryPoint) -> _BondOwnershipHistoryPoint:
    """Map one quarterly share onto a history point."""
    reference_quarter: str | None = _format_quarter_label(
        reference_date=point["reference_date"]
    )
    if reference_quarter is None:
        raise ValueError(
            f"Bond holder history point has no quarter for {point['reference_date']}."
        )
    return _BondOwnershipHistoryPoint(
        reference_date=point["reference_date"],
        reference_quarter=reference_quarter,
        share_percent=_parse_share_percent(share_percent=point["share_percent"]),
    )


def _get_history_series(
    series: BondHolderHistorySeries,
) -> _BondOwnershipHistorySeries:
    """Map one country's quarterly metric history."""
    return _BondOwnershipHistorySeries(
        location=series["location"],
        location_label=_get_location_label(location_code=series["location"]),
        points=[_get_history_point(point=point) for point in series["points"]],
    )


def _list_history_series(
    metric: BondHolderMetricChoices,
) -> list[_BondOwnershipHistorySeries]:
    """Load quarterly history of one ownership metric for each country."""
    history: BondHolderHistory = list_bond_holder_history(metric=metric)
    return [_get_history_series(series=series) for series in history["series"]]


def _get_metric_charts(metric: BondHolderMetricChoices) -> _BondOwnershipMetricCharts:
    """Load the bar and the history line that share one ownership metric."""
    return _BondOwnershipMetricCharts(
        metric=metric.value,
        label=_get_metric_label(metric=metric),
        comparison=_get_comparison(metric=metric),
        history=_list_history_series(metric=metric),
    )


def _build_bond_ownership_page_data() -> BondOwnershipPageData:
    """Assemble holder pies plus the bar and history for every ownership metric."""
    pie_groups: list[_BondOwnershipPieGroup] = _list_pie_groups()
    return BondOwnershipPageData(
        default_metric=BondHolderMetricChoices.FOREIGN.value,
        default_pie_reference_date=_get_default_pie_reference_date(
            pie_groups=pie_groups
        ),
        instruments=_list_shared_instrument_options(),
        pie_groups=pie_groups,
        metrics=[
            _get_metric_charts(metric=metric)
            for metric in BOND_OWNERSHIP_METRIC_LABEL_BY_METRIC
        ],
        methodological_note=BOND_OWNERSHIP_METHODOLOGICAL_NOTE,
    )


def get_bond_ownership_page_data() -> BondOwnershipPageData:
    """Return holder pies plus shared-metric charts, Redis-cached when possible."""
    cached_page: BondOwnershipPageData | None = get_cached_bond_market_page(
        cache_type=BondMarketPageCacheType.OWNERSHIP,
        fingerprint=_OWNERSHIP_PAGE_FINGERPRINT,
        adapter=_OWNERSHIP_PAGE_ADAPTER,
    )
    if cached_page is not None:
        return cached_page
    page_data: BondOwnershipPageData = _build_bond_ownership_page_data()
    set_cached_bond_market_page(
        cache_type=BondMarketPageCacheType.OWNERSHIP,
        fingerprint=_OWNERSHIP_PAGE_FINGERPRINT,
        payload=page_data,
    )
    return page_data
