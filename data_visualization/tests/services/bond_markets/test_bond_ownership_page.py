"""Tests for Bond Market ownership chart payload assembly."""

from unittest.mock import MagicMock, patch

from django.test import TestCase

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderMetricChoices,
)
from data_visualization.services.bond_markets.bond_holder_metrics import (
    BondHolderComparison,
    BondHolderComparisonPoint,
    BondHolderHistory,
    BondHolderHistoryPoint,
    BondHolderHistorySeries,
    BondHolderPie,
    BondHolderSlice,
)
from data_visualization.services.bond_markets.bond_ownership_page import (
    BondOwnershipPageData,
    _BondOwnershipComparison,
    _BondOwnershipComparisonPoint,
    _BondOwnershipHistoryPoint,
    _BondOwnershipHistorySeries,
    _BondOwnershipInstrumentOption,
    _BondOwnershipInstrumentPies,
    _BondOwnershipMetricCharts,
    _BondOwnershipPieGroup,
    _BondOwnershipPieQuarter,
    _BondOwnershipPieSlice,
    get_bond_ownership_page_data,
)
from market_overview.models.common import LocationChoices


def _empty_instrument_pies(
    instrument_type: str,
    instrument_label: str,
) -> _BondOwnershipInstrumentPies:
    """Return one instrument with no stored quarters."""
    return _BondOwnershipInstrumentPies(
        instrument_type=instrument_type,
        instrument_label=instrument_label,
        quarters=[],
    )


def _empty_metric_charts(metric: str, label: str) -> _BondOwnershipMetricCharts:
    """Return one metric with no comparison points and no history."""
    return _BondOwnershipMetricCharts(
        metric=metric,
        label=label,
        comparison=_BondOwnershipComparison(
            reference_date=None,
            reference_quarter=None,
            points=[],
        ),
        history=[],
    )


def _france_and_japan_instruments() -> list[_BondOwnershipInstrumentPies]:
    """Return the three empty instrument series France and Japan both publish."""
    return [
        _empty_instrument_pies(instrument_type="ALL", instrument_label="All"),
        _empty_instrument_pies(instrument_type="BILL", instrument_label="Bills"),
        _empty_instrument_pies(instrument_type="BOND", instrument_label="Bonds"),
    ]


def _pies_by_quarter(
    *,
    location: LocationChoices,
    instrument_type: BondHolderInstrumentTypeChoices,
) -> list[BondHolderPie]:
    """Return the US all-securities pie, or no quarters for every other request."""
    if (
        location is LocationChoices.US
        and instrument_type is BondHolderInstrumentTypeChoices.ALL
    ):
        return [
            BondHolderPie(
                location="US",
                instrument_type="ALL",
                reference_date="2025-09-30",
                denominator="100.00",
                holders=[
                    BondHolderSlice(
                        holder_type="US_REST_OF_WORLD",
                        amount="30.00",
                        share_percent="30.0000",
                    )
                ],
            )
        ]
    return []


def _comparison(*, metric: BondHolderMetricChoices) -> BondHolderComparison:
    """Return the foreign comparison, or an empty comparison for other metrics."""
    if metric is BondHolderMetricChoices.FOREIGN:
        return BondHolderComparison(
            metric="FOREIGN",
            instrument_type="ALL",
            reference_date="2025-09-30",
            points=[
                BondHolderComparisonPoint(
                    location="JP",
                    amount="40.50",
                    denominator="100.00",
                    share_percent="40.5000",
                ),
                BondHolderComparisonPoint(
                    location="US",
                    amount="30.00",
                    denominator="100.00",
                    share_percent="30.0000",
                ),
            ],
        )
    return BondHolderComparison(
        metric=metric.value,
        instrument_type="ALL",
        reference_date=None,
        points=[],
    )


def _history(*, metric: BondHolderMetricChoices) -> BondHolderHistory:
    """Return US foreign history, or an empty history for other metrics."""
    if metric is BondHolderMetricChoices.FOREIGN:
        return BondHolderHistory(
            metric="FOREIGN",
            instrument_type="ALL",
            series=[
                BondHolderHistorySeries(
                    location="US",
                    points=[
                        BondHolderHistoryPoint(
                            reference_date="2025-09-30",
                            amount="30.00",
                            denominator="100.00",
                            share_percent="30.0000",
                        )
                    ],
                )
            ],
        )
    return BondHolderHistory(
        metric=metric.value,
        instrument_type="ALL",
        series=[],
    )


