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
from market_overview.services.config import EQUITY_INDEX_BY_LOCATION
from market_overview.services.earnings_watchlist.watchlist_companies_listings import (
    EarningsWatchlistCompany,
    list_earnings_watchlist_companies_for_location,
)
from market_overview.services.sector_analysis import (
    SubsectorDailyMove,
    SubsectorTopMover,
    list_subsector_daily_moves_for_equity_index_in_date_range,
    list_subsector_daily_moves_for_equity_index_on_date,
)


class _SectorDaySlice(TypedDict):
    """Hold one sector slice for the day pie, rolled up from subsector moves."""

    name: str
    weight: float
    daily_return: float
    contribution: float


class _SubsectorDaySlice(TypedDict):
    """Hold one subsector slice for the day pie, including top equity movers."""

    name: str
    sector: str
    weight: float
    daily_return: float
    contribution: float
    top_movers: list[SubsectorTopMover]


class _SectorHistoryPoint(TypedDict):
    """Hold one date's sector returns for the historical line chart."""

    date: str
    # Usage of dict: keys are sector names; values are that day's sector return %.
    returns_by_sector: dict[str, float]


class SectorAnalysisPageData(TypedDict):
    """Hold the display payload for one region and date on the sector page."""

    location: LocationChoices
    equity_index: EquityIndexChoices
    as_of: str | None
    selected_sector: str | None
    selected_subsector: str | None
    sector_history: list[_SectorHistoryPoint]
    sector_day: list[_SectorDaySlice]
    subsector_day: list[_SubsectorDaySlice]
    earnings_card: list[EarningsWatchlistCompany]


_SECTOR_ANALYSIS_PAGE_ADAPTER: TypeAdapter[SectorAnalysisPageData] = TypeAdapter[
    SectorAnalysisPageData
](type=SectorAnalysisPageData)


def _get_sector_day_slices_from_subsector_moves(
    subsector_moves: list[SubsectorDailyMove],
) -> list[_SectorDaySlice]:
    """Roll subsector moves up into one weighted sector slice per sector."""
    # Usage of dict: keys are sector names; values are that sector's moves.
    moves_by_sector: dict[str, list[SubsectorDailyMove]] = defaultdict(list)
    for subsector_move in subsector_moves:
        moves_by_sector[subsector_move["sector"]].append(subsector_move)

    sector_day_slices: list[_SectorDaySlice] = []
    for sector_name in sorted(moves_by_sector):
        sector_moves: list[SubsectorDailyMove] = moves_by_sector[sector_name]
        weight: float = sum(subsector_move["weight"] for subsector_move in sector_moves)
        if weight == 0:
            raise ValueError(f"Sector {sector_name!r} has zero total weight.")
        weighted_return: float = sum(
            subsector_move["weight"] * subsector_move["daily_return"]
            for subsector_move in sector_moves
        )
        sector_day_slices.append(
            _SectorDaySlice(
                name=sector_name,
                weight=weight,
                daily_return=weighted_return / weight,
                contribution=sum(
                    subsector_move["contribution"] for subsector_move in sector_moves
                ),
            )
        )
    return sector_day_slices


def _list_subsector_day_slices(
    subsector_moves: list[SubsectorDailyMove],
) -> list[_SubsectorDaySlice]:
    """Return subsector pie slices with top movers from stored subsector moves."""
    return [
        _SubsectorDaySlice(
            name=subsector_move["subsector"],
            sector=subsector_move["sector"],
            weight=subsector_move["weight"],
            daily_return=subsector_move["daily_return"],
            contribution=subsector_move["contribution"],
            top_movers=list(subsector_move["top_movers"]),
        )
        for subsector_move in subsector_moves
    ]


def _list_sector_history_points(
    equity_index: EquityIndexChoices,
    as_of: date,
) -> list[_SectorHistoryPoint]:
    """Return sector daily-return history ending on 'as_of' for the line chart."""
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

    history_points: list[_SectorHistoryPoint] = []
    for history_date in sorted(moves_by_date):
        sector_slices: list[_SectorDaySlice] = (
            _get_sector_day_slices_from_subsector_moves(
                subsector_moves=moves_by_date[history_date]
            )
        )
        history_points.append(
            _SectorHistoryPoint(
                date=history_date,
                returns_by_sector={
                    sector_slice["name"]: sector_slice["daily_return"]
                    for sector_slice in sector_slices
                },
            )
        )
    return history_points


def _get_sector_with_biggest_contribution(
    sector_day: list[_SectorDaySlice],
) -> _SectorDaySlice | None:
    """Return the sector slice with the largest absolute index contribution."""
    if not sector_day:
        return None
    # Biggest sector contributor wins; ties break on absolute return, then name.
    return max(
        sector_day,
        key=lambda sector_slice: (
            abs(sector_slice["contribution"]),
            abs(sector_slice["daily_return"]),
            sector_slice["name"],
        ),
    )


