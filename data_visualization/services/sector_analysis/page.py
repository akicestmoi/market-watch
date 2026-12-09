"""Build sector-analysis page payloads from stored subsector moves and earnings."""

from collections import defaultdict
from datetime import date, timedelta
from typing import NamedTuple, TypedDict

from pydantic import TypeAdapter

from core.models import LocationChoices
from data_visualization.services.cache import (
    VisualizationPageCacheName,
    get_cached_visualization_page,
    set_cached_visualization_page,
)
from data_visualization.services.config import SECTOR_ANALYSIS_HISTORY_CALENDAR_DAYS
from market_overview.models.common import EquityIndexChoices
from market_overview.services.config import (
    EQUITY_INDEX_BY_LOCATION,
    INVESTMENT_STRATEGY_DISPLAY_ORDER,
    EquitySectorChoices,
    EquitySubsectorChoices,
    InvestmentStrategyChoices,
)
from market_overview.services.earnings_watchlist.watchlist_companies_listings import (
    EarningsWatchlistCompany,
    list_earnings_watchlist_companies_for_location,
)
from market_overview.services.sector_analysis import (
    SubsectorDailyMove,
    SubsectorTopMover,
    get_investment_strategy_for_equity_activity,
    list_subsector_daily_moves_for_equity_index_in_date_range,
    list_subsector_daily_moves_for_equity_index_on_date,
)


class _SectorDailyMoveSlice(TypedDict):
    """Hold one sector slice for the day pie, rolled up from subsector moves."""

    name: EquitySectorChoices
    weight: float
    daily_return: float
    contribution: float


class _SubsectorDailyMoveSlice(TypedDict):
    """Hold one subsector slice for the day pie, including top equity movers."""

    name: EquitySubsectorChoices
    sector: EquitySectorChoices
    weight: float
    daily_return: float
    contribution: float
    top_movers: list[SubsectorTopMover]


class _StrategyDailyMoveSlice(TypedDict):
    """Hold one investment-strategy slice for the day pie."""

    name: InvestmentStrategyChoices
    weight: float
    daily_return: float
    contribution: float


def _list_sector_daily_move_slices_from_subsector_moves(
    subsector_moves: list[SubsectorDailyMove],
) -> list[_SectorDailyMoveSlice]:
    """Roll subsector moves up into one weighted sector slice per sector."""
    # Usage of dict: keys are sectors; values are that sector's moves.
    moves_by_sector: dict[EquitySectorChoices, list[SubsectorDailyMove]] = defaultdict(
        list
    )
    for subsector_move in subsector_moves:
        moves_by_sector[subsector_move["sector"]].append(subsector_move)

    sector_daily_move_slices: list[_SectorDailyMoveSlice] = []
    for sector in sorted(moves_by_sector, key=lambda sector_key: sector_key.value):
        sector_moves: list[SubsectorDailyMove] = moves_by_sector[sector]
        weight: float = sum(subsector_move["weight"] for subsector_move in sector_moves)
        if weight == 0:
            raise ValueError(f"Sector {sector.value!r} has zero total weight.")
        weighted_return: float = sum(
            subsector_move["weight"] * subsector_move["daily_return"]
            for subsector_move in sector_moves
        )
        sector_daily_move_slices.append(
            _SectorDailyMoveSlice(
                name=sector,
                weight=weight,
                daily_return=weighted_return / weight,
                contribution=sum(
                    subsector_move["contribution"] for subsector_move in sector_moves
                ),
            )
        )
    return sector_daily_move_slices


def _list_strategy_daily_move_slices(
    subsector_moves: list[SubsectorDailyMove],
    *,
    equity_index: EquityIndexChoices,
) -> list[_StrategyDailyMoveSlice]:
    """Roll subsector moves into investment-strategy day slices for the strategy pie."""
    # Usage of dict: keys are strategies; values are that strategy's subsector moves.
    moves_by_strategy: dict[InvestmentStrategyChoices, list[SubsectorDailyMove]] = (
        defaultdict(list)
    )
    for subsector_move in subsector_moves:
        strategy: InvestmentStrategyChoices = (
            get_investment_strategy_for_equity_activity(
                sector=subsector_move["sector"],
                subsector=subsector_move["subsector"],
                equity_index=equity_index,
            )
        )
        moves_by_strategy[strategy].append(subsector_move)

    strategy_daily_move_slices: list[_StrategyDailyMoveSlice] = []
    for strategy in INVESTMENT_STRATEGY_DISPLAY_ORDER:
        strategy_moves: list[SubsectorDailyMove] = moves_by_strategy.get(strategy, [])
        if not strategy_moves:
            continue
        weight: float = sum(
            subsector_move["weight"] for subsector_move in strategy_moves
        )
        if weight == 0:
            raise ValueError(f"Strategy {strategy.value!r} has zero total weight.")
        weighted_return: float = sum(
            subsector_move["weight"] * subsector_move["daily_return"]
            for subsector_move in strategy_moves
        )
        strategy_daily_move_slices.append(
            _StrategyDailyMoveSlice(
                name=strategy,
                weight=weight,
                daily_return=weighted_return / weight,
                contribution=sum(
                    subsector_move["contribution"] for subsector_move in strategy_moves
                ),
            )
        )
    return strategy_daily_move_slices


