"""Tests for generic dated math in 'core.services.calculations.time_series'."""

import math
from datetime import date

from django.test import SimpleTestCase

from core.services.calculations.time_series import (
    DirectionalBreadth,
    DirectionalStreak,
    LogLinearFit,
    TimeSeriesPoint,
    ValueChangeType,
    YearToDateStep,
    average_points_by_calendar_year,
    build_percent_change_vs_lookback_period,
    build_ratio_percent_time_series,
    build_same_period_year_over_year_percent_time_series,
    build_year_to_date_cumulative_time_series,
    calculate_directional_breadth,
    calculate_directional_streak,
    calculate_extrapolated_log_level,
    calculate_linear_fit,
    calculate_log_linear_annualized_percent,
    calculate_log_linear_fit,
    calculate_value_change,
    collapse_to_latest_point_per_calendar_year,
    convert_annualized_levels_to_period_amounts,
    scale_value_by_thousand_powers,
    sum_points_by_calendar_year,
)


class TestCalculateValueChange(SimpleTestCase):
    """Test cases for calculate_value_change."""

    def test_calculate_value_change_absolute_percent_and_bps(self) -> None:
        """
        GIVEN current and previous levels
        WHEN calculate_value_change is called for each output
        THEN the matching scalar is returned
        """
        assert (
            calculate_value_change(
                current=110.0,
                previous=100.0,
                value_change_type=ValueChangeType.ABSOLUTE,
            )
            == 10.0
        )
        assert (
            calculate_value_change(
                current=110.0,
                previous=100.0,
                value_change_type=ValueChangeType.PERCENT,
            )
            == 10.0
        )
        assert (
            calculate_value_change(
                current=110.0,
                previous=100.0,
                value_change_type=ValueChangeType.BPS,
            )
            == 1000.0
        )

    def test_calculate_value_change_annualized_percent(self) -> None:
        """
        GIVEN rising and falling levels with annualized_ratio=4
        WHEN output is ANNUALIZED_PERCENT
        THEN the compounded pace keeps the sign of the period move
        """
        assert (
            calculate_value_change(
                current=102.0,
                previous=100.0,
                value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
                annualized_ratio=4,
            )
            == ((102.0 / 100.0) ** 4 - 1) * 100
        )
        decline: float | None = calculate_value_change(
            current=90.0,
            previous=100.0,
            value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
            annualized_ratio=4,
        )
        assert decline is not None
        assert decline < 0
        assert decline == ((90.0 / 100.0) ** 4 - 1) * 100

    def test_calculate_value_change_annualized_percent_requires_ratio(self) -> None:
        """
        GIVEN ANNUALIZED_PERCENT without a positive annualized_ratio
        WHEN calculate_value_change is called
        THEN ValueError is raised
        """
        with self.assertRaises(ValueError):
            calculate_value_change(
                current=102.0,
                previous=100.0,
                value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
            )

    def test_calculate_value_change_undefined_when_previous_zero(self) -> None:
        """
        GIVEN a zero previous value
        WHEN percent or annualized outputs are requested
        THEN None is returned while absolute and bps remain defined
        """
        assert (
            calculate_value_change(
                current=5.0,
                previous=0.0,
                value_change_type=ValueChangeType.ABSOLUTE,
            )
            == 5.0
        )
        assert (
            calculate_value_change(
                current=5.0,
                previous=0.0,
                value_change_type=ValueChangeType.BPS,
            )
            == 500.0
        )
        assert (
            calculate_value_change(
                current=5.0,
                previous=0.0,
                value_change_type=ValueChangeType.PERCENT,
            )
            is None
        )
        assert (
            calculate_value_change(
                current=5.0,
                previous=0.0,
                value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
                annualized_ratio=4,
            )
            is None
        )

    def test_calculate_value_change_skips_negative_levels(self) -> None:
        """
        GIVEN a negative current or previous level
        WHEN PERCENT or ANNUALIZED_PERCENT is requested
        THEN None is returned because percent growth is not defined
        """
        assert (
            calculate_value_change(
                current=-5.0,
                previous=-10.0,
                value_change_type=ValueChangeType.PERCENT,
            )
            is None
        )
        assert (
            calculate_value_change(
                current=-1.0,
                previous=100.0,
                value_change_type=ValueChangeType.PERCENT,
            )
            is None
        )
        assert (
            calculate_value_change(
                current=-1.0,
                previous=100.0,
                value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
                annualized_ratio=4,
            )
            is None
        )

    def test_calculate_value_change_missing_inputs(self) -> None:
        """
        GIVEN a missing current or previous value
        WHEN calculate_value_change is called
        THEN None is returned for every value-change type
        """
        for value_change_type in ValueChangeType:
            assert (
                calculate_value_change(
                    current=None,
                    previous=100.0,
                    value_change_type=value_change_type,
                )
                is None
            )
            assert (
                calculate_value_change(
                    current=100.0,
                    previous=None,
                    value_change_type=value_change_type,
                    annualized_ratio=4,
                )
                is None
            )

    def test_percent_change_requires_a_positive_base(self) -> None:
        """
        GIVEN positive, negative, and zero previous levels
        WHEN percent change is computed
        THEN only a positive previous returns a rate
        """
        percent_change: float | None = calculate_value_change(
            current=1.19,
            previous=1.22,
            value_change_type=ValueChangeType.PERCENT,
        )
        assert percent_change is not None
        assert round(number=percent_change, ndigits=10) == round(
            number=(1.19 - 1.22) / 1.22 * 100.0, ndigits=10
        )
        assert (
            calculate_value_change(
                current=5,
                previous=0,
                value_change_type=ValueChangeType.PERCENT,
            )
            is None
        )
        assert (
            calculate_value_change(
                current=5,
                previous=-1,
                value_change_type=ValueChangeType.PERCENT,
            )
            is None
        )

    def test_annualized_percent_raises_a_quarter_to_a_year(self) -> None:
        """
        GIVEN a 10 percent quarterly change and a 1.4845 percent three-month change
        WHEN each is raised to an annual pace
        THEN the paces are 46.41 percent and about 6.07 percent
        """
        quarter: float | None = calculate_value_change(
            current=1.10,
            previous=1.0,
            value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
            annualized_ratio=4.0,
        )
        momentum: float | None = calculate_value_change(
            current=1.0 + 1.4845 / 100.0,
            previous=1.0,
            value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
            annualized_ratio=4.0,
        )
        assert quarter is not None
        assert momentum is not None
        assert round(number=quarter, ndigits=2) == 46.41
        assert round(number=momentum, ndigits=2) == 6.07

    def test_compound_growth_from_100_to_133_1_is_ten_percent(self) -> None:
        """
        GIVEN a level rising from 100 to 133.1 over three years
        WHEN cumulative growth and the compound annual pace are calculated
        THEN the cumulative change is 33.1 percent and the annual pace is 10 percent
        """
        cumulative: float | None = calculate_value_change(
            current=133.1,
            previous=100.0,
            value_change_type=ValueChangeType.PERCENT,
        )
        annual: float | None = calculate_value_change(
            current=133.1,
            previous=100.0,
            value_change_type=ValueChangeType.ANNUALIZED_PERCENT,
            annualized_ratio=1.0 / 3.0,
        )
        assert cumulative is not None and annual is not None
        assert round(number=cumulative, ndigits=4) == 33.1
        assert round(number=annual, ndigits=10) == 10


