"""LLM market recap — sector day aggregates and investment-strategy time series."""

from collections import defaultdict
from datetime import date, timedelta
from typing import NamedTuple, TypedDict

from core.models import LocationChoices
from llm_analysis.services.config import (
    MATERIALITY_HISTORY_CALENDAR_DAYS,
    SECTOR_CONTEXT_TOP_EQUITY_COUNT,
)
from llm_analysis.services.market_analysis.context.statistics import (
    HistoricalMateriality,
    MaterialityChangeUnit,
    build_historical_materiality,
    get_historical_materiality_for_prompt,
)
from market_overview.models.common import EquityIndexChoices
from market_overview.services.config import (
    EQUITY_INDEX_BY_LOCATION,
    INVESTMENT_STRATEGY_DISPLAY_ORDER,
    EquitySectorChoices,
    InvestmentStrategyChoices,
)
from market_overview.services.sector_analysis import (
    SubsectorDailyMove,
    get_investment_strategy_for_equity_activity,
    list_subsector_daily_moves_for_equity_index_in_date_range,
    list_subsector_daily_moves_for_equity_index_on_date,
)


def _list_sector_context_locations() -> list[LocationChoices]:
    """Locations that have a mapped equity index for sector analysis."""
    return [
        location
        for location in LocationChoices.main_coverage()
        if location in EQUITY_INDEX_BY_LOCATION
    ]


class SectorTopEquityEntry(TypedDict):
    """One top equity contributor inside a sector day for LLM prompts."""

    company: str
    ticker: str
    weight: float
    daily_return: float
    contribution: float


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


class _DailyMoveSummary(NamedTuple):
    """One day's weight, weight-weighted daily return, and contribution."""

    weight: float
    daily_return: float
    contribution: float


def _aggregate_daily_move_summary(
    moves: list[SubsectorDailyMove],
) -> _DailyMoveSummary | None:
    """Return weight, weight-weighted daily return, and contribution for a move group."""
    weight: float = sum(move["weight"] for move in moves)
    if weight == 0.0:
        return None
    weighted_return_sum: float = sum(
        move["weight"] * move["daily_return"] for move in moves
    )
    contribution: float = sum(move["contribution"] for move in moves)
    return _DailyMoveSummary(
        weight=weight,
        daily_return=weighted_return_sum / weight,
        contribution=contribution,
    )


class _SectorDailyReturnHistory(NamedTuple):
    """Newest-first daily returns for one sector; index 0 is the as-of session."""

    sector: EquitySectorChoices
    daily_returns: list[float]


def _list_sector_daily_return_histories(
    *,
    equity_index: EquityIndexChoices,
    as_of: date,
) -> list[_SectorDailyReturnHistory]:
    """Return newest-first sector daily-return histories for the materiality window."""
    history_start: date = as_of - timedelta(days=MATERIALITY_HISTORY_CALENDAR_DAYS)
    subsector_moves: list[SubsectorDailyMove] = (
        list_subsector_daily_moves_for_equity_index_in_date_range(
            equity_index=equity_index,
            start_date=history_start,
            end_date=as_of,
        )
    )
    # Usage of dict: ISO date -> that day's subsector moves.
    moves_by_date: dict[str, list[SubsectorDailyMove]] = defaultdict(list)
    for subsector_move in subsector_moves:
        moves_by_date[subsector_move["date"]].append(subsector_move)

    # Usage of dict: sector -> newest-first daily returns while folding history dates.
    daily_returns_by_sector: dict[EquitySectorChoices, list[float]] = defaultdict(list)
    for history_date in sorted(moves_by_date, reverse=True):
        day_moves: list[SubsectorDailyMove] = moves_by_date[history_date]
        # Usage of dict: sector -> that sector's subsector moves on history_date.
        moves_by_sector: dict[EquitySectorChoices, list[SubsectorDailyMove]] = (
            defaultdict(list)
        )
        for subsector_move in day_moves:
            moves_by_sector[subsector_move["sector"]].append(subsector_move)
        for sector, sector_moves in moves_by_sector.items():
            aggregated: _DailyMoveSummary | None = _aggregate_daily_move_summary(
                moves=sector_moves
            )
            if aggregated is None:
                continue
            daily_returns_by_sector[sector].append(aggregated.daily_return)
    return [
        _SectorDailyReturnHistory(
            sector=sector,
            daily_returns=daily_returns,
        )
        for sector, daily_returns in daily_returns_by_sector.items()
    ]


def _get_daily_returns_for_sector(
    *,
    sector_return_histories: list[_SectorDailyReturnHistory],
    sector: EquitySectorChoices,
) -> list[float]:
    """Return the newest-first daily returns for one sector, or an empty list."""
    for sector_return_history in sector_return_histories:
        if sector_return_history.sector == sector:
            return sector_return_history.daily_returns
    return []


class SectorContextEntry(TypedDict):
    """One equity-index sector aggregate for LLM prompts."""

    location: LocationChoices
    equity_index: EquityIndexChoices
    sector: EquitySectorChoices
    weight: float
    daily_return: float
    contribution: float
    top_equities: list[SectorTopEquityEntry]
    materiality: HistoricalMateriality | None


