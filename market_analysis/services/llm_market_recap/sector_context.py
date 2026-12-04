"""LLM market recap — sector analysis context with top equity movers."""

from collections import defaultdict
from datetime import date, timedelta
from enum import StrEnum
from typing import NamedTuple, TypedDict

from market_analysis.services.config import (
    MATERIALITY_HISTORY_CALENDAR_DAYS,
    SECTOR_CONTEXT_TOP_EQUITY_COUNT,
)
from market_analysis.services.llm_market_recap.market_technical import (
    HistoricalMateriality,
    MaterialityChangeUnit,
    build_historical_materiality,
    get_historical_materiality_for_prompt,
)
from market_overview.models.common import EquityIndexChoices, LocationChoices
from market_overview.services.config import EQUITY_INDEX_BY_LOCATION
from market_overview.services.sector_analysis import (
    SubsectorDailyMove,
    list_subsector_daily_moves_for_equity_index_in_date_range,
    list_subsector_daily_moves_for_equity_index_on_date,
)


class _SectorCategoryChoices(StrEnum):
    """Cyclical / sensitive / defensive bucket for equity-sector reads."""

    CYCLICAL = "cyclical"
    SENSITIVE = "sensitive"
    DEFENSIVE = "defensive"


# GICS-style names plus clear index-member aliases used in stored sector moves.
_SECTOR_CATEGORY_BY_SECTOR_NAME: dict[str, _SectorCategoryChoices] = {
    "Consumer Discretionary": _SectorCategoryChoices.CYCLICAL,
    "Financials": _SectorCategoryChoices.CYCLICAL,
    "Materials": _SectorCategoryChoices.CYCLICAL,
    "Real Estate": _SectorCategoryChoices.CYCLICAL,
    "Information Technology": _SectorCategoryChoices.SENSITIVE,
    "Communication Services": _SectorCategoryChoices.SENSITIVE,
    "Industrials": _SectorCategoryChoices.SENSITIVE,
    "Energy": _SectorCategoryChoices.SENSITIVE,
    "Consumer Staples": _SectorCategoryChoices.DEFENSIVE,
    "Health Care": _SectorCategoryChoices.DEFENSIVE,
    "Utilities": _SectorCategoryChoices.DEFENSIVE,
    # Clear non-GICS labels from some index-member catalogs.
    "Technology": _SectorCategoryChoices.SENSITIVE,
    "Healthcare": _SectorCategoryChoices.DEFENSIVE,
    "Information and Communications": _SectorCategoryChoices.SENSITIVE,
    "Capital Goods/Others": _SectorCategoryChoices.SENSITIVE,
}


class SectorTopEquityEntry(TypedDict):
    """One top equity contributor inside a sector day for LLM prompts."""

    company: str
    ticker: str
    weight: float
    daily_return: float
    contribution: float


class SectorContextEntry(TypedDict):
    """One equity-index sector aggregate for LLM prompts."""

    location: str
    equity_index: str
    sector: str
    category: str | None
    weight: float
    daily_return: float
    contribution: float
    top_equities: list[SectorTopEquityEntry]
    materiality: HistoricalMateriality | None


def _list_sector_context_locations() -> list[LocationChoices]:
    """Locations that have a mapped equity index for sector analysis."""
    return [
        location
        for location in (LocationChoices.US, LocationChoices.FR, LocationChoices.JP)
        if location in EQUITY_INDEX_BY_LOCATION
    ]


def _merge_top_equities_for_sector(
    subsector_moves: list[SubsectorDailyMove],
    *,
    top_count: int,
) -> list[SectorTopEquityEntry]:
    """Merge subsector top movers and keep the largest absolute contributors."""
    # Usage of dict: ticker -> best absolute-contribution mover seen in the sector.
    top_equity_by_ticker: dict[str, SectorTopEquityEntry] = {}
    for subsector_move in subsector_moves:
        for top_mover in subsector_move["top_movers"]:
            ticker: str = top_mover["ticker"]
            candidate: SectorTopEquityEntry = SectorTopEquityEntry(
                company=top_mover["company"],
                ticker=ticker,
                weight=top_mover["weight"],
                daily_return=top_mover["daily_return"],
                contribution=top_mover["contribution"],
            )
            existing: SectorTopEquityEntry | None = top_equity_by_ticker.get(ticker)
            if existing is None or abs(candidate["contribution"]) > abs(
                existing["contribution"]
            ):
                top_equity_by_ticker[ticker] = candidate
    top_equities: list[SectorTopEquityEntry] = list(top_equity_by_ticker.values())
    top_equities.sort(
        key=lambda equity: (-abs(equity["contribution"]), equity["company"])
    )
    # Prompt context keeps only the largest absolute contributors.
    return top_equities[:top_count]


class _SectorDailyReturn(NamedTuple):
    """One sector day's weight, daily return, and contribution."""

    weight: float
    daily_return: float
    contribution: float


def _aggregate_sector_daily_return(
    sector_moves: list[SubsectorDailyMove],
) -> _SectorDailyReturn | None:
    """Return weight, weight-weighted daily return, and contribution for a sector day."""
    weight: float = sum(move["weight"] for move in sector_moves)
    if weight == 0.0:
        return None
    weighted_return_sum: float = sum(
        move["weight"] * move["daily_return"] for move in sector_moves
    )
    contribution: float = sum(move["contribution"] for move in sector_moves)
    return _SectorDailyReturn(
        weight=weight,
        daily_return=weighted_return_sum / weight,
        contribution=contribution,
    )


