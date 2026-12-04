"""LLM market recap — market context (asset prices)."""

from datetime import date, timedelta
from typing import NamedTuple, TypedDict

from django.db.models import QuerySet

from core.services.calculations.time_series import (
    ValueChangeType,
    calculate_value_change,
)
from market_analysis.services.config import (
    MARKET_CONTEXT_IGNORE_MARKERS,
    MATERIALITY_HISTORY_CALENDAR_DAYS,
)
from market_analysis.services.llm_market_recap.market_technical import (
    HistoricalMateriality,
    MaterialityChangeUnit,
    build_historical_materiality,
    get_historical_materiality_for_prompt,
)
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceSourceChoices,
)


class MarketContextEntry(TypedDict):
    """Market context for one asset in LLM prompts."""

    short_name: str
    ticker: str | None
    asset_class: AssetClassChoices
    date: str  # ISO date string for the LLM/JSON boundary
    price: float
    source: PriceSourceChoices
    previous_date: str | None  # ISO date string for the LLM/JSON boundary
    previous_price: float | None
    # Session two steps before as-of (base for previous_change_dod*).
    previous_previous_date: str | None
    previous_previous_price: float | None
    change_dod: float | None
    change_dod_pct: float | None
    change_dod_bps: float | None
    change_dod_pts: float | None
    # DoD on previous_date (previous_price vs previous_previous_price).
    previous_change_dod: float | None
    previous_change_dod_pct: float | None
    previous_change_dod_bps: float | None
    previous_change_dod_pts: float | None
    change_wow_pct: float | None
    change_wow_bps: float | None
    change_wow_pts: float | None
    change_mom_pct: float | None
    change_mom_bps: float | None
    change_mom_pts: float | None
    # Historical materiality for the prompt (present only when is_material).
    materiality: HistoricalMateriality | None


class _MarketContextPeriodChanges(NamedTuple):
    """Holds DoD / prior-session DoD / WoW / MoM change metrics for one entry."""

    dod_absolute: float | None
    dod_percent: float | None
    dod_bps: float | None
    previous_dod_absolute: float | None
    previous_dod_percent: float | None
    previous_dod_bps: float | None
    wow_absolute: float | None
    wow_percent: float | None
    wow_bps: float | None
    mom_absolute: float | None
    mom_percent: float | None
    mom_bps: float | None


class _MarketContextComparisonPriceLevels(NamedTuple):
    """Holds as-of, prior, two-sessions-back, WoW, and MoM price levels."""

    as_of_price: MarketPriceModel
    as_of_level: float
    previous_price_entry: MarketPriceModel | None
    previous_price: float | None
    previous_previous_price_entry: MarketPriceModel | None
    previous_previous_price: float | None
    wow_price: float | None
    mom_price: float | None


class _MarketContextChangeFields(NamedTuple):
    """Holds recap-style DoD / prior DoD / WoW / MoM fields for one entry."""

    change_dod: float | None
    change_dod_pct: float | None
    change_dod_bps: float | None
    change_dod_pts: float | None
    previous_change_dod: float | None
    previous_change_dod_pct: float | None
    previous_change_dod_bps: float | None
    previous_change_dod_pts: float | None
    change_wow_pct: float | None
    change_wow_bps: float | None
    change_wow_pts: float | None
    change_mom_pct: float | None
    change_mom_bps: float | None
    change_mom_pts: float | None


class _CurrentAndHistoricalDodChanges(NamedTuple):
    """Holds the current DoD change and prior newest-first history."""

    current_change: float | None
    historical_changes_newest_first: list[float]


def _should_skip_asset_for_market_context(short_name: str | None) -> bool:
    """Return whether an asset short name is excluded from market LLM context."""
    short_name_upper: str = (short_name or "").upper()
    return any(marker in short_name_upper for marker in MARKET_CONTEXT_IGNORE_MARKERS)


def _list_asset_market_prices_in_window(
    asset: AssetModel,
    window_start: date,
    as_of: date,
) -> list[MarketPriceModel]:
    """List verified prices for one asset in the market-context lookback window."""
    return list(
        MarketPriceModel.objects.filter(
            asset=asset,
            date__gte=window_start,
            date__lte=as_of,
            price__isnull=False,
        ).order_by("-date")
    )


