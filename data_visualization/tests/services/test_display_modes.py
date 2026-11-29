"""Tests for economic indicator display-mode transforms."""

from datetime import date

from django.test import SimpleTestCase

from core.services.calculations.time_series import (
    ValueChangeType,
    calculate_value_change,
)
from data_visualization.services.economic_recap.display_modes import (
    IndicatorValueTriplet,
    TimedEconomicDataValue,
    change_triplet_values_for_mode,
    get_lag_for_mode_change_calculation,
    get_lookback_period_for_mode_change,
)
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
)


class TestGetLagForModeChangeCalculation(SimpleTestCase):
    """Lag lookup for MoM / QoQ / QoQy / YoY modes."""

    def test_raw_always_zero(self):
        """
        GIVEN any publication frequency
        WHEN lag is requested for Raw mode
        THEN the lag is 0
        """
        assert (
            get_lag_for_mode_change_calculation(
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                mode=IndicatorDisplayModeChoices.RAW,
            )
            == 0
        )

    def test_month_lag_is_one(self):
        """
        GIVEN any publication frequency
        WHEN lag is requested for MoM mode
        THEN the lag is 1
        """
        assert (
            get_lag_for_mode_change_calculation(
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                mode=IndicatorDisplayModeChoices.MONTH,
            )
            == 1
        )
        assert (
            get_lag_for_mode_change_calculation(
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                mode=IndicatorDisplayModeChoices.MONTH,
            )
            == 1
        )

    def test_quarter_lags_by_frequency(self):
        """
        GIVEN monthly / quarterly / annual frequency
        WHEN lag is requested for QoQ mode
        THEN the lag is 3 / 1 / 1
        """
        assert (
            get_lag_for_mode_change_calculation(
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                mode=IndicatorDisplayModeChoices.QUARTER,
            )
            == 3
        )
        assert (
            get_lag_for_mode_change_calculation(
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                mode=IndicatorDisplayModeChoices.QUARTER,
            )
            == 1
        )
        assert (
            get_lag_for_mode_change_calculation(
                frequency=EconomicPublicationFrequencyChoices.ANNUAL,
                mode=IndicatorDisplayModeChoices.ANNUALIZED_QUARTER,
            )
            == 1
        )

    def test_annual_lags_by_frequency(self):
        """
        GIVEN monthly / quarterly / annual frequency
        WHEN lag is requested for YoY mode
        THEN the lag is 12 / 4 / 1
        """
        assert (
            get_lag_for_mode_change_calculation(
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                mode=IndicatorDisplayModeChoices.ANNUAL,
            )
            == 12
        )
        assert (
            get_lag_for_mode_change_calculation(
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                mode=IndicatorDisplayModeChoices.ANNUAL,
            )
            == 4
        )
        assert (
            get_lag_for_mode_change_calculation(
                frequency=EconomicPublicationFrequencyChoices.ANNUAL,
                mode=IndicatorDisplayModeChoices.ANNUAL,
            )
            == 1
        )


class TestGetLookbackPeriodForModeChange(SimpleTestCase):
    """Calendar lookback periods for growth modes."""

    def test_monthly_annual_lookback_is_same_month_prior_year(self):
        """
        GIVEN a monthly period and Annual mode
        WHEN resolving the lookback period
        THEN the same calendar month one year earlier is returned
        """
        assert get_lookback_period_for_mode_change(
            period=date(year=2026, month=9, day=1),
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
            mode=IndicatorDisplayModeChoices.ANNUAL,
        ) == date(year=2025, month=9, day=1)


