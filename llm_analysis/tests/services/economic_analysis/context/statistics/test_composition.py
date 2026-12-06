"""Tests for economic-analysis rate and flow composition helpers."""

from django.test import SimpleTestCase

from llm_analysis.services.economic_analysis.context.statistics.growth_analytics import (
    calculate_carry_over_percent,
    calculate_deflated_percent_change,
    calculate_mean_change_for_period_window,
    calculate_recovery_share,
    sum_deannualized_values,
)


class TestEconomicRecapComposition(SimpleTestCase):
    """Unit tests for deflated percent change, windows, and deannualized sums."""

    def test_calculate_deflated_percent_change(self) -> None:
        """
        GIVEN a 19 percent nominal move and a 22 percent price move
        WHEN the deflated percent change is computed
        THEN the real change is about −2.46 percent
        """
        assert (
            round(
                number=calculate_deflated_percent_change(
                    nominal_percent=19, price_percent=22
                ),
                ndigits=2,
            )
            == -2.46
        )

    def test_recovery_momentum_and_carry_over(self) -> None:
        """
        GIVEN worked examples for recovery, a three-point window, and carry-over
        WHEN each formula runs
        THEN the figures match those examples
        """
        assert calculate_recovery_share(current=96, peak=100, trough=90) == 60.0
        momentum: float | None = calculate_mean_change_for_period_window(
            values_oldest_first=[100, 100, 100, 110, 110, 110],
            window_length=3,
        )
        assert momentum is not None
        assert round(number=momentum, ndigits=4) == 10.0
        carry_over: float | None = calculate_carry_over_percent(
            period_levels=[100, 100, 100, 110]
        )
        assert carry_over is not None
        assert round(number=carry_over, ndigits=4) == round(
            number=100.0 * (110 / 102.5 - 1.0), ndigits=4
        )

    def test_sum_deannualized_values_divides_before_adding(self) -> None:
        """
        GIVEN three annualized quarterly prints of 400
        WHEN they are summed as period amounts
        THEN each print is divided by 4 first
        """
        assert (
            sum_deannualized_values(values=[400.0, 400.0, 400.0], periods_per_year=4)
            == 300.0
        )

    def test_sum_deannualized_values_rejects_non_positive_periods(self) -> None:
        """
        GIVEN a non-positive periods_per_year
        WHEN a deannualized sum is requested
        THEN ValueError is raised
        """
        with self.assertRaises(ValueError):
            sum_deannualized_values(values=[1.0], periods_per_year=0)
