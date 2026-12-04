"""Build pie, comparison, and history metrics from stored bond-holder amounts."""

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
from bond_market_overview.services.config import BOND_HOLDER_LOCATIONS
from data_visualization.services.config import (
    BOND_OWNERSHIP_HOLDER_TYPES_BY_METRIC_AND_LOCATION,
)
from market_overview.models.common import LocationChoices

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


def _list_stored_bond_holders(
    *,
    location: LocationChoices,
    instrument_type: BondHolderInstrumentTypeChoices,
) -> list[BondHolderRecord]:
    """Return every stored holder amount for one country and instrument."""
    return list_bond_holders(
        location=location,
        instrument_type=instrument_type,
    )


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
    stored_holders: list[BondHolderRecord] = _list_stored_bond_holders(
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
    for location in BOND_HOLDER_LOCATIONS:
        stored_holders = _list_stored_bond_holders(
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
    for location in BOND_HOLDER_LOCATIONS:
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
    stored_holders: list[BondHolderRecord] = _list_stored_bond_holders(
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
    for location in BOND_HOLDER_LOCATIONS:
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