def _get_closest_as_of_price(
    market_prices: list[MarketPriceModel], as_of: date
) -> MarketPriceModel | None:
    """Return the newest price on or before 'as_of' (series newest-first)."""
    for market_price in market_prices:
        if market_price.date <= as_of:
            return market_price
    return None


def _get_market_context_comparison_price_levels(
    *,
    asset_short_name: str,
    market_prices: list[MarketPriceModel],
    wow_target: date,
    mom_target: date,
) -> _MarketContextComparisonPriceLevels:
    """Get as-of, prior, two-back, WoW, and MoM levels (newest-first series)."""
    # The series is newest-first by date, so index 0 is the as-of price.
    as_of_price: MarketPriceModel = market_prices[0]
    as_of_level: float | None = as_of_price.price
    if as_of_level is None:
        raise ValueError(
            f"Missing as-of price for asset {asset_short_name} "
            f"on {as_of_price.date.isoformat()}"
        )
    # Index 1 = prior session (DoD base); index 2 = session before that.
    previous_price_entry: MarketPriceModel | None = (
        market_prices[1] if len(market_prices) > 1 else None
    )
    previous_previous_price_entry: MarketPriceModel | None = (
        market_prices[2] if len(market_prices) > 2 else None
    )
    wow_price_entry: MarketPriceModel | None = _get_closest_as_of_price(
        market_prices=market_prices, as_of=wow_target
    )
    mom_price_entry: MarketPriceModel | None = _get_closest_as_of_price(
        market_prices=market_prices, as_of=mom_target
    )
    previous_price: float | None = (
        previous_price_entry.price if previous_price_entry else None
    )
    previous_previous_price: float | None = (
        previous_previous_price_entry.price if previous_previous_price_entry else None
    )
    wow_price: float | None = wow_price_entry.price if wow_price_entry else None
    mom_price: float | None = mom_price_entry.price if mom_price_entry else None
    return _MarketContextComparisonPriceLevels(
        as_of_price=as_of_price,
        as_of_level=as_of_level,
        previous_price_entry=previous_price_entry,
        previous_price=previous_price,
        previous_previous_price_entry=previous_previous_price_entry,
        previous_previous_price=previous_previous_price,
        wow_price=wow_price,
        mom_price=mom_price,
    )


class _LevelChangeValues(NamedTuple):
    """Holds absolute, percent, and bps change between two levels."""

    absolute: float | None
    percent: float | None
    bps: float | None


def _calculate_level_change_values(
    *,
    current: float | None,
    previous: float | None,
) -> _LevelChangeValues:
    """Compute absolute / percent / bps change for one level pair."""
    return _LevelChangeValues(
        absolute=calculate_value_change(
            current=current,
            previous=previous,
            value_change_type=ValueChangeType.ABSOLUTE,
        ),
        percent=calculate_value_change(
            current=current,
            previous=previous,
            value_change_type=ValueChangeType.PERCENT,
        ),
        bps=calculate_value_change(
            current=current,
            previous=previous,
            value_change_type=ValueChangeType.BPS,
        ),
    )


def _calculate_market_context_period_changes(
    as_of_price: float,
    previous_price: float | None,
    previous_previous_price: float | None,
    wow_price: float | None,
    mom_price: float | None,
) -> _MarketContextPeriodChanges:
    """Compute as-of DoD, prior-session DoD, WoW, and MoM for one price."""
    dod: _LevelChangeValues = _calculate_level_change_values(
        current=as_of_price, previous=previous_price
    )
    previous_dod: _LevelChangeValues = _calculate_level_change_values(
        current=previous_price, previous=previous_previous_price
    )
    wow: _LevelChangeValues = _calculate_level_change_values(
        current=as_of_price, previous=wow_price
    )
    mom: _LevelChangeValues = _calculate_level_change_values(
        current=as_of_price, previous=mom_price
    )
    return _MarketContextPeriodChanges(
        dod_absolute=dod.absolute,
        dod_percent=dod.percent,
        dod_bps=dod.bps,
        previous_dod_absolute=previous_dod.absolute,
        previous_dod_percent=previous_dod.percent,
        previous_dod_bps=previous_dod.bps,
        wow_absolute=wow.absolute,
        wow_percent=wow.percent,
        wow_bps=wow.bps,
        mom_absolute=mom.absolute,
        mom_percent=mom.percent,
        mom_bps=mom.bps,
    )