def _list_subsector_daily_move_slices(
    subsector_moves: list[SubsectorDailyMove],
) -> list[_SubsectorDailyMoveSlice]:
    """Return subsector pie slices with top equity movers."""
    return [
        _SubsectorDailyMoveSlice(
            name=subsector_move["subsector"],
            sector=subsector_move["sector"],
            weight=subsector_move["weight"],
            daily_return=subsector_move["daily_return"],
            contribution=subsector_move["contribution"],
            top_movers=list(subsector_move["top_movers"]),
        )
        for subsector_move in subsector_moves
    ]


class _SectorHistoryPoint(TypedDict):
    """Hold one date's sector returns for the historical line chart."""

    date: str
    # Usage of dict: wire keys are sector choice values for chart JS.
    returns_by_sector: dict[str, float]


class _StrategyHistoryPoint(TypedDict):
    """Hold one date's investment-strategy returns for the historical line chart."""

    date: str
    # Usage of dict: wire keys are strategy choice values for chart JS.
    returns_by_strategy: dict[str, float]


class _SectorAndStrategyHistory(NamedTuple):
    """Hold sector and investment-strategy return histories for the same window."""

    sector_history: list[_SectorHistoryPoint]
    strategy_history: list[_StrategyHistoryPoint]


def _list_sector_and_strategy_history_points(
    equity_index: EquityIndexChoices,
    as_of: date,
) -> _SectorAndStrategyHistory:
    """Return sector and strategy daily-return histories ending on 'as_of'."""
    history_start: date = as_of - timedelta(days=SECTOR_ANALYSIS_HISTORY_CALENDAR_DAYS)
    subsector_moves: list[SubsectorDailyMove] = (
        list_subsector_daily_moves_for_equity_index_in_date_range(
            equity_index=equity_index,
            start_date=history_start,
            end_date=as_of,
        )
    )
    # Usage of dict: keys are ISO dates; values are that day's subsector moves.
    moves_by_date: dict[str, list[SubsectorDailyMove]] = defaultdict(list)
    for subsector_move in subsector_moves:
        moves_by_date[subsector_move["date"]].append(subsector_move)

    sector_history_points: list[_SectorHistoryPoint] = []
    strategy_history_points: list[_StrategyHistoryPoint] = []
    for history_date in sorted(moves_by_date):
        day_moves: list[SubsectorDailyMove] = moves_by_date[history_date]
        sector_slices: list[_SectorDailyMoveSlice] = (
            _list_sector_daily_move_slices_from_subsector_moves(subsector_moves=day_moves)
        )
        strategy_slices: list[_StrategyDailyMoveSlice] = _list_strategy_daily_move_slices(
            subsector_moves=day_moves,
            equity_index=equity_index,
        )
        sector_history_points.append(
            _SectorHistoryPoint(
                date=history_date,
                returns_by_sector={
                    sector_slice["name"].value: sector_slice["daily_return"]
                    for sector_slice in sector_slices
                },
            )
        )
        strategy_history_points.append(
            _StrategyHistoryPoint(
                date=history_date,
                returns_by_strategy={
                    strategy_slice["name"].value: strategy_slice["daily_return"]
                    for strategy_slice in strategy_slices
                },
            )
        )
    return _SectorAndStrategyHistory(
        sector_history=sector_history_points,
        strategy_history=strategy_history_points,
    )


def _get_sector_with_biggest_contribution(
    sector_day: list[_SectorDailyMoveSlice],
) -> _SectorDailyMoveSlice | None:
    """Return the sector slice with the largest absolute index contribution."""
    if not sector_day:
        return None
    # Biggest sector contributor wins; ties break on absolute return, then name.
    return max(
        sector_day,
        key=lambda sector_slice: (
            abs(sector_slice["contribution"]),
            abs(sector_slice["daily_return"]),
            sector_slice["name"].value,
        ),
    )


