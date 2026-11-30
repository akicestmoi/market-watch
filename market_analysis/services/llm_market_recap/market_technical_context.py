"""LLM market recap — equity-index market technical context."""

from datetime import date, timedelta
from enum import StrEnum
from typing import NamedTuple, TypedDict

from django.db.models import QuerySet

from core.services.calculations.time_series import (
    ValueChangeType,
    calculate_value_change,
)
from market_analysis.services.config import (
    MARKET_CONTEXT_IGNORE_MARKERS,
    MARKET_STREAK_LOOKBACK_SESSIONS,
    MARKET_STREAK_MIN_SESSIONS,
    MAX_MARKET_CONTEXT_DAYS,
)
from market_overview.models.market_prices import (
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
)


class MarketStreakDirection(StrEnum):
    """Signed direction of a consecutive same-sign DoD equity move."""

    BULLISH = "bullish"
    BEARISH = "bearish"


class MarketTechnicalContextEntry(TypedDict):
    """One equity-index streak long enough to flag retracement risk."""

    short_name: str
    ticker: str | None
    direction: str
    streak_sessions: int
    streak_return_pct: float
    as_of_date: str
    streak_start_date: str


def _should_skip_asset_for_market_technical_context(short_name: str | None) -> bool:
    """Return whether an asset short name is excluded from market technical context."""
    short_name_upper: str = (short_name or "").upper()
    return any(marker in short_name_upper for marker in MARKET_CONTEXT_IGNORE_MARKERS)


def _list_equity_index_prices_in_window(
    asset: AssetModel,
    window_start: date,
    as_of: date,
) -> list[MarketPriceModel]:
    """List verified prices for one equity index in the streak lookback window."""
    return list(
        MarketPriceModel.objects.filter(
            asset=asset,
            date__gte=window_start,
            date__lte=as_of,
            price__isnull=False,
        ).order_by("-date")
    )


def _sign_of_return(return_pct: float) -> int:
    """Return -1 / 0 / +1 for a percent return."""
    if return_pct > 0.0:
        return 1
    if return_pct < 0.0:
        return -1
    return 0


class _SameSignStreakWalk(NamedTuple):
    """How far a same-sign DoD walk reached on a newest-first price series."""

    streak_sign: int
    streak_sessions: int
    streak_start_index: int


def _walk_same_sign_streak(
    *,
    market_prices: list[MarketPriceModel],
    max_pairs: int,
) -> _SameSignStreakWalk | None:
    """Walk consecutive same-sign DoD moves from as-of back through 'max_pairs'."""
    first_return_pct: float | None = calculate_value_change(
        current=market_prices[0].price,
        previous=market_prices[1].price,
        value_change_type=ValueChangeType.PERCENT,
    )
    if first_return_pct is None:
        return None
    streak_sign: int = _sign_of_return(return_pct=first_return_pct)
    if streak_sign == 0:
        return None

    streak_sessions: int = 1
    streak_start_index: int = 1
    for pair_index in range(1, max_pairs):
        newer: MarketPriceModel = market_prices[pair_index]
        older: MarketPriceModel = market_prices[pair_index + 1]
        session_return_pct: float | None = calculate_value_change(
            current=newer.price,
            previous=older.price,
            value_change_type=ValueChangeType.PERCENT,
        )
        if session_return_pct is None:
            break
        if _sign_of_return(return_pct=session_return_pct) != streak_sign:
            break
        streak_sessions += 1
        streak_start_index = pair_index + 1
    return _SameSignStreakWalk(
        streak_sign=streak_sign,
        streak_sessions=streak_sessions,
        streak_start_index=streak_start_index,
    )


def _compute_equity_index_streak(
    *,
    asset: AssetModel,
    market_prices: list[MarketPriceModel],
) -> MarketTechnicalContextEntry | None:
    """Measure consecutive same-sign DoD moves on a newest-first price series.

    'streak_sessions' counts how many session closes moved in the same direction
    ending at as-of (e.g. 4 means four up days in a row). Flat days break the streak.
    """
    if len(market_prices) < 2:
        return None
    # Cap how far back we walk so a year-long grind does not dominate the prompt.
    max_pairs: int = min(MARKET_STREAK_LOOKBACK_SESSIONS, len(market_prices) - 1)
    streak_walk: _SameSignStreakWalk | None = _walk_same_sign_streak(
        market_prices=market_prices, max_pairs=max_pairs
    )
    if streak_walk is None:
        return None
    if streak_walk.streak_sessions < MARKET_STREAK_MIN_SESSIONS:
        return None
    streak_start_price: MarketPriceModel = market_prices[streak_walk.streak_start_index]
    if streak_start_price.price is None or market_prices[0].price is None:
        return None
    streak_return_pct: float | None = calculate_value_change(
        current=market_prices[0].price,
        previous=streak_start_price.price,
        value_change_type=ValueChangeType.PERCENT,
    )
    if streak_return_pct is None:
        return None
    direction: MarketStreakDirection = (
        MarketStreakDirection.BULLISH
        if streak_walk.streak_sign > 0
        else MarketStreakDirection.BEARISH
    )
    return MarketTechnicalContextEntry(
        short_name=asset.short_name,
        ticker=asset.ticker,
        direction=direction.value,
        streak_sessions=streak_walk.streak_sessions,
        streak_return_pct=streak_return_pct,
        as_of_date=market_prices[0].date.isoformat(),
        streak_start_date=streak_start_price.date.isoformat(),
    )


def build_market_technical_context(as_of: date) -> list[MarketTechnicalContextEntry]:
    """Build equity-index technical context for multi-day same-direction runs.

    Includes streaks of at least 'MARKET_STREAK_MIN_SESSIONS' so the recap can
    treat multi-day bullish/bearish runs as a plausible backdrop for position
    adjustment / partial retracement (skill §3c).
    """
    window_start: date = as_of - timedelta(days=MAX_MARKET_CONTEXT_DAYS)
    technical_entries: list[MarketTechnicalContextEntry] = []
    equity_indices: QuerySet[AssetModel] = AssetModel.objects.filter(
        asset_type=AssetTypeChoices.EQUITY_INDEX.value
    ).order_by("short_name")
    for asset in equity_indices:
        if _should_skip_asset_for_market_technical_context(short_name=asset.short_name):
            continue
        market_prices: list[MarketPriceModel] = _list_equity_index_prices_in_window(
            asset=asset, window_start=window_start, as_of=as_of
        )
        technical_entry: MarketTechnicalContextEntry | None = (
            _compute_equity_index_streak(asset=asset, market_prices=market_prices)
        )
        if technical_entry is not None:
            technical_entries.append(technical_entry)
    return technical_entries
