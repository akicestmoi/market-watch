"""LLM market recap — market context (asset prices and FX heatmap)."""

import math
from datetime import date, timedelta
from typing import NamedTuple, TypedDict

from django.db.models import QuerySet

from core.services.calculations.time_series import (
    ValueChangeType,
    calculate_value_change,
)
from core.services.calendar import get_previous_business_day
from data_visualization.services.config import FX_MATRIX_ORDER
from data_visualization.services.market_recap.prices import (
    FxMatrixEntry,
    get_fx_prices_matrix,
)
from market_analysis.services.config import (
    MARKET_CONTEXT_IGNORE_MARKERS,
    MAX_MARKET_CONTEXT_DAYS,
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
    change_dod: float | None
    change_dod_pct: float | None
    change_dod_bps: float | None
    change_dod_pts: float | None
    change_wow_pct: float | None
    change_wow_bps: float | None
    change_wow_pts: float | None
    change_mom_pct: float | None
    change_mom_bps: float | None
    change_mom_pts: float | None


class _MarketContextPeriodChanges(NamedTuple):
    """DoD / WoW / MoM change metrics for one market-context price entry."""

    dod_absolute: float | None
    dod_percent: float | None
    dod_bps: float | None
    wow_absolute: float | None
    wow_percent: float | None
    wow_bps: float | None
    mom_absolute: float | None
    mom_percent: float | None
    mom_bps: float | None


class _MarketContextComparisonPriceLevels(NamedTuple):
    """As-of, prior, WoW, and MoM price levels for one market-context entry."""

    as_of_price: MarketPriceModel
    as_of_level: float
    previous_price_entry: MarketPriceModel | None
    previous_price: float | None
    wow_price: float | None
    mom_price: float | None


class _MarketContextChangeFields(NamedTuple):
    """Recap-style DoD / WoW / MoM fields for one market-context entry."""

    change_dod: float | None
    change_dod_pct: float | None
    change_dod_bps: float | None
    change_dod_pts: float | None
    change_wow_pct: float | None
    change_wow_bps: float | None
    change_wow_pts: float | None
    change_mom_pct: float | None
    change_mom_bps: float | None
    change_mom_pts: float | None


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
    """Resolve as-of, prior, WoW, and MoM price levels from a newest-first series."""
    # The series is newest-first by date, so index 0 is the as-of price.
    as_of_price: MarketPriceModel = market_prices[0]
    as_of_level: float | None = as_of_price.price
    if as_of_level is None:
        raise ValueError(
            f"Missing as-of price for asset {asset_short_name} "
            f"on {as_of_price.date.isoformat()}"
        )
    # The series is newest-first, so index 1 is the prior session for DoD.
    previous_price_entry: MarketPriceModel | None = (
        market_prices[1] if len(market_prices) > 1 else None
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
    wow_price: float | None = wow_price_entry.price if wow_price_entry else None
    mom_price: float | None = mom_price_entry.price if mom_price_entry else None
    return _MarketContextComparisonPriceLevels(
        as_of_price=as_of_price,
        as_of_level=as_of_level,
        previous_price_entry=previous_price_entry,
        previous_price=previous_price,
        wow_price=wow_price,
        mom_price=mom_price,
    )


def _calculate_market_context_period_changes(
    as_of_price: float,
    previous_price: float | None,
    wow_price: float | None,
    mom_price: float | None,
) -> _MarketContextPeriodChanges:
    """Compute DoD / WoW / MoM changes for one as-of market price."""
    return _MarketContextPeriodChanges(
        dod_absolute=calculate_value_change(
            current=as_of_price,
            previous=previous_price,
            value_change_type=ValueChangeType.ABSOLUTE,
        ),
        dod_percent=calculate_value_change(
            current=as_of_price,
            previous=previous_price,
            value_change_type=ValueChangeType.PERCENT,
        ),
        dod_bps=calculate_value_change(
            current=as_of_price,
            previous=previous_price,
            value_change_type=ValueChangeType.BPS,
        ),
        wow_absolute=calculate_value_change(
            current=as_of_price,
            previous=wow_price,
            value_change_type=ValueChangeType.ABSOLUTE,
        ),
        wow_percent=calculate_value_change(
            current=as_of_price,
            previous=wow_price,
            value_change_type=ValueChangeType.PERCENT,
        ),
        wow_bps=calculate_value_change(
            current=as_of_price,
            previous=wow_price,
            value_change_type=ValueChangeType.BPS,
        ),
        mom_absolute=calculate_value_change(
            current=as_of_price,
            previous=mom_price,
            value_change_type=ValueChangeType.ABSOLUTE,
        ),
        mom_percent=calculate_value_change(
            current=as_of_price,
            previous=mom_price,
            value_change_type=ValueChangeType.PERCENT,
        ),
        mom_bps=calculate_value_change(
            current=as_of_price,
            previous=mom_price,
            value_change_type=ValueChangeType.BPS,
        ),
    )


def _format_market_context_entry_changes(
    *,
    asset: AssetModel,
    period_changes: _MarketContextPeriodChanges,
) -> _MarketContextChangeFields:
    """Map period changes to recap-style DoD / WoW / MoM fields for one asset."""
    is_rates: bool = asset.asset_class == AssetClassChoices.RATES.value
    is_vol: bool = asset.asset_type == AssetTypeChoices.VOLATILITY_INDEX.value
    return _MarketContextChangeFields(
        change_dod=period_changes.dod_absolute,
        change_dod_pct=None if is_rates or is_vol else period_changes.dod_percent,
        change_dod_bps=period_changes.dod_bps if is_rates else None,
        change_dod_pts=period_changes.dod_absolute if is_vol else None,
        change_wow_pct=None if is_rates or is_vol else period_changes.wow_percent,
        change_wow_bps=period_changes.wow_bps if is_rates else None,
        change_wow_pts=period_changes.wow_absolute if is_vol else None,
        change_mom_pct=None if is_rates or is_vol else period_changes.mom_percent,
        change_mom_bps=period_changes.mom_bps if is_rates else None,
        change_mom_pts=period_changes.mom_absolute if is_vol else None,
    )


def _build_market_context_entry_for_asset(
    asset: AssetModel,
    market_prices: list[MarketPriceModel],
    wow_target: date,
    mom_target: date,
) -> MarketContextEntry:
    """Build one market-context entry with DoD / WoW / MoM changes for an asset."""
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
            wow_price=comparison_levels.wow_price,
            mom_price=comparison_levels.mom_price,
        )
    )
    change_fields: _MarketContextChangeFields = _format_market_context_entry_changes(
        asset=asset, period_changes=period_changes
    )
    previous_price_entry: MarketPriceModel | None = (
        comparison_levels.previous_price_entry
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
        change_dod=change_fields.change_dod,
        change_dod_pct=change_fields.change_dod_pct,
        change_dod_bps=change_fields.change_dod_bps,
        change_dod_pts=change_fields.change_dod_pts,
        change_wow_pct=change_fields.change_wow_pct,
        change_wow_bps=change_fields.change_wow_bps,
        change_wow_pts=change_fields.change_wow_pts,
        change_mom_pct=change_fields.change_mom_pct,
        change_mom_bps=change_fields.change_mom_bps,
        change_mom_pts=change_fields.change_mom_pts,
    )


