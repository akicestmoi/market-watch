"""Scrape closing prices, day returns, and earnings details from Yahoo Finance."""

from collections import defaultdict
from collections.abc import Mapping
from datetime import UTC, date, datetime, time, timedelta
from typing import NamedTuple, TypedDict

import pandas as pd
from cachetools.func import ttl_cache
from pydantic import TypeAdapter, ValidationError
lazy import yfinance as yf

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from core.services.calendar import convert_local_wall_time_to_utc
from market_overview.services.scrapers.common import ScrapingResult


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_yahoo_finance_closing_prices(target_date: date, ticker: str) -> ScrapingResult:
    """Get closing prices from Yahoo Finance.

    Using publicly available yahoo scraper module yfiance.
    """
    prices: pd.DataFrame = (
        yf.Ticker(str(ticker))
        # yfinance: no shipped types and no published stub package for Ticker.history.
        .history(  # pyright: ignore[reportUnknownMemberType]
            period="1mo"
        )
        .reset_index()
    )
    if prices.empty:
        return ScrapingResult(price=None, comment="Yahoo Finance: No prices found.")
    closing_rows_maybe = prices.loc[  # pyright: ignore[reportUnknownVariableType]
        prices["Date"].dt.date == target_date
    ]
    if not isinstance(closing_rows_maybe, pd.DataFrame) or closing_rows_maybe.empty:
        return ScrapingResult(price=None, comment="Yahoo Finance: No prices found.")
    return ScrapingResult(
        price=float(str(closing_rows_maybe["Close"].iloc[0])), comment=""
    )


def _list_daily_returns_by_date_from_close_series(
    closes_by_date: pd.Series,
    start_date: date,
    end_date: date,
    # Usage of dict: keys are trading dates; values are percent day returns.
) -> dict[date, float]:
    """Return percent day moves keyed by trading date within the window."""
    ordered_closes: pd.Series = closes_by_date.sort_index().dropna()
    if ordered_closes.empty:
        return {}
    percent_changes: pd.Series = ordered_closes.pct_change() * 100.0
    daily_returns: dict[date, float] = {}
    for timestamp, percent_change in percent_changes.items():
        if pd.isna(percent_change) or not isinstance(timestamp, pd.Timestamp):
            continue
        trading_date: date = timestamp.date()
        if start_date <= trading_date <= end_date:
            daily_returns[trading_date] = float(percent_change)
    return daily_returns


def _get_close_series_for_ticker(
    downloaded: pd.DataFrame,
    ticker: str,
    ticker_count: int,
) -> pd.Series | None:
    """Return one ticker's Close series from a Yahoo batch download."""
    try:
        if ticker_count == 1:
            return downloaded["Close"].dropna()
        return downloaded[ticker]["Close"].dropna()
    except (
        KeyError,
        TypeError,
    ):
        return None


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _list_yahoo_daily_returns_by_date_for_batch(
    tickers: tuple[str, ...],
    start_date: date,
    end_date: date,
    # Usage of dict: keys are trading dates; values are ticker→percent day return maps.
) -> dict[date, dict[str, float]]:
    """Download one Yahoo batch and return percent day moves by date then ticker."""
    # Usage of tuple: tickers must be hashable for '@ttl_cache'.
    download_start: date = start_date - timedelta(days=10)
    download_end: date = end_date + timedelta(days=1)
    # yfinance: no shipped types and no published stub package for download.
    downloaded_maybe: object = yf.download(  # pyright: ignore[reportUnknownMemberType]
        tickers=list(tickers),
        start=download_start.isoformat(),
        end=download_end.isoformat(),
        group_by="ticker",
        auto_adjust=True,
        threads=True,
        progress=False,
    )
    # Usage of dict: keys are price dates; values are per-ticker return maps.
    returns_by_date: dict[date, dict[str, float]] = defaultdict(dict)
    if not isinstance(downloaded_maybe, pd.DataFrame) or downloaded_maybe.empty:
        return {}
    for ticker in tickers:
        closes_by_date: pd.Series | None = _get_close_series_for_ticker(
            downloaded=downloaded_maybe, ticker=ticker, ticker_count=len(tickers)
        )
        if closes_by_date is None:
            continue
        for trading_date, daily_return in _list_daily_returns_by_date_from_close_series(
            closes_by_date=closes_by_date,
            start_date=start_date,
            end_date=end_date,
        ).items():
            returns_by_date[trading_date][ticker] = daily_return
    return dict(returns_by_date)