def _expected_pie_groups() -> list[_BondOwnershipPieGroup]:
    """Return the three country pie groups assembled from the stubbed pies."""
    return [
        _BondOwnershipPieGroup(
            location="US",
            location_label="United States",
            instruments=[
                _BondOwnershipInstrumentPies(
                    instrument_type="ALL",
                    instrument_label="All",
                    quarters=[
                        _BondOwnershipPieQuarter(
                            reference_date="2025-09-30",
                            reference_quarter="2025 Q3",
                            slices=[
                                _BondOwnershipPieSlice(
                                    holder_type="US_REST_OF_WORLD",
                                    label="US rest of the world",
                                    share_percent=30.0,
                                )
                            ],
                        )
                    ],
                )
            ],
        ),
        _BondOwnershipPieGroup(
            location="FR",
            location_label="France",
            instruments=_france_and_japan_instruments(),
        ),
        _BondOwnershipPieGroup(
            location="JP",
            location_label="Japan",
            instruments=_france_and_japan_instruments(),
        ),
    ]


def _expected_metric_charts() -> list[_BondOwnershipMetricCharts]:
    """Return the four metric charts assembled from the stubbed comparisons."""
    return [
        _BondOwnershipMetricCharts(
            metric="FOREIGN",
            label="Foreign",
            comparison=_BondOwnershipComparison(
                reference_date="2025-09-30",
                reference_quarter="2025 Q3",
                points=[
                    _BondOwnershipComparisonPoint(
                        location="JP",
                        location_label="Japan",
                        share_percent=40.5,
                    ),
                    _BondOwnershipComparisonPoint(
                        location="US",
                        location_label="United States",
                        share_percent=30.0,
                    ),
                ],
            ),
            history=[
                _BondOwnershipHistorySeries(
                    location="US",
                    location_label="United States",
                    points=[
                        _BondOwnershipHistoryPoint(
                            reference_date="2025-09-30",
                            reference_quarter="2025 Q3",
                            share_percent=30.0,
                        )
                    ],
                )
            ],
        ),
        _empty_metric_charts(
            metric="DOMESTIC_CENTRAL_BANK",
            label="Domestic central bank",
        ),
        _empty_metric_charts(metric="DOMESTIC_BANKS", label="Domestic banks"),
        _empty_metric_charts(
            metric="INSURANCE_AND_PENSIONS",
            label="Insurance and pension funds",
        ),
    ]


def _expected_bond_ownership_page_data() -> BondOwnershipPageData:
    """Return the ownership payload assembled from the stubbed holder queries."""
    return BondOwnershipPageData(
        default_metric="FOREIGN",
        default_pie_reference_date="2025-09-30",
        instruments=[
            _BondOwnershipInstrumentOption(
                instrument_type="ALL",
                instrument_label="All",
            ),
            _BondOwnershipInstrumentOption(
                instrument_type="BILL",
                instrument_label="Bills",
            ),
            _BondOwnershipInstrumentOption(
                instrument_type="BOND",
                instrument_label="Bonds",
            ),
        ],
        pie_groups=_expected_pie_groups(),
        metrics=_expected_metric_charts(),
        methodological_note=(
            "French domestic central bank is Banque de France only. Other "
            "Eurosystem holdings of French government debt, including the ECB and "
            "the other national central banks, are recorded as non-residents in "
            "Banque de France statistics, so they appear under Foreign rather "
            "than Domestic central bank."
        ),
    )


class TestGetBondOwnershipPageData(TestCase):
    """Test cases for get_bond_ownership_page_data."""

    @patch(
        target="data_visualization.services.bond_markets.bond_ownership_page.set_cached_bond_market_page"
    )
    @patch(
        target="data_visualization.services.bond_markets.bond_ownership_page.get_cached_bond_market_page"
    )
    @patch(
        target="data_visualization.services.bond_markets.bond_ownership_page.list_bond_holder_history"
    )
    @patch(
        target="data_visualization.services.bond_markets.bond_ownership_page.list_bond_holder_comparison"
    )
    @patch(
        target="data_visualization.services.bond_markets.bond_ownership_page.list_bond_holder_pies_by_quarter"
    )
    def test_get_bond_ownership_page_data(
        self,
        mock_list_bond_holder_pies_by_quarter: MagicMock,
        mock_list_bond_holder_comparison: MagicMock,
        mock_list_bond_holder_history: MagicMock,
        mock_get_cached_bond_market_page: MagicMock,
        mock_set_cached_bond_market_page: MagicMock,
    ) -> None:
        """
        GIVEN a US all-securities pie and a foreign share for Japan and the US
        WHEN assembling the ownership page payload
        THEN pies, the shared metric charts, and the Banque de France note are returned
        """
        mock_get_cached_bond_market_page.return_value = None
        mock_list_bond_holder_pies_by_quarter.side_effect = _pies_by_quarter
        mock_list_bond_holder_comparison.side_effect = _comparison
        mock_list_bond_holder_history.side_effect = _history

        result: BondOwnershipPageData = get_bond_ownership_page_data()

        assert mock_list_bond_holder_pies_by_quarter.call_count == 7
        assert mock_list_bond_holder_comparison.call_count == 4
        assert mock_list_bond_holder_history.call_count == 4
        assert result == _expected_bond_ownership_page_data()
        mock_set_cached_bond_market_page.assert_called_once()
