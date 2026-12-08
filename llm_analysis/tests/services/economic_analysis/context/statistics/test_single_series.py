"""Tests for economic-recap statistic labels and context rules."""

from datetime import date

from django.test import TestCase

from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
    IndicatorMeasureTypeChoices,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.cross_series_context import (
    CrossSeriesContext,
    _description_marks_annualized_flow,
    build_cross_series_context,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.indicator_series_context import (
    SeriesContext,
    build_series_statistics,
)
from llm_analysis.services.economic_analysis.context.market_yields_context import (
    list_market_yield_statistics,
)
from llm_analysis.services.economic_analysis.context.statistics.contribution_analytics import (
    list_contribution_statistics,
)
from llm_analysis.services.economic_analysis.context.statistics.history_analytics import (
    calculate_position_statistic,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    StatisticResult,
)
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceSourceChoices,
)


def test_short_history_is_an_unavailable_position() -> None:
    """
    GIVEN a monthly history shorter than the required sample
    WHEN historical position is requested
    THEN the result is unavailable and names the required sample
    """
    position: StatisticResult = calculate_position_statistic(
        tool="S5",
        current=5,
        historical_values=[1, 2, 3],
        minimum_sample=36,
        unit="percent",
        seasonal_treatment="seasonally adjusted",
        cutoff="2025-12-31",
        robust=False,
    )
    assert position["available"] is False
    assert position["value"] is None
    assert "36" in position["reason"]


def _build_level_series(
    *,
    ticker: str,
    frequency: str,
    measure_type: str,
    observations: list[tuple[date, float]],
    series_label: str = "Real GDP",
    base_unit: str = "B",
    horizon: str = "quarterly",
    description: str | None = None,
) -> SeriesContext:
    """Build one series context with the fields the context builder requires."""
    return build_series_statistics(
        category="MACROECONOMICS",
        series_label=series_label,
        full_name=series_label,
        technical_name=series_label,
        frequency=frequency,
        source="FRED",
        description=description if description is not None else f"{series_label}.",
        measure_type=measure_type,
        base_unit=base_unit,
        base_currency="USD",
        default_mode="RAW",
        parent_series_label="",
        expansion_relation="",
        ticker=ticker,
        observations=observations,
        cutoff="2025-12-31",
        horizon=horizon,
    )


def _available(
    *,
    tool: str,
    value: float,
    transform: str,
    horizon: str,
    reference_period: str,
    sample_size: int,
    unit: str,
) -> StatisticResult:
    """Return one available statistic with the fields the context always sets."""
    return StatisticResult(
        tool=tool,
        available=True,
        value=value,
        reason="",
        transform=transform,
        horizon=horizon,
        reference_period=reference_period,
        sample_size=sample_size,
        unit=unit,
        seasonal_treatment="seasonally adjusted",
        cutoff="2025-12-31",
    )


def _unavailable(
    *, tool: str, reason: str, transform: str, horizon: str, unit: str
) -> StatisticResult:
    """Return one unavailable statistic with the fields the context always sets."""
    return StatisticResult(
        tool=tool,
        available=False,
        value=None,
        reason=reason,
        transform=transform,
        horizon=horizon,
        reference_period="",
        sample_size=None,
        unit=unit,
        seasonal_treatment="seasonally adjusted",
        cutoff="2025-12-31",
    )


def test_annualized_flow_is_divided_before_the_sum_and_nsa_skips_momentum() -> None:
    """
    GIVEN an annualized quarterly flow and a not-seasonally-adjusted monthly series
    WHEN their statistics are built
    THEN the flow sum divides by 4 and short-term momentum is unavailable
    """
    annualized: SeriesContext = _build_level_series(
        ticker="GDPC1",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.FLOW.value,
        observations=[
            (date(year=2025, month=4, day=1), 400.0),
            (date(year=2025, month=7, day=1), 400.0),
            (date(year=2025, month=10, day=1), 400.0),
        ],
    )
    flow_sums: list[float | None] = [
        statistic["value"]
        for statistic in annualized["statistics"]
        if statistic["tool"] == "flow_sum" and statistic["available"]
    ]
    assert flow_sums == [300.0]
    nsa: SeriesContext = _build_level_series(
        ticker="nasq_10_nf_tr_nos",
        frequency=EconomicPublicationFrequencyChoices.MONTHLY.value,
        measure_type=IndicatorMeasureTypeChoices.INDEX.value,
        observations=[
            (date(year=2025, month=month, day=1), 100.0 + month)
            for month in range(1, 7)
        ],
    )
    momentum: list[str] = [
        statistic["tool"]
        for statistic in nsa["statistics"]
        if statistic["tool"] == "S2" and statistic["available"]
    ]
    unavailable_momentum: list[bool] = [
        statistic["available"]
        for statistic in nsa["statistics"]
        if statistic["tool"] == "S2"
    ]
    assert momentum == []
    assert unavailable_momentum == [False]