class TestChangeIndicatorValuesMode(SimpleTestCase):
    """Newest-first dated raw series → current / previous / change triplet."""

    def test_empty_series(self):
        """
        GIVEN an empty time series
        WHEN changing mode
        THEN all triplet fields are None
        """
        assert change_triplet_values_for_mode(
            economic_data_time_series=[],
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            mode=IndicatorDisplayModeChoices.RAW,
        ) == IndicatorValueTriplet(current=None, previous=None, change=None)

    def test_raw_absolute_change(self):
        """
        GIVEN a newest-first raw series
        WHEN changing to Raw mode
        THEN current / previous are consecutive levels and change is absolute
        """
        assert change_triplet_values_for_mode(
            economic_data_time_series=[
                TimedEconomicDataValue(
                    period=date(year=2024, month=7, day=1), value=110.0
                ),
                TimedEconomicDataValue(
                    period=date(year=2024, month=4, day=1), value=100.0
                ),
                TimedEconomicDataValue(
                    period=date(year=2024, month=1, day=1), value=90.0
                ),
            ],
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            mode=IndicatorDisplayModeChoices.RAW,
        ) == IndicatorValueTriplet(current=110.0, previous=100.0, change=10.0)

    def test_quarter_percent_growth(self):
        """
        GIVEN a quarterly series with enough history
        WHEN changing to Quarter mode
        THEN current / previous are QoQ percent growths and change is their delta
        """
        # Newest-first: 110, 100, 80 → QoQ at 0 = 10%, QoQ at 1 = 25%
        assert change_triplet_values_for_mode(
            economic_data_time_series=[
                TimedEconomicDataValue(
                    period=date(year=2024, month=7, day=1), value=110.0
                ),
                TimedEconomicDataValue(
                    period=date(year=2024, month=4, day=1), value=100.0
                ),
                TimedEconomicDataValue(
                    period=date(year=2024, month=1, day=1), value=80.0
                ),
            ],
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            mode=IndicatorDisplayModeChoices.QUARTER,
        ) == IndicatorValueTriplet(current=10.0, previous=25.0, change=-15.0)

    def test_monthly_yoy_uses_calendar_month_not_observation_count(self):
        """
        GIVEN monthly CPI with Sep 2025 missing and Aug 2025 present
        WHEN changing to Annual (YoY) mode
        THEN Sep YoY is None; Aug YoY still uses Aug 2025
        """
        previous_yoy = calculate_value_change(
            current=334.131, previous=323.291, value_change_type=ValueChangeType.PERCENT
        )
        assert change_triplet_values_for_mode(
            economic_data_time_series=[
                TimedEconomicDataValue(
                    period=date(year=2026, month=9, day=1), value=336.298
                ),
                TimedEconomicDataValue(
                    period=date(year=2026, month=8, day=1), value=334.131
                ),
                TimedEconomicDataValue(
                    period=date(year=2025, month=8, day=1), value=323.291
                ),
            ],
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
            mode=IndicatorDisplayModeChoices.ANNUAL,
        ) == IndicatorValueTriplet(current=None, previous=previous_yoy, change=None)

    def test_monthly_yoy_matches_same_calendar_month(self):
        """
        GIVEN monthly CPI with Sep 2026 and Sep 2025
        WHEN changing to Annual (YoY) mode
        THEN YoY uses the same calendar month one year earlier
        """
        current_yoy = calculate_value_change(
            current=336.298, previous=324.245, value_change_type=ValueChangeType.PERCENT
        )
        previous_yoy = calculate_value_change(
            current=334.131, previous=323.291, value_change_type=ValueChangeType.PERCENT
        )
        assert change_triplet_values_for_mode(
            economic_data_time_series=[
                TimedEconomicDataValue(
                    period=date(year=2026, month=9, day=1), value=336.298
                ),
                TimedEconomicDataValue(
                    period=date(year=2026, month=8, day=1), value=334.131
                ),
                TimedEconomicDataValue(
                    period=date(year=2025, month=9, day=1), value=324.245
                ),
                TimedEconomicDataValue(
                    period=date(year=2025, month=8, day=1), value=323.291
                ),
            ],
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
            mode=IndicatorDisplayModeChoices.ANNUAL,
        ) == IndicatorValueTriplet(
            current=current_yoy,
            previous=previous_yoy,
            change=(
                current_yoy - previous_yoy
                if current_yoy is not None and previous_yoy is not None
                else None
            ),
        )
