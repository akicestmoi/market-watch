"""Market technical helpers: historical materiality over DoD changes."""

from enum import StrEnum
from typing import NamedTuple, TypedDict

from core.services.calculations.statistical_analysis import (
    SampleMoments,
    calculate_absolute_percentile,
    calculate_moments,
    calculate_z_score,
    get_absolute_percentile_band,
    get_z_score_band,
)
from market_analysis.services.config import (
    MATERIALITY_ABSOLUTE_THRESHOLD_BPS,
    MATERIALITY_ABSOLUTE_THRESHOLD_PCT,
    MATERIALITY_ABSOLUTE_THRESHOLD_PTS,
    MATERIALITY_PERCENTILE_UNUSUAL,
    MATERIALITY_WINDOW_RECENT,
    MATERIALITY_WINDOW_SHORT,
    MATERIALITY_WINDOW_YEAR,
    MATERIALITY_Z_SCORE_UNUSUAL,
)


class MaterialityChangeUnit(StrEnum):
    """Unit of the DoD change used for historical materiality."""

    PERCENT = "%"
    BPS = "bps"
    PTS = "pts"


class MaterialityReason(StrEnum):
    """Which rule caused 'is_material' to become true."""

    ABSOLUTE_THRESHOLD = "absolute_threshold"
    Z_SCORE_15D = "z_score_15d"
    Z_SCORE_60D = "z_score_60d"
    Z_SCORE_252D = "z_score_252d"
    PERCENTILE_15D = "percentile_15d"
    PERCENTILE_60D = "percentile_60d"
    PERCENTILE_252D = "percentile_252d"


class HistoricalMateriality(TypedDict):
    """Compact historical materiality fields for one current market change."""

    change_unit: str
    historical_mean_15d: float | None
    historical_std_15d: float | None
    z_score_15d: float | None
    z_score_band_15d: str | None
    abs_change_percentile_15d: float | None
    percentile_band_15d: str | None
    historical_mean_60d: float | None
    historical_std_60d: float | None
    z_score_60d: float | None
    z_score_band_60d: str | None
    abs_change_percentile_60d: float | None
    percentile_band_60d: str | None
    historical_mean_252d: float | None
    historical_std_252d: float | None
    z_score_252d: float | None
    z_score_band_252d: str | None
    abs_change_percentile_252d: float | None
    percentile_band_252d: str | None
    historical_observation_count_15d: int
    historical_observation_count_60d: int
    historical_observation_count_252d: int
    is_material: bool
    materiality_reasons: list[str]


class _PriceChangeMagnitude(NamedTuple):
    """Mean / std / z / abs-percentile for one fixed-length historical sample."""

    mean: float | None
    std: float | None
    z_score: float | None
    z_score_band: str | None
    abs_change_percentile: float | None
    percentile_band: str | None
    observation_count: int


def does_absolute_threshold_exceed(
    *,
    current_change: float,
    change_unit: MaterialityChangeUnit,
) -> bool:
    """Return whether the absolute DoD threshold for this unit is exceeded."""
    absolute_change: float = abs(current_change)
    match change_unit:
        case MaterialityChangeUnit.PERCENT:
            return absolute_change > MATERIALITY_ABSOLUTE_THRESHOLD_PCT
        case MaterialityChangeUnit.BPS:
            return absolute_change > MATERIALITY_ABSOLUTE_THRESHOLD_BPS
        case MaterialityChangeUnit.PTS:
            return absolute_change > MATERIALITY_ABSOLUTE_THRESHOLD_PTS


def _calculate_price_change_magnitude(
    *,
    current_change: float,
    historical_changes_newest_first: list[float],
    history_length: int,
) -> _PriceChangeMagnitude:
    """Compute z-score and abs-percentile when the history span is full; else nulls."""
    # Newest-first history: only the first 'history_length' observations belong to this window.
    historical_sample: list[float] = historical_changes_newest_first[:history_length]
    observation_count: int = min(len(historical_sample), history_length)
    if len(historical_sample) < history_length:
        return _PriceChangeMagnitude(
            mean=None,
            std=None,
            z_score=None,
            z_score_band=None,
            abs_change_percentile=None,
            percentile_band=None,
            observation_count=observation_count,
        )
    moments: SampleMoments | None = calculate_moments(values=historical_sample)
    mean: float | None = moments.mean if moments is not None else None
    std: float | None = moments.std if moments is not None else None
    z_score: float | None = calculate_z_score(
        current_value=current_change,
        historical_values=historical_sample,
    )
    z_score_band: str | None = None
    if z_score is not None:
        z_score_band = get_z_score_band(absolute_z_score=abs(z_score)).value
    abs_change_percentile: float | None = calculate_absolute_percentile(
        current_value=current_change,
        historical_values=historical_sample,
    )
    percentile_band: str | None = None
    if abs_change_percentile is not None:
        percentile_band = get_absolute_percentile_band(
            absolute_percentile=abs_change_percentile
        ).value
    return _PriceChangeMagnitude(
        mean=mean,
        std=std,
        z_score=z_score,
        z_score_band=z_score_band,
        abs_change_percentile=abs_change_percentile,
        percentile_band=percentile_band,
        observation_count=observation_count,
    )


