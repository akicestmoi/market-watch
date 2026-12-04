"""Deterministic 2s10s, 2s5s10s butterfly, and yield-curve shape labels."""

from datetime import date, timedelta
from enum import StrEnum
from typing import NamedTuple, TypedDict

from market_analysis.services.config import (
    MAX_MARKET_CONTEXT_DAYS,
    YIELD_CURVE_BUTTERFLY_MIN_ABS_CHANGE_BPS,
    YIELD_CURVE_SHAPE_MIN_ABS_CHANGE_BPS,
    YIELD_CURVE_SPREAD_CALLOUT_MIN_ABS_CHANGE_BPS,
)
from market_overview.models.market_prices import AssetModel, MarketPriceModel


class YieldCurveShapeLabel(StrEnum):
    """Bull/bear/twist steepening or flattening when the 2s10s move is material."""

    BULL_STEEPING = "bull_steepening"
    BULL_FLATTENING = "bull_flattening"
    BEAR_STEEPING = "bear_steepening"
    BEAR_FLATTENING = "bear_flattening"
    TWIST_STEEPING = "twist_steepening"
    TWIST_FLATTENING = "twist_flattening"


class YieldCurveContextEntry(TypedDict):
    """One sovereign curve snapshot for LLM prompts."""

    curve_key: str
    location: str
    yield_2y: float | None
    yield_5y: float | None
    yield_10y: float | None
    change_2y_bps: float | None
    change_5y_bps: float | None
    change_10y_bps: float | None
    spread_2s10s: float | None
    change_2s10s_bps: float | None
    report_2s10s: bool
    butterfly_2_5_10: float | None
    change_butterfly_bps: float | None
    report_butterfly: bool
    shape_label: str | None


class _YieldCurveTenorMap(NamedTuple):
    """Short names for the 2Y / 5Y / 10Y points on one curve."""

    curve_key: str
    location: str
    short_name_2y: str
    short_name_5y: str
    short_name_10y: str


_YIELD_CURVE_TENOR_MAPS: tuple[_YieldCurveTenorMap, ...] = (
    _YieldCurveTenorMap(
        curve_key="US",
        location="US",
        short_name_2y="UST2Y",
        short_name_5y="UST5Y",
        short_name_10y="UST10Y",
    ),
    _YieldCurveTenorMap(
        curve_key="DE",
        location="DE",
        short_name_2y="BUND2Y",
        short_name_5y="BUND5Y",
        short_name_10y="BUND10Y",
    ),
    _YieldCurveTenorMap(
        curve_key="FR",
        location="FR",
        short_name_2y="OAT2Y",
        short_name_5y="OAT5Y",
        short_name_10y="OAT10Y",
    ),
    _YieldCurveTenorMap(
        curve_key="JP",
        location="JP",
        short_name_2y="JGB2Y",
        short_name_5y="JGB5Y",
        short_name_10y="JGB10Y",
    ),
)


class _YieldAndDodChangeBps(NamedTuple):
    """Holds an as-of yield level plus its DoD change in basis points."""

    yield_level: float | None
    change_bps: float | None


def _get_yield_and_dod_bps(
    *,
    # Usage of dict: short_name -> newest-first MarketPrice rows.
    prices_by_short_name: dict[str, list[MarketPriceModel]],
    short_name: str,
) -> _YieldAndDodChangeBps:
    """Return as-of yield level and DoD change in bps for one tenor."""
    market_prices: list[MarketPriceModel] = prices_by_short_name.get(short_name, [])
    if not market_prices:
        return _YieldAndDodChangeBps(yield_level=None, change_bps=None)
    # Newest-first series: index 0 is as-of.
    as_of_price: float | None = market_prices[0].price
    if as_of_price is None:
        return _YieldAndDodChangeBps(yield_level=None, change_bps=None)
    # Index 1 is the previous stored session in that newest-first series.
    if len(market_prices) < 2 or market_prices[1].price is None:
        return _YieldAndDodChangeBps(yield_level=as_of_price, change_bps=None)
    previous_price: float = market_prices[1].price
    # Yields are stored in percent; DoD bps = 100 * level change.
    change_bps: float = 100.0 * (as_of_price - previous_price)
    return _YieldAndDodChangeBps(yield_level=as_of_price, change_bps=change_bps)