def test_missing_series_is_a_limitation_and_a_rate_skips_momentum() -> None:
    """
    GIVEN a series with no observations and a rate series
    WHEN statistics are built
    THEN the gap is a limitation and the rate is not given short-term momentum
    """
    missing: SeriesContext = _build_level_series(
        ticker="GDPC1",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.FLOW.value,
        observations=[],
    )
    assert missing["statistics"] == []
    assert missing["limitations"] == [
        "No stored observations for Real GDP at or before 2025-12-31."
    ]
    rate: SeriesContext = _build_level_series(
        ticker="UNRATE",
        frequency=EconomicPublicationFrequencyChoices.MONTHLY.value,
        measure_type=IndicatorMeasureTypeChoices.RATE.value,
        observations=[
            (date(year=2025, month=month, day=1), 4.0) for month in range(1, 9)
        ],
    )
    tools: list[str] = [statistic["tool"] for statistic in rate["statistics"]]
    assert "S2" not in tools
    assert all(
        statistic["transform"] != "relative growth" for statistic in rate["statistics"]
    )


def _annualized_quarter_growth() -> StatisticResult:
    """Return the annual pace of a 20 percent quarterly change."""
    return _available(
        tool="S1",
        value=107.36,
        transform="annualized previous-period growth",
        horizon="previous period, annualized",
        reference_period=(
            "Quarterly percent growth raised to an annual pace. Not a forecast, "
            "and not the year-earlier rate."
        ),
        sample_size=2,
        unit="percent",
    )


def _rising_level_statistics() -> list[StatisticResult]:
    """Return the context for 100, then 110, then 132."""
    return [
        _available(
            tool="S1",
            value=20.0,
            transform="relative growth",
            horizon="previous period",
            reference_period="previous period",
            sample_size=2,
            unit="percent",
        ),
        _annualized_quarter_growth(),
        _available(
            tool="S3",
            value=10.0,
            transform="growth acceleration",
            horizon="previous period",
            reference_period=(
                "previous period growth minus the prior previous period growth"
            ),
            sample_size=3,
            unit="percentage points",
        ),
        _available(
            tool="flow_sum",
            value=85.5,
            transform="sum of period flows",
            horizon="latest observations",
            reference_period="divided by 4 because the print is annualized",
            sample_size=3,
            unit="period flow",
        ),
        _unavailable(
            tool="S4",
            reason="Only 3 observations; 12 are required for the 3 years trend.",
            transform="log-linear annualized growth",
            horizon="3 years",
            unit="percent",
        ),
        _unavailable(
            tool="S4",
            reason="Only 3 observations; 20 are required for the 5 years trend.",
            transform="log-linear annualized growth",
            horizon="5 years",
            unit="percent",
        ),
        _unavailable(
            tool="S9",
            reason="Latest level is not below an earlier peak.",
            transform="recovery share",
            horizon="since the last earlier peak",
            unit="percent",
        ),
        *_three_point_depth_statistics(),
    ]


def _three_point_streak_statistics() -> list[StatisticResult]:
    """Return the streak and breadth results for 100, 110, and 132."""
    missing_change: str = "The latest change is missing, so the streak stops."
    return [
        _unavailable(
            tool="S8",
            reason=missing_change,
            transform="year-earlier change streak",
            horizon="year earlier",
            unit="periods",
        ),
        _unavailable(
            tool="S8",
            reason=missing_change,
            transform="year-earlier change acceleration streak",
            horizon="year earlier",
            unit="periods",
        ),
        _unavailable(
            tool="S8",
            reason="The 4-period window has no valid changes.",
            transform="directional breadth",
            horizon="4 year earlier changes",
            unit="percent",
        ),
        _unavailable(
            tool="S8",
            reason="The 8-period window has no valid changes.",
            transform="directional breadth",
            horizon="8 year earlier changes",
            unit="percent",
        ),
        _available(
            tool="S8",
            value=2.0,
            transform="previous-period change streak",
            horizon="previous period",
            reference_period=(
                "positive, 2025-07-01 to 2025-10-01. "
                "A missing change would have broken the run."
            ),
            sample_size=2,
            unit="periods",
        ),
        _available(
            tool="S8",
            value=1.0,
            transform="previous-period change acceleration streak",
            horizon="previous period",
            reference_period=(
                "positive, 2025-10-01 to 2025-10-01. "
                "A missing change would have broken the run."
            ),
            sample_size=1,
            unit="periods",
        ),
    ]


def _three_point_depth_statistics() -> list[StatisticResult]:
    """Return the depth statistics for 100, 110, and 132 with no year-earlier history."""
    missing_position: str = (
        "The latest change is missing, so it has no historical position."
    )
    statistics: list[StatisticResult] = _three_point_streak_statistics()
    statistics.extend(_three_point_longer_horizon_statistics())
    statistics.extend(
        _unavailable(
            tool=tool,
            reason=missing_position,
            transform=f"historical position of {prefix}",
            horizon="history excluding the current change",
            unit=unit,
        )
        for prefix, unit in (
            ("year-earlier change", "percent"),
            ("year-earlier acceleration", "percentage points"),
        )
        for tool in ("S5", "S6", "S7")
    )
    return statistics