def _get_sector_context_entry(
    *,
    location: LocationChoices,
    equity_index: EquityIndexChoices,
    sector: EquitySectorChoices,
    sector_moves: list[SubsectorDailyMove],
    sector_return_histories: list[_SectorDailyReturnHistory],
) -> SectorContextEntry | None:
    """Build one sector context entry, including materiality when the move is notable."""
    aggregated: _DailyMoveSummary | None = _aggregate_daily_move_summary(
        moves=sector_moves
    )
    if aggregated is None:
        return None
    sector_returns: list[float] = _get_daily_returns_for_sector(
        sector_return_histories=sector_return_histories,
        sector=sector,
    )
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
        location=location,
        equity_index=equity_index,
        sector=sector,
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
    sector_return_histories: list[_SectorDailyReturnHistory] = (
        _list_sector_daily_return_histories(
            equity_index=equity_index,
            as_of=as_of,
        )
    )
    # Usage of dict: sector -> subsector day moves in that sector.
    moves_by_sector: dict[EquitySectorChoices, list[SubsectorDailyMove]] = defaultdict(
        list
    )
    for subsector_move in subsector_moves:
        moves_by_sector[subsector_move["sector"]].append(subsector_move)

    sector_context_entries: list[SectorContextEntry] = []
    for sector, sector_moves in sorted(
        moves_by_sector.items(),
        key=lambda item: item[0].value,
    ):
        sector_context_entry: SectorContextEntry | None = _get_sector_context_entry(
            location=location,
            equity_index=equity_index,
            sector=sector,
            sector_moves=sector_moves,
            sector_return_histories=sector_return_histories,
        )
        if sector_context_entry is None:
            continue
        sector_context_entries.append(sector_context_entry)
    sector_context_entries.sort(
        key=lambda entry: (-abs(entry["contribution"]), entry["sector"].value)
    )
    return sector_context_entries


def build_sector_context(as_of: date) -> list[SectorContextEntry]:
    """Sector aggregates with top equities for each mapped index on 'as_of'."""
    sector_context_entries: list[SectorContextEntry] = []
    for location in _list_sector_context_locations():
        sector_context_entries.extend(
            _build_sector_context_entries_for_location(location=location, as_of=as_of)
        )
    return sector_context_entries


class InvestmentStrategyContextEntry(TypedDict):
    """One investment-strategy series for LLM prompts."""

    location: LocationChoices
    equity_index: EquityIndexChoices
    strategy: InvestmentStrategyChoices
    weight: float
    daily_return: float
    contribution: float
    # Newest-first daily returns; index 0 is the as-of session.
    daily_returns: list[float]
    materiality: HistoricalMateriality | None


class _StrategySubsectorMoves(NamedTuple):
    """Subsector day moves rolled into one investment strategy."""

    strategy: InvestmentStrategyChoices
    subsector_moves: list[SubsectorDailyMove]


def _list_subsector_moves_by_investment_strategy(
    *,
    subsector_moves: list[SubsectorDailyMove],
    equity_index: EquityIndexChoices,
) -> list[_StrategySubsectorMoves]:
    """Group subsector moves by investment strategy in display order."""
    # Usage of dict: strategy -> that strategy's subsector moves while grouping.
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
    return [
        _StrategySubsectorMoves(
            strategy=strategy,
            subsector_moves=moves_by_strategy[strategy],
        )
        for strategy in INVESTMENT_STRATEGY_DISPLAY_ORDER
        if strategy in moves_by_strategy
    ]


def _get_subsector_moves_for_strategy(
    *,
    strategy_subsector_moves: list[_StrategySubsectorMoves],
    strategy: InvestmentStrategyChoices,
) -> list[SubsectorDailyMove]:
    """Return the subsector moves for one strategy, or an empty list."""
    for strategy_group in strategy_subsector_moves:
        if strategy_group.strategy == strategy:
            return strategy_group.subsector_moves
    return []


class _StrategyDailyReturnHistory(NamedTuple):
    """Newest-first daily returns for one strategy; index 0 is the as-of session."""

    strategy: InvestmentStrategyChoices
    daily_returns: list[float]