class TestScaleAndAnnualizedPeriodAmounts(SimpleTestCase):
    """Thousand-power scaling and SAAR → period amount helpers."""

    def test_scale_value_by_thousand_powers(self) -> None:
        """
        GIVEN an amount and a thousand-power difference
        WHEN scaling the value
        THEN the amount moves by 1000 raised to that power
        """
        assert (
            scale_value_by_thousand_powers(value=34_000.0, power_difference=-1) == 34.0
        )
        assert (
            scale_value_by_thousand_powers(value=3.5955, power_difference=1) == 3_595.5
        )

    def test_convert_annualized_levels_to_period_amounts(self) -> None:
        """
        GIVEN annualized quarterly levels
        WHEN converting with periods_per_year=4
        THEN each value is divided by 4
        """
        points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=400.0),
            TimeSeriesPoint(period=date(year=2024, month=4, day=1), value=440.0),
        ]
        assert convert_annualized_levels_to_period_amounts(
            points=points, periods_per_year=4
        ) == [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=100.0),
            TimeSeriesPoint(period=date(year=2024, month=4, day=1), value=110.0),
        ]


class TestLookbackAndYearAggregation(SimpleTestCase):
    """Lookback percent change and calendar-year sum / average helpers."""

    def test_build_percent_change_vs_lookback_period_quarterly(self) -> None:
        """
        GIVEN quarterly levels
        WHEN computing percent change with a 3-month lookback
        THEN each point compares to the prior quarter
        """
        points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2023, month=1, day=1), value=100.0),
            TimeSeriesPoint(period=date(year=2023, month=4, day=1), value=102.0),
            TimeSeriesPoint(period=date(year=2023, month=7, day=1), value=104.0),
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=110.0),
        ]
        assert build_percent_change_vs_lookback_period(
            points=points, lookback_months=3
        ) == [
            TimeSeriesPoint(period=date(year=2023, month=4, day=1), value=2.0),
            TimeSeriesPoint(
                period=date(year=2023, month=7, day=1),
                value=(104.0 - 102.0) / 102.0 * 100,
            ),
        ]

    def test_build_percent_change_vs_lookback_period_annualized(self) -> None:
        """
        GIVEN quarterly levels and annualized_ratio=4
        WHEN computing lookback percent change
        THEN compounded annualized percent is returned
        """
        points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2023, month=1, day=1), value=100.0),
            TimeSeriesPoint(period=date(year=2023, month=4, day=1), value=102.0),
        ]
        assert build_percent_change_vs_lookback_period(
            points=points, lookback_months=3, annualized_ratio=4.0
        ) == [
            TimeSeriesPoint(
                period=date(year=2023, month=4, day=1),
                value=((102.0 / 100.0) ** 4 - 1) * 100,
            ),
        ]

    def test_build_percent_change_vs_lookback_period_drops_negative_levels(
        self,
    ) -> None:
        """
        GIVEN a lookback pair with negative levels and a later positive pair
        WHEN computing lookback percent change
        THEN only the positive pair is kept
        """
        points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2010, month=1, day=1), value=-509.192),
            TimeSeriesPoint(period=date(year=2010, month=4, day=1), value=-542.514),
            TimeSeriesPoint(period=date(year=2010, month=7, day=1), value=100.0),
            TimeSeriesPoint(period=date(year=2010, month=10, day=1), value=110.0),
        ]
        assert build_percent_change_vs_lookback_period(
            points=points, lookback_months=3
        ) == [
            TimeSeriesPoint(period=date(year=2010, month=10, day=1), value=10.0),
        ]

    def test_sum_and_average_points_by_calendar_year(self) -> None:
        """
        GIVEN four quarterly points in one year and two in another
        WHEN summing and averaging with required_observations=4
        THEN only the complete year is kept
        """
        points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=10.0),
            TimeSeriesPoint(period=date(year=2024, month=4, day=1), value=20.0),
            TimeSeriesPoint(period=date(year=2024, month=7, day=1), value=30.0),
            TimeSeriesPoint(period=date(year=2024, month=10, day=1), value=40.0),
            TimeSeriesPoint(period=date(year=2025, month=1, day=1), value=50.0),
            TimeSeriesPoint(period=date(year=2025, month=4, day=1), value=60.0),
        ]
        assert sum_points_by_calendar_year(points=points, required_observations=4) == [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=100.0),
        ]
        assert average_points_by_calendar_year(
            points=points, required_observations=4
        ) == [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=25.0),
        ]


