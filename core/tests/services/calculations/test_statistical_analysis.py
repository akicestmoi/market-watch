"""Tests for magnitude stats, correlations, regression, and related fit math."""

from django.test import SimpleTestCase

from core.services.calculations.statistical_analysis import (
    LagCorrelation,
    MagnitudeBand,
    SampleMoments,
    SimpleRegression,
    calculate_absolute_percentile,
    calculate_cusum_shift,
    calculate_empirical_percentile,
    calculate_median,
    calculate_moments,
    calculate_pearson_correlation,
    calculate_r_squared,
    calculate_robust_z_score,
    calculate_simple_regression,
    calculate_z_score,
    count_trailing_values_below,
    get_absolute_percentile_band,
    get_z_score_band,
    list_cross_correlations,
)


class TestCalculateMoments(SimpleTestCase):
    """Unit tests for calculate_moments."""

    def test_calculate_moments_requires_two_observations(self) -> None:
        """
        GIVEN fewer than two values
        WHEN computing sample moments
        THEN None is returned
        """
        assert calculate_moments(values=[1.0]) is None

    def test_calculate_moments_sample_stdev(self) -> None:
        """
        GIVEN two values
        WHEN computing sample moments
        THEN mean and sample stdev (N-1) match
        """
        moments: SampleMoments | None = calculate_moments(values=[1.0, 3.0])
        assert moments is not None
        assert moments.mean == 2.0
        assert abs(moments.std - 1.41421356237) < 1e-9


class TestCalculateZScore(SimpleTestCase):
    """Unit tests for calculate_z_score."""

    def test_calculate_z_score(self) -> None:
        """
        GIVEN a current value far from a tight history
        WHEN computing the z-score
        THEN the signed standardized distance is returned
        """
        z_score: float | None = calculate_z_score(
            current_value=10.0,
            historical_values=[0.0, 0.0, 0.0, 0.0, 0.1],
        )
        assert z_score is not None
        assert z_score > 2.0

    def test_zero_stdev_returns_null_z_score(self) -> None:
        """
        GIVEN a constant historical sample
        WHEN computing the z-score
        THEN None is returned
        """
        assert (
            calculate_z_score(
                current_value=1.0,
                historical_values=[0.5, 0.5, 0.5],
            )
            is None
        )


class TestCalculateAbsolutePercentile(SimpleTestCase):
    """Unit tests for calculate_absolute_percentile."""

    def test_calculate_absolute_percentile_includes_ties(self) -> None:
        """
        GIVEN abs(current) at least as large as every historical abs move
        WHEN computing the absolute percentile
        THEN 100 is returned
        """
        percentile: float | None = calculate_absolute_percentile(
            current_value=5.0,
            historical_values=[0.1, -0.2, 0.3, -5.0],
        )
        assert percentile == 100.0


class TestMagnitudeBands(SimpleTestCase):
    """Unit tests for z-score and abs-percentile band maps."""

    def test_get_z_score_band(self) -> None:
        """
        GIVEN absolute z-score thresholds
        WHEN mapping onto bands
        THEN the configured labels are returned
        """
        assert get_z_score_band(absolute_z_score=0.5) == MagnitudeBand.ORDINARY
        assert get_z_score_band(absolute_z_score=1.2) == MagnitudeBand.MODERATE
        assert get_z_score_band(absolute_z_score=1.7) == MagnitudeBand.NOTABLE
        assert get_z_score_band(absolute_z_score=2.5) == MagnitudeBand.UNUSUAL
        assert get_z_score_band(absolute_z_score=3.0) == MagnitudeBand.EXCEPTIONAL

    def test_get_absolute_percentile_band(self) -> None:
        """
        GIVEN absolute percentile thresholds
        WHEN mapping onto bands
        THEN the configured labels are returned
        """
        assert (
            get_absolute_percentile_band(absolute_percentile=50.0)
            == MagnitudeBand.ORDINARY
        )
        assert (
            get_absolute_percentile_band(absolute_percentile=80.0)
            == MagnitudeBand.MODERATE
        )
        assert (
            get_absolute_percentile_band(absolute_percentile=92.0)
            == MagnitudeBand.NOTABLE
        )
        assert (
            get_absolute_percentile_band(absolute_percentile=97.0)
            == MagnitudeBand.UNUSUAL
        )
        assert (
            get_absolute_percentile_band(absolute_percentile=99.0)
            == MagnitudeBand.EXCEPTIONAL
        )