def _three_point_longer_horizon_statistics() -> list[StatisticResult]:
    """Return the trend, cumulative, and volatility gaps for a three-point quarter."""
    statistics: list[StatisticResult] = [
        _unavailable(
            tool="S10",
            reason=(
                "Only 2 observations before the latest; "
                f"{window} are required for the {years} years trend."
            ),
            transform="deviation from log-linear trend",
            horizon=f"{years} years",
            unit="percent",
        )
        for years, window in ((3, 12), (5, 20), (10, 40))
    ]
    statistics.extend(
        _unavailable(
            tool="S11",
            reason=f"No level {years} years earlier, so the cumulative change is not computed.",
            transform=transform,
            horizon=f"{years} years",
            unit="percent",
        )
        for years in (3, 5, 10)
        for transform in ("cumulative growth", "compound annual growth")
    )
    statistics.append(
        _unavailable(
            tool="S12",
            reason="Recent volatility needs 8 consecutive year earlier changes.",
            transform="recent volatility",
            horizon="year earlier",
            unit="percentage points",
        )
    )
    return statistics


def test_acceleration_recovery_and_trends_follow_the_level() -> None:
    """
    GIVEN three quarterly levels that rise from 100 to 110 to 132
    WHEN the series statistics are built
    THEN growth, acceleration, the flow sum, both trends, and recovery match
    """
    series: SeriesContext = _build_level_series(
        ticker="GDPC1",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.FLOW.value,
        observations=[
            (date(year=2025, month=4, day=1), 100.0),
            (date(year=2025, month=7, day=1), 110.0),
            (date(year=2025, month=10, day=1), 132.0),
        ],
    )
    assert series["statistics"] == _rising_level_statistics()


def test_recovery_share_uses_the_last_earlier_peak() -> None:
    """
    GIVEN a level that falls from 100 to 80 and then returns to 90
    WHEN recovery is computed
    THEN half of the peak-to-trough drop has been regained
    """
    series: SeriesContext = _build_level_series(
        ticker="INDPRO",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.INDEX.value,
        observations=[
            (date(year=2025, month=4, day=1), 100.0),
            (date(year=2025, month=7, day=1), 80.0),
            (date(year=2025, month=10, day=1), 90.0),
        ],
    )
    recovery: list[StatisticResult] = [
        statistic for statistic in series["statistics"] if statistic["tool"] == "S9"
    ]
    assert recovery == [
        _available(
            tool="S9",
            value=50.0,
            transform="recovery share",
            horizon="since the last earlier peak",
            reference_period="latest level between the last earlier peak and the later trough",
            sample_size=3,
            unit="percent",
        )
    ]


def test_a_rate_is_placed_in_history_and_a_level_is_not() -> None:
    """
    GIVEN a short unemployment rate and a short real GDP level
    WHEN statistics are built
    THEN the rate's level is placed in history and the GDP level is not
    """
    rate: SeriesContext = _build_level_series(
        ticker="UNRATE",
        frequency=EconomicPublicationFrequencyChoices.MONTHLY.value,
        measure_type=IndicatorMeasureTypeChoices.RATE.value,
        base_unit="PERCENT",
        observations=[
            (date(year=2025, month=month, day=1), 4.0) for month in range(1, 9)
        ],
    )
    position: list[StatisticResult] = [
        statistic
        for statistic in rate["statistics"]
        if statistic["transform"] == "historical position"
    ]
    assert position == [
        _unavailable(
            tool=tool,
            reason="Only 7 historical observations; 36 are required.",
            transform="historical position",
            horizon="history excluding the current observation",
            unit="percent",
        )
        for tool in ("S5", "S6", "S7")
    ]
    level: SeriesContext = _build_level_series(
        ticker="GDPC1",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.FLOW.value,
        observations=[
            (date(year=2025, month=4, day=1), 100.0),
            (date(year=2025, month=7, day=1), 110.0),
        ],
    )
    assert [
        statistic
        for statistic in level["statistics"]
        if statistic["transform"]
        in {"historical position", "z-score", "empirical percentile", "robust z-score"}
    ] == []


def test_a_survey_changes_in_points() -> None:
    """
    GIVEN a manufacturing PMI that rises from 48 to 52 over a year
    WHEN statistics are built
    THEN the change is 4 index points and percent growth is not used
    """
    series: SeriesContext = _build_level_series(
        ticker="us_sp_manufacturing_pmi",
        frequency=EconomicPublicationFrequencyChoices.MONTHLY.value,
        measure_type=IndicatorMeasureTypeChoices.INDEX.value,
        series_label="S&P Manufacturing PMI",
        base_unit="",
        observations=[
            (date(year=2024, month=10, day=1), 48.0),
            (date(year=2025, month=10, day=1), 52.0),
        ],
    )
    changes: list[StatisticResult] = [
        statistic
        for statistic in series["statistics"]
        if statistic["transform"] == "absolute change"
        and statistic["horizon"] == "year earlier"
    ]
    assert changes == [
        _available(
            tool="S1",
            value=4.0,
            transform="absolute change",
            horizon="year earlier",
            reference_period="year earlier",
            sample_size=2,
            unit="index points",
        )
    ]