class TestRatioAndYtdHelpers(SimpleTestCase):
    """Ratio percent, YTD cumulative, collapse, and same-period YoY helpers."""

    def test_build_ratio_percent_time_series(self) -> None:
        """
        GIVEN numerator and denominator series on shared periods
        WHEN building the ratio percent series
        THEN missing or zero denominators are dropped
        """
        numerator_points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=50.0),
            TimeSeriesPoint(period=date(year=2024, month=4, day=1), value=60.0),
            TimeSeriesPoint(period=date(year=2024, month=7, day=1), value=70.0),
        ]
        denominator_points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=100.0),
            TimeSeriesPoint(period=date(year=2024, month=4, day=1), value=0.0),
        ]
        assert build_ratio_percent_time_series(
            numerator_points=numerator_points, denominator_points=denominator_points
        ) == [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=50.0),
        ]

    def test_build_year_to_date_cumulative_time_series_monthly(self) -> None:
        """
        GIVEN monthly levels with a mid-year gap
        WHEN building year-to-date cumulative totals
        THEN contiguous months accumulate and the gap stops that year
        """
        points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=10.0),
            TimeSeriesPoint(period=date(year=2024, month=2, day=1), value=20.0),
            TimeSeriesPoint(period=date(year=2024, month=4, day=1), value=40.0),
            TimeSeriesPoint(period=date(year=2025, month=1, day=1), value=5.0),
            TimeSeriesPoint(period=date(year=2025, month=2, day=1), value=7.0),
        ]
        assert build_year_to_date_cumulative_time_series(
            points=points, step=YearToDateStep.MONTHLY
        ) == [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=10.0),
            TimeSeriesPoint(period=date(year=2024, month=2, day=1), value=30.0),
            TimeSeriesPoint(period=date(year=2025, month=1, day=1), value=5.0),
            TimeSeriesPoint(period=date(year=2025, month=2, day=1), value=12.0),
        ]

    def test_collapse_to_latest_point_per_calendar_year(self) -> None:
        """
        GIVEN several points across two years
        WHEN collapsing to the latest point per calendar year
        THEN each year keeps its latest value on 1 January
        """
        points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2024, month=3, day=1), value=10.0),
            TimeSeriesPoint(period=date(year=2024, month=9, day=1), value=30.0),
            TimeSeriesPoint(period=date(year=2025, month=6, day=1), value=40.0),
        ]
        assert collapse_to_latest_point_per_calendar_year(points=points) == [
            TimeSeriesPoint(period=date(year=2024, month=1, day=1), value=30.0),
            TimeSeriesPoint(period=date(year=2025, month=1, day=1), value=40.0),
        ]

    def test_build_same_period_year_over_year_percent_maps_leap_day_to_feb_28(
        self,
    ) -> None:
        """
        GIVEN a 29 Feb observation and a 28 Feb value one year earlier
        WHEN building same-period year-over-year percent points
        THEN 29 Feb compares against 28 Feb of the prior year
        """
        points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2023, month=2, day=28), value=100.0),
            TimeSeriesPoint(period=date(year=2024, month=2, day=28), value=110.0),
            TimeSeriesPoint(period=date(year=2024, month=2, day=29), value=120.0),
        ]
        assert build_same_period_year_over_year_percent_time_series(points=points) == [
            TimeSeriesPoint(period=date(year=2024, month=2, day=28), value=10.0),
            TimeSeriesPoint(period=date(year=2024, month=2, day=29), value=20.0),
        ]

    def test_build_same_period_year_over_year_percent_drops_negative_levels(
        self,
    ) -> None:
        """
        GIVEN a negative same-period pair and a later positive pair
        WHEN building same-period year-over-year percent points
        THEN only the positive pair is kept
        """
        points: list[TimeSeriesPoint] = [
            TimeSeriesPoint(period=date(year=2009, month=4, day=1), value=-509.192),
            TimeSeriesPoint(period=date(year=2010, month=4, day=1), value=-542.514),
            TimeSeriesPoint(period=date(year=2009, month=7, day=1), value=100.0),
            TimeSeriesPoint(period=date(year=2010, month=7, day=1), value=110.0),
        ]
        assert build_same_period_year_over_year_percent_time_series(points=points) == [
            TimeSeriesPoint(period=date(year=2010, month=7, day=1), value=10.0),
        ]