def classify_yield_curve_shape(
    *,
    change_2y_bps: float,
    change_10y_bps: float,
    change_2s10s_bps: float,
    min_abs_shape_change_bps: float = YIELD_CURVE_SHAPE_MIN_ABS_CHANGE_BPS,
) -> YieldCurveShapeLabel | None:
    """
    Classify bull/bear/twist steepening or flattening from 2Y and 10Y DoD moves.

    Requires '|change_2s10s| >= threshold'. Spread = y10 - y2 so
    'change_2s10s = change_10y - change_2y'.
    """
    if abs(change_2s10s_bps) < min_abs_shape_change_bps:
        return None

    opposite_directions: bool = (change_2y_bps > 0.0 and change_10y_bps < 0.0) or (
        change_2y_bps < 0.0 and change_10y_bps > 0.0
    )
    if opposite_directions:
        if change_2s10s_bps > 0.0:
            return YieldCurveShapeLabel.TWIST_STEEPING
        return YieldCurveShapeLabel.TWIST_FLATTENING

    both_non_positive: bool = change_2y_bps <= 0.0 and change_10y_bps <= 0.0
    both_non_negative: bool = change_2y_bps >= 0.0 and change_10y_bps >= 0.0
    if both_non_positive and not (change_2y_bps == 0.0 and change_10y_bps == 0.0):
        # Bull: yields fall (or one end unchanged). Steepening when short falls more.
        if change_2s10s_bps > 0.0:
            return YieldCurveShapeLabel.BULL_STEEPING
        return YieldCurveShapeLabel.BULL_FLATTENING
    if both_non_negative and not (change_2y_bps == 0.0 and change_10y_bps == 0.0):
        # Bear: yields rise (or one end unchanged). Steepening when long rises more.
        if change_2s10s_bps > 0.0:
            return YieldCurveShapeLabel.BEAR_STEEPING
        return YieldCurveShapeLabel.BEAR_FLATTENING
    return None


class _YieldCurveShapeMetrics(NamedTuple):
    """2s10s, butterfly, and shape fields for one curve snapshot."""

    spread_2s10s: float | None
    change_2s10s_bps: float | None
    butterfly_2_5_10: float | None
    change_butterfly_bps: float | None
    shape_label: str | None
    report_2s10s: bool
    report_butterfly: bool


def _get_yield_curve_shape_metrics(
    *,
    yield_2y: float | None,
    yield_5y: float | None,
    yield_10y: float | None,
    change_2y_bps: float | None,
    change_5y_bps: float | None,
    change_10y_bps: float | None,
) -> _YieldCurveShapeMetrics:
    """Derive 2s10s, butterfly, and the shape label from the three tenors."""
    spread_2s10s: float | None = None
    change_2s10s_bps: float | None = None
    if yield_2y is not None and yield_10y is not None:
        spread_2s10s = yield_10y - yield_2y
    if change_2y_bps is not None and change_10y_bps is not None:
        change_2s10s_bps = change_10y_bps - change_2y_bps
    butterfly_2_5_10: float | None = None
    change_butterfly_bps: float | None = None
    if yield_2y is not None and yield_5y is not None and yield_10y is not None:
        butterfly_2_5_10 = 2.0 * yield_5y - yield_2y - yield_10y
    if (
        change_2y_bps is not None
        and change_5y_bps is not None
        and change_10y_bps is not None
    ):
        change_butterfly_bps = 2.0 * change_5y_bps - change_2y_bps - change_10y_bps
    shape_label: str | None = None
    if (
        change_2y_bps is not None
        and change_10y_bps is not None
        and change_2s10s_bps is not None
    ):
        classified: YieldCurveShapeLabel | None = classify_yield_curve_shape(
            change_2y_bps=change_2y_bps,
            change_10y_bps=change_10y_bps,
            change_2s10s_bps=change_2s10s_bps,
        )
        shape_label = None if classified is None else classified.value
    report_2s10s: bool = (
        change_2s10s_bps is not None
        and abs(change_2s10s_bps) >= YIELD_CURVE_SPREAD_CALLOUT_MIN_ABS_CHANGE_BPS
    )
    report_butterfly: bool = (
        change_butterfly_bps is not None
        and abs(change_butterfly_bps) >= YIELD_CURVE_BUTTERFLY_MIN_ABS_CHANGE_BPS
    )
    return _YieldCurveShapeMetrics(
        spread_2s10s=spread_2s10s,
        change_2s10s_bps=change_2s10s_bps,
        butterfly_2_5_10=butterfly_2_5_10,
        change_butterfly_bps=change_butterfly_bps,
        shape_label=shape_label,
        report_2s10s=report_2s10s,
        report_butterfly=report_butterfly,
    )