# Yahoo download calls stay reliable when tickers are fetched in batches of this size.
_YAHOO_DAILY_RETURN_BATCH_SIZE: int = 80


def get_yahoo_finance_daily_returns_for_date_range(
    tickers: list[str],
    start_date: date,
    end_date: date,
    # Usage of dict: keys are trading dates; values are ticker→percent day return maps.
) -> dict[date, dict[str, float]]:
    """
    Return percent day moves for 'tickers' for each trading day in the window.

    Missing tickers are omitted on each day; callers decide whether that is OK.
    """
    if end_date < start_date:
        raise ValueError(
            "end_date must be greater than or equal to start_date "
            f"(got {start_date.isoformat()} .. {end_date.isoformat()})."
        )
    # Usage of dict: keys are trading dates; values are ticker->percent day return maps.
    returns_by_date: dict[date, dict[str, float]] = {}
    for start_index in range(0, len(tickers), _YAHOO_DAILY_RETURN_BATCH_SIZE):
        batch: list[str] = tickers[
            start_index : start_index + _YAHOO_DAILY_RETURN_BATCH_SIZE
        ]
        # Usage of dict: keys are price dates; values are per-ticker return maps for one Yahoo batch.
        batch_returns: dict[date, dict[str, float]] = (
            _list_yahoo_daily_returns_by_date_for_batch(
                tickers=tuple(batch),
                start_date=start_date,
                end_date=end_date,
            )
        )
        for trading_date, returns_by_ticker in batch_returns.items():
            returns_by_date.setdefault(trading_date, {}).update(returns_by_ticker)
    return returns_by_date


class YahooEarningsInformation(NamedTuple):
    """One earnings release scraped from Yahoo Finance."""

    announcement_datetime: datetime | None
    reporting_period_end: date | None
    is_reported: bool
    eps_actual: float | None
    eps_expected: float | None
    revenue_expected: float | None
    revenue: float | None
    operating_income: float | None
    gross_profit: float | None
    ebitda: float | None


class YahooEarningsSnapshot(NamedTuple):
    """Upcoming schedule plus the latest and previous reported results for one ticker."""

    upcoming: YahooEarningsInformation | None
    current: YahooEarningsInformation | None
    previous: YahooEarningsInformation | None


_INCOME_STMT_REVENUE_LABEL: str = "Total Revenue"
_INCOME_STMT_OPERATING_INCOME_LABEL: str = "Operating Income"
_INCOME_STMT_GROSS_PROFIT_LABEL: str = "Gross Profit"
_INCOME_STMT_EBITDA_LABEL: str = "EBITDA"

# Earnings calls usually land within about two months after the fiscal period end.
_MAX_DAYS_AFTER_PERIOD_END_FOR_CALL: int = 75

type _YahooScrapedScalar = str | int | float | datetime | date | pd.Timestamp | None


def _to_optional_float(value: _YahooScrapedScalar) -> float | None:
    """Convert a scraped scalar to float, or None when it is missing."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, bool) or isinstance(value, pd.Timestamp):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _to_utc_datetime(value: _YahooScrapedScalar) -> datetime | None:
    """Normalize a Yahoo date or datetime to an aware UTC datetime.

    Date-only earnings labels are treated as US after-close (16:00 America/New_York).
    """
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return convert_local_wall_time_to_utc(
                year=value.year,
                month=value.month,
                day=value.day,
                hour=value.hour,
                minute=value.minute,
                source_timezone="America/New_York",
            )
        return value.astimezone(UTC)
    if isinstance(value, date):
        return convert_local_wall_time_to_utc(
            year=value.year,
            month=value.month,
            day=value.day,
            hour=16,
            minute=0,
            source_timezone="America/New_York",
        )
    return None


def _to_optional_date(value: _YahooScrapedScalar) -> date | None:
    """Convert a scraped period label to a calendar date."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


class _IncomeStatementMetrics(NamedTuple):
    """Revenue, operating income, gross profit, and EBITDA for one fiscal period."""

    revenue: float | None
    operating_income: float | None
    gross_profit: float | None
    ebitda: float | None


