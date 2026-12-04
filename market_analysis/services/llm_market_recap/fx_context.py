"""FX heatmap and currency metrics context for LLM / recap prompts."""

from datetime import date, timedelta
from typing import NamedTuple, TypedDict

from core.services.calendar import get_previous_business_day
from data_visualization.services.config import FX_MATRIX_ORDER
from data_visualization.services.market_recap.fx_metrics import (
    FxCurrencyMetrics,
    list_fx_currency_metrics,
    list_fx_currency_metrics_from_price_maps,
    load_fx_spot_prices_by_date,
)
from data_visualization.services.market_recap.prices import (
    FxMatrixEntry,
    get_fx_prices_matrix,
)
from market_analysis.services.config import (
    MATERIALITY_HISTORY_CALENDAR_DAYS,
    MATERIALITY_WINDOW_YEAR,
)
from market_analysis.services.llm_market_recap.market_technical import (
    HistoricalMateriality,
    MaterialityChangeUnit,
    build_historical_materiality,
    get_historical_materiality_for_prompt,
)
from market_overview.models.market_prices import (
    AssetTypeChoices,
    MarketPriceModel,
    SpecialComment,
)


class FxCurrencyAnalytics(TypedDict):
    """Session FX metrics plus optional prompt materiality."""

    currency: str
    peer_count: int
    signed_strength: float | None
    rms_log: float | None
    dispersion: float | None
    directional_coherence: float | None
    matrix_complete: bool
    strength_materiality: HistoricalMateriality | None
    rms_materiality: HistoricalMateriality | None
    dispersion_materiality: HistoricalMateriality | None


def _get_fx_currency_analytics_from_metrics(
    *,
    metrics: FxCurrencyMetrics,
    strength_materiality: HistoricalMateriality | None = None,
    rms_materiality: HistoricalMateriality | None = None,
    dispersion_materiality: HistoricalMateriality | None = None,
) -> FxCurrencyAnalytics:
    """Map session FX metrics into the prompt payload shape."""
    return FxCurrencyAnalytics(
        currency=metrics["currency"],
        peer_count=metrics["peer_count"],
        signed_strength=metrics["signed_strength"],
        rms_log=metrics["rms_log"],
        dispersion=metrics["dispersion"],
        directional_coherence=metrics["directional_coherence"],
        matrix_complete=metrics["matrix_complete"],
        strength_materiality=strength_materiality,
        rms_materiality=rms_materiality,
        dispersion_materiality=dispersion_materiality,
    )


class _FxMetricHistories(NamedTuple):
    """Newest-first prior complete session strength / RMS / dispersion by currency."""

    # Usage of dict: currency -> newest-first prior complete session values.
    strength_by_currency: dict[str, list[float]]
    # Usage of dict: currency -> newest-first prior complete session values.
    rms_by_currency: dict[str, list[float]]
    # Usage of dict: currency -> newest-first prior complete session values.
    dispersion_by_currency: dict[str, list[float]]


def _append_complete_session_metric_histories(
    *,
    session_metrics: list[FxCurrencyMetrics],
    histories: _FxMetricHistories,
    max_history: int,
) -> None:
    """Append one complete session's metrics into the newest-first history maps."""
    for entry in session_metrics:
        if not entry["matrix_complete"]:
            continue
        currency: str = entry["currency"]
        if (
            entry["signed_strength"] is not None
            and len(histories.strength_by_currency[currency]) < max_history
        ):
            histories.strength_by_currency[currency].append(entry["signed_strength"])
        if (
            entry["rms_log"] is not None
            and len(histories.rms_by_currency[currency]) < max_history
        ):
            histories.rms_by_currency[currency].append(entry["rms_log"])
        if (
            entry["dispersion"] is not None
            and len(histories.dispersion_by_currency[currency]) < max_history
        ):
            histories.dispersion_by_currency[currency].append(entry["dispersion"])


def _collect_fx_metric_histories(
    *,
    basket: list[str],
    trading_dates: list[date],
    # Usage of dict: trading date -> (pair short_name -> positive level).
    prices_by_date: dict[date, dict[str, float]],
    max_history: int,
) -> _FxMetricHistories:
    """Collect newest-first prior complete session strength / RMS / dispersion."""
    histories: _FxMetricHistories = _FxMetricHistories(
        strength_by_currency={currency: [] for currency in basket},
        rms_by_currency={currency: [] for currency in basket},
        dispersion_by_currency={currency: [] for currency in basket},
    )
    for date_index in range(1, len(trading_dates) - 1):
        if all(
            len(histories.strength_by_currency[currency]) >= max_history
            for currency in basket
        ):
            break
        session_as_of: date = trading_dates[date_index]
        session_previous: date = trading_dates[date_index + 1]
        _append_complete_session_metric_histories(
            session_metrics=list_fx_currency_metrics_from_price_maps(
                current_prices_by_pair=prices_by_date.get(session_as_of, {}),
                previous_prices_by_pair=prices_by_date.get(session_previous, {}),
                currencies=basket,
            ),
            histories=histories,
            max_history=max_history,
        )
    return histories


