"""Build and cache the market recap page display payload."""

from datetime import date
from typing import TypedDict

from pydantic import TypeAdapter

from data_visualization.services.cache import (
    MarketPriceDisplayCacheType,
    VisualizationPageCacheName,
    get_cached_visualization_page,
    set_cached_visualization_page,
)
from data_visualization.services.config import FX_MATRIX_ORDER
from data_visualization.services.market_recap.common import DayEventsLocationGroup
from data_visualization.services.market_recap.day_events_recap import (
    get_day_events_grouped_by_location,
)
from data_visualization.services.market_recap.fx_metrics import (
    FxCurrencyMetrics,
    list_fx_currency_metrics,
)
from data_visualization.services.market_recap.prices import (
    DisplayData,
    FxMatrixEntry,
    format_market_prices_for_recap_display,
    get_fx_prices_matrix,
)
from market_overview.models.market_prices import AssetClassChoices, MarketPriceModel


class MarketRecapDisplayPayload(TypedDict):
    """Heavy display fields for the market recap page."""

    data_to_display: list[DisplayData]
    left_asset_classes: list[str]
    right_asset_classes: list[str]
    fx_matrix: list[FxMatrixEntry]
    fx_matrix_order: list[str]
    fx_currency_metrics: list[FxCurrencyMetrics]
    day_events_by_location: list[DayEventsLocationGroup]


_RECAP_DISPLAY_ADAPTER: TypeAdapter[MarketRecapDisplayPayload] = TypeAdapter[
    MarketRecapDisplayPayload
](type=MarketRecapDisplayPayload)


def _build_market_recap_display_payload(
    *,
    reference_date: date,
    previous_date: date,
    reference_market_prices: list[MarketPriceModel],
    previous_market_prices: list[MarketPriceModel],
) -> MarketRecapDisplayPayload:
    """Assemble uncached market recap display fields from loaded prices."""
    left_asset_classes: list[str] = [
        str(AssetClassChoices.EQUITY_INDEX.label),
        str(AssetClassChoices.COMMODITIES.label),
        str(AssetClassChoices.FX.label),
        str(AssetClassChoices.CRYPTO.label),
        str(AssetClassChoices.OTHERS.label),
    ]
    right_asset_classes: list[str] = [
        str(AssetClassChoices.RATES.label),
    ]
    return MarketRecapDisplayPayload(
        data_to_display=format_market_prices_for_recap_display(
            reference_market_prices=reference_market_prices,
            previous_market_prices=previous_market_prices,
        ),
        left_asset_classes=left_asset_classes,
        right_asset_classes=right_asset_classes,
        fx_matrix=get_fx_prices_matrix(
            price_date=reference_date,
            previous_price_date=previous_date,
        ),
        fx_matrix_order=FX_MATRIX_ORDER,
        fx_currency_metrics=list_fx_currency_metrics(
            as_of=reference_date,
            previous_date=previous_date,
        ),
        day_events_by_location=get_day_events_grouped_by_location(
            event_date=reference_date
        ),
    )


def get_market_recap_page_payload(
    *,
    reference_date: date,
    previous_date: date,
    reference_market_prices: list[MarketPriceModel],
    previous_market_prices: list[MarketPriceModel],
) -> MarketRecapDisplayPayload:
    """Return market recap display payload, Redis-cached by reference and previous dates."""
    fingerprint: str = f"{reference_date.isoformat()}|{previous_date.isoformat()}"
    cached_payload: MarketRecapDisplayPayload | None = get_cached_visualization_page(
        cache_name=VisualizationPageCacheName.MARKET_PRICE_DISPLAY,
        fingerprint=fingerprint,
        adapter=_RECAP_DISPLAY_ADAPTER,
        cache_type=MarketPriceDisplayCacheType.RECAP,
    )
    if cached_payload is not None:
        return cached_payload

    display_payload: MarketRecapDisplayPayload = _build_market_recap_display_payload(
        reference_date=reference_date,
        previous_date=previous_date,
        reference_market_prices=reference_market_prices,
        previous_market_prices=previous_market_prices,
    )
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.MARKET_PRICE_DISPLAY,
        fingerprint=fingerprint,
        payload=display_payload,
        cache_type=MarketPriceDisplayCacheType.RECAP,
    )
    return display_payload