def test_annual_pack_adds_average_growth_q4_growth_and_carry_over() -> None:
    """
    GIVEN four quarterly levels of 100 in 2024 and four of 110 in 2025
    WHEN an annual context is built
    THEN annual-average growth, Q4-to-Q4 growth, and carry-over are 10, 10, and 0
    """
    observations: list[tuple[date, float]] = []
    for year, level in ((2024, 100.0), (2025, 110.0)):
        for month in (1, 4, 7, 10):
            observations.append((date(year=year, month=month, day=1), level))
    series: SeriesContext = _build_level_series(
        ticker="INDPRO",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.INDEX.value,
        observations=observations,
        horizon="annual",
    )
    annual: list[StatisticResult] = [
        statistic
        for statistic in series["statistics"]
        if statistic["transform"]
        in {"annual average growth", "Q4 to Q4 growth", "carry-over"}
    ]
    assert annual == [
        _available(
            tool="S1",
            value=10.0,
            transform="annual average growth",
            horizon="calendar year",
            reference_period="average of the reporting year minus the year before",
            sample_size=8,
            unit="percent",
        ),
        _available(
            tool="S1",
            value=10.0,
            transform="Q4 to Q4 growth",
            horizon="fourth quarter",
            reference_period="fourth quarter",
            sample_size=2,
            unit="percent",
        ),
        _available(
            tool="S20",
            value=0.0,
            transform="carry-over",
            horizon="following year",
            reference_period="last level of the year versus the year's average level",
            sample_size=4,
            unit="percent",
        ),
    ]


def _year_apart_flow(
    *, series_label: str, ticker: str, earlier: float, latest: float
) -> SeriesContext:
    """Return a quarterly flow with one point in 2024 Q4 and one in 2025 Q4."""
    return _build_level_series(
        ticker=ticker,
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.FLOW.value,
        series_label=series_label,
        observations=[
            (date(year=2024, month=10, day=1), earlier),
            (date(year=2025, month=10, day=1), latest),
        ],
    )


def _debt_statistic(*, value: float, transform: str) -> StatisticResult:
    """Return one piece of the public-debt split."""
    return StatisticResult(
        tool="S22",
        available=True,
        value=value,
        reason="",
        transform=transform,
        horizon="year earlier",
        reference_period=(
            "Observed accounting split. Debt ratios and the primary balance are "
            "percent of GDP. Effective interest is interest expenditure over the "
            "previous debt stock (annualized when the interest print is a period "
            "flow), not a market yield. Nominal growth is a decimal. The residual "
            "is the stock-flow adjustment."
        ),
        sample_size=2,
        unit="debt-ratio points",
        seasonal_treatment="not applicable",
        cutoff="2025-12-31",
    )


def _cross_statistic(
    *, tool: str, value: float, transform: str, unit: str, reference_period: str
) -> StatisticResult:
    """Return one cross-series statistic with the shared context fields."""
    return StatisticResult(
        tool=tool,
        available=True,
        value=value,
        reason="",
        transform=transform,
        horizon="year earlier",
        reference_period=reference_period,
        sample_size=2,
        unit=unit,
        seasonal_treatment="not applicable",
        cutoff="2025-12-31",
    )


def _price_and_income_series() -> list[SeriesContext]:
    """Return consumption, income, nominal GDP, and real GDP a year apart."""
    return [
        _year_apart_flow(
            series_label="Household Consumption",
            ticker="PCECC96",
            earlier=100.0,
            latest=110.0,
        ),
        _year_apart_flow(
            series_label="Real Disposable Household Income",
            ticker="DSPIC96",
            earlier=100.0,
            latest=105.0,
        ),
        _year_apart_flow(
            series_label="Nominal GDP", ticker="GDP", earlier=100.0, latest=102.0
        ),
        _year_apart_flow(
            series_label="Real GDP", ticker="GDPC1", earlier=100.0, latest=104.0
        ),
    ]


def test_growth_gap_withholds_mixed_price_bases() -> None:
    """
    GIVEN household consumption marked real and disposable income forced to nominal
    WHEN the consumption-income growth gap is built
    THEN the gap is unavailable and names the price-basis conflict
    """
    consumption: SeriesContext = _year_apart_flow(
        series_label="Household Consumption",
        ticker="PCECC96",
        earlier=100.0,
        latest=110.0,
    )
    income: SeriesContext = _year_apart_flow(
        series_label="Real Disposable Household Income",
        ticker="DSPIC96",
        earlier=100.0,
        latest=105.0,
    )
    income["price_basis"] = "nominal"
    cross_series: list[CrossSeriesContext] = build_cross_series_context(
        series=[consumption, income],
        observations_by_label={},
        cutoff="2025-12-31",
    )
    gaps: list[CrossSeriesContext] = [
        item for item in cross_series if item["left_label"] == "Household Consumption"
    ]
    assert len(gaps) == 1
    assert gaps[0]["statistic"]["available"] is False
    assert gaps[0]["statistic"]["value"] is None
    assert "nominal and real" in gaps[0]["statistic"]["reason"]