def _get_materiality_for_fx_metric(
    *,
    matrix_complete: bool,
    current_change: float | None,
    historical_changes_newest_first: list[float],
) -> HistoricalMateriality | None:
    """Build lean prompt materiality when the session metric is complete."""
    if not matrix_complete or current_change is None:
        return None
    return get_historical_materiality_for_prompt(
        materiality=build_historical_materiality(
            current_change=current_change,
            historical_changes_newest_first=historical_changes_newest_first,
            change_unit=MaterialityChangeUnit.PERCENT,
        )
    )


def _enrich_fx_analytics_with_materiality(
    *,
    analytics_entries: list[FxCurrencyAnalytics],
    histories: _FxMetricHistories,
) -> list[FxCurrencyAnalytics]:
    """Attach strength / RMS / dispersion materiality onto session analytics."""
    enriched_entries: list[FxCurrencyAnalytics] = []
    for currency_analytics in analytics_entries:
        currency: str = currency_analytics["currency"]
        enriched_entries.append(
            _get_fx_currency_analytics_from_metrics(
                metrics=FxCurrencyMetrics(
                    currency=currency_analytics["currency"],
                    peer_count=currency_analytics["peer_count"],
                    signed_strength=currency_analytics["signed_strength"],
                    rms_log=currency_analytics["rms_log"],
                    dispersion=currency_analytics["dispersion"],
                    directional_coherence=currency_analytics["directional_coherence"],
                    matrix_complete=currency_analytics["matrix_complete"],
                ),
                strength_materiality=_get_materiality_for_fx_metric(
                    matrix_complete=currency_analytics["matrix_complete"],
                    current_change=currency_analytics["signed_strength"],
                    historical_changes_newest_first=histories.strength_by_currency[
                        currency
                    ],
                ),
                rms_materiality=_get_materiality_for_fx_metric(
                    matrix_complete=currency_analytics["matrix_complete"],
                    current_change=currency_analytics["rms_log"],
                    historical_changes_newest_first=histories.rms_by_currency[currency],
                ),
                dispersion_materiality=_get_materiality_for_fx_metric(
                    matrix_complete=currency_analytics["matrix_complete"],
                    current_change=currency_analytics["dispersion"],
                    historical_changes_newest_first=histories.dispersion_by_currency[
                        currency
                    ],
                ),
            )
        )
    return enriched_entries


def attach_fx_analytics_historical_materiality(
    *,
    as_of: date,
    analytics_entries: list[FxCurrencyAnalytics],
    currencies: list[str] | None = None,
) -> list[FxCurrencyAnalytics]:
    """Attach historical materiality for the prompt on strength / RMS / dispersion."""
    basket: list[str] = (
        list(currencies) if currencies is not None else list(FX_MATRIX_ORDER)
    )
    history_start: date = as_of - timedelta(days=MATERIALITY_HISTORY_CALENDAR_DAYS)
    prices_by_date: dict[date, dict[str, float]] = load_fx_spot_prices_by_date(
        start_date=history_start,
        end_date=as_of,
    )
    trading_dates: list[date] = sorted(prices_by_date.keys(), reverse=True)
    if len(trading_dates) < 2:
        return analytics_entries
    return _enrich_fx_analytics_with_materiality(
        analytics_entries=analytics_entries,
        histories=_collect_fx_metric_histories(
            basket=basket,
            trading_dates=trading_dates,
            prices_by_date=prices_by_date,
            max_history=MATERIALITY_WINDOW_YEAR,
        ),
    )


class FxHeatmapContext(TypedDict):
    """FX heatmap (pairwise DoD %) plus log-return currency analytics."""

    as_of: str
    previous_date: str
    currencies: list[str]
    matrix: list[FxMatrixEntry]
    currency_analytics: list[FxCurrencyAnalytics]


def _get_previous_fx_trading_date(as_of: date) -> date:
    """Return the prior stored FX trading date before 'as_of'."""
    previous_trading_dates: list[date] = list(
        MarketPriceModel.objects.filter(
            asset__asset_type=AssetTypeChoices.FX_SPOT_RATE,
            date__lt=as_of,
            price__isnull=False,
        )
        .exclude(comment=SpecialComment.BANK_HOLIDAY)
        .order_by("-date")
        .values_list("date", flat=True)
        .distinct()[:1]
    )
    if previous_trading_dates:
        # The query is newest-first, so index 0 is the latest stored FX session.
        return previous_trading_dates[0]
    return get_previous_business_day(as_of=as_of)


def get_fx_heatmap_context(as_of: date) -> FxHeatmapContext:
    """FX heatmap DoD % matrix and log-return currency analytics."""
    previous_date: date = _get_previous_fx_trading_date(as_of=as_of)
    matrix: list[FxMatrixEntry] = get_fx_prices_matrix(
        price_date=as_of, previous_price_date=previous_date
    )
    session_metrics: list[FxCurrencyMetrics] = list_fx_currency_metrics(
        as_of=as_of,
        previous_date=previous_date,
    )
    currency_analytics: list[FxCurrencyAnalytics] = [
        _get_fx_currency_analytics_from_metrics(metrics=metrics)
        for metrics in session_metrics
    ]
    currency_analytics = attach_fx_analytics_historical_materiality(
        as_of=as_of,
        analytics_entries=currency_analytics,
    )
    return FxHeatmapContext(
        as_of=as_of.isoformat(),
        previous_date=previous_date.isoformat(),
        currencies=list(FX_MATRIX_ORDER),
        matrix=matrix,
        currency_analytics=currency_analytics,
    )
