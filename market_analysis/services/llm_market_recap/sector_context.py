"""LLM market recap — sector analysis context with top equity movers."""

from collections import defaultdict
from datetime import date
from enum import StrEnum
from typing import TypedDict

from market_analysis.services.config import SECTOR_CONTEXT_TOP_EQUITY_COUNT
from market_overview.models.common import LocationChoices
from market_overview.services.config import EQUITY_INDEX_BY_LOCATION
from market_overview.services.sector_analysis import (
    SubsectorDailyMove,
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
    return top_equities[:top_count]


def _build_sector_context_entries_for_location(
    location: LocationChoices,
    as_of: date,
) -> list[SectorContextEntry]:
    """Aggregate subsector day moves into sector context entries for one location."""
    equity_index = EQUITY_INDEX_BY_LOCATION[location]
    subsector_moves: list[SubsectorDailyMove] = (
        list_subsector_daily_moves_for_equity_index_on_date(
            equity_index=equity_index,
            target_date=as_of,
        )
    )
    # Usage of dict: sector name -> subsector day moves in that sector.
    moves_by_sector: dict[str, list[SubsectorDailyMove]] = defaultdict(list)
    for subsector_move in subsector_moves:
        moves_by_sector[subsector_move["sector"]].append(subsector_move)

    sector_context_entries: list[SectorContextEntry] = []
    for sector, sector_moves in sorted(moves_by_sector.items()):
        weight: float = sum(move["weight"] for move in sector_moves)
        if weight == 0.0:
            continue
        weighted_return_sum: float = sum(
            move["weight"] * move["daily_return"] for move in sector_moves
        )
        contribution: float = sum(move["contribution"] for move in sector_moves)
        sector_category: _SectorCategoryChoices | None = (
            _SECTOR_CATEGORY_BY_SECTOR_NAME.get(sector)
        )
        sector_context_entries.append(
            SectorContextEntry(
                location=location.value,
                equity_index=equity_index.value,
                sector=sector,
                category=(None if sector_category is None else sector_category.value),
                weight=weight,
                daily_return=weighted_return_sum / weight,
                contribution=contribution,
                top_equities=_merge_top_equities_for_sector(
                    subsector_moves=sector_moves,
                    top_count=SECTOR_CONTEXT_TOP_EQUITY_COUNT,
                ),
            )
        )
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