def test_consumption_gap_and_implicit_gdp_price() -> None:
    """
    GIVEN consumption up 10 percent, income up 5, nominal GDP up 2, and real GDP up 4
    WHEN cross-series context is built
    THEN the consumption gap is 5 points and the implicit GDP price is about −1.9 percent
    """
    cross_series: list[CrossSeriesContext] = build_cross_series_context(
        series=_price_and_income_series(),
        observations_by_label={},
        cutoff="2025-12-31",
    )
    gaps: list[CrossSeriesContext] = [
        item for item in cross_series if item["left_label"] == "Household Consumption"
    ]
    prices: list[CrossSeriesContext] = [
        item for item in cross_series if item["statistic"]["tool"] == "S19"
    ]
    assert gaps == [
        CrossSeriesContext(
            left_label="Household Consumption",
            right_label="Real Disposable Household Income",
            statistic=_cross_statistic(
                tool="S13",
                value=5.0,
                transform="growth gap",
                unit="percentage points",
                reference_period="year-earlier change, left minus right",
            ),
        )
    ]
    assert prices == [
        CrossSeriesContext(
            left_label="Nominal GDP",
            right_label="Real GDP",
            statistic=_cross_statistic(
                tool="S19",
                value=-1.9231,
                transform="implicit GDP price growth",
                unit="percent",
                reference_period=(
                    "100 × ((1 + nominal GDP growth) / (1 + real GDP growth) − 1)"
                ),
            ),
        )
    ]


def _annual_rate(*, series_label: str, ticker: str, level: float) -> SeriesContext:
    """Return one annual rate observation for 1 January 2025."""
    return _build_level_series(
        ticker=ticker,
        frequency=EconomicPublicationFrequencyChoices.ANNUAL.value,
        measure_type=IndicatorMeasureTypeChoices.RATE.value,
        series_label=series_label,
        base_unit="PERCENT",
        observations=[(date(year=2025, month=1, day=1), level)],
    )


def test_debt_split_keeps_the_residual() -> None:
    """
    GIVEN a debt ratio rising from 100 to 102, effective interest of 3 percent,
    2 percent growth, and a 1 point surplus
    WHEN the debt split is built
    THEN interest, the primary balance, and the residual are all returned
    """
    debt_ratio: SeriesContext = _build_level_series(
        ticker="gg_debt_ratio",
        frequency=EconomicPublicationFrequencyChoices.ANNUAL.value,
        measure_type=IndicatorMeasureTypeChoices.RATE.value,
        series_label="Government Debt Ratio",
        base_unit="PERCENT",
        observations=[
            (date(year=2024, month=1, day=1), 100.0),
            (date(year=2025, month=1, day=1), 102.0),
        ],
    )
    debt_stock: SeriesContext = _build_level_series(
        ticker="gg_debt",
        frequency=EconomicPublicationFrequencyChoices.ANNUAL.value,
        measure_type=IndicatorMeasureTypeChoices.STOCK.value,
        series_label="Government Debt",
        base_unit="B",
        observations=[
            (date(year=2024, month=1, day=1), 1000.0),
            (date(year=2025, month=1, day=1), 1020.0),
        ],
    )
    interest: SeriesContext = _build_level_series(
        ticker="gg_interest",
        frequency=EconomicPublicationFrequencyChoices.ANNUAL.value,
        measure_type=IndicatorMeasureTypeChoices.FLOW.value,
        series_label="Government Interest Expenditure",
        base_unit="B",
        description=(
            "Interest paid by general government. The printed level is a "
            "seasonally adjusted annual rate."
        ),
        observations=[(date(year=2025, month=1, day=1), 30.0)],
    )
    nominal: SeriesContext = _year_apart_flow(
        series_label="Nominal GDP", ticker="GDP", earlier=100.0, latest=102.0
    )
    # Usage of dict: keys are the series labels the debt split reads levels from.
    observations_by_label: dict[str, list[tuple[date, float]]] = {
        "Government Debt Ratio": [
            (date(year=2024, month=1, day=1), 100.0),
            (date(year=2025, month=1, day=1), 102.0),
        ],
        "Government Debt": [
            (date(year=2024, month=1, day=1), 1000.0),
            (date(year=2025, month=1, day=1), 1020.0),
        ],
        "Government Interest Expenditure": [(date(year=2025, month=1, day=1), 30.0)],
        "Government Primary Balance (IMF)": [(date(year=2025, month=1, day=1), 1.0)],
    }
    cross_series: list[CrossSeriesContext] = build_cross_series_context(
        series=[
            debt_ratio,
            debt_stock,
            interest,
            nominal,
            _annual_rate(
                series_label="Government Primary Balance (IMF)",
                ticker="GGXONLB_G01_GDP_PT",
                level=1.0,
            ),
        ],
        observations_by_label=observations_by_label,
        cutoff="2025-12-31",
    )
    debt_split: list[StatisticResult] = [
        item["statistic"] for item in cross_series if item["statistic"]["tool"] == "S22"
    ]
    assert debt_split == [
        _debt_statistic(value=0.9804, transform="interest-growth effect"),
        _debt_statistic(value=-1.0, transform="primary-balance effect"),
        _debt_statistic(value=2.0196, transform="residual stock-flow adjustment"),
    ]