def _get_subsector_with_biggest_contribution(
    subsector_day: list[_SubsectorDaySlice],
) -> _SubsectorDaySlice | None:
    """Return the subsector slice with the largest absolute index contribution."""
    if not subsector_day:
        return None
    # Biggest contributor wins; ties break on absolute return, then name.
    return max(
        subsector_day,
        key=lambda subsector_slice: (
            abs(subsector_slice["contribution"]),
            abs(subsector_slice["daily_return"]),
            subsector_slice["name"],
        ),
    )


class _SelectedSectorAndSubsector(NamedTuple):
    """Hold the default sector and subsector highlighted on the page."""

    sector: str | None
    subsector: str | None


def _get_selected_sector_and_subsector(
    sector_day: list[_SectorDaySlice],
    subsector_day: list[_SubsectorDaySlice],
) -> _SelectedSectorAndSubsector:
    """Pick the main sector by abs contribution, then its biggest subsector."""
    selected_sector_slice: _SectorDaySlice | None = (
        _get_sector_with_biggest_contribution(sector_day=sector_day)
    )
    if selected_sector_slice is None:
        return _SelectedSectorAndSubsector(sector=None, subsector=None)
    selected_sector: str = selected_sector_slice["name"]
    subsectors_in_sector: list[_SubsectorDaySlice] = [
        subsector_slice
        for subsector_slice in subsector_day
        if subsector_slice["sector"] == selected_sector
    ]
    selected_subsector_slice: _SubsectorDaySlice | None = (
        _get_subsector_with_biggest_contribution(subsector_day=subsectors_in_sector)
    )
    if selected_subsector_slice is None:
        return _SelectedSectorAndSubsector(
            sector=selected_sector,
            subsector=None,
        )
    return _SelectedSectorAndSubsector(
        sector=selected_sector,
        subsector=selected_subsector_slice["name"],
    )


def _apply_selected_sector_and_subsector(
    page_data: SectorAnalysisPageData,
) -> SectorAnalysisPageData:
    """Re-derive selected sector and subsector from the day slices on the page."""
    selected: _SelectedSectorAndSubsector = _get_selected_sector_and_subsector(
        sector_day=page_data["sector_day"],
        subsector_day=page_data["subsector_day"],
    )
    return SectorAnalysisPageData(
        location=page_data["location"],
        equity_index=page_data["equity_index"],
        as_of=page_data["as_of"],
        selected_sector=selected.sector,
        selected_subsector=selected.subsector,
        sector_history=page_data["sector_history"],
        sector_day=page_data["sector_day"],
        subsector_day=page_data["subsector_day"],
        earnings_card=page_data["earnings_card"],
    )


def _get_equity_index_for_location(location: LocationChoices) -> EquityIndexChoices:
    """Return the equity index mapped to one sector-analysis location."""
    equity_index: EquityIndexChoices | None = EQUITY_INDEX_BY_LOCATION.get(location)
    if equity_index is None:
        raise ValueError(f"No equity index mapped for location {location.value}.")
    return equity_index


def _get_empty_sector_analysis_page_data(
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
        sector_history=[],
        sector_day=[],
        subsector_day=[],
        earnings_card=earnings_card,
    )


def _get_populated_sector_analysis_page_data(
    location: LocationChoices,
    equity_index: EquityIndexChoices,
    as_of: date,
    earnings_card: list[EarningsWatchlistCompany],
    subsector_moves: list[SubsectorDailyMove],
) -> SectorAnalysisPageData:
    """Return a page payload from the subsector moves stored on the target date."""
    sector_day: list[_SectorDaySlice] = _get_sector_day_slices_from_subsector_moves(
        subsector_moves=subsector_moves
    )
    subsector_day: list[_SubsectorDaySlice] = _list_subsector_day_slices(
        subsector_moves=subsector_moves
    )
    selected: _SelectedSectorAndSubsector = _get_selected_sector_and_subsector(
        sector_day=sector_day,
        subsector_day=subsector_day,
    )
    return SectorAnalysisPageData(
        location=location,
        equity_index=equity_index,
        as_of=as_of.isoformat(),
        selected_sector=selected.sector,
        selected_subsector=selected.subsector,
        sector_history=_list_sector_history_points(
            equity_index=equity_index, as_of=as_of
        ),
        sector_day=sector_day,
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
        return _apply_selected_sector_and_subsector(page_data=cached_page)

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
        page_data: SectorAnalysisPageData = _get_empty_sector_analysis_page_data(
            location=location,
            equity_index=equity_index,
            as_of=as_of,
            earnings_card=earnings_card,
        )
    else:
        page_data = _get_populated_sector_analysis_page_data(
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
