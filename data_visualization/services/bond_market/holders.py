"""Build bond-holder pies, comparison/history series, and holders-tab page data."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import TypedDict

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderMetricChoices,
    BondHolderTypeChoices,
)
from bond_market_overview.services.bond_holders import (
    BondHolderRecord,
    list_bond_holders,
)
from core.models import LocationChoices
from data_visualization.services.config import (
    BOND_OWNERSHIP_HOLDER_TYPES_BY_METRIC_AND_LOCATION,
    BOND_OWNERSHIP_INSTRUMENTS_BY_LOCATION,
    BOND_OWNERSHIP_LOCATION_LABEL_BY_LOCATION,
    BOND_OWNERSHIP_METHODOLOGICAL_NOTE,
    BOND_OWNERSHIP_METRIC_LABEL_BY_METRIC,
    BOND_OWNERSHIP_SHARED_INSTRUMENTS,
)

_AMOUNT_QUANTUM: Decimal = Decimal(value="0.01")
_SHARE_QUANTUM: Decimal = Decimal(value="0.0001")


class BondHolderSlice(TypedDict):
    """One holder category's amount and share for a pie chart."""

    holder_type: str
    amount: str
    share_percent: str


class BondHolderPie(TypedDict):
    """Holder amounts for one country, instrument, and quarter."""

    location: str
    instrument_type: str
    reference_date: str | None
    denominator: str | None
    holders: list[BondHolderSlice]


class BondHolderComparisonPoint(TypedDict):
    """One country's share of a cross-country ownership metric."""

    location: str
    amount: str
    denominator: str
    share_percent: str


class BondHolderComparison(TypedDict):
    """Latest common quarter of one ownership metric for the US, France, and Japan."""

    metric: str
    instrument_type: str
    reference_date: str | None
    points: list[BondHolderComparisonPoint]


class BondHolderHistoryPoint(TypedDict):
    """One quarter of an ownership metric for one country."""

    reference_date: str
    amount: str
    denominator: str
    share_percent: str


class BondHolderHistorySeries(TypedDict):
    """Quarterly history of one ownership metric for one country."""

    location: str
    points: list[BondHolderHistoryPoint]


class BondHolderHistory(TypedDict):
    """Quarterly history of one ownership metric for the US, France, and Japan."""

    metric: str
    instrument_type: str
    series: list[BondHolderHistorySeries]


def _format_amount(amount: Decimal) -> str:
    """Format an absolute currency amount with two decimal places."""
    return format(amount.quantize(exp=_AMOUNT_QUANTUM), "f")


def _format_share_percent(share_percent: Decimal) -> str:
    """Format an ownership share with four decimal places."""
    return format(share_percent, "f")


def _get_share_percent(*, amount: Decimal, denominator: Decimal) -> Decimal:
    """Return amount as a percent of the holder-leaf denominator."""
    if denominator == 0:
        raise ValueError("Bond holder denominator is zero.")
    share_percent: Decimal = (amount / denominator) * Decimal(value=100)
    return share_percent.quantize(exp=_SHARE_QUANTUM, rounding=ROUND_HALF_UP)


def _get_denominator(
    amounts_by_holder_type: dict[BondHolderTypeChoices, Decimal],
) -> Decimal:
    """Sum stored mutually exclusive leaves for one country, instrument, and quarter."""
    denominator: Decimal = sum(
        amounts_by_holder_type.values(),
        start=Decimal(value=0),
    )
    if denominator == 0:
        raise ValueError("Bond holder denominator is zero.")
    return denominator


def _get_metric_amount(
    *,
    amounts_by_holder_type: dict[BondHolderTypeChoices, Decimal],
    metric: BondHolderMetricChoices,
    location: LocationChoices,
) -> Decimal:
    """Sum the holder leaves that make up one cross-country ownership metric."""
    holder_types: list[BondHolderTypeChoices] | None = (
        BOND_OWNERSHIP_HOLDER_TYPES_BY_METRIC_AND_LOCATION.get((metric, location))
    )
    if holder_types is None:
        raise ValueError(
            f"No bond holder metric mapping for {metric.value} in {location.value}."
        )
    metric_amount: Decimal = Decimal(value=0)
    holder_type: BondHolderTypeChoices
    for holder_type in holder_types:
        metric_amount += amounts_by_holder_type.get(holder_type, Decimal(value=0))
    return metric_amount