def test_description_marks_annualized_flow_rejects_negation() -> None:
    """
    GIVEN series descriptions that say annualized, not annualized, or annual rate
    WHEN annualization detection runs
    THEN negation phrases are rejected and true annual-rate wording is accepted
    """
    assert (
        _description_marks_annualized_flow(
            description="seasonally adjusted annual rate"
        )
        is True
    )
    assert (
        _description_marks_annualized_flow(
            description="The printed level is a seasonally adjusted annualized flow."
        )
        is True
    )
    assert (
        _description_marks_annualized_flow(
            description=(
                "The printed level is the seasonally adjusted flow for that "
                "period (not annualized)."
            )
        )
        is False
    )
    assert (
        _description_marks_annualized_flow(
            description="This is not an annualized total."
        )
        is False
    )


def test_debt_split_annualizes_period_flow_interest_and_gdp() -> None:
    """
    GIVEN quarterly debt, period-flow interest, and period-flow nominal GDP
    WHEN the debt split is built
    THEN interest and GDP are annualized before the effective rate and debt ratio
    """
    period_flow_note: str = (
        "The printed level is the seasonally adjusted flow for that period "
        "(not annualized)."
    )
    debt_stock: SeriesContext = _build_level_series(
        ticker="gg_debt_q",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.STOCK.value,
        series_label="Government Debt",
        base_unit="B",
        observations=[
            (date(year=2024, month=10, day=1), 100.0),
            (date(year=2025, month=10, day=1), 102.0),
        ],
    )
    interest: SeriesContext = _build_level_series(
        ticker="gg_interest_q",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.FLOW.value,
        series_label="Government Interest Expenditure",
        base_unit="B",
        description=f"Interest paid by general government. {period_flow_note}",
        # Period flow: 0.75 × 4 = 3, so effective interest is 3 percent of prior debt.
        observations=[(date(year=2025, month=10, day=1), 0.75)],
    )
    nominal: SeriesContext = _build_level_series(
        ticker="gdp_q",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.FLOW.value,
        series_label="Nominal GDP",
        base_unit="B",
        description=f"Nominal GDP. {period_flow_note}",
        # Period flow: 25 × 4 = 100 and 25.5 × 4 = 102, matching a 2 percent g.
        observations=[
            (date(year=2024, month=10, day=1), 25.0),
            (date(year=2025, month=10, day=1), 25.5),
        ],
    )
    observations_by_label: dict[str, list[tuple[date, float]]] = {
        "Government Debt": [
            (date(year=2024, month=10, day=1), 100.0),
            (date(year=2025, month=10, day=1), 102.0),
        ],
        "Government Interest Expenditure": [(date(year=2025, month=10, day=1), 0.75)],
        "Nominal GDP": [
            (date(year=2024, month=10, day=1), 25.0),
            (date(year=2025, month=10, day=1), 25.5),
        ],
        "Government Primary Balance (IMF)": [(date(year=2025, month=1, day=1), 1.0)],
    }
    cross_series: list[CrossSeriesContext] = build_cross_series_context(
        series=[
            debt_stock,
            interest,
            nominal,
            _annual_rate(
                series_label="Government Primary Balance (IMF)",
                ticker="GGXONLB_G01_GDP_PT",
                level=1.0,
            ),
        ],
        observations_by_label=observations_by_label,
        cutoff="2025-12-31",
    )
    debt_split: list[StatisticResult] = [
        item["statistic"] for item in cross_series if item["statistic"]["tool"] == "S22"
    ]
    # Derived ratios stay at 100 (100/100 and 102/102), so Δd = 0.
    assert debt_split == [
        _debt_statistic(value=0.9804, transform="interest-growth effect"),
        _debt_statistic(value=-1.0, transform="primary-balance effect"),
        _debt_statistic(value=0.0196, transform="residual stock-flow adjustment"),
    ]


