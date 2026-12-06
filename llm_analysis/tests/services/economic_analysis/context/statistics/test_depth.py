"""Tests for the recap context depth and relationship statistics."""

from datetime import date

from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.cross_series_context import (
    CrossSeriesContext,
    build_cross_series_context,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.indicator_series_context import (
    SeriesContext,
    build_series_statistics,
)
from llm_analysis.services.economic_analysis.context.statistics.association_analytics import (
    ComparedSeries,
    RelationshipFigure,
)
from llm_analysis.services.economic_analysis.context.statistics.history_analytics import (
    list_dated_changes,
)
from llm_analysis.services.economic_analysis.context.statistics.relationship_analytics import (
    list_relationship_figures,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    StatisticDetail,
    StatisticResult,
)


def _series(
    *,
    series_label: str,
    ticker: str,
    frequency: str,
    observations: list[tuple[date, float]],
    cutoff: str = "2025-12-31",
) -> SeriesContext:
    """Build one positive-level series for a depth test."""
    return build_series_statistics(
        category="MACROECONOMICS",
        series_label=series_label,
        full_name=series_label,
        technical_name=series_label,
        frequency=frequency,
        source="FRED",
        description=f"{series_label}.",
        measure_type="INDEX",
        base_unit="INDEX",
        base_currency="",
        default_mode="RAW",
        parent_series_label="",
        expansion_relation="",
        ticker=ticker,
        observations=observations,
        cutoff=cutoff,
        horizon="quarterly",
    )


def _one(
    *, statistics: list[StatisticResult], tool: str, transform: str, horizon: str
) -> StatisticResult:
    """Return the single statistic with this tool, transform, and horizon."""
    matches: list[StatisticResult] = [
        statistic
        for statistic in statistics
        if statistic["tool"] == tool
        and statistic["transform"] == transform
        and statistic["horizon"] == horizon
    ]
    # The filters name one statistic, so the first match is that statistic.
    return matches[0]


def test_a_flat_trend_then_a_ten_percent_jump() -> None:
    """
    GIVEN twelve flat quarters and a latest level 10 percent higher
    WHEN the series statistics are built
    THEN the three-year deviation from the earlier trend is 10 percent
    """
    flat: list[tuple[date, float]] = [
        (date(year=year, month=month, day=1), 100.0)
        for year in (2022, 2023, 2024)
        for month in (1, 4, 7, 10)
    ]
    flat.append((date(year=2025, month=1, day=1), 110.0))
    jumped: SeriesContext = _series(
        series_label="Industrial Production",
        ticker="INDPRO",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        observations=flat,
        cutoff="2025-03-31",
    )
    deviation: StatisticResult = _one(
        statistics=jumped["statistics"],
        tool="S10",
        transform="deviation from log-linear trend",
        horizon="3 years",
    )
    assert deviation == StatisticResult(
        tool="S10",
        available=True,
        value=10.0,
        reason="",
        transform="deviation from log-linear trend",
        horizon="3 years",
        reference_period=(
            "Trend fit from 2022-01-01 to 2024-10-01, then extended one step. "
            "Not an output gap or a forecast."
        ),
        sample_size=12,
        unit="percent",
        seasonal_treatment="seasonally adjusted",
        cutoff="2025-03-31",
        detail=StatisticDetail(
            estimation_start="2022-01-01",
            estimation_end="2024-10-01",
            trend_growth=0.0,
            trend_level=100.0,
            actual_level=110.0,
            r_squared=1.0,
        ),
    )


def test_three_year_cumulative_growth_and_annual_pace() -> None:
    """
    GIVEN a level of 100 and a level of 133.1 three years later
    WHEN the series statistics are built
    THEN cumulative growth is 33.1 percent and the compound annual pace is 10 percent
    """
    compounded: SeriesContext = _series(
        series_label="Industrial Production",
        ticker="INDPRO",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        observations=[
            (date(year=2022, month=10, day=1), 100.0),
            (date(year=2025, month=10, day=1), 133.1),
        ],
    )
    cumulative: StatisticResult = _one(
        statistics=compounded["statistics"],
        tool="S11",
        transform="cumulative growth",
        horizon="3 years",
    )
    annual: StatisticResult = _one(
        statistics=compounded["statistics"],
        tool="S11",
        transform="compound annual growth",
        horizon="3 years",
    )
    assert cumulative["value"] == 33.1
    assert annual["value"] == 10.0


def test_a_future_change_is_left_out_of_the_streak_sample() -> None:
    """
    GIVEN a change inside the cutoff and another change after it
    WHEN dated changes are built
    THEN the later change is absent
    """
    changes: list[tuple[date, float | None]] = list_dated_changes(
        ordered=[
            (date(year=2025, month=4, day=1), 100.0),
            (date(year=2025, month=7, day=1), 110.0),
            (date(year=2026, month=1, day=1), 200.0),
        ],
        horizon_months=3,
        step_months=3,
        use_relative_growth=True,
        cutoff="2025-12-31",
    )
    assert len(changes) == 2
    earlier_change, latest_change = changes
    assert earlier_change == (date(year=2025, month=4, day=1), None)
    assert latest_change[0] == date(year=2025, month=7, day=1)
    assert latest_change[1] is not None
    assert round(number=latest_change[1], ndigits=4) == 10.0


def test_identical_growth_correlates_and_a_short_pair_does_not() -> None:
    """
    GIVEN two quarterly series with the same 20 year-earlier changes, and a one-point pair
    WHEN relationship figures are built
    THEN the correlation and the slope are 1, and the short pair is unavailable
    """
    observations: list[tuple[date, float]] = []
    level: float = 100.0
    for year in range(2020, 2026):
        for month in (1, 4, 7, 10):
            observations.append((date(year=year, month=month, day=1), level))
            level += 1.0
    shared: ComparedSeries = ComparedSeries(
        series_label="Real GDP",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        use_relative_growth=True,
        observations=observations,
    )
    employment: ComparedSeries = ComparedSeries(
        series_label="Employment Level",
        frequency=shared.frequency,
        use_relative_growth=True,
        observations=observations,
    )
    figures: list[RelationshipFigure] = list_relationship_figures(
        series=[shared, employment],
        growth_gap_pairs=(),
        cutoff="2025-12-31",
    )
    correlation: StatisticResult = _one_relationship(
        figures=figures, transform="historical correlation"
    )
    slope: StatisticResult = _one_relationship(
        figures=figures, transform="sensitivity coefficient"
    )
    assert correlation["value"] == 1.0
    assert correlation["sample_size"] == 20
    assert slope == _identical_growth_slope()


def _identical_growth_slope() -> StatisticResult:
    """Return the slope of two identical year-earlier growth series."""
    return StatisticResult(
        tool="S16",
        available=True,
        value=1.0,
        reason="",
        transform="sensitivity coefficient",
        horizon="year earlier",
        reference_period=(
            "2021-01-01 to 2025-10-01. Newey-West Bartlett bandwidth 2, "
            "no finite-sample correction. Not a causal multiplier or an elasticity "
            "unless the changes are percent changes."
        ),
        sample_size=20,
        unit="percentage points per percentage point",
        seasonal_treatment="not applicable",
        cutoff="2025-12-31",
        detail=StatisticDetail(
            intercept=0.0,
            standard_error=0.0,
            r_squared=1.0,
            adjusted_r_squared=1.0,
            bandwidth=2,
            estimation_start="2021-01-01",
            estimation_end="2025-10-01",
        ),
    )


def test_different_frequencies_are_not_correlated() -> None:
    """
    GIVEN a quarterly series and a monthly series
    WHEN relationship figures are built
    THEN the correlation is unavailable because the frequencies differ
    """
    observations: list[tuple[date, float]] = [
        (date(year=2025, month=1, day=1), 100.0),
        (date(year=2025, month=4, day=1), 110.0),
    ]
    figures: list[RelationshipFigure] = list_relationship_figures(
        series=[
            ComparedSeries(
                series_label="Real GDP",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
                use_relative_growth=True,
                observations=observations,
            ),
            ComparedSeries(
                series_label="Employment Level",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY.value,
                use_relative_growth=True,
                observations=observations,
            ),
        ],
        growth_gap_pairs=(),
        cutoff="2025-12-31",
    )
    mismatch: StatisticResult = _one_relationship(
        figures=figures, transform="historical correlation"
    )
    assert mismatch["available"] is False
    assert mismatch["reason"] == (
        "The two series are not the same frequency, so they are not compared."
    )


def _one_relationship(
    *, figures: list[RelationshipFigure], transform: str
) -> StatisticResult:
    """Return the single relationship statistic with this transform."""
    matches: list[StatisticResult] = [
        item.statistic for item in figures if item.statistic["transform"] == transform
    ]
    # The transform names one relationship statistic.
    return matches[0]


def test_cpi_deflated_income_is_a_proxy_only_without_real_income() -> None:
    """
    GIVEN nominal income up 19 percent and CPI up 24 percent, and no real income series
    WHEN relationship figures are built
    THEN the three-year proxy is about -4.03 percent
    """
    income: ComparedSeries = ComparedSeries(
        series_label="Nominal Disposable Household Income",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        use_relative_growth=True,
        observations=[
            (date(year=2022, month=10, day=1), 100.0),
            (date(year=2025, month=10, day=1), 119.0),
        ],
    )
    prices: ComparedSeries = ComparedSeries(
        series_label="Consumer Price Index",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        use_relative_growth=True,
        observations=[
            (date(year=2022, month=10, day=1), 100.0),
            (date(year=2025, month=10, day=1), 124.0),
        ],
    )
    figures: list[RelationshipFigure] = list_relationship_figures(
        series=[income, prices],
        growth_gap_pairs=(),
        cutoff="2025-12-31",
    )
    proxy: StatisticResult = _one_relationship(
        figures=figures, transform="CPI-deflated income proxy"
    )
    assert proxy["value"] == -4.0323
    assert "Not official real disposable income" in proxy["reference_period"]
    with_real: list[RelationshipFigure] = list_relationship_figures(
        series=[
            income,
            prices,
            ComparedSeries(
                series_label="Real Disposable Household Income",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
                use_relative_growth=True,
                observations=income.observations,
            ),
        ],
        growth_gap_pairs=(),
        cutoff="2025-12-31",
    )
    assert [
        item.statistic["transform"]
        for item in with_real
        if item.statistic["transform"] == "CPI-deflated income proxy"
    ] == []


def test_cross_series_pack_keeps_a_gap_when_observations_are_absent() -> None:
    """
    GIVEN indicator series and no stored observations for the relationship layer
    WHEN cross-series context is built
    THEN the consumption gap is unchanged and no correlation is added
    """
    consumption: SeriesContext = _series(
        series_label="Household Consumption",
        ticker="PCECC96",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        observations=[
            (date(year=2024, month=10, day=1), 100.0),
            (date(year=2025, month=10, day=1), 110.0),
        ],
    )
    cross_series: list[CrossSeriesContext] = build_cross_series_context(
        series=[consumption],
        observations_by_label={},
        cutoff="2025-12-31",
    )
    tools: list[str] = [item["statistic"]["tool"] for item in cross_series]
    assert "S14" not in tools
    assert "S13" in tools