def _get_subsector_with_biggest_contribution(
    subsector_day: list[_SubsectorDailyMoveSlice],
) -> _SubsectorDailyMoveSlice | None:
    """Return the subsector slice with the largest absolute index contribution."""
    if not subsector_day:
        return None
    # Biggest contributor wins; ties break on absolute return, then name.
    return max(
        subsector_day,
        key=lambda subsector_slice: (
            abs(subsector_slice["contribution"]),
            abs(subsector_slice["daily_return"]),
            subsector_slice["name"].value,
        ),
    )


def _get_strategy_with_biggest_contribution(
    strategy_day: list[_StrategyDailyMoveSlice],
) -> _StrategyDailyMoveSlice | None:
    """Return the strategy slice with the largest absolute index contribution."""
    if not strategy_day:
        return None
    # Biggest strategy contributor wins; ties break on absolute return, then name.
    return max(
        strategy_day,
        key=lambda strategy_slice: (
            abs(strategy_slice["contribution"]),
            abs(strategy_slice["daily_return"]),
            strategy_slice["name"].value,
        ),
    )


class _SelectedPageHighlights(NamedTuple):
    """Hold the default sector, subsector, and strategy highlighted on the page."""

    sector: EquitySectorChoices | None
    subsector: EquitySubsectorChoices | None
    strategy: InvestmentStrategyChoices | None


def _get_selected_page_highlights(
    sector_day: list[_SectorDailyMoveSlice],
    subsector_day: list[_SubsectorDailyMoveSlice],
    strategy_day: list[_StrategyDailyMoveSlice],
) -> _SelectedPageHighlights:
    """Pick main sector, its biggest subsector, and the biggest strategy."""
    selected_sector_slice: _SectorDailyMoveSlice | None = (
        _get_sector_with_biggest_contribution(sector_day=sector_day)
    )
    selected_strategy_slice: _StrategyDailyMoveSlice | None = (
        _get_strategy_with_biggest_contribution(strategy_day=strategy_day)
    )
    selected_strategy: InvestmentStrategyChoices | None = (
        None if selected_strategy_slice is None else selected_strategy_slice["name"]
    )
    if selected_sector_slice is None:
        return _SelectedPageHighlights(
            sector=None,
            subsector=None,
            strategy=selected_strategy,
        )
    selected_sector: EquitySectorChoices = selected_sector_slice["name"]
    subsectors_in_sector: list[_SubsectorDailyMoveSlice] = [
        subsector_slice
        for subsector_slice in subsector_day
        if subsector_slice["sector"] == selected_sector
    ]
    selected_subsector_slice: _SubsectorDailyMoveSlice | None = (
        _get_subsector_with_biggest_contribution(subsector_day=subsectors_in_sector)
    )
    if selected_subsector_slice is None:
        return _SelectedPageHighlights(
            sector=selected_sector,
            subsector=None,
            strategy=selected_strategy,
        )
    return _SelectedPageHighlights(
        sector=selected_sector,
        subsector=selected_subsector_slice["name"],
        strategy=selected_strategy,
    )


class SectorAnalysisPageData(TypedDict):
    """Hold the display payload for one region and date on the sector page."""

    location: LocationChoices
    equity_index: EquityIndexChoices
    as_of: str | None
    selected_sector: EquitySectorChoices | None
    selected_subsector: EquitySubsectorChoices | None
    selected_strategy: InvestmentStrategyChoices | None
    sector_history: list[_SectorHistoryPoint]
    strategy_history: list[_StrategyHistoryPoint]
    sector_day: list[_SectorDailyMoveSlice]
    strategy_day: list[_StrategyDailyMoveSlice]
    subsector_day: list[_SubsectorDailyMoveSlice]
    earnings_card: list[EarningsWatchlistCompany]


_SECTOR_ANALYSIS_PAGE_ADAPTER: TypeAdapter[SectorAnalysisPageData] = TypeAdapter[
    SectorAnalysisPageData
](type=SectorAnalysisPageData)


def _refresh_default_highlights_on_page_data(
    page_data: SectorAnalysisPageData,
) -> SectorAnalysisPageData:
    """Re-derive selected sector, subsector, and strategy from the day slices."""
    selected: _SelectedPageHighlights = _get_selected_page_highlights(
        sector_day=page_data["sector_day"],
        subsector_day=page_data["subsector_day"],
        strategy_day=page_data["strategy_day"],
    )
    return SectorAnalysisPageData(
        location=page_data["location"],
        equity_index=page_data["equity_index"],
        as_of=page_data["as_of"],
        selected_sector=selected.sector,
        selected_subsector=selected.subsector,
        selected_strategy=selected.strategy,
        sector_history=page_data["sector_history"],
        strategy_history=page_data["strategy_history"],
        sector_day=page_data["sector_day"],
        strategy_day=page_data["strategy_day"],
        subsector_day=page_data["subsector_day"],
        earnings_card=page_data["earnings_card"],
    )