def _format_market_context_entry_changes(
    *,
    asset: AssetModel,
    period_changes: _MarketContextPeriodChanges,
) -> _MarketContextChangeFields:
    """Map period changes to recap-style DoD / prior DoD / WoW / MoM fields."""
    is_rates: bool = asset.asset_class == AssetClassChoices.RATES.value
    is_vol: bool = asset.asset_type == AssetTypeChoices.VOLATILITY_INDEX.value
    return _MarketContextChangeFields(
        change_dod=period_changes.dod_absolute,
        change_dod_pct=None if is_rates or is_vol else period_changes.dod_percent,
        change_dod_bps=period_changes.dod_bps if is_rates else None,
        change_dod_pts=period_changes.dod_absolute if is_vol else None,
        previous_change_dod=period_changes.previous_dod_absolute,
        previous_change_dod_pct=(
            None if is_rates or is_vol else period_changes.previous_dod_percent
        ),
        previous_change_dod_bps=(period_changes.previous_dod_bps if is_rates else None),
        previous_change_dod_pts=(
            period_changes.previous_dod_absolute if is_vol else None
        ),
        change_wow_pct=None if is_rates or is_vol else period_changes.wow_percent,
        change_wow_bps=period_changes.wow_bps if is_rates else None,
        change_wow_pts=period_changes.wow_absolute if is_vol else None,
        change_mom_pct=None if is_rates or is_vol else period_changes.mom_percent,
        change_mom_bps=period_changes.mom_bps if is_rates else None,
        change_mom_pts=period_changes.mom_absolute if is_vol else None,
    )


def _get_materiality_change_unit(asset: AssetModel) -> MaterialityChangeUnit:
    """Return the DoD unit used for historical materiality for one asset."""
    if asset.asset_class == AssetClassChoices.RATES.value:
        return MaterialityChangeUnit.BPS
    if asset.asset_type == AssetTypeChoices.VOLATILITY_INDEX.value:
        return MaterialityChangeUnit.PTS
    return MaterialityChangeUnit.PERCENT


def _list_historical_dod_changes_newest_first(
    *,
    market_prices: list[MarketPriceModel],
    change_unit: MaterialityChangeUnit,
) -> _CurrentAndHistoricalDodChanges:
    """
    Return current DoD change and prior DoD changes (newest first).

    'market_prices' is newest-first. The current observation is excluded from
    the historical list.
    """
    consecutive_changes: list[float] = []
    for price_index in range(len(market_prices) - 1):
        current_level: float | None = market_prices[price_index].price
        previous_level: float | None = market_prices[price_index + 1].price
        if current_level is None or previous_level is None:
            continue
        match change_unit:
            case MaterialityChangeUnit.PERCENT:
                if previous_level == 0.0:
                    continue
                consecutive_changes.append(
                    100.0 * (current_level / previous_level - 1.0)
                )
            case MaterialityChangeUnit.BPS:
                consecutive_changes.append(100.0 * (current_level - previous_level))
            case MaterialityChangeUnit.PTS:
                consecutive_changes.append(current_level - previous_level)
    if not consecutive_changes:
        return _CurrentAndHistoricalDodChanges(
            current_change=None,
            historical_changes_newest_first=[],
        )
    # Index 0 is the current session change; the rest are history.
    return _CurrentAndHistoricalDodChanges(
        current_change=consecutive_changes[0],
        historical_changes_newest_first=consecutive_changes[1:],
    )


