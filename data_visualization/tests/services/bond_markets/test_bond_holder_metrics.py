"""Tests for bond-holder pie shares, metric aliases, and historical series."""

from datetime import date
from decimal import Decimal
from typing import NamedTuple

from django.test import TestCase

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderMetricChoices,
    BondHolderModel,
    BondHolderTypeChoices,
)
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
from market_overview.models.common import LocationChoices


class _StoredLeaf(NamedTuple):
    """One all-securities holder amount inserted by a chart test."""

    location: LocationChoices
    reference_date: date
    holder_type: BondHolderTypeChoices
    amount: str


def _store_bond_holder(
    *,
    location: LocationChoices,
    reference_date: date,
    holder_type: BondHolderTypeChoices,
    amount: str,
) -> None:
    """Insert one all-securities holder amount for a chart test."""
    BondHolderModel.objects.create(
        location=location,
        reference_date=reference_date,
        holder_type=holder_type,
        instrument_type=BondHolderInstrumentTypeChoices.ALL,
        amount=Decimal(value=amount),
    )


def _store_bond_holder_leaves(*, leaves: list[_StoredLeaf]) -> None:
    """Insert the all-securities leaves a metric test compares."""
    stored_leaf: _StoredLeaf
    for stored_leaf in leaves:
        _store_bond_holder(
            location=stored_leaf.location,
            reference_date=stored_leaf.reference_date,
            holder_type=stored_leaf.holder_type,
            amount=stored_leaf.amount,
        )


def _list_domestic_bank_comparison_leaves(*, reference_date: date) -> list[_StoredLeaf]:
    """Return leaves that separate domestic banks from foreign banking offices."""
    return [
        _StoredLeaf(
            location=LocationChoices.US,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.US_CHARTERED_BANKS,
            amount="20.00",
        ),
        _StoredLeaf(
            location=LocationChoices.US,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.US_CREDIT_UNIONS,
            amount="5.00",
        ),
        _StoredLeaf(
            location=LocationChoices.US,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.US_BANKS_IN_AFFILIATED_AREAS,
            amount="5.00",
        ),
        _StoredLeaf(
            location=LocationChoices.US,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.US_FOREIGN_BANKING_OFFICES,
            amount="10.00",
        ),
        _StoredLeaf(
            location=LocationChoices.US,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.US_REST_OF_WORLD,
            amount="60.00",
        ),
        _StoredLeaf(
            location=LocationChoices.FR,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.FR_DOMESTIC_BANKS,
            amount="40.00",
        ),
        _StoredLeaf(
            location=LocationChoices.FR,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.FR_NON_RESIDENTS,
            amount="60.00",
        ),
        _StoredLeaf(
            location=LocationChoices.JP,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.JP_BANKS,
            amount="10.00",
        ),
        _StoredLeaf(
            location=LocationChoices.JP,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.JP_OVERSEAS,
            amount="90.00",
        ),
    ]


def _list_foreign_history_leaves() -> list[_StoredLeaf]:
    """Return foreign and central-bank leaves with a missing US quarter."""
    return [
        _StoredLeaf(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=3, day=31),
            holder_type=BondHolderTypeChoices.US_REST_OF_WORLD,
            amount="25.00",
        ),
        _StoredLeaf(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=3, day=31),
            holder_type=BondHolderTypeChoices.US_FEDERAL_RESERVE,
            amount="75.00",
        ),
        _StoredLeaf(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=9, day=30),
            holder_type=BondHolderTypeChoices.US_REST_OF_WORLD,
            amount="50.00",
        ),
        _StoredLeaf(
            location=LocationChoices.US,
            reference_date=date(year=2026, month=9, day=30),
            holder_type=BondHolderTypeChoices.US_FEDERAL_RESERVE,
            amount="50.00",
        ),
        _StoredLeaf(
            location=LocationChoices.FR,
            reference_date=date(year=2026, month=3, day=31),
            holder_type=BondHolderTypeChoices.FR_NON_RESIDENTS,
            amount="10.00",
        ),
        _StoredLeaf(
            location=LocationChoices.FR,
            reference_date=date(year=2026, month=3, day=31),
            holder_type=BondHolderTypeChoices.FR_BANQUE_DE_FRANCE,
            amount="90.00",
        ),
    ]