def _build_sector_return_history_by_sector(
    *,
    equity_index: EquityIndexChoices,
    as_of: date,
) -> dict[str, list[float]]:
    """
    Build newest-first sector daily-return histories keyed by sector name.

    Each list includes the as-of return at index 0 when present.
    """
    history_start: date = as_of - timedelta(days=MATERIALITY_HISTORY_CALENDAR_DAYS)
    subsector_moves: list[SubsectorDailyMove] = (
        list_subsector_daily_moves_for_equity_index_in_date_range(
            equity_index=equity_index,
            start_date=history_start,
            end_date=as_of,
        )
    )
    # Usage of dict: (sector, ISO date) -> subsector moves.
    moves_by_sector_date: dict[tuple[str, str], list[SubsectorDailyMove]] = defaultdict(
        list
    )
    for subsector_move in subsector_moves:
        moves_by_sector_date[(subsector_move["sector"], subsector_move["date"])].append(
            subsector_move
        )

    # Usage of dict: sector -> newest-first daily returns.
    returns_by_sector: dict[str, list[float]] = defaultdict(list)
    sector_dates: dict[str, list[str]] = defaultdict(list)
    for sector, move_date in moves_by_sector_date:
        sector_dates[sector].append(move_date)
    for sector, dates in sector_dates.items():
        for move_date in sorted(set(dates), reverse=True):
            aggregated: _SectorDailyReturn | None = _aggregate_sector_daily_return(
                sector_moves=moves_by_sector_date[(sector, move_date)]
            )
            if aggregated is None:
                continue
            returns_by_sector[sector].append(aggregated.daily_return)
    return returns_by_sector


def _get_sector_context_entry(
    *,
    location: LocationChoices,
    equity_index: EquityIndexChoices,
    sector: str,
    sector_moves: list[SubsectorDailyMove],
    # Usage of dict: sector -> newest-first daily returns.
    returns_by_sector: dict[str, list[float]],
) -> SectorContextEntry | None:
    """Build one sector context entry, including materiality when the move is notable."""
    aggregated: _SectorDailyReturn | None = _aggregate_sector_daily_return(
        sector_moves=sector_moves
    )
    if aggregated is None:
        return None
    sector_category: _SectorCategoryChoices | None = (
        _SECTOR_CATEGORY_BY_SECTOR_NAME.get(sector)
    )
    sector_returns: list[float] = returns_by_sector.get(sector, [])
    # Newest-first history includes the as-of return at index 0, so the rest is prior history.
    historical_returns: list[float] = sector_returns[1:] if sector_returns else []
    materiality: HistoricalMateriality | None = get_historical_materiality_for_prompt(
        materiality=build_historical_materiality(
            current_change=aggregated.daily_return,
            historical_changes_newest_first=historical_returns,
            change_unit=MaterialityChangeUnit.PERCENT,
        )
    )
    return SectorContextEntry(
        location=location.value,
        equity_index=equity_index.value,
        sector=sector,
        category=(None if sector_category is None else sector_category.value),
        weight=aggregated.weight,
        daily_return=aggregated.daily_return,
        contribution=aggregated.contribution,
        top_equities=_merge_top_equities_for_sector(
            subsector_moves=sector_moves,
            top_count=SECTOR_CONTEXT_TOP_EQUITY_COUNT,
        ),
        materiality=materiality,
    )


def _build_sector_context_entries_for_location(
    location: LocationChoices,
    as_of: date,
) -> list[SectorContextEntry]:
    """Aggregate subsector day moves into sector context entries for one location."""
    equity_index: EquityIndexChoices = EQUITY_INDEX_BY_LOCATION[location]
    subsector_moves: list[SubsectorDailyMove] = (
        list_subsector_daily_moves_for_equity_index_on_date(
            equity_index=equity_index,
            target_date=as_of,
        )
    )
    returns_by_sector: dict[str, list[float]] = _build_sector_return_history_by_sector(
        equity_index=equity_index,
        as_of=as_of,
    )
    # Usage of dict: sector name -> subsector day moves in that sector.
    moves_by_sector: dict[str, list[SubsectorDailyMove]] = defaultdict(list)
    for subsector_move in subsector_moves:
        moves_by_sector[subsector_move["sector"]].append(subsector_move)

    sector_context_entries: list[SectorContextEntry] = []
    for sector, sector_moves in sorted(moves_by_sector.items()):
        sector_context_entry: SectorContextEntry | None = _get_sector_context_entry(
            location=location,
            equity_index=equity_index,
            sector=sector,
            sector_moves=sector_moves,
            returns_by_sector=returns_by_sector,
        )
        if sector_context_entry is None:
            continue
        sector_context_entries.append(sector_context_entry)
    sector_context_entries.sort(
        key=lambda entry: (-abs(entry["contribution"]), entry["sector"])
    )
    return sector_context_entries


def build_sector_context(as_of: date) -> list[SectorContextEntry]:
    """Sector aggregates with category and top equities for each mapped index on 'as_of'."""
    sector_context_entries: list[SectorContextEntry] = []
    for location in _list_sector_context_locations():
        sector_context_entries.extend(
            _build_sector_context_entries_for_location(location=location, as_of=as_of)
        )
    return sector_context_entries