def _assemble_market_context_entry(
    *,
    asset: AssetModel,
    comparison_levels: _MarketContextComparisonPriceLevels,
    change_fields: _MarketContextChangeFields,
    materiality: HistoricalMateriality | None,
) -> MarketContextEntry:
    """Assemble the TypedDict entry from levels and formatted change fields."""
    previous_price_entry: MarketPriceModel | None = (
        comparison_levels.previous_price_entry
    )
    previous_previous_price_entry: MarketPriceModel | None = (
        comparison_levels.previous_previous_price_entry
    )
    return MarketContextEntry(
        short_name=asset.short_name,
        ticker=asset.ticker,
        asset_class=AssetClassChoices(value=asset.asset_class),
        date=comparison_levels.as_of_price.date.isoformat(),
        price=comparison_levels.as_of_level,
        source=PriceSourceChoices(value=asset.source),
        previous_date=(
            previous_price_entry.date.isoformat() if previous_price_entry else None
        ),
        previous_price=comparison_levels.previous_price,
        previous_previous_date=(
            previous_previous_price_entry.date.isoformat()
            if previous_previous_price_entry
            else None
        ),
        previous_previous_price=comparison_levels.previous_previous_price,
        change_dod=change_fields.change_dod,
        change_dod_pct=change_fields.change_dod_pct,
        change_dod_bps=change_fields.change_dod_bps,
        change_dod_pts=change_fields.change_dod_pts,
        previous_change_dod=change_fields.previous_change_dod,
        previous_change_dod_pct=change_fields.previous_change_dod_pct,
        previous_change_dod_bps=change_fields.previous_change_dod_bps,
        previous_change_dod_pts=change_fields.previous_change_dod_pts,
        change_wow_pct=change_fields.change_wow_pct,
        change_wow_bps=change_fields.change_wow_bps,
        change_wow_pts=change_fields.change_wow_pts,
        change_mom_pct=change_fields.change_mom_pct,
        change_mom_bps=change_fields.change_mom_bps,
        change_mom_pts=change_fields.change_mom_pts,
        materiality=materiality,
    )


def _build_market_context_entry_for_asset(
    asset: AssetModel,
    market_prices: list[MarketPriceModel],
    wow_target: date,
    mom_target: date,
) -> MarketContextEntry:
    """Build one market-context entry with as-of and prior-session DoD / WoW / MoM."""
    comparison_levels: _MarketContextComparisonPriceLevels = (
        _get_market_context_comparison_price_levels(
            asset_short_name=asset.short_name,
            market_prices=market_prices,
            wow_target=wow_target,
            mom_target=mom_target,
        )
    )
    period_changes: _MarketContextPeriodChanges = (
        _calculate_market_context_period_changes(
            as_of_price=comparison_levels.as_of_level,
            previous_price=comparison_levels.previous_price,
            previous_previous_price=comparison_levels.previous_previous_price,
            wow_price=comparison_levels.wow_price,
            mom_price=comparison_levels.mom_price,
        )
    )
    change_fields: _MarketContextChangeFields = _format_market_context_entry_changes(
        asset=asset, period_changes=period_changes
    )
    change_unit: MaterialityChangeUnit = _get_materiality_change_unit(asset=asset)
    dod_changes: _CurrentAndHistoricalDodChanges = (
        _list_historical_dod_changes_newest_first(
            market_prices=market_prices,
            change_unit=change_unit,
        )
    )
    materiality: HistoricalMateriality | None = None
    if dod_changes.current_change is not None:
        materiality = get_historical_materiality_for_prompt(
            materiality=build_historical_materiality(
                current_change=dod_changes.current_change,
                historical_changes_newest_first=(
                    dod_changes.historical_changes_newest_first
                ),
                change_unit=change_unit,
            )
        )
    return _assemble_market_context_entry(
        asset=asset,
        comparison_levels=comparison_levels,
        change_fields=change_fields,
        materiality=materiality,
    )


def build_market_context(as_of: date) -> list[MarketContextEntry]:
    """Verified prices with DoD / WoW / MoM changes for the agent prompt."""
    # Materiality needs ~252 trading days; WoW/MoM still use the same series.
    window_start: date = as_of - timedelta(days=MATERIALITY_HISTORY_CALENDAR_DAYS)
    wow_target: date = as_of - timedelta(days=7)
    mom_target: date = as_of - timedelta(days=30)
    market_context: list[MarketContextEntry] = []
    assets: QuerySet[AssetModel] = AssetModel.objects.all().order_by(
        "asset_class", "short_name"
    )
    for asset in assets:
        if _should_skip_asset_for_market_context(short_name=asset.short_name):
            continue
        market_prices: list[MarketPriceModel] = _list_asset_market_prices_in_window(
            asset=asset, window_start=window_start, as_of=as_of
        )
        if not market_prices:
            continue
        market_context.append(
            _build_market_context_entry_for_asset(
                asset=asset,
                market_prices=market_prices,
                wow_target=wow_target,
                mom_target=mom_target,
            )
        )
    return market_context
