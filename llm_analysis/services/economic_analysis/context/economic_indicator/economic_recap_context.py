"""Build the full economic-recap context for one country and period."""

from datetime import date
from typing import NamedTuple, TypedDict

from central_banks_overview.models import CentralBankDataModel
from economic_overview.models.common import IndicatorBaseUnitChoices
from economic_overview.models.economic_indicators import (
    EconomicDataModel,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
    IndicatorExpansionRelationChoices,
    IndicatorMeasureTypeChoices,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.coverage_period import (
    get_observation_period_limit,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.cross_series_context import (
    CrossSeriesContext,
    build_cross_series_context,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.indicator_series_context import (
    SeriesContext,
    build_series_statistics,
)
from llm_analysis.services.economic_analysis.context.equity_index_context import (
    EquityIndexHistory,
    list_equity_index_histories,
)
from llm_analysis.services.economic_analysis.context.market_yields_context import (
    list_government_yield_month_start_levels,
    list_market_yield_statistics,
)
from llm_analysis.services.economic_analysis.context.policy_rate_context import (
    PolicyRateSeries,
    get_policy_rate_series,
    list_policy_rate_month_start_points,
)
from llm_analysis.services.economic_analysis.context.statistics.contribution_analytics import (
    list_contribution_statistics,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    StatisticResult,
    get_available_statistic,
    get_unavailable_statistic,
)


class EconomicRecapContext(TypedDict):
    """Everything the writer may quote for one country and period."""

    location: str
    horizon: str
    year: int
    quarter: int | None
    cutoff: str
    vintage_note: str
    series: list[SeriesContext]
    cross_series: list[CrossSeriesContext]
    policy_rates: list[StatisticResult]
    market_yields: list[StatisticResult]


class _AllIndicatorsContext(NamedTuple):
    """Series statistics plus the observations the debt split still needs."""

    series: list[SeriesContext]
    # Usage of dict: keys are series labels in this country. A repeated label keeps the last series.
    observations_by_label: dict[str, list[tuple[date, float]]]


def _copy_series_with_statistics(
    *, item: SeriesContext, statistics: list[StatisticResult]
) -> SeriesContext:
    """Return the same series metadata with a replaced statistics list."""
    return SeriesContext(
        category=item["category"],
        series_label=item["series_label"],
        full_name=item["full_name"],
        technical_name=item["technical_name"],
        ticker=item["ticker"],
        frequency=item["frequency"],
        source=item["source"],
        description=item["description"],
        measure_type=item["measure_type"],
        base_unit=item["base_unit"],
        base_currency=item["base_currency"],
        default_mode=item["default_mode"],
        parent_series_label=item["parent_series_label"],
        expansion_relation=item["expansion_relation"],
        statistical_family=item["statistical_family"],
        level_unit=item["level_unit"],
        price_basis=item["price_basis"],
        seasonal_adjustment=item["seasonal_adjustment"],
        survey_threshold=item["survey_threshold"],
        latest_level=item["latest_level"],
        previous_level=item["previous_level"],
        limitations=item["limitations"],
        statistics=statistics,
    )


def _with_contribution_statistics(
    *,
    series: list[SeriesContext],
    observations_by_label: dict[str, list[tuple[date, float]]],
    cutoff: str,
) -> list[SeriesContext]:
    """Attach Contr readings to each component that has a parent in the context."""
    # Usage of dict: keys are series labels present in this country's context.
    by_label: dict[str, SeriesContext] = {item["series_label"]: item for item in series}
    with_contributions: list[SeriesContext] = []
    for item in series:
        parent: SeriesContext | None = by_label.get(item["parent_series_label"])
        if (
            item["expansion_relation"]
            != IndicatorExpansionRelationChoices.COMPONENT.value
            or parent is None
        ):
            with_contributions.append(item)
            continue
        statistics: list[StatisticResult] = list(item["statistics"])
        statistics.extend(
            list_contribution_statistics(
                frequency=item["frequency"],
                child_observations=observations_by_label.get(item["series_label"], []),
                parent_observations=observations_by_label.get(
                    parent["series_label"], []
                ),
                child_unit=item["base_unit"],
                parent_unit=parent["base_unit"],
                seasonal=item["seasonal_adjustment"],
                cutoff=cutoff,
            )
        )
        with_contributions.append(
            _copy_series_with_statistics(item=item, statistics=statistics)
        )
    return with_contributions


def _list_indicator_observations(
    *,
    indicator: EconomicIndicatorInformationModel,
    year: int,
    quarter: int | None,
    period_end: date,
) -> list[tuple[date, float]]:
    """Load stored points for one indicator inside the recap observation window."""
    observation_limit: date = get_observation_period_limit(
        frequency=indicator.frequency,
        year=year,
        quarter=quarter,
        period_end=period_end,
    )
    observations: list[tuple[date, float]] = []
    observation: EconomicDataModel
    for observation in EconomicDataModel.objects.filter(
        indicator=indicator,
        period__isnull=False,
        period__lte=observation_limit,
        data_value__isnull=False,
    ):
        if observation.period is None or observation.data_value is None:
            continue
        observations.append((observation.period, observation.data_value))
    return observations


def _list_all_indicators_context(
    *,
    location: str,
    year: int,
    quarter: int | None,
    period_end: date,
    cutoff: str,
    horizon: str,
) -> _AllIndicatorsContext:
    """Build statistics for every indicator series in one country."""
    series: list[SeriesContext] = []
    # Usage of dict: keys are series labels in this country. A repeated label keeps the last series.
    observations_by_label: dict[str, list[tuple[date, float]]] = {}
    indicator: EconomicIndicatorInformationModel
    for indicator in EconomicIndicatorInformationModel.objects.filter(
        location=location
    ):
        observations: list[tuple[date, float]] = _list_indicator_observations(
            indicator=indicator,
            year=year,
            quarter=quarter,
            period_end=period_end,
        )
        series.append(
            build_series_statistics(
                category=indicator.category,
                series_label=indicator.series_label,
                full_name=indicator.full_name,
                technical_name=indicator.technical_name,
                frequency=indicator.frequency,
                source=indicator.source,
                description=indicator.description,
                measure_type=indicator.measure_type,
                base_unit=indicator.base_unit,
                base_currency=indicator.base_currency,
                default_mode=indicator.default_mode,
                parent_series_label=indicator.parent_series_label,
                expansion_relation=indicator.expansion_relation,
                ticker=indicator.ticker,
                observations=observations,
                cutoff=cutoff,
                horizon=horizon,
            )
        )
        observations_by_label[indicator.series_label] = observations
    return _AllIndicatorsContext(
        series=_with_contribution_statistics(
            series=series,
            observations_by_label=observations_by_label,
            cutoff=cutoff,
        ),
        observations_by_label=observations_by_label,
    )


def _get_reporting_period_end(*, year: int, quarter: int | None) -> date:
    """Return the last day of the reporting quarter, or 31 December for a year."""
    if quarter is None:
        return date(year=year, month=12, day=31)
    end_month: int = {1: 3, 2: 6, 3: 9, 4: 12}[quarter]
    if end_month == 12:
        return date(year=year, month=12, day=31)
    next_month: date = date(year=year, month=end_month + 1, day=1)
    return date.fromordinal(next_month.toordinal() - 1)


def _build_policy_rate_statistics(
    *, location: str, period_end: date, cutoff: str
) -> list[StatisticResult]:
    """Attach the latest stored policy rate at or before the period end."""
    policy_rate_series: PolicyRateSeries = get_policy_rate_series(location=location)
    rate: CentralBankDataModel | None = (
        CentralBankDataModel.objects.filter(
            central_bank=policy_rate_series.central_bank,
            short_name=policy_rate_series.short_name,
            date__lte=period_end,
            value__isnull=False,
        )
        .order_by("-date")
        .first()
    )
    if rate is None or rate.value is None:
        return [
            get_unavailable_statistic(
                tool="policy_rate",
                reason=(
                    f"No stored {policy_rate_series.short_name} rate at or before {cutoff}."
                ),
                transform="end-of-period level",
                horizon="latest stored rate",
                unit="percent",
                seasonal_treatment="not applicable",
                cutoff=cutoff,
            )
        ]
    return [
        get_available_statistic(
            tool="policy_rate",
            value=rate.value,
            transform="end-of-period level",
            horizon="latest stored rate",
            reference_period=rate.date.isoformat(),
            sample_size=1,
            unit="percent",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    ]


def _build_market_context_series(
    *,
    series_label: str,
    full_name: str,
    technical_name: str,
    frequency: str,
    source: str,
    description: str,
    measure_type: str,
    base_unit: str,
    ticker: str,
    observations: list[tuple[date, float]],
    cutoff: str,
    horizon: str,
) -> SeriesContext:
    """Build one macro series from market or policy-rate points."""
    return build_series_statistics(
        category="MACROECONOMICS",
        series_label=series_label,
        full_name=full_name,
        technical_name=technical_name,
        frequency=frequency,
        source=source,
        description=description,
        measure_type=measure_type,
        base_unit=base_unit,
        base_currency="",
        default_mode=IndicatorDisplayModeChoices.RAW.value,
        parent_series_label="",
        expansion_relation=IndicatorExpansionRelationChoices.RELATED.value,
        ticker=ticker,
        observations=observations,
        cutoff=cutoff,
        horizon=horizon,
    )


def _list_equity_market_context_series(
    *,
    equity_histories: list[EquityIndexHistory],
    cutoff: str,
    horizon: str,
) -> list[SeriesContext]:
    """Build one context series per configured equity index."""
    return [
        _build_market_context_series(
            series_label=equity_history.name,
            full_name=equity_history.name,
            technical_name=f"equity_index_{equity_history.short_name.lower()}",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY.value,
            source="market",
            description=(
                "Month-end close of this equity index. "
                "A market price, not a measure of real activity."
            ),
            measure_type=IndicatorMeasureTypeChoices.INDEX.value,
            base_unit=IndicatorBaseUnitChoices.INDEX.value,
            ticker=equity_history.short_name,
            observations=equity_history.points,
            cutoff=cutoff,
            horizon=horizon,
        )
        for equity_history in equity_histories
    ]


def _get_market_context_series(
    *,
    policy_rate: list[tuple[date, float]],
    government_yields: list[tuple[date, float]],
    equity_histories: list[EquityIndexHistory],
    cutoff: str,
    horizon: str,
) -> list[SeriesContext]:
    """Turn policy-rate, yield, and equity points into context series."""
    return [
        _build_market_context_series(
            series_label="Policy Rate",
            full_name="Policy rate",
            technical_name="policy_rate",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY.value,
            source="central bank",
            description=(
                "Central-bank policy rate by month-start. "
                "A print is carried forward until the next change."
            ),
            measure_type=IndicatorMeasureTypeChoices.RATE.value,
            base_unit=IndicatorBaseUnitChoices.PERCENT.value,
            ticker="POLICY_RATE",
            observations=policy_rate,
            cutoff=cutoff,
            horizon=horizon,
        ),
        _build_market_context_series(
            series_label="Government Yield Curve",
            full_name="Government yield curve",
            technical_name="government_yield_curve",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY.value,
            source="market",
            description=(
                "Average government-bond yield in each month. "
                "Not interest expenditure over debt."
            ),
            measure_type=IndicatorMeasureTypeChoices.RATE.value,
            base_unit=IndicatorBaseUnitChoices.PERCENT.value,
            ticker="GOVERNMENT_YIELD_CURVE",
            observations=government_yields,
            cutoff=cutoff,
            horizon=horizon,
        ),
        *_list_equity_market_context_series(
            equity_histories=equity_histories,
            cutoff=cutoff,
            horizon=horizon,
        ),
    ]


def _list_series_with_market_context(
    *,
    series: list[SeriesContext],
    location: str,
    period_end: date,
    cutoff: str,
    horizon: str,
) -> list[SeriesContext]:
    """Append policy-rate, yield-curve, and equity-index series to the context."""
    return series + _get_market_context_series(
        policy_rate=list_policy_rate_month_start_points(
            location=location, period_end=period_end
        ),
        government_yields=list_government_yield_month_start_levels(
            location=location, period_end=period_end
        ),
        equity_histories=list_equity_index_histories(
            location=location, period_end=period_end
        ),
        cutoff=cutoff,
        horizon=horizon,
    )


def build_economic_recap_context(
    *, location: str, year: int, quarter: int | None, horizon: str
) -> EconomicRecapContext:
    """Load one country's indicators and compute the statistics the skill may quote."""
    period_end: date = _get_reporting_period_end(year=year, quarter=quarter)
    cutoff: str = period_end.isoformat()
    all_indicators: _AllIndicatorsContext = _list_all_indicators_context(
        location=location,
        year=year,
        quarter=quarter,
        period_end=period_end,
        cutoff=cutoff,
        horizon=horizon,
    )
    series: list[SeriesContext] = all_indicators.series
    market_yields: list[StatisticResult] = list_market_yield_statistics(
        location=location, year=year, quarter=quarter, cutoff=cutoff
    )
    series = _list_series_with_market_context(
        series=series,
        location=location,
        period_end=period_end,
        cutoff=cutoff,
        horizon=horizon,
    )
    return EconomicRecapContext(
        location=location,
        horizon=horizon,
        year=year,
        quarter=quarter,
        cutoff=cutoff,
        vintage_note=(
            "Observations stop at the end of the reporting period: monthly through "
            "the last month of the quarter, quarterly through the reporting quarter, "
            "and annual through the previous completed year on a quarterly context "
            "(the reporting year itself on an annual context). Values are the latest "
            "stored vintage of those periods, not a real-time reconstruction of what "
            "was published then. Read each series' frequency before treating a figure "
            "as stale."
        ),
        series=series,
        cross_series=build_cross_series_context(
            series=series,
            observations_by_label=all_indicators.observations_by_label,
            cutoff=cutoff,
        ),
        policy_rates=_build_policy_rate_statistics(
            location=location, period_end=period_end, cutoff=cutoff
        ),
        market_yields=market_yields,
    )