def _group_amounts_by_reference_date(
    stored_holders: list[BondHolderRecord],
) -> dict[date, dict[BondHolderTypeChoices, Decimal]]:
    """Index stored amounts by quarter-end and holder category."""
    # Usage of dict: keys are quarter-end dates then holder categories from the domain list.
    amounts_by_reference_date: dict[date, dict[BondHolderTypeChoices, Decimal]] = {}
    amounts_by_holder_type: dict[BondHolderTypeChoices, Decimal]
    stored_holder: BondHolderRecord
    reference_date: date
    for stored_holder in stored_holders:
        reference_date = date.fromisoformat(stored_holder["reference_date"])
        amounts_by_holder_type = amounts_by_reference_date.setdefault(
            reference_date,
            {},
        )
        amounts_by_holder_type[
            BondHolderTypeChoices(value=stored_holder["holder_type"])
        ] = Decimal(value=stored_holder["amount"])
    return amounts_by_reference_date


def _list_holder_slices(
    *,
    amounts_by_holder_type: dict[BondHolderTypeChoices, Decimal],
    denominator: Decimal,
) -> list[BondHolderSlice]:
    """Build pie slices sorted by share, then by holder category."""
    holder_slices: list[BondHolderSlice] = []
    holder_type: BondHolderTypeChoices
    amount: Decimal
    share_percent: Decimal
    for holder_type, amount in amounts_by_holder_type.items():
        share_percent = _get_share_percent(
            amount=amount,
            denominator=denominator,
        )
        holder_slices.append(
            BondHolderSlice(
                holder_type=holder_type.value,
                amount=_format_amount(amount=amount),
                share_percent=_format_share_percent(share_percent=share_percent),
            )
        )
    holder_slices.sort(
        key=lambda holder_slice: (
            -Decimal(value=holder_slice["share_percent"]),
            holder_slice["holder_type"],
        )
    )
    return holder_slices


def _get_bond_holder_pie_for_amounts(
    *,
    location: LocationChoices,
    instrument_type: BondHolderInstrumentTypeChoices,
    reference_date: date,
    amounts_by_holder_type: dict[BondHolderTypeChoices, Decimal],
) -> BondHolderPie:
    """Build one country-instrument pie from already grouped holder amounts."""
    denominator: Decimal = _get_denominator(
        amounts_by_holder_type=amounts_by_holder_type
    )
    return BondHolderPie(
        location=location.value,
        instrument_type=instrument_type.value,
        reference_date=reference_date.isoformat(),
        denominator=_format_amount(amount=denominator),
        holders=_list_holder_slices(
            amounts_by_holder_type=amounts_by_holder_type,
            denominator=denominator,
        ),
    )


def list_bond_holder_pies_by_quarter(
    *,
    location: LocationChoices,
    instrument_type: BondHolderInstrumentTypeChoices,
) -> list[BondHolderPie]:
    """Return one holder pie per stored quarter, newest first."""
    stored_holders: list[BondHolderRecord] = list_bond_holders(
        location=location,
        instrument_type=instrument_type,
    )
    amounts_by_reference_date: dict[date, dict[BondHolderTypeChoices, Decimal]] = (
        _group_amounts_by_reference_date(stored_holders=stored_holders)
    )
    pies: list[BondHolderPie] = []
    reference_date: date
    amounts_by_holder_type: dict[BondHolderTypeChoices, Decimal]
    for reference_date, amounts_by_holder_type in sorted(
        amounts_by_reference_date.items(),
        reverse=True,
    ):
        pies.append(
            _get_bond_holder_pie_for_amounts(
                location=location,
                instrument_type=instrument_type,
                reference_date=reference_date,
                amounts_by_holder_type=amounts_by_holder_type,
            )
        )
    return pies


def _get_latest_common_bond_holder_reference_date() -> date | None:
    """Return the newest quarter stored for all-securities in every country."""
    reference_dates_by_location: list[set[date]] = []
    location: LocationChoices
    stored_holders: list[BondHolderRecord]
    for location in LocationChoices.main_coverage():
        stored_holders = list_bond_holders(
            location=location,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
        )
        reference_dates_by_location.append(
            {
                date.fromisoformat(stored_holder["reference_date"])
                for stored_holder in stored_holders
            }
        )
    if any(not reference_dates for reference_dates in reference_dates_by_location):
        return None
    common_reference_dates: set[date] | None = None
    reference_dates: set[date]
    for reference_dates in reference_dates_by_location:
        if common_reference_dates is None:
            common_reference_dates = set(reference_dates)
            continue
        common_reference_dates &= reference_dates
    if not common_reference_dates:
        return None
    return max(common_reference_dates)


