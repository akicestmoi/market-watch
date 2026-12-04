"""Tests for market technical materiality, FX context, and yield-curve context."""

from datetime import date, timedelta

from django.test import SimpleTestCase, TestCase

from core.services.calculations.statistical_analysis import (
    calculate_absolute_percentile,
)
from data_visualization.services.config import FX_MATRIX_ORDER
from market_analysis.models import DailyRecapModel
from market_analysis.services.llm_market_recap.market_technical import (
    HistoricalMateriality,
    MaterialityChangeUnit,
    MaterialityReason,
    build_historical_materiality,
    get_historical_materiality_for_prompt,
)
from market_analysis.services.llm_market_recap.previous_recap_context import (
    PreviousRecapContextEntry,
    list_previous_recap_context,
)
from market_analysis.services.llm_market_recap.yield_curve_context import (
    YieldCurveShapeLabel,
    classify_yield_curve_shape,
)


class TestHistoricalMateriality(SimpleTestCase):
    """Unit tests for z-score / percentile / is_material rules."""

    def test_build_historical_materiality_absolute_only(self) -> None:
        """
        GIVEN a large absolute % move and short history
        WHEN building materiality
        THEN only the absolute threshold fires
        """
        result: HistoricalMateriality = build_historical_materiality(
            current_change=2.0,
            historical_changes_newest_first=[0.1],
            change_unit=MaterialityChangeUnit.PERCENT,
        )
        assert result == HistoricalMateriality(
            change_unit="%",
            historical_mean_15d=None,
            historical_std_15d=None,
            z_score_15d=None,
            z_score_band_15d=None,
            abs_change_percentile_15d=None,
            percentile_band_15d=None,
            historical_mean_60d=None,
            historical_std_60d=None,
            z_score_60d=None,
            z_score_band_60d=None,
            abs_change_percentile_60d=None,
            percentile_band_60d=None,
            historical_mean_252d=None,
            historical_std_252d=None,
            z_score_252d=None,
            z_score_band_252d=None,
            abs_change_percentile_252d=None,
            percentile_band_252d=None,
            historical_observation_count_15d=1,
            historical_observation_count_60d=1,
            historical_observation_count_252d=1,
            is_material=True,
            materiality_reasons=[MaterialityReason.ABSOLUTE_THRESHOLD.value],
        )

    def test_calculate_z_score_and_percentile_with_full_windows(self) -> None:
        """
        GIVEN full 15/60/252 histories with small variation and a large current move
        WHEN computing materiality
        THEN z and abs percentile mark the move as unusual on every window
        """
        history_252: list[float] = [0.05 * ((index % 5) - 2) for index in range(252)]
        percentile: float | None = calculate_absolute_percentile(
            current_value=2.0,
            historical_values=history_252,
        )
        assert percentile == 100.0

        result: HistoricalMateriality = build_historical_materiality(
            current_change=2.0,
            historical_changes_newest_first=history_252,
            change_unit=MaterialityChangeUnit.PERCENT,
        )
        assert result["z_score_15d"] is not None
        assert abs(result["z_score_15d"]) >= 2.0
        assert result["z_score_60d"] is not None
        assert abs(result["z_score_60d"]) >= 2.0
        assert result["z_score_252d"] is not None
        assert abs(result["z_score_252d"]) >= 2.0
        assert result["abs_change_percentile_15d"] == 100.0
        assert result["abs_change_percentile_60d"] == 100.0
        assert result["abs_change_percentile_252d"] == 100.0
        assert MaterialityReason.Z_SCORE_15D.value in result["materiality_reasons"]
        assert MaterialityReason.Z_SCORE_60D.value in result["materiality_reasons"]
        assert MaterialityReason.Z_SCORE_252D.value in result["materiality_reasons"]
        assert MaterialityReason.PERCENTILE_15D.value in result["materiality_reasons"]
        assert MaterialityReason.PERCENTILE_60D.value in result["materiality_reasons"]
        assert MaterialityReason.PERCENTILE_252D.value in result["materiality_reasons"]
        assert (
            MaterialityReason.ABSOLUTE_THRESHOLD.value in result["materiality_reasons"]
        )

    def test_short_window_stats_without_mid_or_long(self) -> None:
        """
        GIVEN exactly 15 prior observations and a large current move
        WHEN building materiality
        THEN only the 15d z-score and abs percentile fire among statistical rules
        """
        history_15: list[float] = [0.05 * ((index % 5) - 2) for index in range(15)]
        result: HistoricalMateriality = build_historical_materiality(
            current_change=2.0,
            historical_changes_newest_first=history_15,
            change_unit=MaterialityChangeUnit.PERCENT,
        )
        assert result["z_score_15d"] is not None
        assert abs(result["z_score_15d"]) >= 2.0
        assert result["abs_change_percentile_15d"] == 100.0
        assert result["z_score_60d"] is None
        assert result["z_score_252d"] is None
        assert result["abs_change_percentile_60d"] is None
        assert result["abs_change_percentile_252d"] is None
        assert result["historical_observation_count_15d"] == 15
        assert result["historical_observation_count_60d"] == 15
        assert result["historical_observation_count_252d"] == 15
        assert MaterialityReason.Z_SCORE_15D.value in result["materiality_reasons"]
        assert MaterialityReason.PERCENTILE_15D.value in result["materiality_reasons"]
        assert MaterialityReason.Z_SCORE_60D.value not in result["materiality_reasons"]
        assert MaterialityReason.Z_SCORE_252D.value not in result["materiality_reasons"]
        assert (
            MaterialityReason.PERCENTILE_60D.value not in result["materiality_reasons"]
        )
        assert (
            MaterialityReason.PERCENTILE_252D.value not in result["materiality_reasons"]
        )
        assert (
            MaterialityReason.ABSOLUTE_THRESHOLD.value in result["materiality_reasons"]
        )

    def test_get_historical_materiality_for_prompt_omits_ordinary_moves(self) -> None:
        """
        GIVEN a sub-threshold move with short history
        WHEN filtering materiality for the prompt
        THEN the payload is omitted
        """
        ordinary: HistoricalMateriality = build_historical_materiality(
            current_change=0.2,
            historical_changes_newest_first=[0.1],
            change_unit=MaterialityChangeUnit.PERCENT,
        )
        assert ordinary["is_material"] is False
        assert get_historical_materiality_for_prompt(materiality=ordinary) is None