class TestDistributionReads(SimpleTestCase):
    """Unit tests for median, empirical percentile, robust z, streaks, and CUSUM."""

    def test_median_percentile_and_zero_mad(self) -> None:
        """
        GIVEN an even sample, a current value inside history, and a constant history
        WHEN median, percentile, and robust z-score run
        THEN the median averages the center pair, ties count as half, and a zero MAD is None
        """
        assert calculate_median(values=[1.0, 3.0]) == 2.0
        assert calculate_median(values=[]) is None
        assert calculate_empirical_percentile(
            current_value=2.0, historical_values=[1.0, 2.0, 3.0]
        ) == 100.0 / 3 * (1 + 0.5)
        assert (
            calculate_robust_z_score(current_value=5, historical_values=[2, 2, 2])
            is None
        )

    def test_trailing_count_and_cusum_floor(self) -> None:
        """
        GIVEN a series that ends with two negatives and a short CUSUM sample
        WHEN the trailing count and the CUSUM run
        THEN the streak is 2 and a sample under the floor is None
        """
        assert count_trailing_values_below(values=[1.0, -0.5, -0.2], threshold=0.0) == 2
        assert calculate_cusum_shift(values=[1.0, 2.0, 3.0], minimum_sample=10) is None
        shift: float | None = calculate_cusum_shift(
            values=[1.0, 1.0, 1.0, 4.0], minimum_sample=4
        )
        assert shift is not None
        assert shift > 0


class TestCalculateRSquared(SimpleTestCase):
    """Unit tests for calculate_r_squared."""

    def test_perfect_fit_has_unit_r_squared(self) -> None:
        """
        GIVEN actual values that match the fitted values
        WHEN r-squared is computed
        THEN the result is 1
        """
        assert (
            calculate_r_squared(
                actual=[1.0, 2.0, 3.0],
                fitted=[1.0, 2.0, 3.0],
            )
            == 1.0
        )

    def test_flat_actual_with_matching_fit_is_one(self) -> None:
        """
        GIVEN a flat actual series and the same fitted values
        WHEN r-squared is computed
        THEN the result is 1
        """
        assert (
            calculate_r_squared(
                actual=[2.0, 2.0, 2.0],
                fitted=[2.0, 2.0, 2.0],
            )
            == 1.0
        )

    def test_flat_actual_with_mismatched_fit_is_unavailable(self) -> None:
        """
        GIVEN a flat actual series and a different fitted series
        WHEN r-squared is computed
        THEN None is returned
        """
        assert (
            calculate_r_squared(
                actual=[2.0, 2.0, 2.0],
                fitted=[1.0, 2.0, 3.0],
            )
            is None
        )


class TestAssociation(SimpleTestCase):
    """Correlations, a known lag, and a known regression line."""

    def test_perfect_positive_and_negative_correlations(self) -> None:
        """
        GIVEN identical series and mirror-image series
        WHEN the Pearson correlation is calculated
        THEN the results are 1 and -1, and a flat series is undefined
        """
        positive: float | None = calculate_pearson_correlation(
            left=[1.0, 2.0, 3.0], right=[1.0, 2.0, 3.0]
        )
        negative: float | None = calculate_pearson_correlation(
            left=[1.0, 2.0, 3.0], right=[3.0, 2.0, 1.0]
        )
        flat: float | None = calculate_pearson_correlation(
            left=[1.0, 1.0, 1.0], right=[1.0, 2.0, 3.0]
        )
        assert positive == 1.0
        assert negative == -1.0
        assert flat is None

    def test_a_two_period_shift_peaks_at_lag_two(self) -> None:
        """
        GIVEN a right-hand series that repeats the left-hand series two periods later
        WHEN lags from -4 to 4 are correlated on one shared sample
        THEN lag 2 has correlation 1 and a positive lag means the left series comes first
        """
        left: list[float] = [
            float(value)
            for value in (1, 3, 2, 5, 4, 7, 6, 9, 8, 2, 4, 1, 6, 3, 8, 5, 2, 9, 4, 7)
        ]
        right: list[float] = [0.0, 0.0, *left[:-2]]
        correlations: list[LagCorrelation] | None = list_cross_correlations(
            left=left, right=right, max_lag=4
        )
        assert correlations is not None
        peak: LagCorrelation = max(
            correlations,
            key=lambda item: (
                -1.0 if item.correlation is None else abs(item.correlation)
            ),
        )
        assert peak == LagCorrelation(lag=2, correlation=1.0, sample_size=12)

    def test_a_perfect_line_has_slope_two_and_no_residual_variation(self) -> None:
        """
        GIVEN dependent values that are twice the explanatory values
        WHEN a simple regression is fit
        THEN the slope is 2, the intercept is 0, and the Newey-West error is 0
        """
        fitted: SimpleRegression | None = calculate_simple_regression(
            explanatory=[1.0, 2.0, 3.0, 4.0, 5.0],
            dependent=[2.0, 4.0, 6.0, 8.0, 10.0],
        )
        assert fitted is not None
        assert fitted.intercept == 0.0
        assert fitted.slope == 2.0
        assert fitted.r_squared == 1.0
        assert fitted.standard_error == 0.0
        assert fitted.bandwidth == 2
