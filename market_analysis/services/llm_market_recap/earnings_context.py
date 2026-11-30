"""LLM market recap — earnings vs expectation context."""

from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from typing import NamedTuple, TypedDict

from django.db.models import Q, QuerySet
from pydantic import TypeAdapter, ValidationError

from core.services.calculations.time_series import (
    ValueChangeType,
    calculate_value_change,
)
from core.services.calendar import (
    convert_to_display_timezone,
    get_previous_business_day,
)
from market_overview.models.common import LocationChoices
from market_overview.models.earnings import EarningsWatchlistModel
from market_overview.models.market_prices import AssetModel, MarketPriceModel
from market_overview.models.sector_analysis import IndexSubsectorDailyMoveModel
from market_overview.services.earnings_watchlist.watchlist_companies_listings import (
    get_location_for_earnings_watchlist,
)
from market_overview.services.sector_analysis import SubsectorTopMover

_SUBSECTOR_TOP_MOVERS_ADAPTER: TypeAdapter[list[SubsectorTopMover]] = TypeAdapter[
    list[SubsectorTopMover]
](type=list[SubsectorTopMover])


class EarningsSurpriseAssessment(StrEnum):
    """EPS actual vs expected for one announcement."""

    BEAT = "beat"
    MISS = "miss"
    INLINE = "inline"
    UNKNOWN = "unknown"


class EarningsContextEntry(TypedDict):
    """One earnings announcement on the reporting date for LLM prompts."""

    company: str
    ticker: str
    location: str
    equity_index: str
    weight_pct: float | None
    announcement_datetime: str | None
    eps_actual: float | None
    eps_expected: float | None
    eps_surprise: float | None
    revenue_actual: float | None
    revenue_expected: float | None
    surprise_assessment: str
    equity_day_return_pct: float | None


def _does_earnings_announcement_match_as_of(
    announcement_datetime: datetime | None,
    as_of: date,
) -> bool:
    """Return whether the announcement falls on 'as_of' in display TZ."""
    if announcement_datetime is None:
        return False
    return convert_to_display_timezone(value=announcement_datetime).date() == as_of


def _assess_eps_surprise(
    eps_actual: float | None,
    eps_expected: float | None,
) -> EarningsSurpriseAssessment:
    """Assess EPS actual vs expected."""
    if eps_actual is None or eps_expected is None:
        return EarningsSurpriseAssessment.UNKNOWN
    if eps_actual > eps_expected:
        return EarningsSurpriseAssessment.BEAT
    if eps_actual < eps_expected:
        return EarningsSurpriseAssessment.MISS
    return EarningsSurpriseAssessment.INLINE


def _get_equity_day_return_from_sector_top_movers(
    ticker: str, as_of: date
) -> float | None:
    """Return day return from stored sector top-movers when the ticker appears."""
    for subsector_move in IndexSubsectorDailyMoveModel.objects.filter(date=as_of):
        # Usage of dict: JSON top-movers before TypeAdapter validation.
        raw_top_movers: list[dict[str, object]] | None = subsector_move.top_movers
        if not raw_top_movers:
            continue
        try:
            top_movers: list[SubsectorTopMover] = (
                _SUBSECTOR_TOP_MOVERS_ADAPTER.validate_python(raw_top_movers)
            )
        except ValidationError:
            continue
        for top_mover in top_movers:
            if top_mover["ticker"] == ticker:
                return top_mover["daily_return"]
    return None


def _get_equity_day_return_pct(ticker: str, as_of: date) -> float | None:
    """Return DoD % change for 'ticker' on 'as_of' from sector moves or prices."""
    sector_return: float | None = _get_equity_day_return_from_sector_top_movers(
        ticker=ticker, as_of=as_of
    )
    if sector_return is not None:
        return sector_return
    asset: AssetModel | None = AssetModel.objects.filter(ticker=ticker).first()
    if asset is None:
        return None
    as_of_price: MarketPriceModel | None = MarketPriceModel.objects.filter(
        asset=asset, date=as_of, price__isnull=False
    ).first()
    if as_of_price is None or as_of_price.price is None:
        return None
    previous_date: date = get_previous_business_day(as_of=as_of)
    previous_price: MarketPriceModel | None = MarketPriceModel.objects.filter(
        asset=asset, date=previous_date, price__isnull=False
    ).first()
    if previous_price is None or previous_price.price is None:
        return None
    return calculate_value_change(
        current=float(as_of_price.price),
        previous=float(previous_price.price),
        value_change_type=ValueChangeType.PERCENT,
    )


class _ReportedEarningsFigures(NamedTuple):
    """Actual/expected EPS and revenue for one matched announcement."""

    eps_actual: float | None
    eps_expected: float | None
    revenue_actual: float | None
    revenue_expected: float | None