def _get_equity_index_for_location(location: LocationChoices) -> EquityIndexChoices:
    """Return the equity index mapped to one sector-analysis location."""
    equity_index: EquityIndexChoices | None = EQUITY_INDEX_BY_LOCATION.get(location)
    if equity_index is None:
        raise ValueError(f"No equity index mapped for location {location.value}.")
    return equity_index


def _build_empty_sector_analysis_page_data(
    location: LocationChoices,
    equity_index: EquityIndexChoices,
    as_of: date,
    earnings_card: list[EarningsWatchlistCompany],
) -> SectorAnalysisPageData:
    """Return a page payload with no sector moves for the target date."""
    return SectorAnalysisPageData(
        location=location,
        equity_index=equity_index,
        as_of=as_of.isoformat(),
        selected_sector=None,
        selected_subsector=None,
        selected_strategy=None,
        sector_history=[],
        strategy_history=[],
        sector_day=[],
        strategy_day=[],
        subsector_day=[],
        earnings_card=earnings_card,
    )


def _build_populated_sector_analysis_page_data(
    location: LocationChoices,
    equity_index: EquityIndexChoices,
    as_of: date,
    earnings_card: list[EarningsWatchlistCompany],
    subsector_moves: list[SubsectorDailyMove],
) -> SectorAnalysisPageData:
    """Return a page payload from the subsector moves stored on the target date."""
    subsector_day: list[_SubsectorDailyMoveSlice] = _list_subsector_daily_move_slices(
        subsector_moves=subsector_moves,
    )
    sector_day: list[_SectorDailyMoveSlice] = _list_sector_daily_move_slices_from_subsector_moves(
        subsector_moves=subsector_moves,
    )
    strategy_day: list[_StrategyDailyMoveSlice] = _list_strategy_daily_move_slices(
        subsector_moves=subsector_moves,
        equity_index=equity_index,
    )
    selected: _SelectedPageHighlights = _get_selected_page_highlights(
        sector_day=sector_day,
        subsector_day=subsector_day,
        strategy_day=strategy_day,
    )
    history: _SectorAndStrategyHistory = _list_sector_and_strategy_history_points(
        equity_index=equity_index,
        as_of=as_of,
    )
    return SectorAnalysisPageData(
        location=location,
        equity_index=equity_index,
        as_of=as_of.isoformat(),
        selected_sector=selected.sector,
        selected_subsector=selected.subsector,
        selected_strategy=selected.strategy,
        sector_history=history.sector_history,
        strategy_history=history.strategy_history,
        sector_day=sector_day,
        strategy_day=strategy_day,
        subsector_day=subsector_day,
        earnings_card=earnings_card,
    )


def get_sector_analysis_page_payload(
    location: LocationChoices,
    as_of: date,
) -> SectorAnalysisPageData:
    """Return the sector-analysis page payload for one region and target date.

    Results are Redis-cached and versioned by subsector-move and earnings state.
    """
    fingerprint: str = f"{location.value}|{as_of.isoformat()}"
    cached_page: SectorAnalysisPageData | None = get_cached_visualization_page(
        cache_name=VisualizationPageCacheName.SECTOR_ANALYSIS_PAGE,
        fingerprint=fingerprint,
        adapter=_SECTOR_ANALYSIS_PAGE_ADAPTER,
    )
    if cached_page is not None:
        # Selection rules can change without a cache bump; re-derive on read.
        return _refresh_default_highlights_on_page_data(page_data=cached_page)

    equity_index: EquityIndexChoices = _get_equity_index_for_location(location=location)
    earnings_card: list[EarningsWatchlistCompany] = (
        list_earnings_watchlist_companies_for_location(location=location)
    )
    subsector_moves: list[SubsectorDailyMove] = (
        list_subsector_daily_moves_for_equity_index_on_date(
            equity_index=equity_index,
            target_date=as_of,
        )
    )
    if not subsector_moves:
        page_data: SectorAnalysisPageData = _build_empty_sector_analysis_page_data(
            location=location,
            equity_index=equity_index,
            as_of=as_of,
            earnings_card=earnings_card,
        )
    else:
        page_data = _build_populated_sector_analysis_page_data(
            location=location,
            equity_index=equity_index,
            as_of=as_of,
            earnings_card=earnings_card,
            subsector_moves=subsector_moves,
        )
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.SECTOR_ANALYSIS_PAGE,
        fingerprint=fingerprint,
        payload=page_data,
    )
    return page_data