class TestSectorMaterialityForPrompt(SimpleTestCase):
    """Sector daily_return uses the same materiality helper as assets."""

    def test_sector_return_materiality_marks_large_move(self) -> None:
        """
        GIVEN a large sector daily_return and short history
        WHEN building materiality for the prompt
        THEN absolute threshold marks the move material
        """
        materiality: HistoricalMateriality | None = (
            get_historical_materiality_for_prompt(
                materiality=build_historical_materiality(
                    current_change=2.5,
                    historical_changes_newest_first=[0.1, -0.2, 0.05],
                    change_unit=MaterialityChangeUnit.PERCENT,
                )
            )
        )
        assert materiality is not None
        assert materiality["is_material"] is True
        assert (
            MaterialityReason.ABSOLUTE_THRESHOLD.value
            in materiality["materiality_reasons"]
        )


class TestFxBasketConfig(SimpleTestCase):
    """FX analytics basket follows the configured matrix order."""

    def test_fx_basket_excludes_cad(self) -> None:
        """
        GIVEN the configured FX matrix order
        WHEN inspecting the analytics basket
        THEN CAD is not present
        """
        assert "CAD" not in FX_MATRIX_ORDER
        assert FX_MATRIX_ORDER == ["EUR", "USD", "GBP", "JPY", "CHF", "AUD", "CNY"]


class TestYieldCurveShape(SimpleTestCase):
    """Unit tests for bull/bear/twist curve labels."""

    def test_bear_steepening_and_bear_flattening(self) -> None:
        """
        GIVEN rising yields with long vs short dominance
        WHEN classifying the curve shape
        THEN bear steepening and bear flattening match the corrected definitions
        """
        assert (
            classify_yield_curve_shape(
                change_2y_bps=3.0,
                change_10y_bps=10.0,
                change_2s10s_bps=7.0,
            )
            == YieldCurveShapeLabel.BEAR_STEEPING
        )
        assert (
            classify_yield_curve_shape(
                change_2y_bps=10.0,
                change_10y_bps=3.0,
                change_2s10s_bps=-7.0,
            )
            == YieldCurveShapeLabel.BEAR_FLATTENING
        )

    def test_bull_steepening_and_twist(self) -> None:
        """
        GIVEN falling yields or opposite-end moves
        WHEN classifying the curve shape
        THEN bull steepening and twist labels are returned
        """
        assert (
            classify_yield_curve_shape(
                change_2y_bps=-10.0,
                change_10y_bps=-3.0,
                change_2s10s_bps=7.0,
            )
            == YieldCurveShapeLabel.BULL_STEEPING
        )
        assert (
            classify_yield_curve_shape(
                change_2y_bps=-5.0,
                change_10y_bps=5.0,
                change_2s10s_bps=10.0,
            )
            == YieldCurveShapeLabel.TWIST_STEEPING
        )

    def test_sub_threshold_shape_is_null(self) -> None:
        """
        GIVEN a 2s10s move below 5bps
        WHEN classifying the curve shape
        THEN no label is returned
        """
        assert (
            classify_yield_curve_shape(
                change_2y_bps=1.0,
                change_10y_bps=3.0,
                change_2s10s_bps=2.0,
            )
            is None
        )


class TestPreviousRecapContext(TestCase):
    """Tests for prior daily recap narrative-memory loading."""

    def test_list_previous_recap_context_excludes_reporting_date(self) -> None:
        """
        GIVEN recaps on T-2 and T-1
        WHEN listing previous context before T-1
        THEN only the older recap is returned
        """
        reporting_date: date = date(year=2026, month=3, day=10)
        DailyRecapModel.objects.create(
            reporting_date=reporting_date - timedelta(days=1),
            title="Older",
            main_summary="main older",
            us_summary="us",
            eur_summary="eur",
            jp_summary="jp",
            additional_summary="add",
            source_urls=[],
            model_name="test",
            prompt_version="market_analysis.v2",
        )
        DailyRecapModel.objects.create(
            reporting_date=reporting_date,
            title="Same day",
            main_summary="main same",
            us_summary="us",
            eur_summary="eur",
            jp_summary="jp",
            additional_summary="add",
            source_urls=[],
            model_name="test",
            prompt_version="market_analysis.v2",
        )
        result: list[PreviousRecapContextEntry] = list_previous_recap_context(
            before_date=reporting_date
        )
        assert result == [
            PreviousRecapContextEntry(
                reporting_date=(reporting_date - timedelta(days=1)).isoformat(),
                title="Older",
                main_summary="main older",
                us_summary="us",
                eur_summary="eur",
                jp_summary="jp",
                additional_summary="add",
            )
        ]