def _list_strategy_daily_return_histories(
    *,
    equity_index: EquityIndexChoices,
    as_of: date,
) -> list[_StrategyDailyReturnHistory]:
    """Return newest-first strategy daily-return histories for the materiality window."""
    history_start: date = as_of - timedelta(days=MATERIALITY_HISTORY_CALENDAR_DAYS)
    subsector_moves: list[SubsectorDailyMove] = (
        list_subsector_daily_moves_for_equity_index_in_date_range(
            equity_index=equity_index,
            start_date=history_start,
            end_date=as_of,
        )
    )
    # Usage of dict: ISO date -> that day's subsector moves.
    moves_by_date: dict[str, list[SubsectorDailyMove]] = defaultdict(list)
    for subsector_move in subsector_moves:
        moves_by_date[subsector_move["date"]].append(subsector_move)

    # Usage of dict: strategy -> newest-first daily returns while folding history dates.
    daily_returns_by_strategy: dict[InvestmentStrategyChoices, list[float]] = (
        defaultdict(list)
    )
    for history_date in sorted(moves_by_date, reverse=True):
        day_moves: list[SubsectorDailyMove] = moves_by_date[history_date]
        for strategy_group in _list_subsector_moves_by_investment_strategy(
            subsector_moves=day_moves,
            equity_index=equity_index,
        ):
            aggregated: _DailyMoveSummary | None = _aggregate_daily_move_summary(
                moves=strategy_group.subsector_moves
            )
            if aggregated is None:
                continue
            daily_returns_by_strategy[strategy_group.strategy].append(
                aggregated.daily_return
            )
    return [
        _StrategyDailyReturnHistory(
            strategy=strategy,
            daily_returns=daily_returns_by_strategy[strategy],
        )
        for strategy in INVESTMENT_STRATEGY_DISPLAY_ORDER
        if strategy in daily_returns_by_strategy
    ]


def _get_daily_returns_for_strategy(
    *,
    strategy_return_histories: list[_StrategyDailyReturnHistory],
    strategy: InvestmentStrategyChoices,
) -> list[float]:
    """Return the newest-first daily returns for one strategy, or an empty list."""
    for strategy_return_history in strategy_return_histories:
        if strategy_return_history.strategy == strategy:
            return strategy_return_history.daily_returns
    return []


def _get_investment_strategy_context_entry(
    *,
    location: LocationChoices,
    equity_index: EquityIndexChoices,
    strategy: InvestmentStrategyChoices,
    strategy_moves: list[SubsectorDailyMove],
    strategy_return_histories: list[_StrategyDailyReturnHistory],
) -> InvestmentStrategyContextEntry | None:
    """Build one strategy context entry, including materiality when the move is notable."""
    aggregated: _DailyMoveSummary | None = _aggregate_daily_move_summary(
        moves=strategy_moves
    )
    if aggregated is None:
        return None
    strategy_returns: list[float] = _get_daily_returns_for_strategy(
        strategy_return_histories=strategy_return_histories,
        strategy=strategy,
    )
    # Newest-first history includes the as-of return at index 0.
    historical_returns: list[float] = strategy_returns[1:] if strategy_returns else []
    materiality: HistoricalMateriality | None = get_historical_materiality_for_prompt(
        materiality=build_historical_materiality(
            current_change=aggregated.daily_return,
            historical_changes_newest_first=historical_returns,
            change_unit=MaterialityChangeUnit.PERCENT,
        )
    )
    return InvestmentStrategyContextEntry(
        location=location,
        equity_index=equity_index,
        strategy=strategy,
        weight=aggregated.weight,
        daily_return=aggregated.daily_return,
        contribution=aggregated.contribution,
        daily_returns=strategy_returns,
        materiality=materiality,
    )


def _build_investment_strategy_context_entries_for_location(
    location: LocationChoices,
    as_of: date,
) -> list[InvestmentStrategyContextEntry]:
    """Build as-of strategy slices with return history for one location."""
    equity_index: EquityIndexChoices = EQUITY_INDEX_BY_LOCATION[location]
    subsector_moves: list[SubsectorDailyMove] = (
        list_subsector_daily_moves_for_equity_index_on_date(
            equity_index=equity_index,
            target_date=as_of,
        )
    )
    strategy_subsector_moves: list[_StrategySubsectorMoves] = (
        _list_subsector_moves_by_investment_strategy(
            subsector_moves=subsector_moves,
            equity_index=equity_index,
        )
    )
    strategy_return_histories: list[_StrategyDailyReturnHistory] = (
        _list_strategy_daily_return_histories(
            equity_index=equity_index,
            as_of=as_of,
        )
    )

    strategy_context_entries: list[InvestmentStrategyContextEntry] = []
    for strategy in INVESTMENT_STRATEGY_DISPLAY_ORDER:
        strategy_moves: list[SubsectorDailyMove] = _get_subsector_moves_for_strategy(
            strategy_subsector_moves=strategy_subsector_moves,
            strategy=strategy,
        )
        if not strategy_moves:
            continue
        strategy_context_entry: InvestmentStrategyContextEntry | None = (
            _get_investment_strategy_context_entry(
                location=location,
                equity_index=equity_index,
                strategy=strategy,
                strategy_moves=strategy_moves,
                strategy_return_histories=strategy_return_histories,
            )
        )
        if strategy_context_entry is None:
            continue
        strategy_context_entries.append(strategy_context_entry)
    return strategy_context_entries


def build_investment_strategy_context(
    as_of: date,
) -> list[InvestmentStrategyContextEntry]:
    """Investment-strategy day moves and return histories for each mapped index."""
    strategy_context_entries: list[InvestmentStrategyContextEntry] = []
    for location in _list_sector_context_locations():
        strategy_context_entries.extend(
            _build_investment_strategy_context_entries_for_location(
                location=location,
                as_of=as_of,
            )
        )
    return strategy_context_entries
