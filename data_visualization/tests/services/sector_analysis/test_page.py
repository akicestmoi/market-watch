"""Tests for sector-analysis page payload assembly."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from core.models import LocationChoices
from data_visualization.services.cache import VisualizationPageCacheName
from data_visualization.services.sector_analysis.page import (
    SectorAnalysisPageData,
    _list_sector_daily_move_slices_from_subsector_moves,
    _list_strategy_daily_move_slices,
    _SectorDailyMoveSlice,
    _SectorHistoryPoint,
    _StrategyDailyMoveSlice,
    _StrategyHistoryPoint,
    _SubsectorDailyMoveSlice,
    get_sector_analysis_page_payload,
)
from market_overview.models.common import EquityIndexChoices
from market_overview.models.sector_analysis import IndexSubsectorDailyMoveModel
from market_overview.services.config import (
    EquitySectorChoices,
    EquitySubsectorChoices,
    InvestmentStrategyChoices,
)
from market_overview.services.sector_analysis import (
    SubsectorDailyMove,
    SubsectorTopMover,
)


def _get_oil_top_mover() -> SubsectorTopMover:
    """Return the stored top mover for the oil subsector fixture."""
    return SubsectorTopMover(
        company="Oil Co",
        ticker="OIL",
        weight=10.0,
        daily_return=-3.0,
        contribution=-0.3,
    )


def _get_software_top_mover() -> SubsectorTopMover:
    """Return the stored top mover for the software subsector fixture."""
    return SubsectorTopMover(
        company="Soft Co",
        ticker="SOFT",
        weight=40.0,
        daily_return=1.5,
        contribution=0.6,
    )


def _get_technology_and_energy_subsector_moves() -> list[SubsectorDailyMove]:
    """Return two subsector moves used to roll a sector slice up."""
    return [
        SubsectorDailyMove(
            date="2026-11-18",
            equity_index=EquityIndexChoices.SPX,
            sector=EquitySectorChoices.TECHNOLOGY,
            subsector=EquitySubsectorChoices.SOFTWARE,
            weight=40.0,
            daily_return=-0.25,
            contribution=-0.1,
            top_movers=[],
        ),
        SubsectorDailyMove(
            date="2026-11-18",
            equity_index=EquityIndexChoices.SPX,
            sector=EquitySectorChoices.TECHNOLOGY,
            subsector=EquitySubsectorChoices.SEMICONDUCTORS,
            weight=10.0,
            daily_return=2.0,
            contribution=0.2,
            top_movers=[],
        ),
    ]


def _create_technology_and_energy_moves() -> None:
    """Store oil and software subsector moves for the US page fixture."""
    IndexSubsectorDailyMoveModel.objects.bulk_create(
        objs=[
            IndexSubsectorDailyMoveModel(
                date=date(year=2026, month=11, day=19),
                equity_index=EquityIndexChoices.SPX.value,
                sector=EquitySectorChoices.TECHNOLOGY,
                subsector=EquitySubsectorChoices.SOFTWARE,
                weight=40.0,
                daily_return=1.5,
                contribution=0.6,
                top_movers=[_get_software_top_mover()],
            ),
            IndexSubsectorDailyMoveModel(
                date=date(year=2026, month=11, day=19),
                equity_index=EquityIndexChoices.SPX.value,
                sector=EquitySectorChoices.ENERGY,
                subsector=EquitySubsectorChoices.INTEGRATED_OIL_AND_GAS,
                weight=10.0,
                daily_return=-3.0,
                contribution=-0.3,
                top_movers=[_get_oil_top_mover()],
            ),
        ],
    )


def _get_banks_top_mover() -> SubsectorTopMover:
    """Return the stored top mover for the banks subsector fixture."""
    return SubsectorTopMover(
        company="Bank Co",
        ticker="BANK",
        weight=20.0,
        daily_return=1.0,
        contribution=0.2,
    )


def _get_machinery_top_mover() -> SubsectorTopMover:
    """Return the stored top mover for the machinery subsector fixture."""
    return SubsectorTopMover(
        company="Machine Co",
        ticker="MACH",
        weight=12.0,
        daily_return=-1.0,
        contribution=-0.12,
    )


def _get_expected_page_with_biggest_contributor() -> SectorAnalysisPageData:
    """Return the page payload that selects technology as the biggest sector."""
    return SectorAnalysisPageData(
        location=LocationChoices.US,
        equity_index=EquityIndexChoices.SPX,
        as_of="2026-11-19",
        selected_sector=EquitySectorChoices.TECHNOLOGY,
        selected_subsector=EquitySubsectorChoices.SOFTWARE,
        selected_strategy=InvestmentStrategyChoices.SENSITIVE,
        sector_history=[
            _SectorHistoryPoint(
                date="2026-11-19",
                returns_by_sector={"Energy": -3.0, "Technology": 1.5},
            )
        ],
        strategy_history=[
            _StrategyHistoryPoint(
                date="2026-11-19",
                returns_by_strategy={
                    InvestmentStrategyChoices.SENSITIVE.value: 0.6,
                },
            )
        ],
        sector_day=[
            _SectorDailyMoveSlice(
                name=EquitySectorChoices.ENERGY,
                weight=10.0,
                daily_return=-3.0,
                contribution=-0.3,
            ),
            _SectorDailyMoveSlice(
                name=EquitySectorChoices.TECHNOLOGY,
                weight=40.0,
                daily_return=1.5,
                contribution=0.6,
            ),
        ],
        strategy_day=[
            _StrategyDailyMoveSlice(
                name=InvestmentStrategyChoices.SENSITIVE,
                weight=50.0,
                daily_return=0.6,
                contribution=0.3,
            )
        ],
        subsector_day=[
            _SubsectorDailyMoveSlice(
                name=EquitySubsectorChoices.INTEGRATED_OIL_AND_GAS,
                sector=EquitySectorChoices.ENERGY,
                weight=10.0,
                daily_return=-3.0,
                contribution=-0.3,
                top_movers=[_get_oil_top_mover()],
            ),
            _SubsectorDailyMoveSlice(
                name=EquitySubsectorChoices.SOFTWARE,
                sector=EquitySectorChoices.TECHNOLOGY,
                weight=40.0,
                daily_return=1.5,
                contribution=0.6,
                top_movers=[_get_software_top_mover()],
            ),
        ],
        earnings_card=[],
    )


def _create_industrials_and_financials_moves() -> None:
    """Store France-style moves where sector abs beats a larger subsector abs."""
    IndexSubsectorDailyMoveModel.objects.bulk_create(
        objs=[
            IndexSubsectorDailyMoveModel(
                date=date(year=2026, month=12, day=7),
                equity_index=EquityIndexChoices.CAC40.value,
                sector=EquitySectorChoices.INDUSTRIALS,
                subsector=EquitySubsectorChoices.MACHINERY,
                weight=12.0,
                daily_return=-1.0,
                contribution=-0.12,
                top_movers=[_get_machinery_top_mover()],
            ),
            IndexSubsectorDailyMoveModel(
                date=date(year=2026, month=12, day=7),
                equity_index=EquityIndexChoices.CAC40.value,
                sector=EquitySectorChoices.INDUSTRIALS,
                subsector=EquitySubsectorChoices.CONSTRUCTION,
                weight=10.0,
                daily_return=-1.0,
                contribution=-0.1,
                top_movers=[],
            ),
            IndexSubsectorDailyMoveModel(
                date=date(year=2026, month=12, day=7),
                equity_index=EquityIndexChoices.CAC40.value,
                sector=EquitySectorChoices.FINANCIALS,
                subsector=EquitySubsectorChoices.BANKING,
                weight=20.0,
                daily_return=1.0,
                contribution=0.2,
                top_movers=[_get_banks_top_mover()],
            ),
        ],
    )


def _get_expected_page_preferring_sector_abs_contribution() -> SectorAnalysisPageData:
    """Return the page that picks Industrials over a larger Financials subsector."""
    return SectorAnalysisPageData(
        location=LocationChoices.FR,
        equity_index=EquityIndexChoices.CAC40,
        as_of="2026-12-07",
        selected_sector=EquitySectorChoices.INDUSTRIALS,
        selected_subsector=EquitySubsectorChoices.MACHINERY,
        selected_strategy=InvestmentStrategyChoices.SENSITIVE,
        sector_history=[
            _SectorHistoryPoint(
                date="2026-12-07",
                returns_by_sector={
                    "Financials": 1.0,
                    "Industrials": -1.0,
                },
            )
        ],
        strategy_history=[
            _StrategyHistoryPoint(
                date="2026-12-07",
                returns_by_strategy={
                    InvestmentStrategyChoices.CYCLICAL.value: 1.0,
                    InvestmentStrategyChoices.SENSITIVE.value: -1.0,
                },
            )
        ],
        sector_day=[
            _SectorDailyMoveSlice(
                name=EquitySectorChoices.FINANCIALS,
                weight=20.0,
                daily_return=1.0,
                contribution=0.2,
            ),
            _SectorDailyMoveSlice(
                name=EquitySectorChoices.INDUSTRIALS,
                weight=22.0,
                daily_return=-1.0,
                contribution=-0.22,
            ),
        ],
        strategy_day=[
            _StrategyDailyMoveSlice(
                name=InvestmentStrategyChoices.CYCLICAL,
                weight=20.0,
                daily_return=1.0,
                contribution=0.2,
            ),
            _StrategyDailyMoveSlice(
                name=InvestmentStrategyChoices.SENSITIVE,
                weight=22.0,
                daily_return=-1.0,
                contribution=-0.22,
            ),
        ],
        subsector_day=[
            _SubsectorDailyMoveSlice(
                name=EquitySubsectorChoices.BANKING,
                sector=EquitySectorChoices.FINANCIALS,
                weight=20.0,
                daily_return=1.0,
                contribution=0.2,
                top_movers=[_get_banks_top_mover()],
            ),
            _SubsectorDailyMoveSlice(
                name=EquitySubsectorChoices.CONSTRUCTION,
                sector=EquitySectorChoices.INDUSTRIALS,
                weight=10.0,
                daily_return=-1.0,
                contribution=-0.1,
                top_movers=[],
            ),
            _SubsectorDailyMoveSlice(
                name=EquitySubsectorChoices.MACHINERY,
                sector=EquitySectorChoices.INDUSTRIALS,
                weight=12.0,
                daily_return=-1.0,
                contribution=-0.12,
                top_movers=[_get_machinery_top_mover()],
            ),
        ],
        earnings_card=[],
    )


class TestSectorDailyMoveSlices(TestCase):
    """Test cases for deriving sector slices from subsector moves."""

    def test_list_sector_daily_move_slices_from_subsector_moves(self) -> None:
        """
        GIVEN two subsector moves in the same sector
        WHEN sector slices are derived
        THEN the sector weight, return, and contribution are set
        """
        result: list[_SectorDailyMoveSlice] = _list_sector_daily_move_slices_from_subsector_moves(
            subsector_moves=_get_technology_and_energy_subsector_moves(),
        )

        assert result == [
            _SectorDailyMoveSlice(
                name=EquitySectorChoices.TECHNOLOGY,
                weight=50.0,
                daily_return=0.2,
                contribution=0.1,
            )
        ]


class TestStrategyDailyMoveSlices(TestCase):
    """Test cases for deriving investment-strategy slices from subsector moves."""

    def test_list_strategy_daily_move_slices_maps_unmapped_to_other(self) -> None:
        """
        GIVEN Information and Communications with its unmapped subsector
        WHEN strategy slices are derived
        THEN Other comes from the sector fallback
        """
        result: list[_StrategyDailyMoveSlice] = _list_strategy_daily_move_slices(
            subsector_moves=[
                SubsectorDailyMove(
                    date="2026-11-18",
                    equity_index=EquityIndexChoices.NIKKEI225,
                    sector=EquitySectorChoices.INFORMATION_AND_COMMUNICATIONS,
                    subsector=EquitySubsectorChoices.INFORMATION_AND_COMMUNICATIONS,
                    weight=5.0,
                    daily_return=1.0,
                    contribution=0.05,
                    top_movers=[],
                )
            ],
            equity_index=EquityIndexChoices.NIKKEI225,
        )

        assert result == [
            _StrategyDailyMoveSlice(
                name=InvestmentStrategyChoices.OTHER,
                weight=5.0,
                daily_return=1.0,
                contribution=0.05,
            )
        ]

    def test_list_strategy_daily_move_slices_prefers_subsector_over_sector(self) -> None:
        """
        GIVEN Nikkei Technology Automobiles & Auto parts
        WHEN strategy slices are derived
        THEN Cyclical comes from the subsector despite Technology sector rules
        """
        result: list[_StrategyDailyMoveSlice] = _list_strategy_daily_move_slices(
            subsector_moves=[
                SubsectorDailyMove(
                    date="2026-11-18",
                    equity_index=EquityIndexChoices.NIKKEI225,
                    sector=EquitySectorChoices.TECHNOLOGY,
                    subsector=EquitySubsectorChoices.AUTOMOBILES_AND_AUTO_PARTS,
                    weight=8.0,
                    daily_return=1.0,
                    contribution=0.08,
                    top_movers=[],
                )
            ],
            equity_index=EquityIndexChoices.NIKKEI225,
        )

        assert result == [
            _StrategyDailyMoveSlice(
                name=InvestmentStrategyChoices.CYCLICAL,
                weight=8.0,
                daily_return=1.0,
                contribution=0.08,
            )
        ]


class TestGetSectorAnalysisPageData(TestCase):
    """Test cases for 'get_sector_analysis_page_payload'."""

    @patch(
        target="data_visualization.services.sector_analysis.page.list_earnings_watchlist_companies_for_location"
    )
    @patch(
        target="data_visualization.services.sector_analysis.page.set_cached_visualization_page"
    )
    @patch(
        target="data_visualization.services.sector_analysis.page.get_cached_visualization_page"
    )
    def test_get_sector_analysis_page_payload_empty(
        self,
        mock_get_cached_visualization_page: MagicMock,
        mock_set_cached_visualization_page: MagicMock,
        mock_list_earnings_watchlist_companies_for_location: MagicMock,
    ) -> None:
        """
        GIVEN no stored subsector moves for the target date
        WHEN get_sector_analysis_page_payload is called
        THEN an empty page payload is returned for that region and date
        """
        mock_get_cached_visualization_page.return_value = None
        mock_list_earnings_watchlist_companies_for_location.return_value = []

        result: SectorAnalysisPageData = get_sector_analysis_page_payload(
            location=LocationChoices.US,
            as_of=date(year=2026, month=11, day=19),
        )

        assert result == SectorAnalysisPageData(
            location=LocationChoices.US,
            equity_index=EquityIndexChoices.SPX,
            as_of="2026-11-19",
            selected_sector=None,
            selected_subsector=None,
            selected_strategy=None,
            sector_history=[],
            strategy_history=[],
            sector_day=[],
            strategy_day=[],
            subsector_day=[],
            earnings_card=[],
        )
        mock_set_cached_visualization_page.assert_called_once_with(
            cache_name=VisualizationPageCacheName.SECTOR_ANALYSIS_PAGE,
            fingerprint="US|2026-11-19",
            payload=result,
        )

    @patch(
        target="data_visualization.services.sector_analysis.page.list_earnings_watchlist_companies_for_location"
    )
    @patch(
        target="data_visualization.services.sector_analysis.page.set_cached_visualization_page"
    )
    @patch(
        target="data_visualization.services.sector_analysis.page.get_cached_visualization_page"
    )
    def test_get_sector_analysis_page_payload_selects_biggest_contributor(
        self,
        mock_get_cached_visualization_page: MagicMock,
        mock_set_cached_visualization_page: MagicMock,
        mock_list_earnings_watchlist_companies_for_location: MagicMock,
    ) -> None:
        """
        GIVEN two sectors with different absolute contributions
        WHEN get_sector_analysis_page_payload is called
        THEN selected sector, subsector, and strategy follow the biggest sector
        """
        mock_get_cached_visualization_page.return_value = None
        mock_list_earnings_watchlist_companies_for_location.return_value = []
        _create_technology_and_energy_moves()

        result: SectorAnalysisPageData = get_sector_analysis_page_payload(
            location=LocationChoices.US,
            as_of=date(year=2026, month=11, day=19),
        )

        assert result == _get_expected_page_with_biggest_contributor()
        mock_set_cached_visualization_page.assert_called_once_with(
            cache_name=VisualizationPageCacheName.SECTOR_ANALYSIS_PAGE,
            fingerprint="US|2026-11-19",
            payload=result,
        )

    @patch(
        target="data_visualization.services.sector_analysis.page.list_earnings_watchlist_companies_for_location"
    )
    @patch(
        target="data_visualization.services.sector_analysis.page.set_cached_visualization_page"
    )
    @patch(
        target="data_visualization.services.sector_analysis.page.get_cached_visualization_page"
    )
    def test_get_sector_analysis_page_payload_prefers_sector_abs_over_subsector(
        self,
        mock_get_cached_visualization_page: MagicMock,
        mock_set_cached_visualization_page: MagicMock,
        mock_list_earnings_watchlist_companies_for_location: MagicMock,
    ) -> None:
        """
        GIVEN Industrials at -0.22pp and a Financials subsector at +0.2pp
        WHEN get_sector_analysis_page_payload is called
        THEN Industrials is selected as the main sector
        """
        mock_get_cached_visualization_page.return_value = None
        mock_list_earnings_watchlist_companies_for_location.return_value = []
        _create_industrials_and_financials_moves()

        result: SectorAnalysisPageData = get_sector_analysis_page_payload(
            location=LocationChoices.FR,
            as_of=date(year=2026, month=12, day=7),
        )

        assert result == _get_expected_page_preferring_sector_abs_contribution()
        mock_set_cached_visualization_page.assert_called_once_with(
            cache_name=VisualizationPageCacheName.SECTOR_ANALYSIS_PAGE,
            fingerprint="FR|2026-12-07",
            payload=result,
        )

    @patch(
        target="data_visualization.services.sector_analysis.page.list_earnings_watchlist_companies_for_location"
    )
    @patch(
        target="data_visualization.services.sector_analysis.page.set_cached_visualization_page"
    )
    @patch(
        target="data_visualization.services.sector_analysis.page.get_cached_visualization_page"
    )
    def test_get_sector_analysis_page_payload_rolls_unmapped_into_other(
        self,
        mock_get_cached_visualization_page: MagicMock,
        mock_set_cached_visualization_page: MagicMock,
        mock_list_earnings_watchlist_companies_for_location: MagicMock,
    ) -> None:
        """
        GIVEN an unmapped sector name on the as-of date
        WHEN get_sector_analysis_page_payload is called
        THEN strategy day and history use Other
        """
        mock_get_cached_visualization_page.return_value = None
        mock_list_earnings_watchlist_companies_for_location.return_value = []
        IndexSubsectorDailyMoveModel.objects.create(
            date=date(year=2026, month=11, day=19),
            equity_index=EquityIndexChoices.NIKKEI225.value,
            sector=EquitySectorChoices.INFORMATION_AND_COMMUNICATIONS,
            subsector=EquitySubsectorChoices.INFORMATION_AND_COMMUNICATIONS,
            weight=5.0,
            daily_return=1.0,
            contribution=0.05,
            top_movers=[],
        )

        result: SectorAnalysisPageData = get_sector_analysis_page_payload(
            location=LocationChoices.JP,
            as_of=date(year=2026, month=11, day=19),
        )

        assert result == SectorAnalysisPageData(
            location=LocationChoices.JP,
            equity_index=EquityIndexChoices.NIKKEI225,
            as_of="2026-11-19",
            selected_sector=EquitySectorChoices.INFORMATION_AND_COMMUNICATIONS,
            selected_subsector=EquitySubsectorChoices.INFORMATION_AND_COMMUNICATIONS,
            selected_strategy=InvestmentStrategyChoices.OTHER,
            sector_history=[
                _SectorHistoryPoint(
                    date="2026-11-19",
                    returns_by_sector={"Information and Communications": 1.0},
                )
            ],
            strategy_history=[
                _StrategyHistoryPoint(
                    date="2026-11-19",
                    returns_by_strategy={
                        InvestmentStrategyChoices.OTHER.value: 1.0,
                    },
                )
            ],
            sector_day=[
                _SectorDailyMoveSlice(
                    name=EquitySectorChoices.INFORMATION_AND_COMMUNICATIONS,
                    weight=5.0,
                    daily_return=1.0,
                    contribution=0.05,
                )
            ],
            strategy_day=[
                _StrategyDailyMoveSlice(
                    name=InvestmentStrategyChoices.OTHER,
                    weight=5.0,
                    daily_return=1.0,
                    contribution=0.05,
                )
            ],
            subsector_day=[
                _SubsectorDailyMoveSlice(
                    name=EquitySubsectorChoices.INFORMATION_AND_COMMUNICATIONS,
                    sector=EquitySectorChoices.INFORMATION_AND_COMMUNICATIONS,
                    weight=5.0,
                    daily_return=1.0,
                    contribution=0.05,
                    top_movers=[],
                )
            ],
            earnings_card=[],
        )
        mock_set_cached_visualization_page.assert_called_once_with(
            cache_name=VisualizationPageCacheName.SECTOR_ANALYSIS_PAGE,
            fingerprint="JP|2026-11-19",
            payload=result,
        )

    @patch(
        target="data_visualization.services.sector_analysis.page.set_cached_visualization_page"
    )
    @patch(
        target="data_visualization.services.sector_analysis.page.get_cached_visualization_page"
    )
    def test_get_sector_analysis_page_payload_rederives_selection_from_cache(
        self,
        mock_get_cached_visualization_page: MagicMock,
        mock_set_cached_visualization_page: MagicMock,
    ) -> None:
        """
        GIVEN a cached page with a stale selected_sector
        WHEN get_sector_analysis_page_payload is called
        THEN selected sector and subsector are re-derived from day slices
        """
        stale_cached_page: SectorAnalysisPageData = (
            _get_expected_page_preferring_sector_abs_contribution()
        )
        stale_cached_page = SectorAnalysisPageData(
            location=stale_cached_page["location"],
            equity_index=stale_cached_page["equity_index"],
            as_of=stale_cached_page["as_of"],
            selected_sector=EquitySectorChoices.FINANCIALS,
            selected_subsector=EquitySubsectorChoices.BANKING,
            selected_strategy=InvestmentStrategyChoices.CYCLICAL,
            sector_history=stale_cached_page["sector_history"],
            strategy_history=stale_cached_page["strategy_history"],
            sector_day=stale_cached_page["sector_day"],
            strategy_day=stale_cached_page["strategy_day"],
            subsector_day=stale_cached_page["subsector_day"],
            earnings_card=stale_cached_page["earnings_card"],
        )
        mock_get_cached_visualization_page.return_value = stale_cached_page

        result: SectorAnalysisPageData = get_sector_analysis_page_payload(
            location=LocationChoices.FR,
            as_of=date(year=2026, month=12, day=7),
        )

        assert result == _get_expected_page_preferring_sector_abs_contribution()
        mock_set_cached_visualization_page.assert_not_called()