def test_debt_split_rejects_year_to_date_interest() -> None:
    """
    GIVEN interest prints described as year-to-date sums
    WHEN the debt split is built
    THEN S22 is unavailable because the effective rate is incompatible
    """
    debt_stock: SeriesContext = _build_level_series(
        ticker="gg_debt",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.STOCK.value,
        series_label="Government Debt",
        base_unit="B",
        observations=[
            (date(year=2024, month=10, day=1), 1000.0),
            (date(year=2025, month=10, day=1), 1020.0),
        ],
    )
    interest: SeriesContext = _build_level_series(
        ticker="gg_interest_ytd",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.FLOW.value,
        series_label="Government Interest Expenditure",
        base_unit="B",
        description="Interest paid as a year-to-date sum from Q1 through the latest quarter.",
        observations=[(date(year=2025, month=10, day=1), 30.0)],
    )
    nominal: SeriesContext = _year_apart_flow(
        series_label="Nominal GDP", ticker="GDP", earlier=100.0, latest=102.0
    )
    observations_by_label: dict[str, list[tuple[date, float]]] = {
        "Government Debt": [
            (date(year=2024, month=10, day=1), 1000.0),
            (date(year=2025, month=10, day=1), 1020.0),
        ],
        "Government Interest Expenditure": [(date(year=2025, month=10, day=1), 30.0)],
        "Nominal GDP": [
            (date(year=2024, month=10, day=1), 100.0),
            (date(year=2025, month=10, day=1), 102.0),
        ],
        "Government Primary Balance (IMF)": [(date(year=2025, month=1, day=1), 1.0)],
    }
    cross_series: list[CrossSeriesContext] = build_cross_series_context(
        series=[
            debt_stock,
            interest,
            nominal,
            _annual_rate(
                series_label="Government Primary Balance (IMF)",
                ticker="GGXONLB_G01_GDP_PT",
                level=1.0,
            ),
        ],
        observations_by_label=observations_by_label,
        cutoff="2025-12-31",
    )
    debt_split: list[StatisticResult] = [
        item["statistic"] for item in cross_series if item["statistic"]["tool"] == "S22"
    ]
    assert len(debt_split) == 1
    assert debt_split[0]["available"] is False
    assert "year-to-date" in debt_split[0]["reason"]


def test_component_contribution_uses_the_prior_parent_level() -> None:
    """
    GIVEN household consumption rising by 2 against a parent GDP of 100
    WHEN contribution statistics are listed
    THEN the previous-period contribution is 2 percentage points of the parent
    """
    contributions: list[StatisticResult] = list_contribution_statistics(
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        child_observations=[
            (date(year=2025, month=4, day=1), 20.0),
            (date(year=2025, month=7, day=1), 22.0),
        ],
        parent_observations=[
            (date(year=2025, month=4, day=1), 100.0),
            (date(year=2025, month=7, day=1), 105.0),
        ],
        child_unit="B",
        parent_unit="B",
        seasonal="seasonally adjusted",
        cutoff="2025-09-30",
    )
    assert contributions[0] == StatisticResult(
        tool="contribution",
        available=True,
        value=2.0,
        reason="",
        transform="contribution to parent",
        horizon="previous period",
        reference_period=(
            "Descriptive Contr mode: child change over the absolute prior parent level "
            "after aligning K/M/B. It is not the child's own growth rate, and it is not "
            "an official additive national-accounts contribution to chain-linked real GDP."
        ),
        sample_size=2,
        unit="percentage points",
        seasonal_treatment="seasonally adjusted",
        cutoff="2025-09-30",
    )