class TestStreaksAndBreadth(SimpleTestCase):
    """Streaks stop at a missing value, and breadth ignores it."""

    def test_a_missing_value_breaks_the_streak(self) -> None:
        """
        GIVEN a positive run, a gap, and a later positive run
        WHEN the trailing streak is counted
        THEN only the run after the gap is counted
        """
        streak: DirectionalStreak | None = calculate_directional_streak(
            values=[1.0, 1.0, None, 1.0, 1.0]
        )
        assert streak == DirectionalStreak(direction=1, length=2)

    def test_negative_and_neutral_runs_keep_their_sign(self) -> None:
        """
        GIVEN a negative pair and a neutral pair
        WHEN each streak is counted
        THEN the signs are negative and neutral
        """
        negative: DirectionalStreak | None = calculate_directional_streak(
            values=[-2.0, -3.0]
        )
        neutral: DirectionalStreak | None = calculate_directional_streak(
            values=[0.0, 0.0]
        )
        assert negative == DirectionalStreak(direction=-1, length=2)
        assert neutral == DirectionalStreak(direction=0, length=2)

    def test_breadth_leaves_a_missing_value_out_of_the_shares(self) -> None:
        """
        GIVEN one rise, one fall, one zero, and one missing value
        WHEN breadth is calculated
        THEN the shares use the three valid values and the window stays four
        """
        breadth: DirectionalBreadth | None = calculate_directional_breadth(
            values=[1.0, -1.0, 0.0, None]
        )
        assert breadth == DirectionalBreadth(
            positive_share=100.0 / 3.0,
            negative_share=100.0 / 3.0,
            neutral_share=100.0 / 3.0,
            valid_count=3,
            expected_count=4,
        )