def _build_yield_curve_context_entry(
    *,
    tenor_map: _YieldCurveTenorMap,
    # Usage of dict: short_name -> newest-first MarketPrice rows.
    prices_by_short_name: dict[str, list[MarketPriceModel]],
) -> YieldCurveContextEntry | None:
    """Build one curve entry when at least one tenor is present."""
    yield_2y, change_2y_bps = _get_yield_and_dod_bps(
        prices_by_short_name=prices_by_short_name,
        short_name=tenor_map.short_name_2y,
    )
    yield_5y, change_5y_bps = _get_yield_and_dod_bps(
        prices_by_short_name=prices_by_short_name,
        short_name=tenor_map.short_name_5y,
    )
    yield_10y, change_10y_bps = _get_yield_and_dod_bps(
        prices_by_short_name=prices_by_short_name,
        short_name=tenor_map.short_name_10y,
    )
    if yield_2y is None and yield_5y is None and yield_10y is None:
        return None
    shape_metrics: _YieldCurveShapeMetrics = _get_yield_curve_shape_metrics(
        yield_2y=yield_2y,
        yield_5y=yield_5y,
        yield_10y=yield_10y,
        change_2y_bps=change_2y_bps,
        change_5y_bps=change_5y_bps,
        change_10y_bps=change_10y_bps,
    )
    return YieldCurveContextEntry(
        curve_key=tenor_map.curve_key,
        location=tenor_map.location,
        yield_2y=yield_2y,
        yield_5y=yield_5y,
        yield_10y=yield_10y,
        change_2y_bps=change_2y_bps,
        change_5y_bps=change_5y_bps,
        change_10y_bps=change_10y_bps,
        spread_2s10s=shape_metrics.spread_2s10s,
        change_2s10s_bps=shape_metrics.change_2s10s_bps,
        report_2s10s=shape_metrics.report_2s10s,
        butterfly_2_5_10=shape_metrics.butterfly_2_5_10,
        change_butterfly_bps=shape_metrics.change_butterfly_bps,
        report_butterfly=shape_metrics.report_butterfly,
        shape_label=shape_metrics.shape_label,
    )


def build_yield_curve_context(as_of: date) -> list[YieldCurveContextEntry]:
    """Build 2s10s / butterfly / shape context for US, DE, FR, and JP curves."""
    short_names: list[str] = []
    for tenor_map in _YIELD_CURVE_TENOR_MAPS:
        short_names.extend(
            [
                tenor_map.short_name_2y,
                tenor_map.short_name_5y,
                tenor_map.short_name_10y,
            ]
        )
    window_start: date = as_of - timedelta(days=MAX_MARKET_CONTEXT_DAYS)
    assets: list[AssetModel] = list(
        AssetModel.objects.filter(short_name__in=short_names)
    )
    # Usage of dict: short_name -> asset id.
    asset_id_by_short_name: dict[str, int] = {
        asset.short_name: asset.pk for asset in assets
    }
    # Usage of dict: short_name -> newest-first prices.
    prices_by_short_name: dict[str, list[MarketPriceModel]] = {
        short_name: [] for short_name in short_names
    }
    if asset_id_by_short_name:
        # Usage of dict: asset id -> short_name.
        short_name_by_asset_id: dict[int, str] = {
            asset_id: short_name
            for short_name, asset_id in asset_id_by_short_name.items()
        }
        for market_price in (
            MarketPriceModel.objects.filter(
                asset_id__in=list(asset_id_by_short_name.values()),
                date__gte=window_start,
                date__lte=as_of,
                price__isnull=False,
            )
            .select_related("asset")
            .order_by("asset_id", "-date")
        ):
            market_asset: AssetModel = market_price.asset
            short_name: str = short_name_by_asset_id[market_asset.pk]
            prices_by_short_name[short_name].append(market_price)

    curve_entries: list[YieldCurveContextEntry] = []
    for tenor_map in _YIELD_CURVE_TENOR_MAPS:
        curve_entry: YieldCurveContextEntry | None = _build_yield_curve_context_entry(
            tenor_map=tenor_map,
            prices_by_short_name=prices_by_short_name,
        )
        if curve_entry is not None:
            curve_entries.append(curve_entry)
    return curve_entries