def _get_income_statement_line(
    quarterly_income_stmt: pd.DataFrame,
    label: str,
    period_column: datetime | date | str,
) -> float | None:
    """Return one income-statement line for a fiscal period column."""
    if label not in quarterly_income_stmt.index:
        return None
    raw_income_statement_line: pd.Series | pd.DataFrame = quarterly_income_stmt.loc[
        label
    ]
    if not isinstance(raw_income_statement_line, pd.Series):
        return None
    income_statement_line: pd.Series = raw_income_statement_line
    return _to_optional_float(value=income_statement_line.get(period_column))


def _get_income_stmt_metrics_for_period(
    quarterly_income_stmt: pd.DataFrame,
    reporting_period_end: date | None,
) -> _IncomeStatementMetrics:
    """Return revenue, operating income, gross profit, and EBITDA for one period."""
    empty_metrics: _IncomeStatementMetrics = _IncomeStatementMetrics(
        revenue=None,
        operating_income=None,
        gross_profit=None,
        ebitda=None,
    )
    if quarterly_income_stmt.empty or reporting_period_end is None:
        return empty_metrics
    matching_columns: list[datetime | date | str] = []
    for column in quarterly_income_stmt.columns:
        if isinstance(column, pd.Timestamp):
            column_label: _YahooScrapedScalar = column
        elif isinstance(column, (datetime, date)):
            column_label = column
        else:
            column_label = column
        if _to_optional_date(value=column_label) != reporting_period_end:
            continue
        matching_columns.append(column)
    if not matching_columns:
        return empty_metrics
    # Yahoo returns one column per fiscal period end, so the first match is that period.
    period_column: datetime | date | str = matching_columns[0]
    return _IncomeStatementMetrics(
        revenue=_get_income_statement_line(
            quarterly_income_stmt=quarterly_income_stmt,
            label=_INCOME_STMT_REVENUE_LABEL,
            period_column=period_column,
        ),
        operating_income=_get_income_statement_line(
            quarterly_income_stmt=quarterly_income_stmt,
            label=_INCOME_STMT_OPERATING_INCOME_LABEL,
            period_column=period_column,
        ),
        gross_profit=_get_income_statement_line(
            quarterly_income_stmt=quarterly_income_stmt,
            label=_INCOME_STMT_GROSS_PROFIT_LABEL,
            period_column=period_column,
        ),
        ebitda=_get_income_statement_line(
            quarterly_income_stmt=quarterly_income_stmt,
            label=_INCOME_STMT_EBITDA_LABEL,
            period_column=period_column,
        ),
    )


def _get_reported_information_from_history_row(
    history_row: pd.Series,
    period_end: date,
    quarterly_income_stmt: pd.DataFrame,
    announcement_datetime: datetime | None,
) -> YahooEarningsInformation:
    """Build one reported earnings release from one Yahoo earnings-history entry."""
    income_statement_metrics: _IncomeStatementMetrics = (
        _get_income_stmt_metrics_for_period(
            quarterly_income_stmt=quarterly_income_stmt, reporting_period_end=period_end
        )
    )
    return YahooEarningsInformation(
        # Do not fake the call date with period end — that makes Prev. Call look
        # monthly vs the next scheduled call.
        announcement_datetime=announcement_datetime,
        reporting_period_end=period_end,
        is_reported=True,
        eps_actual=_to_optional_float(value=history_row.get("epsActual")),
        eps_expected=_to_optional_float(value=history_row.get("epsEstimate")),
        revenue_expected=None,
        revenue=income_statement_metrics.revenue,
        operating_income=income_statement_metrics.operating_income,
        gross_profit=income_statement_metrics.gross_profit,
        ebitda=income_statement_metrics.ebitda,
    )