class MarketYieldStatisticsTests(TestCase):
    """Average government yield-curve rates for economic-recap periods."""

    def test_quarterly_pack_averages_the_curve_and_annual_feeds_four_quarters(
        self,
    ) -> None:
        """
        GIVEN UST prints in 2025 Q2 and none in Q1
        WHEN quarterly and annual market yields are listed
        THEN Q2 averages the curve and the annual context carries four quarter slots
        """
        two_year: AssetModel = AssetModel.objects.create(
            short_name="UST2Y_TEST",
            full_name="UST 2Y test",
            location="US",
            asset_id=91001,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            source=PriceSourceChoices.GOV_TREASURY_DEPT,
            ticker="UST2Y_TEST",
            maturity=2.0,
        )
        ten_year: AssetModel = AssetModel.objects.create(
            short_name="UST10Y_TEST",
            full_name="UST 10Y test",
            location="US",
            asset_id=91002,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            source=PriceSourceChoices.GOV_TREASURY_DEPT,
            ticker="UST10Y_TEST",
            maturity=10.0,
        )
        MarketPriceModel.objects.create(
            asset=two_year, date=date(year=2025, month=5, day=15), price=4.0
        )
        MarketPriceModel.objects.create(
            asset=ten_year, date=date(year=2025, month=5, day=15), price=5.0
        )
        MarketPriceModel.objects.create(
            asset=two_year, date=date(year=2025, month=6, day=15), price=6.0
        )
        quarterly: list[StatisticResult] = list_market_yield_statistics(
            location="US", year=2025, quarter=2, cutoff="2025-06-30"
        )
        annual: list[StatisticResult] = list_market_yield_statistics(
            location="US", year=2025, quarter=None, cutoff="2025-12-31"
        )
        assert quarterly == [
            StatisticResult(
                tool="market_yield",
                available=True,
                value=5.0,
                reason="",
                transform="average yield-curve rate",
                horizon="2025 Q2",
                reference_period=(
                    "Simple average of stored government-bond yield-curve prints in the period. "
                    "Interbank rates are excluded. This is a market rate, not interest expenditure "
                    "over debt."
                ),
                sample_size=3,
                unit="percent",
                seasonal_treatment="not applicable",
                cutoff="2025-06-30",
            )
        ]
        assert [item["horizon"] for item in annual] == [
            "2025 Q1",
            "2025 Q2",
            "2025 Q3",
            "2025 Q4",
        ]
        assert annual[1] == StatisticResult(
            tool="market_yield",
            available=True,
            value=5.0,
            reason="",
            transform="average yield-curve rate",
            horizon="2025 Q2",
            reference_period=(
                "Simple average of stored government-bond yield-curve prints in the period. "
                "Interbank rates are excluded. This is a market rate, not interest expenditure "
                "over debt."
            ),
            sample_size=3,
            unit="percent",
            seasonal_treatment="not applicable",
            cutoff="2025-12-31",
        )
        assert [item["available"] for item in annual] == [False, True, False, False]

    def test_quarterly_pack_skips_nan_yield_prints(self) -> None:
        """
        GIVEN one finite yield print and one NaN print in the same quarter
        WHEN the quarterly market-yield average is built
        THEN only the finite print enters the average
        """
        two_year: AssetModel = AssetModel.objects.create(
            short_name="UST2Y_NAN",
            full_name="UST 2Y nan test",
            location="US",
            asset_id=91011,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            source=PriceSourceChoices.GOV_TREASURY_DEPT,
            ticker="UST2Y_NAN",
            maturity=2.0,
        )
        MarketPriceModel.objects.create(
            asset=two_year, date=date(year=2025, month=5, day=10), price=4.0
        )
        MarketPriceModel.objects.create(
            asset=two_year, date=date(year=2025, month=5, day=11), price=float("nan")
        )
        quarterly: list[StatisticResult] = list_market_yield_statistics(
            location="US", year=2025, quarter=2, cutoff="2025-06-30"
        )
        assert quarterly == [
            StatisticResult(
                tool="market_yield",
                available=True,
                value=4.0,
                reason="",
                transform="average yield-curve rate",
                horizon="2025 Q2",
                reference_period=(
                    "Simple average of stored government-bond yield-curve prints in the period. "
                    "Interbank rates are excluded. This is a market rate, not interest expenditure "
                    "over debt."
                ),
                sample_size=1,
                unit="percent",
                seasonal_treatment="not applicable",
                cutoff="2025-06-30",
            )
        ]


def test_derived_currency_income_uses_relative_growth() -> None:
    """
    GIVEN real disposable income stored as a derived currency level
    WHEN series statistics are built
    THEN year-earlier relative growth is available for the consumption gap
    """
    income: SeriesContext = _build_level_series(
        ticker="FR_REAL_DI",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.DERIVED.value,
        series_label="Real Disposable Household Income",
        base_unit="M",
        observations=[
            (date(year=2024, month=10, day=1), 100.0),
            (date(year=2025, month=10, day=1), 105.0),
        ],
    )
    year_earlier_growth: list[StatisticResult] = [
        statistic
        for statistic in income["statistics"]
        if statistic["transform"] == "relative growth"
        and statistic["horizon"] == "year earlier"
    ]
    assert year_earlier_growth[0]["available"] is True
    assert year_earlier_growth[0]["value"] == 5.0


def test_a_positive_stock_has_percent_growth_and_a_currency_change() -> None:
    """
    GIVEN government debt of 100 then 110 USD billions
    WHEN statistics are built
    THEN percent growth is 10 and the amount change is 10 USD billions
    """
    series: SeriesContext = _build_level_series(
        ticker="GFDEBTN",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY.value,
        measure_type=IndicatorMeasureTypeChoices.STOCK.value,
        series_label="Government Debt",
        base_unit="B",
        observations=[
            (date(year=2025, month=7, day=1), 100.0),
            (date(year=2025, month=10, day=1), 110.0),
        ],
    )
    amount_changes: list[StatisticResult] = [
        statistic
        for statistic in series["statistics"]
        if statistic["transform"] == "absolute change"
        and statistic["horizon"] == "previous period"
    ]
    growth: list[StatisticResult] = [
        statistic
        for statistic in series["statistics"]
        if statistic["transform"] == "relative growth"
        and statistic["horizon"] == "previous period"
    ]
    assert series["latest_level"] == {"value": 110.0, "period": "2025-10-01"}
    assert series["level_unit"] == "USD billions"
    assert growth[0]["value"] == 10.0
    assert growth[0]["unit"] == "percent"
    assert amount_changes == [
        _available(
            tool="S1",
            value=10.0,
            transform="absolute change",
            horizon="previous period",
            reference_period="previous period",
            sample_size=2,
            unit="USD billions",
        )
    ]
