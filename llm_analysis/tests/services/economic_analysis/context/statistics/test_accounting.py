"""Tests for the debt-ratio accounting split."""

from django.test import SimpleTestCase

from llm_analysis.services.economic_analysis.context.statistics.contribution_analytics import (
    DebtRatioDecomposition,
    calculate_debt_ratio_decomposition,
)


class TestDebtRatioDecomposition(SimpleTestCase):
    """Unit tests for calculate_debt_ratio_decomposition."""

    def test_debt_ratio_identity_keeps_the_residual(self) -> None:
        """
        GIVEN a debt ratio that rises by 2 points
        WHEN the interest, primary balance, and residual are split
        THEN the three pieces add back to the observed change
        """
        decomposition: DebtRatioDecomposition | None = (
            calculate_debt_ratio_decomposition(
                debt_ratio=102,
                previous_debt_ratio=100,
                effective_interest_rate=0.03,
                nominal_growth=0.02,
                primary_balance_ratio=0.01,
            )
        )
        assert decomposition == DebtRatioDecomposition(
            interest_growth_effect=(0.03 - 0.02) / 1.02 * 100,
            primary_balance_effect=-0.01,
            residual_stock_flow_adjustment=2 - ((0.03 - 0.02) / 1.02 * 100) + 0.01,
        )

    def test_minus_100_percent_growth_is_unavailable(self) -> None:
        """
        GIVEN nominal growth of −100 percent
        WHEN the debt-ratio change is split
        THEN None is returned because the interest term would divide by zero
        """
        assert (
            calculate_debt_ratio_decomposition(
                debt_ratio=1,
                previous_debt_ratio=1,
                effective_interest_rate=0.01,
                nominal_growth=-1,
                primary_balance_ratio=0,
            )
            is None
        )