def _get_metric_point(
    *,
    location: LocationChoices,
    metric: BondHolderMetricChoices,
    reference_date: date,
) -> BondHolderComparisonPoint | None:
    """Return one country's metric share for a quarter, or None when it has no leaves."""
    stored_holders: list[BondHolderRecord] = list_bond_holders(
        location=location,
        instrument_type=BondHolderInstrumentTypeChoices.ALL,
        start_date=reference_date,
        end_date=reference_date,
    )
    amounts_by_holder_type: dict[BondHolderTypeChoices, Decimal] = (
        _group_amounts_by_reference_date(stored_holders=stored_holders).get(
            reference_date,
            {},
        )
    )
    if not amounts_by_holder_type:
        return None
    denominator: Decimal = _get_denominator(
        amounts_by_holder_type=amounts_by_holder_type
    )
    metric_amount: Decimal = _get_metric_amount(
        amounts_by_holder_type=amounts_by_holder_type,
        metric=metric,
        location=location,
    )
    share_percent: Decimal = _get_share_percent(
        amount=metric_amount,
        denominator=denominator,
    )
    return BondHolderComparisonPoint(
        location=location.value,
        amount=_format_amount(amount=metric_amount),
        denominator=_format_amount(amount=denominator),
        share_percent=_format_share_percent(share_percent=share_percent),
    )


def list_bond_holder_comparison(
    *,
    metric: BondHolderMetricChoices,
) -> BondHolderComparison:
    """Return one ownership metric for the latest quarter shared by all three countries.

    The instrument is always all securities. Countries are sorted by share.
    """
    reference_date: date | None = _get_latest_common_bond_holder_reference_date()
    if reference_date is None:
        return BondHolderComparison(
            metric=metric.value,
            instrument_type=BondHolderInstrumentTypeChoices.ALL.value,
            reference_date=None,
            points=[],
        )
    points: list[BondHolderComparisonPoint] = []
    location: LocationChoices
    point: BondHolderComparisonPoint | None
    for location in LocationChoices.main_coverage():
        point = _get_metric_point(
            location=location,
            metric=metric,
            reference_date=reference_date,
        )
        if point is not None:
            points.append(point)
    points.sort(
        key=lambda comparison_point: (
            -Decimal(value=comparison_point["share_percent"]),
            comparison_point["location"],
        )
    )
    return BondHolderComparison(
        metric=metric.value,
        instrument_type=BondHolderInstrumentTypeChoices.ALL.value,
        reference_date=reference_date.isoformat(),
        points=points,
    )


def _list_history_points(
    *,
    location: LocationChoices,
    metric: BondHolderMetricChoices,
) -> list[BondHolderHistoryPoint]:
    """Return quarterly metric shares for one country, with no filled gaps."""
    stored_holders: list[BondHolderRecord] = list_bond_holders(
        location=location,
        instrument_type=BondHolderInstrumentTypeChoices.ALL,
    )
    amounts_by_reference_date: dict[date, dict[BondHolderTypeChoices, Decimal]] = (
        _group_amounts_by_reference_date(stored_holders=stored_holders)
    )
    history_points: list[BondHolderHistoryPoint] = []
    reference_date: date
    amounts_by_holder_type: dict[BondHolderTypeChoices, Decimal]
    denominator: Decimal
    metric_amount: Decimal
    share_percent: Decimal
    for reference_date, amounts_by_holder_type in sorted(
        amounts_by_reference_date.items()
    ):
        denominator = _get_denominator(amounts_by_holder_type=amounts_by_holder_type)
        metric_amount = _get_metric_amount(
            amounts_by_holder_type=amounts_by_holder_type,
            metric=metric,
            location=location,
        )
        share_percent = _get_share_percent(
            amount=metric_amount,
            denominator=denominator,
        )
        history_points.append(
            BondHolderHistoryPoint(
                reference_date=reference_date.isoformat(),
                amount=_format_amount(amount=metric_amount),
                denominator=_format_amount(amount=denominator),
                share_percent=_format_share_percent(share_percent=share_percent),
            )
        )
    return history_points


def list_bond_holder_history(
    *,
    metric: BondHolderMetricChoices,
) -> BondHolderHistory:
    """Return quarterly history of one ownership metric for each country.

    The instrument is always all securities. Quarters with no stored leaves
    are left out rather than filled forward.
    """
    series: list[BondHolderHistorySeries] = []
    location: LocationChoices
    for location in LocationChoices.main_coverage():
        series.append(
            BondHolderHistorySeries(
                location=location.value,
                points=_list_history_points(location=location, metric=metric),
            )
        )
    return BondHolderHistory(
        metric=metric.value,
        instrument_type=BondHolderInstrumentTypeChoices.ALL.value,
        series=series,
    )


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
    return [
        _get_pie_group(location=location)
        for location in LocationChoices.main_coverage()
    ]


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


def build_bond_ownership_page_data() -> BondOwnershipPageData:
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