def build_market_context(as_of: date) -> list[MarketContextEntry]:
    """Verified prices with DoD / WoW / MoM changes for the agent prompt."""
    window_start: date = as_of - timedelta(days=MAX_MARKET_CONTEXT_DAYS)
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


class _FxCurrencyStrength(TypedDict):
    """Quadratic-mean (RMS) pairwise FX DoD % move for one currency vs the basket.

    Always non-negative: opposing peer moves do not cancel the way a signed
    arithmetic mean would. Direction still comes from the pairwise matrix.
    """

    currency: str
    rms_change_pct: float


class FxHeatmapContext(TypedDict):
    """FX heatmap (pairwise DoD %) plus per-currency RMS strength magnitude."""

    as_of: str
    previous_date: str
    currencies: list[str]
    matrix: list[FxMatrixEntry]
    currency_strength: list[_FxCurrencyStrength]


def _compute_fx_currency_strength(
    matrix: list[FxMatrixEntry],
) -> list[_FxCurrencyStrength]:
    """Quadratic mean (RMS) of off-diagonal pairwise % changes per base currency.

    'rms = sqrt(sum(x_i^2) / n)' so mixed-sign peer moves do not cancel.
    """
    strength_entries: list[_FxCurrencyStrength] = []
    for matrix_entry in matrix:
        base_currency: str = matrix_entry["currency"]
        pairwise_changes: list[float] = []
        for quote_currency in FX_MATRIX_ORDER:
            if quote_currency == base_currency:
                continue
            quote_change: float
            match quote_currency:
                case "EUR":
                    quote_change = matrix_entry["EUR"]
                case "USD":
                    quote_change = matrix_entry["USD"]
                case "GBP":
                    quote_change = matrix_entry["GBP"]
                case "JPY":
                    quote_change = matrix_entry["JPY"]
                case "CHF":
                    quote_change = matrix_entry["CHF"]
                case "AUD":
                    quote_change = matrix_entry["AUD"]
                case "CNY":
                    quote_change = matrix_entry["CNY"]
                case _:
                    continue
            pairwise_changes.append(quote_change)
        if not pairwise_changes:
            rms_change_pct: float = 0.0
        else:
            squared_sum: float = sum(change**2 for change in pairwise_changes)
            rms_change_pct = math.sqrt(squared_sum / len(pairwise_changes))
        strength_entries.append(
            _FxCurrencyStrength(
                currency=base_currency,
                rms_change_pct=round(number=rms_change_pct, ndigits=4),
            )
        )
    return strength_entries


def get_fx_heatmap_context(as_of: date) -> FxHeatmapContext:
    """FX heatmap DoD % matrix and RMS currency-move magnitude for LLM prompts."""
    previous_date: date = get_previous_business_day(as_of=as_of)
    matrix: list[FxMatrixEntry] = get_fx_prices_matrix(
        price_date=as_of, previous_price_date=previous_date
    )
    return FxHeatmapContext(
        as_of=as_of.isoformat(),
        previous_date=previous_date.isoformat(),
        currencies=list(FX_MATRIX_ORDER),
        matrix=matrix,
        currency_strength=_compute_fx_currency_strength(matrix=matrix),
    )