def _get_announcement_datetime_for_period_end(
    period_end: date,
    earnings_dates: pd.DataFrame,
) -> datetime | None:
    """Map a fiscal period end to its earnings-call datetime from Yahoo dates."""
    if earnings_dates.empty:
        return None
    # Prefer an explicit Period End column when yfinance still exposes it.
    announcement_datetime: datetime | None
    for announcement_label, earnings_date_row in earnings_dates.iterrows():
        if not isinstance(announcement_label, (datetime, date, str)):
            continue
        if _to_optional_date(value=earnings_date_row.get("Period End")) != period_end:
            continue
        announcement_datetime = _to_utc_datetime(value=announcement_label)
        if announcement_datetime is not None:
            return announcement_datetime
    # Current yfinance earnings_dates often omit Period End. Match the earliest
    # reported call after the period end (within a normal quarterly lag).
    period_end_utc: datetime = datetime.combine(
        date=period_end, time=time(hour=0, minute=0), tzinfo=UTC
    )
    deadline_utc: datetime = period_end_utc + timedelta(
        days=_MAX_DAYS_AFTER_PERIOD_END_FOR_CALL
    )
    matched_announcement: datetime | None = None
    for announcement_label, earnings_date_row in earnings_dates.iterrows():
        if not isinstance(announcement_label, (datetime, date, str)):
            continue
        announcement_datetime = _to_utc_datetime(value=announcement_label)
        if announcement_datetime is None:
            continue
        if (
            announcement_datetime <= period_end_utc
            or announcement_datetime > deadline_utc
        ):
            continue
        if _to_optional_float(value=earnings_date_row.get("Reported EPS")) is None:
            continue
        if matched_announcement is None or announcement_datetime < matched_announcement:
            matched_announcement = announcement_datetime
    return matched_announcement


def _list_reported_information_from_earnings_history(
    earnings_history: pd.DataFrame,
    quarterly_income_stmt: pd.DataFrame,
    earnings_dates: pd.DataFrame,
) -> list[YahooEarningsInformation]:
    """Return reported earnings releases oldest-first from Yahoo earnings history."""
    if earnings_history.empty:
        return []
    reported_information_list: list[YahooEarningsInformation] = []
    for period_label, history_row in earnings_history.iterrows():
        if not isinstance(period_label, (datetime, date, str)):
            continue
        period_end: date | None = _to_optional_date(value=period_label)
        if period_end is None:
            continue
        reported_information_list.append(
            _get_reported_information_from_history_row(
                history_row=history_row,
                period_end=period_end,
                quarterly_income_stmt=quarterly_income_stmt,
                announcement_datetime=_get_announcement_datetime_for_period_end(
                    period_end=period_end, earnings_dates=earnings_dates
                ),
            )
        )
    return reported_information_list


type _YahooCalendarScalar = str | int | float | datetime | date | None

_YahooEarningsCalendar = TypedDict(
    "_YahooEarningsCalendar",
    {
        "Earnings Date": list[_YahooCalendarScalar] | _YahooCalendarScalar,
        "Earnings Average": _YahooCalendarScalar,
        "Revenue Average": _YahooCalendarScalar,
    },
    total=False,
)
_YahooEarningsCalendar.__doc__ = (
    "Yahoo ticker calendar fields for the next scheduled earnings release."
)

_YAHOO_EARNINGS_CALENDAR_ADAPTER: TypeAdapter[_YahooEarningsCalendar] = TypeAdapter[
    _YahooEarningsCalendar
](type=_YahooEarningsCalendar)


def _get_yahoo_earnings_calendar(
    calendar: Mapping[str, _YahooCalendarScalar | list[_YahooCalendarScalar]],
) -> _YahooEarningsCalendar | None:
    """Validate Yahoo ticker calendar fields, or return None when unusable."""
    try:
        return _YAHOO_EARNINGS_CALENDAR_ADAPTER.validate_python(calendar)
    except ValidationError:
        return None


def _get_announcement_date_from_calendar(
    calendar: _YahooEarningsCalendar,
) -> date | None:
    """Return the earliest upcoming earnings date from a Yahoo ticker calendar."""
    earnings_dates: list[_YahooCalendarScalar] | _YahooCalendarScalar | None = (
        calendar.get("Earnings Date")
    )
    if isinstance(earnings_dates, list):
        if not earnings_dates:
            return None
        # Yahoo lists one date or a short window, so the first date is the earliest.
        return _to_optional_date(value=earnings_dates[0])
    return _to_optional_date(value=earnings_dates)


def _get_next_scheduled_information_from_calendar(
    calendar: _YahooEarningsCalendar,
    eps_expected_fallback: float | None,
) -> YahooEarningsInformation | None:
    """Build the next scheduled earnings release from Yahoo's ticker calendar."""
    announcement_date: date | None = _get_announcement_date_from_calendar(
        calendar=calendar
    )
    if announcement_date is None:
        return None
    eps_expected: float | None = _to_optional_float(
        value=calendar.get("Earnings Average")
    )
    if eps_expected is None:
        eps_expected = eps_expected_fallback
    return YahooEarningsInformation(
        announcement_datetime=convert_local_wall_time_to_utc(
            year=announcement_date.year,
            month=announcement_date.month,
            day=announcement_date.day,
            hour=16,
            minute=0,
            source_timezone="America/New_York",
        ),
        reporting_period_end=None,
        is_reported=False,
        eps_actual=None,
        eps_expected=eps_expected,
        revenue_expected=_to_optional_float(value=calendar.get("Revenue Average")),
        revenue=None,
        operating_income=None,
        gross_profit=None,
        ebitda=None,
    )


