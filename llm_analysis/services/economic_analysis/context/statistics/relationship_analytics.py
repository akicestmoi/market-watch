"""Gap persistence, sector breadth, and the full relationship figure list."""

from datetime import date

from core.services.calculations.time_series import (
    DirectionalBreadth,
    DirectionalStreak,
    ValueChangeType,
    calculate_directional_breadth,
    calculate_directional_streak,
    calculate_value_change,
)
from llm_analysis.services.economic_analysis.context.statistics.association_analytics import (
    SECTOR_GROUPS,
    ComparedSeries,
    RelationshipFigure,
    find_compared_series,
    list_registered_relationships,
)
from llm_analysis.services.economic_analysis.context.statistics.growth_analytics import (
    calculate_deflated_percent_change,
    get_step_months,
    shift_months,
)
from llm_analysis.services.economic_analysis.context.statistics.history_analytics import (
    list_dated_changes,
)
from llm_analysis.services.economic_analysis.context.statistics.statistic_result import (
    BREADTH_WINDOWS_BY_FREQUENCY,
    BreadthWindows,
    StatisticDetail,
    StatisticResult,
    attach_statistic_detail,
    get_available_statistic,
    get_unavailable_statistic,
)


def _list_gap_values(
    *,
    left: ComparedSeries,
    right: ComparedSeries,
    cutoff: str,
) -> list[float | None]:
    """Return the left year-earlier change minus the right one, with gaps kept."""
    step_months: int = get_step_months(frequency=left.frequency)
    left_changes: list[tuple[date, float | None]] = list_dated_changes(
        ordered=left.observations,
        horizon_months=12,
        step_months=step_months,
        use_relative_growth=left.use_relative_growth,
        cutoff=cutoff,
    )
    right_changes: list[tuple[date, float | None]] = list_dated_changes(
        ordered=right.observations,
        horizon_months=12,
        step_months=step_months,
        use_relative_growth=right.use_relative_growth,
        cutoff=cutoff,
    )
    # Usage of dict: keys are the right-hand series' change dates.
    right_by_period: dict[date, float | None] = dict(right_changes)
    gaps: list[float | None] = []
    for period, left_change in left_changes:
        right_change: float | None = right_by_period.get(period)
        if left_change is None or right_change is None:
            gaps.append(None)
            continue
        gaps.append(left_change - right_change)
    return gaps