class TestLogLinearAndLinearFits(SimpleTestCase):
    """Log-linear and linear fits on dated levels."""

    def test_flat_positive_level_has_zero_trend(self) -> None:
        """
        GIVEN three equal positive levels
        WHEN the log-linear annualized growth is fit
        THEN the trend is zero
        """
        growth: float | None = calculate_log_linear_annualized_percent(
            values_oldest_first=[100.0, 100.0, 100.0],
            periods_per_year=4,
        )
        assert growth == 0.0

    def test_short_or_non_positive_level_is_unavailable(self) -> None:
        """
        GIVEN fewer than three points, a non-positive level, or a non-positive frequency
        WHEN the log-linear trend is fit
        THEN None is returned
        """
        assert (
            calculate_log_linear_annualized_percent(
                values_oldest_first=[100.0, 110.0],
                periods_per_year=4,
            )
            is None
        )
        assert (
            calculate_log_linear_annualized_percent(
                values_oldest_first=[100.0, 0.0, 110.0],
                periods_per_year=4,
            )
            is None
        )
        assert (
            calculate_log_linear_annualized_percent(
                values_oldest_first=[100.0, 110.0, 120.0],
                periods_per_year=0,
            )
            is None
        )

    def test_a_flat_level_then_a_ten_percent_jump_deviates_by_ten(self) -> None:
        """
        GIVEN twelve flat levels of 100
        WHEN the next level of 110 is compared with the extrapolated trend
        THEN the deviation is 10 percent and the fitted growth is zero
        """
        fit: LogLinearFit | None = calculate_log_linear_fit(
            values_oldest_first=[100.0] * 12, periods_per_year=4
        )
        assert fit is not None
        trend_level: float = calculate_extrapolated_log_level(fit=fit, time_index=12)
        assert round(number=fit.annualized_percent, ndigits=10) == 0
        assert round(number=trend_level, ndigits=10) == 100
        assert round(number=100.0 * (110.0 / trend_level - 1.0), ndigits=4) == 10

    def test_an_exact_exponential_is_on_its_own_trend(self) -> None:
        """
        GIVEN a level that grows at a constant log pace
        WHEN the next point is compared with the fit of the earlier points
        THEN the deviation is zero
        """
        earlier: list[float] = [100.0 * math.exp(0.01 * index) for index in range(12)]
        fit: LogLinearFit | None = calculate_log_linear_fit(
            values_oldest_first=earlier, periods_per_year=4
        )
        assert fit is not None
        trend_level: float = calculate_extrapolated_log_level(fit=fit, time_index=12)
        actual: float = 100.0 * math.exp(0.12)
        assert abs(100.0 * (actual / trend_level - 1.0)) < 1e-9

    def test_a_linear_fit_recovers_a_unit_slope(self) -> None:
        """
        GIVEN levels 1, 2, and 3
        WHEN a linear trend is fit
        THEN the slope is 1 and the annual change follows the frequency
        """
        fit = calculate_linear_fit(
            values_oldest_first=[1.0, 2.0, 3.0], periods_per_year=4
        )
        assert fit is not None
        assert fit.slope == 1.0
        assert fit.annual_change == 4.0
        assert fit.r_squared == 1.0
