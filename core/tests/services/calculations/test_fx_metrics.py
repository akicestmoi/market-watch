"""Tests for FX peer-basket return analytics math."""

from django.test import SimpleTestCase

from core.services.calculations.fx_metrics import (
    FxCurrencyMetrics,
    calculate_fx_currency_metrics,
    calculate_log_return_pct,
    get_empty_fx_currency_metrics,
)


class TestCalculateLogReturnPct(SimpleTestCase):
    """Unit tests for calculate_log_return_pct."""

    def test_calculate_log_return_pct(self) -> None:
        """
        GIVEN positive current and previous levels
        WHEN computing the log return
        THEN 100 * ln(current / previous) is returned
        """
        assert (
            abs(
                calculate_log_return_pct(current_level=110.0, previous_level=100.0)
                - 9.531017980527215
            )
            < 1e-9
        )


class TestFxCurrencyMetrics(SimpleTestCase):
    """Unit tests for peer-basket strength / RMS / dispersion / coherence."""

    def test_true_zero_return_is_included_not_missing(self) -> None:
        """
        GIVEN a peer basket with one unchanged (0) return
        WHEN computing FX currency metrics
        THEN the zero is kept in the mean / RMS
        """
        result: FxCurrencyMetrics = calculate_fx_currency_metrics(
            returns=[0.0, 1.2, -0.6, 0.3, -0.3, 0.6],
        )
        assert result["signed_strength"] is not None
        assert abs(result["signed_strength"] - 0.2) < 1e-9

    def test_empty_basket_returns_null_aggregates(self) -> None:
        """
        GIVEN an empty peer basket
        WHEN building empty FX currency metrics
        THEN aggregates are null
        """
        result: FxCurrencyMetrics = get_empty_fx_currency_metrics(peer_count=6)
        assert result["signed_strength"] is None
        assert result["rms_log"] is None
        assert result["dispersion"] is None

    def test_synthetic_peer_basket_example(self) -> None:
        """
        GIVEN six peer log returns matching the analytics spec pattern
        WHEN computing FX currency metrics
        THEN strength, RMS, dispersion, and coherence match
        """
        result: FxCurrencyMetrics = calculate_fx_currency_metrics(
            returns=[0.8, 1.2, 0.4, -0.2, 0.6, 0.8],
        )
        assert result["signed_strength"] is not None
        assert abs(result["signed_strength"] - 0.6) < 1e-9
        assert result["rms_log"] is not None
        assert abs(result["rms_log"] - 0.7393691254833346) < 1e-6
        assert result["dispersion"] is not None
        assert abs(result["dispersion"] - 0.43204937927650834) < 1e-6
        assert result["directional_coherence"] is not None
        assert abs(result["directional_coherence"] - (0.6 / result["rms_log"])) < 1e-6
        # Identity: rms^2 = strength^2 + dispersion^2
        assert (
            abs(
                result["rms_log"] ** 2
                - (result["signed_strength"] ** 2 + result["dispersion"] ** 2)
            )
            < 1e-12
        )