def _get_gap_streak(*, gaps: list[float | None], cutoff: str) -> StatisticResult:
    """Return how long the latest gap has kept its sign."""
    streak: DirectionalStreak | None = calculate_directional_streak(values=gaps)
    if streak is None:
        return get_unavailable_statistic(
            tool="S8",
            reason="The latest gap is missing, so its streak stops.",
            transform="growth-gap streak",
            horizon="year earlier",
            unit="periods",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    signed_length: float = (
        0.0 if streak.direction == 0 else float(streak.direction * streak.length)
    )
    direction: str = {1: "positive", -1: "negative", 0: "neutral"}[streak.direction]
    return get_available_statistic(
        tool="S8",
        value=signed_length,
        transform="growth-gap streak",
        horizon="year earlier",
        reference_period=(
            f"{direction} for {streak.length} periods. "
            "Consecutive year-earlier gaps overlap."
        ),
        sample_size=streak.length,
        unit="periods",
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )


def _get_gap_breadth(
    *,
    left_label: str,
    right_label: str,
    gaps: list[float | None],
    window: int,
    cutoff: str,
) -> RelationshipFigure:
    """Return the positive share of one gap window."""
    # The gap list is oldest-first, so the tail is the recent window.
    recent: list[float | None] = gaps[-window:]
    if len(recent) < window:
        recent = [None] * (window - len(recent)) + recent
    breadth: DirectionalBreadth | None = calculate_directional_breadth(values=recent)
    if breadth is None:
        statistic: StatisticResult = get_unavailable_statistic(
            tool="S8",
            reason=f"The {window}-period gap window has no valid changes.",
            transform="growth-gap breadth",
            horizon=f"{window} periods",
            unit="percent",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    else:
        available: StatisticResult = get_available_statistic(
            tool="S8",
            value=breadth.positive_share,
            transform="growth-gap breadth",
            horizon=f"{window} periods",
            reference_period=(
                f"positive {breadth.positive_share:.4f}, negative {breadth.negative_share:.4f}, "
                f"neutral {breadth.neutral_share:.4f}; "
                f"{breadth.valid_count} valid of {breadth.expected_count}."
            ),
            sample_size=breadth.valid_count,
            unit="percent",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
        statistic = attach_statistic_detail(
            statistic=available,
            detail=StatisticDetail(
                positive_share=round(number=breadth.positive_share, ndigits=4),
                negative_share=round(number=breadth.negative_share, ndigits=4),
                neutral_share=round(number=breadth.neutral_share, ndigits=4),
                expected_count=breadth.expected_count,
            ),
        )
    return RelationshipFigure(
        left_label=left_label, right_label=right_label, statistic=statistic
    )


def _list_gap_persistence(
    *,
    series: list[ComparedSeries],
    growth_gap_pairs: tuple[tuple[str, str], ...],
    cutoff: str,
) -> list[RelationshipFigure]:
    """Add a streak for each growth gap whose two series are both stored."""
    figures: list[RelationshipFigure] = []
    for left_label, right_label in growth_gap_pairs:
        left: ComparedSeries | None = find_compared_series(
            series=series, label=left_label
        )
        right: ComparedSeries | None = find_compared_series(
            series=series, label=right_label
        )
        if (
            left is None
            or right is None
            or left.frequency != right.frequency
            or not left.use_relative_growth
            or not right.use_relative_growth
        ):
            continue
        gaps: list[float | None] = _list_gap_values(
            left=left, right=right, cutoff=cutoff
        )
        figures.append(
            RelationshipFigure(
                left_label=left_label,
                right_label=right_label,
                statistic=_get_gap_streak(gaps=gaps, cutoff=cutoff),
            )
        )
        windows: BreadthWindows | None = BREADTH_WINDOWS_BY_FREQUENCY.get(
            left.frequency
        )
        if windows is None:
            continue
        figures.extend(
            _get_gap_breadth(
                left_label=left_label,
                right_label=right_label,
                gaps=gaps,
                window=window,
                cutoff=cutoff,
            )
            for window in (windows.short, windows.long)
        )
    return figures


def _latest_year_change(*, series: ComparedSeries, cutoff: str) -> float | None:
    """Return the newest year-earlier change for one series."""
    dated: list[tuple[date, float | None]] = list_dated_changes(
        ordered=series.observations,
        horizon_months=12,
        step_months=get_step_months(frequency=series.frequency),
        use_relative_growth=series.use_relative_growth,
        cutoff=cutoff,
    )
    if not dated:
        return None
    return dated[-1][1]


def _list_sector_breadth(
    *, series: list[ComparedSeries], cutoff: str
) -> list[RelationshipFigure]:
    """Count how many stored size splits improved. The count is unweighted."""
    figures: list[RelationshipFigure] = []
    for group_name, labels in SECTOR_GROUPS:
        changes: list[float] = []
        for label in labels:
            item: ComparedSeries | None = find_compared_series(
                series=series, label=label
            )
            if item is None:
                continue
            change: float | None = _latest_year_change(series=item, cutoff=cutoff)
            if change is not None:
                changes.append(change)
        if len(changes) < 2:
            continue
        improving: int = sum(1 for change in changes if change > 0)
        statistic: StatisticResult = get_available_statistic(
            tool="S8",
            value=100.0 * improving / len(changes),
            transform="unweighted group breadth",
            horizon="year earlier",
            reference_period=(
                f"{improving} of {len(changes)} stored splits rose. "
                "Unweighted count, not an economic weight. "
                "Employment-conditions surveys are not in this count."
            ),
            sample_size=len(changes),
            unit="percent",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
        figures.append(
            RelationshipFigure(
                left_label=group_name,
                right_label="unweighted count",
                statistic=attach_statistic_detail(
                    statistic=statistic,
                    detail=StatisticDetail(expected_count=len(labels)),
                ),
            )
        )
    return figures


def _level_on_date(*, series: ComparedSeries, period: date) -> float | None:
    """Return the stored level on one date."""
    # Usage of dict: keys are this series' observation dates.
    by_period: dict[date, float] = dict(series.observations)
    return by_period.get(period)


def _get_proxy_growth(*, current: float | None, previous: float | None) -> float | None:
    """Return percent growth when both endpoints are stored and the base is positive."""
    if current is None or previous is None:
        return None
    return calculate_value_change(
        current=current,
        previous=previous,
        value_change_type=ValueChangeType.PERCENT,
    )


def _get_deflated_income_statistic(
    *,
    nominal: ComparedSeries,
    prices: ComparedSeries,
    latest_period: date,
    years: int,
    cutoff: str,
) -> StatisticResult:
    """Return a CPI-deflated income change, labeled as a proxy."""
    earlier: date = shift_months(period=latest_period, months=-years * 12)
    nominal_growth: float | None = _get_proxy_growth(
        current=_level_on_date(series=nominal, period=latest_period),
        previous=_level_on_date(series=nominal, period=earlier),
    )
    price_growth: float | None = _get_proxy_growth(
        current=_level_on_date(series=prices, period=latest_period),
        previous=_level_on_date(series=prices, period=earlier),
    )
    real_growth: float | None = None
    if nominal_growth is not None and price_growth is not None:
        nominal_factor: float = 1.0 + nominal_growth / 100.0
        price_factor: float = 1.0 + price_growth / 100.0
        if nominal_factor >= 0 and price_factor > 0:
            real_growth = calculate_deflated_percent_change(
                nominal_percent=nominal_growth,
                price_percent=price_growth,
            )
    if real_growth is None:
        return get_unavailable_statistic(
            tool="S11",
            reason=(
                f"Nominal income and CPI are not both available and positive "
                f"{years} years apart."
            ),
            transform="CPI-deflated income proxy",
            horizon=f"{years} years",
            unit="percent",
            seasonal_treatment="not applicable",
            cutoff=cutoff,
        )
    return get_available_statistic(
        tool="S11",
        value=real_growth,
        transform="CPI-deflated income proxy",
        horizon=f"{years} years",
        reference_period=(
            "CPI-deflated nominal income. Not official real disposable income, "
            "and not a per-person figure."
        ),
        sample_size=2,
        unit="percent",
        seasonal_treatment="not applicable",
        cutoff=cutoff,
    )


def _list_price_deflated_income(
    *, series: list[ComparedSeries], cutoff: str
) -> list[RelationshipFigure]:
    """Deflate nominal income by CPI only when official real income is absent."""
    if (
        find_compared_series(series=series, label="Real Disposable Household Income")
        is not None
    ):
        return []
    nominal: ComparedSeries | None = find_compared_series(
        series=series, label="Nominal Disposable Household Income"
    )
    prices: ComparedSeries | None = find_compared_series(
        series=series, label="Consumer Price Index"
    )
    if (
        nominal is None
        or prices is None
        or not nominal.observations
        or not prices.observations
    ):
        return []
    # The nominal series is oldest-first after the caller sorts it.
    latest_period: date = max(period for period, _ in nominal.observations)
    figures: list[RelationshipFigure] = []
    for years in (3, 5, 10):
        figures.append(
            RelationshipFigure(
                left_label="Nominal Disposable Household Income",
                right_label="Consumer Price Index",
                statistic=_get_deflated_income_statistic(
                    nominal=nominal,
                    prices=prices,
                    latest_period=latest_period,
                    years=years,
                    cutoff=cutoff,
                ),
            )
        )
    return figures


def list_relationship_figures(
    *,
    series: list[ComparedSeries],
    growth_gap_pairs: tuple[tuple[str, str], ...],
    cutoff: str,
) -> list[RelationshipFigure]:
    """Add correlations, fits, gap streaks, group breadth, and the income proxy."""
    figures: list[RelationshipFigure] = list_registered_relationships(
        series=series, cutoff=cutoff
    )
    figures.extend(
        _list_gap_persistence(
            series=series, growth_gap_pairs=growth_gap_pairs, cutoff=cutoff
        )
    )
    figures.extend(_list_sector_breadth(series=series, cutoff=cutoff))
    figures.extend(_list_price_deflated_income(series=series, cutoff=cutoff))
    return figures
