"""Tests for quarterly and annual economic-recap period gates."""

from datetime import date

from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from llm_analysis.models import EconomicRecapHorizonChoices
from llm_analysis.services.economic_analysis.context.economic_indicator.coverage_period import (
    EconomicRecapPeriod,
    get_annual_economic_recap_period,
    get_default_annual_recap_year,
    get_observation_period_limit,
    get_quarterly_economic_recap_period,
)


def test_january_first_writes_prior_year_quarter_and_two_years_back() -> None:
    """
    GIVEN 1 January 2026
    WHEN the quarterly and annual targets are chosen
    THEN the quarterly recap is 2025 Q3 and the annual recap is 2024
    """
    as_of: date = date(year=2026, month=1, day=1)
    assert get_quarterly_economic_recap_period(as_of=as_of) == EconomicRecapPeriod(
        horizon=EconomicRecapHorizonChoices.QUARTERLY,
        year=2025,
        quarter=3,
    )
    assert get_annual_economic_recap_period(as_of=as_of) == EconomicRecapPeriod(
        horizon=EconomicRecapHorizonChoices.ANNUAL,
        year=2024,
        quarter=None,
    )


def test_later_quarter_starts_write_the_previous_year() -> None:
    """
    GIVEN 1 April, 1 July, and 1 October 2026
    WHEN the annual target is chosen
    THEN each date writes 2025
    """
    april: EconomicRecapPeriod | None = get_annual_economic_recap_period(
        as_of=date(year=2026, month=4, day=1)
    )
    july: EconomicRecapPeriod | None = get_annual_economic_recap_period(
        as_of=date(year=2026, month=7, day=1)
    )
    october: EconomicRecapPeriod | None = get_annual_economic_recap_period(
        as_of=date(year=2026, month=10, day=1)
    )
    expected: EconomicRecapPeriod = EconomicRecapPeriod(
        horizon=EconomicRecapHorizonChoices.ANNUAL,
        year=2025,
        quarter=None,
    )
    assert april == expected
    assert july == expected
    assert october == expected


def test_quarterly_pack_caps_annual_observations_at_the_previous_year() -> None:
    """
    GIVEN a 2025 Q2 reporting window
    WHEN observation limits are chosen by frequency
    THEN monthly and quarterly stop at 30 June 2025 and annual stops at 2024
    """
    period_end: date = date(year=2025, month=6, day=30)
    assert (
        get_observation_period_limit(
            frequency=EconomicPublicationFrequencyChoices.MONTHLY.value,
            year=2025,
            quarter=2,
            period_end=period_end,
        )
        == period_end
    )
    assert (
        get_observation_period_limit(
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
            year=2025,
            quarter=2,
            period_end=period_end,
        )
        == period_end
    )
    assert get_observation_period_limit(
        frequency=EconomicPublicationFrequencyChoices.ANNUAL.value,
        year=2025,
        quarter=2,
        period_end=period_end,
    ) == date(year=2024, month=12, day=31)
    assert get_observation_period_limit(
        frequency=EconomicPublicationFrequencyChoices.ANNUAL.value,
        year=2024,
        quarter=None,
        period_end=date(year=2024, month=12, day=31),
    ) == date(year=2024, month=12, day=31)


def test_other_first_of_month_skips_and_january_default_is_two_years_back() -> None:
    """
    GIVEN 1 February 2026 and a January calendar day
    WHEN the schedule target and the annual dropdown default are chosen
    THEN both jobs skip and the dropdown sits on Y−2
    """
    as_of: date = date(year=2026, month=2, day=1)
    assert get_quarterly_economic_recap_period(as_of=as_of) is None
    assert get_annual_economic_recap_period(as_of=as_of) is None
    assert get_default_annual_recap_year(today=date(year=2026, month=1, day=15)) == 2024
    assert get_default_annual_recap_year(today=date(year=2026, month=4, day=1)) == 2025