def _get_reported_eps_and_revenue_for_announcement(
    earnings_watchlist: EarningsWatchlistModel,
    *,
    matched_via_current_announcement: bool,
) -> _ReportedEarningsFigures:
    """Return actual/expected EPS and revenue for the matched announcement."""
    if matched_via_current_announcement:
        return _ReportedEarningsFigures(
            eps_actual=earnings_watchlist.current_eps,
            eps_expected=earnings_watchlist.current_eps_expected,
            revenue_actual=earnings_watchlist.current_revenue,
            revenue_expected=earnings_watchlist.current_revenue_expected,
        )
    # Still on upcoming: prefer current_* when the fiscal period already matches.
    if (
        earnings_watchlist.upcoming_reporting_period_end is not None
        and earnings_watchlist.upcoming_reporting_period_end
        == earnings_watchlist.current_reporting_period_end
    ):
        return _ReportedEarningsFigures(
            eps_actual=earnings_watchlist.current_eps,
            eps_expected=(
                earnings_watchlist.current_eps_expected
                if earnings_watchlist.current_eps_expected is not None
                else earnings_watchlist.upcoming_eps_expected
            ),
            revenue_actual=earnings_watchlist.current_revenue,
            revenue_expected=(
                earnings_watchlist.current_revenue_expected
                if earnings_watchlist.current_revenue_expected is not None
                else earnings_watchlist.upcoming_revenue_expected
            ),
        )
    return _ReportedEarningsFigures(
        eps_actual=None,
        eps_expected=earnings_watchlist.upcoming_eps_expected,
        revenue_actual=None,
        revenue_expected=earnings_watchlist.upcoming_revenue_expected,
    )


def _build_earnings_context_entry(
    earnings_watchlist: EarningsWatchlistModel,
    as_of: date,
    *,
    announcement_datetime: datetime | None,
    matched_via_current_announcement: bool,
) -> EarningsContextEntry:
    """Build one earnings-context entry for LLM prompts."""
    reported_figures: _ReportedEarningsFigures = (
        _get_reported_eps_and_revenue_for_announcement(
            earnings_watchlist=earnings_watchlist,
            matched_via_current_announcement=matched_via_current_announcement,
        )
    )
    eps_surprise: float | None = None
    if (
        reported_figures.eps_actual is not None
        and reported_figures.eps_expected is not None
    ):
        eps_surprise = round(
            number=reported_figures.eps_actual - reported_figures.eps_expected,
            ndigits=6,
        )
    location: LocationChoices = get_location_for_earnings_watchlist(
        earnings_watchlist=earnings_watchlist
    )
    return EarningsContextEntry(
        company=earnings_watchlist.company,
        ticker=earnings_watchlist.ticker,
        location=location.value,
        equity_index=earnings_watchlist.equity_index,
        weight_pct=earnings_watchlist.weight_pct,
        announcement_datetime=(
            announcement_datetime.isoformat() if announcement_datetime else None
        ),
        eps_actual=reported_figures.eps_actual,
        eps_expected=reported_figures.eps_expected,
        eps_surprise=eps_surprise,
        revenue_actual=reported_figures.revenue_actual,
        revenue_expected=reported_figures.revenue_expected,
        surprise_assessment=_assess_eps_surprise(
            eps_actual=reported_figures.eps_actual,
            eps_expected=reported_figures.eps_expected,
        ).value,
        equity_day_return_pct=_get_equity_day_return_pct(
            ticker=earnings_watchlist.ticker, as_of=as_of
        ),
    )


def _list_earnings_watchlists_for_as_of(
    as_of: date,
) -> QuerySet[EarningsWatchlistModel]:
    """Watchlist entries whose upcoming or current announcement falls near 'as_of'."""
    lookback_utc: datetime = datetime.combine(
        date=as_of - timedelta(days=1),
        time=datetime.min.time(),
    ).replace(tzinfo=UTC)
    window_end_utc: datetime = datetime.combine(
        date=as_of,
        time=datetime.max.time(),
    ).replace(tzinfo=UTC)
    return EarningsWatchlistModel.objects.filter(
        Q(
            upcoming_announcement_datetime__gte=lookback_utc,
            upcoming_announcement_datetime__lte=window_end_utc,
        )
        | Q(
            current_announcement_datetime__gte=lookback_utc,
            current_announcement_datetime__lte=window_end_utc,
        )
    )


def build_earnings_context(as_of: date) -> list[EarningsContextEntry]:
    """Watchlist earnings announcing on 'as_of', with surprise and index weight."""
    # Usage of dict: ticker -> context entry so upcoming/current matches de-dupe.
    earnings_context_by_ticker: dict[str, EarningsContextEntry] = {}
    for earnings_watchlist in _list_earnings_watchlists_for_as_of(as_of=as_of):
        matched_via_current: bool = _does_earnings_announcement_match_as_of(
            announcement_datetime=earnings_watchlist.current_announcement_datetime,
            as_of=as_of,
        )
        matched_via_upcoming: bool = _does_earnings_announcement_match_as_of(
            announcement_datetime=earnings_watchlist.upcoming_announcement_datetime,
            as_of=as_of,
        )
        if not matched_via_current and not matched_via_upcoming:
            continue
        announcement_datetime: datetime | None = (
            earnings_watchlist.current_announcement_datetime
            if matched_via_current
            else earnings_watchlist.upcoming_announcement_datetime
        )
        earnings_context_by_ticker[earnings_watchlist.ticker] = (
            _build_earnings_context_entry(
                earnings_watchlist=earnings_watchlist,
                as_of=as_of,
                announcement_datetime=announcement_datetime,
                matched_via_current_announcement=matched_via_current,
            )
        )
    earnings_context_entries: list[EarningsContextEntry] = list(
        earnings_context_by_ticker.values()
    )
    earnings_context_entries.sort(
        key=lambda entry: (
            -(entry["weight_pct"] or 0.0),
            entry["company"],
        )
    )
    return earnings_context_entries