def _get_earnings_dates_frame(ticker_client: yf.Ticker) -> pd.DataFrame:
    """Return Yahoo earnings-call dates, or an empty frame when unavailable."""
    try:
        fetched_earnings_dates: pd.DataFrame | None = ticker_client.get_earnings_dates(
            limit=24
        )
    except Exception:
        return pd.DataFrame()
    if fetched_earnings_dates is None or fetched_earnings_dates.empty:
        return pd.DataFrame()
    earnings_dates: pd.DataFrame = fetched_earnings_dates
    return earnings_dates


def _get_current_quarter_eps_estimate(earnings_estimate: pd.DataFrame) -> float | None:
    """Return the consensus EPS for the current quarter when present."""
    if earnings_estimate.empty or "0q" not in earnings_estimate.index:
        return None
    current_quarter_estimate: pd.Series | pd.DataFrame = earnings_estimate.loc["0q"]
    if not isinstance(current_quarter_estimate, pd.Series):
        return None
    return _to_optional_float(value=current_quarter_estimate.get("avg"))


def _get_scheduled_information_from_ticker(
    ticker_client: yf.Ticker,
    eps_expected_fallback: float | None,
) -> YahooEarningsInformation | None:
    """Read the next scheduled earnings release from one Yahoo ticker client."""
    calendar: _YahooEarningsCalendar | None = _get_yahoo_earnings_calendar(
        # yfinance: no shipped types and no published stub package for Ticker.calendar.
        calendar=ticker_client.calendar  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    )
    if calendar is None:
        return None
    return _get_next_scheduled_information_from_calendar(
        calendar=calendar, eps_expected_fallback=eps_expected_fallback
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_yahoo_finance_earnings_snapshot(ticker: str) -> YahooEarningsSnapshot:
    """Scrape the upcoming schedule plus the latest and previous reported results."""
    ticker_client: yf.Ticker = yf.Ticker(str(ticker))
    # yfinance stubs type these frames as DataFrame (never None).
    earnings_history: pd.DataFrame = ticker_client.earnings_history
    quarterly_income_stmt: pd.DataFrame = ticker_client.quarterly_income_stmt
    earnings_estimate: pd.DataFrame = ticker_client.earnings_estimate

    reported_information_list: list[YahooEarningsInformation] = (
        _list_reported_information_from_earnings_history(
            earnings_history=earnings_history,
            quarterly_income_stmt=quarterly_income_stmt,
            earnings_dates=_get_earnings_dates_frame(ticker_client=ticker_client),
        )
    )
    scheduled_information: YahooEarningsInformation | None = (
        _get_scheduled_information_from_ticker(
            ticker_client=ticker_client,
            eps_expected_fallback=_get_current_quarter_eps_estimate(
                earnings_estimate=earnings_estimate
            ),
        )
    )

    # Earnings history is oldest-first, so the last entry is the latest reported release.
    latest_reported: YahooEarningsInformation | None = (
        reported_information_list[-1] if reported_information_list else None
    )
    # Earnings history is oldest-first, so the entry before last is the previous release.
    prior_reported: YahooEarningsInformation | None = (
        reported_information_list[-2] if len(reported_information_list) >= 2 else None
    )

    upcoming: YahooEarningsInformation | None = None
    if scheduled_information is not None and (
        latest_reported is None
        or (
            scheduled_information.announcement_datetime is not None
            and latest_reported.announcement_datetime is not None
            and scheduled_information.announcement_datetime
            > latest_reported.announcement_datetime
        )
        or (
            scheduled_information.announcement_datetime is not None
            and latest_reported.announcement_datetime is None
        )
    ):
        upcoming = scheduled_information
    return YahooEarningsSnapshot(
        upcoming=upcoming,
        current=latest_reported,
        previous=prior_reported,
    )
