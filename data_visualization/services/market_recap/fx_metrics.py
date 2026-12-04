"""FX currency peer-basket metrics from stored spot prices."""

from datetime import date
from typing import TypedDict

from core.services.calculations.fx_metrics import (
    FxCurrencyMetrics as FxCurrencyBasketMetrics,
)
from core.services.calculations.fx_metrics import (
    calculate_fx_currency_metrics,
    calculate_log_return_pct,
    get_empty_fx_currency_metrics,
)
from data_visualization.services.config import FX_MATRIX_ORDER
from market_overview.models.market_prices import (
    AssetTypeChoices,
    MarketPriceModel,
)


class FxCurrencyMetrics(TypedDict):
    """Log-return FX metrics for one currency vs the fixed peer basket."""

    currency: str
    peer_count: int
    signed_strength: float | None
    rms_log: float | None
    dispersion: float | None
    directional_coherence: float | None
    matrix_complete: bool


def _lookup_fx_pair_price(
    *,
    # Usage of dict: FX pair short_name -> positive spot level for one date.
    prices_by_pair: dict[str, float],
    pair: str,
) -> float | None:
    """Return a stored FX pair level when present and positive."""
    price: float | None = prices_by_pair.get(pair)
    if price is None or price <= 0.0:
        return None
    return price


def _get_fx_pair_level(
    *,
    # Usage of dict: FX pair short_name -> positive spot level for one date.
    prices_by_pair: dict[str, float],
    base_currency: str,
    quote_currency: str,
) -> float | None:
    """Return units of quote per unit of base, or None when the pair is missing."""
    if base_currency == quote_currency:
        return None
    direct_price: float | None = _lookup_fx_pair_price(
        prices_by_pair=prices_by_pair,
        pair=f"{base_currency}{quote_currency}",
    )
    if direct_price is not None:
        return direct_price
    inverted_price: float | None = _lookup_fx_pair_price(
        prices_by_pair=prices_by_pair,
        pair=f"{quote_currency}{base_currency}",
    )
    if inverted_price is not None:
        return 1.0 / inverted_price
    return None


def _list_bilateral_log_returns_for_currency(
    *,
    base_currency: str,
    # Usage of dict: FX pair short_name -> positive spot level.
    current_prices_by_pair: dict[str, float],
    # Usage of dict: FX pair short_name -> positive spot level.
    previous_prices_by_pair: dict[str, float],
    currencies: list[str],
) -> list[float] | None:
    """
    Build bilateral log returns vs every peer, or None if any peer level is missing.

    A true zero move (unchanged level) is a valid 0.0 return and is kept.
    Missing prices are not coerced to zero.
    """
    bilateral_log_returns: list[float] = []
    for quote_currency in currencies:
        if quote_currency == base_currency:
            continue
        current_level: float | None = _get_fx_pair_level(
            prices_by_pair=current_prices_by_pair,
            base_currency=base_currency,
            quote_currency=quote_currency,
        )
        previous_level: float | None = _get_fx_pair_level(
            prices_by_pair=previous_prices_by_pair,
            base_currency=base_currency,
            quote_currency=quote_currency,
        )
        if current_level is None or previous_level is None:
            return None
        bilateral_log_returns.append(
            calculate_log_return_pct(
                current_level=current_level,
                previous_level=previous_level,
            )
        )
    return bilateral_log_returns


def _get_fx_currency_metrics_from_basket(
    *,
    currency: str,
    basket_metrics: FxCurrencyBasketMetrics,
    matrix_complete: bool,
) -> FxCurrencyMetrics:
    """Attach the currency label and completeness flag to peer-basket metrics."""
    return FxCurrencyMetrics(
        currency=currency,
        peer_count=basket_metrics["peer_count"],
        signed_strength=basket_metrics["signed_strength"],
        rms_log=basket_metrics["rms_log"],
        dispersion=basket_metrics["dispersion"],
        directional_coherence=basket_metrics["directional_coherence"],
        matrix_complete=matrix_complete,
    )


def list_fx_currency_metrics_from_price_maps(
    *,
    # Usage of dict: FX pair short_name -> positive spot level.
    current_prices_by_pair: dict[str, float],
    # Usage of dict: FX pair short_name -> positive spot level.
    previous_prices_by_pair: dict[str, float],
    currencies: list[str] | None = None,
) -> list[FxCurrencyMetrics]:
    """Build FX metrics for every basket currency from two date price maps."""
    basket: list[str] = (
        list(currencies) if currencies is not None else list(FX_MATRIX_ORDER)
    )
    metrics_entries: list[FxCurrencyMetrics] = []
    for base_currency in basket:
        bilateral_log_returns: list[float] | None = (
            _list_bilateral_log_returns_for_currency(
                base_currency=base_currency,
                current_prices_by_pair=current_prices_by_pair,
                previous_prices_by_pair=previous_prices_by_pair,
                currencies=basket,
            )
        )
        if bilateral_log_returns is None:
            metrics_entries.append(
                _get_fx_currency_metrics_from_basket(
                    currency=base_currency,
                    basket_metrics=get_empty_fx_currency_metrics(
                        peer_count=len(basket) - 1,
                    ),
                    matrix_complete=False,
                )
            )
            continue
        metrics_entries.append(
            _get_fx_currency_metrics_from_basket(
                currency=base_currency,
                basket_metrics=calculate_fx_currency_metrics(
                    returns=bilateral_log_returns,
                ),
                matrix_complete=True,
            )
        )
    return metrics_entries


def load_fx_spot_prices_by_date(
    *,
    start_date: date,
    end_date: date,
) -> dict[date, dict[str, float]]:
    """Load positive FX spot levels keyed by date then pair short name."""
    # Usage of dict: trading date -> (pair short_name -> positive level).
    prices_by_date: dict[date, dict[str, float]] = {}
    for price_date, short_name, price in (
        MarketPriceModel.objects.filter(
            asset__asset_type=AssetTypeChoices.FX_SPOT_RATE,
            date__gte=start_date,
            date__lte=end_date,
            price__isnull=False,
        )
        .values_list("date", "asset__short_name", "price")
        .iterator()
    ):
        if price is None or float(price) <= 0.0:
            continue
        pair_map: dict[str, float] = prices_by_date.setdefault(price_date, {})
        pair_map[str(short_name)] = float(price)
    return prices_by_date


def list_fx_currency_metrics(
    *,
    as_of: date,
    previous_date: date,
    currencies: list[str] | None = None,
) -> list[FxCurrencyMetrics]:
    """Build log-return FX metrics for every currency in the fixed basket."""
    basket: list[str] = (
        list(currencies) if currencies is not None else list(FX_MATRIX_ORDER)
    )
    prices_by_date: dict[date, dict[str, float]] = load_fx_spot_prices_by_date(
        start_date=previous_date,
        end_date=as_of,
    )
    return list_fx_currency_metrics_from_price_maps(
        current_prices_by_pair=prices_by_date.get(as_of, {}),
        previous_prices_by_pair=prices_by_date.get(previous_date, {}),
        currencies=basket,
    )