def _list_materiality_reasons(
    *,
    current_change: float,
    change_unit: MaterialityChangeUnit,
    short_stats: _PriceChangeMagnitude,
    mid_stats: _PriceChangeMagnitude,
    long_stats: _PriceChangeMagnitude,
) -> list[str]:
    """Collect which absolute / z / percentile rules mark the move material."""
    materiality_reasons: list[str] = []
    if does_absolute_threshold_exceed(
        current_change=current_change,
        change_unit=change_unit,
    ):
        materiality_reasons.append(MaterialityReason.ABSOLUTE_THRESHOLD.value)
    for z_score, reason in (
        (short_stats.z_score, MaterialityReason.Z_SCORE_15D),
        (mid_stats.z_score, MaterialityReason.Z_SCORE_60D),
        (long_stats.z_score, MaterialityReason.Z_SCORE_252D),
    ):
        if z_score is not None and abs(z_score) >= MATERIALITY_Z_SCORE_UNUSUAL:
            materiality_reasons.append(reason.value)
    for abs_percentile, reason in (
        (short_stats.abs_change_percentile, MaterialityReason.PERCENTILE_15D),
        (mid_stats.abs_change_percentile, MaterialityReason.PERCENTILE_60D),
        (long_stats.abs_change_percentile, MaterialityReason.PERCENTILE_252D),
    ):
        if (
            abs_percentile is not None
            and abs_percentile >= MATERIALITY_PERCENTILE_UNUSUAL
        ):
            materiality_reasons.append(reason.value)
    return materiality_reasons


def _get_historical_materiality(
    *,
    change_unit: MaterialityChangeUnit,
    short_stats: _PriceChangeMagnitude,
    mid_stats: _PriceChangeMagnitude,
    long_stats: _PriceChangeMagnitude,
    materiality_reasons: list[str],
) -> HistoricalMateriality:
    """Assemble the 15d / 60d / 252d materiality payload."""
    return HistoricalMateriality(
        change_unit=change_unit.value,
        historical_mean_15d=short_stats.mean,
        historical_std_15d=short_stats.std,
        z_score_15d=short_stats.z_score,
        z_score_band_15d=short_stats.z_score_band,
        abs_change_percentile_15d=short_stats.abs_change_percentile,
        percentile_band_15d=short_stats.percentile_band,
        historical_mean_60d=mid_stats.mean,
        historical_std_60d=mid_stats.std,
        z_score_60d=mid_stats.z_score,
        z_score_band_60d=mid_stats.z_score_band,
        abs_change_percentile_60d=mid_stats.abs_change_percentile,
        percentile_band_60d=mid_stats.percentile_band,
        historical_mean_252d=long_stats.mean,
        historical_std_252d=long_stats.std,
        z_score_252d=long_stats.z_score,
        z_score_band_252d=long_stats.z_score_band,
        abs_change_percentile_252d=long_stats.abs_change_percentile,
        percentile_band_252d=long_stats.percentile_band,
        historical_observation_count_15d=short_stats.observation_count,
        historical_observation_count_60d=mid_stats.observation_count,
        historical_observation_count_252d=long_stats.observation_count,
        is_material=bool(materiality_reasons),
        materiality_reasons=materiality_reasons,
    )


def build_historical_materiality(
    *,
    current_change: float,
    historical_changes_newest_first: list[float],
    change_unit: MaterialityChangeUnit,
) -> HistoricalMateriality:
    """
    Build materiality for one current change vs prior trading observations.

    'historical_changes_newest_first' must exclude the current observation.
    Full history spans are required: fewer than 15/60/252 observations yields
    null for that statistic (absolute threshold can still mark material).
    """
    short_stats: _PriceChangeMagnitude = _calculate_price_change_magnitude(
        current_change=current_change,
        historical_changes_newest_first=historical_changes_newest_first,
        history_length=MATERIALITY_WINDOW_SHORT,
    )
    mid_stats: _PriceChangeMagnitude = _calculate_price_change_magnitude(
        current_change=current_change,
        historical_changes_newest_first=historical_changes_newest_first,
        history_length=MATERIALITY_WINDOW_RECENT,
    )
    long_stats: _PriceChangeMagnitude = _calculate_price_change_magnitude(
        current_change=current_change,
        historical_changes_newest_first=historical_changes_newest_first,
        history_length=MATERIALITY_WINDOW_YEAR,
    )
    materiality_reasons: list[str] = _list_materiality_reasons(
        current_change=current_change,
        change_unit=change_unit,
        short_stats=short_stats,
        mid_stats=mid_stats,
        long_stats=long_stats,
    )
    return _get_historical_materiality(
        change_unit=change_unit,
        short_stats=short_stats,
        mid_stats=mid_stats,
        long_stats=long_stats,
        materiality_reasons=materiality_reasons,
    )


def get_historical_materiality_for_prompt(
    materiality: HistoricalMateriality | None,
) -> HistoricalMateriality | None:
    """Keep materiality in the LLM payload only when the move is material."""
    if materiality is None or not materiality["is_material"]:
        return None
    return materiality