def _get_expected_foreign_history() -> BondHolderHistory:
    """Return foreign-ownership history with the missing quarter left out."""
    return BondHolderHistory(
        metric="FOREIGN",
        instrument_type="ALL",
        series=[
            BondHolderHistorySeries(
                location="US",
                points=[
                    BondHolderHistoryPoint(
                        reference_date="2026-03-31",
                        amount="25.00",
                        denominator="100.00",
                        share_percent="25.0000",
                    ),
                    BondHolderHistoryPoint(
                        reference_date="2026-09-30",
                        amount="50.00",
                        denominator="100.00",
                        share_percent="50.0000",
                    ),
                ],
            ),
            BondHolderHistorySeries(
                location="FR",
                points=[
                    BondHolderHistoryPoint(
                        reference_date="2026-03-31",
                        amount="10.00",
                        denominator="100.00",
                        share_percent="10.0000",
                    )
                ],
            ),
            BondHolderHistorySeries(location="JP", points=[]),
        ],
    )


def _get_expected_domestic_bank_comparison() -> BondHolderComparison:
    """Return the domestic-bank comparison for the stored one-quarter leaves."""
    return BondHolderComparison(
        metric="DOMESTIC_BANKS",
        instrument_type="ALL",
        reference_date="2026-06-30",
        points=[
            BondHolderComparisonPoint(
                location="FR",
                amount="40.00",
                denominator="100.00",
                share_percent="40.0000",
            ),
            BondHolderComparisonPoint(
                location="US",
                amount="30.00",
                denominator="100.00",
                share_percent="30.0000",
            ),
            BondHolderComparisonPoint(
                location="JP",
                amount="10.00",
                denominator="100.00",
                share_percent="10.0000",
            ),
        ],
    )


class TestBondHolderMetrics(TestCase):
    """Tests for pie shares, metric aliases, and historical series."""

    def test_list_bond_holder_pies_by_quarter_uses_stored_leaves_as_denominator(
        self,
    ) -> None:
        """
        GIVEN two US holder amounts for one quarter
        WHEN all-securities pies are listed by quarter
        THEN each share uses the sum of those leaves and the amounts stay absolute
        """
        reference_date: date = date(year=2026, month=6, day=30)
        _store_bond_holder(
            location=LocationChoices.US,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.US_REST_OF_WORLD,
            amount="60.00",
        )
        _store_bond_holder(
            location=LocationChoices.US,
            reference_date=reference_date,
            holder_type=BondHolderTypeChoices.US_FEDERAL_RESERVE,
            amount="40.00",
        )

        pies: list[BondHolderPie] = list_bond_holder_pies_by_quarter(
            location=LocationChoices.US,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
        )

        assert pies == [
            BondHolderPie(
                location="US",
                instrument_type="ALL",
                reference_date="2026-06-30",
                denominator="100.00",
                holders=[
                    BondHolderSlice(
                        holder_type="US_REST_OF_WORLD",
                        amount="60.00",
                        share_percent="60.0000",
                    ),
                    BondHolderSlice(
                        holder_type="US_FEDERAL_RESERVE",
                        amount="40.00",
                        share_percent="40.0000",
                    ),
                ],
            )
        ]

    def test_list_bond_holder_comparison_uses_metric_aliases(self) -> None:
        """
        GIVEN US, French, and Japanese leaves for one common quarter
        WHEN domestic-bank ownership is compared
        THEN US banks exclude foreign banking offices and shares use each country's leaves
        """
        reference_date: date = date(year=2026, month=6, day=30)
        _store_bond_holder_leaves(
            leaves=_list_domestic_bank_comparison_leaves(reference_date=reference_date)
        )

        comparison: BondHolderComparison = list_bond_holder_comparison(
            metric=BondHolderMetricChoices.DOMESTIC_BANKS
        )

        assert comparison == _get_expected_domestic_bank_comparison()

    def test_list_bond_holder_history_does_not_fill_missing_quarters(self) -> None:
        """
        GIVEN US foreign ownership in Q1 and Q3, and France only in Q1
        WHEN foreign-ownership history is listed
        THEN the missing US quarter is absent and Japan has no points
        """
        _store_bond_holder_leaves(leaves=_list_foreign_history_leaves())

        history: BondHolderHistory = list_bond_holder_history(
            metric=BondHolderMetricChoices.FOREIGN
        )

        assert history == _get_expected_foreign_history()
