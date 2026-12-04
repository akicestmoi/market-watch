"""Tests for generic z-score and absolute-percentile magnitude math."""

from django.test import SimpleTestCase

from core.services.calculations.statistical_analysis import (
    MagnitudeBand,
    SampleMoments,
    calculate_absolute_percentile,
    calculate_moments,
    calculate_z_score,
    get_absolute_percentile_band,
    get_z_score_band,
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
