"""Ingest and refresh orchestration for the earnings watchlist."""

import logging
from datetime import date, datetime
from enum import StrEnum
from typing import NamedTuple, NotRequired, TypedDict

from core.services.cache import (
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME,
    VersionedRedisCacheName,
    bump_versioned_redis_cache,
)
from core.services.calendar import (
    convert_to_display_timezone,
    get_market_watch_as_of_date,
)
from core.services.concurrency import map_concurrently
from market_overview.models.common import EquityIndexChoices
from market_overview.models.earnings import EarningsWatchlistModel
from market_overview.services.cache import bump_earnings_watchlist_companies_cache
from market_overview.services.earnings_watchlist.watchlist_companies_listings import (
    EarningsWatchlistCatalogEntry,
    list_earnings_watchlist_catalog_entries,
)
from market_overview.services.scrapers.yahoo import (
    YahooEarningsInformation,
    YahooEarningsSnapshot,
    get_yahoo_finance_earnings_snapshot,
)
from market_overview.services.sector_analysis import WEIGHT_SCRAP_MAP

logger: logging.Logger = logging.getLogger(name=__name__)
# Usage of tuple: ordered stems for current_/previous_ reported-result fields.
_REPORTED_FIELD_NAMES: tuple[str, ...] = (
    "reporting_period_end",
    "announcement_datetime",
    "eps",
    "eps_expected",
    "revenue_expected",
    "revenue",
    "operating_income",
    "gross_profit",
    "ebitda",
)


class EarningsIngestionResult(TypedDict):
    """Summary of one earnings watchlist ingest or refresh run for one index."""

    equity_index: EquityIndexChoices
    companies_updated: int
    tickers_failed: list[str]
    as_of: NotRequired[str]


class EarningsWatchlistRunResult(TypedDict):
    """Earnings update and weight outcomes from one ingest or refresh run."""

    as_of: str
    earnings_results: list[EarningsIngestionResult]
    weight_results: list[EarningsIngestionResult]
    tickers_failed: list[str]


type _EarningsWatchlistFieldValue = datetime | date | float | str | None


class _EarningsUpcomingFieldUpdates(TypedDict):
    """ORM values for the upcoming earnings schedule on one watchlist company."""

    upcoming_announcement_datetime: datetime | None
    upcoming_reporting_period_end: date | None
    upcoming_eps_expected: float | None
    upcoming_revenue_expected: float | None


class _UpcomingCurrentAndPreviousForIngest(NamedTuple):
    """Upcoming, current, and previous earnings information written on ingest."""

    upcoming: YahooEarningsInformation | None
    current: YahooEarningsInformation | None
    previous: YahooEarningsInformation | None


def _get_upcoming_field_updates(
    information: YahooEarningsInformation | None,
) -> _EarningsUpcomingFieldUpdates:
    """Build ORM updates for the 'upcoming_*' schedule fields."""
    if information is None:
        return _EarningsUpcomingFieldUpdates(
            upcoming_announcement_datetime=None,
            upcoming_reporting_period_end=None,
            upcoming_eps_expected=None,
            upcoming_revenue_expected=None,
        )
    return _EarningsUpcomingFieldUpdates(
        upcoming_announcement_datetime=information.announcement_datetime,
        upcoming_reporting_period_end=information.reporting_period_end,
        upcoming_eps_expected=information.eps_expected,
        upcoming_revenue_expected=information.revenue_expected,
    )


def _get_reported_field_updates(
    prefix: str,
    information: YahooEarningsInformation | None,
) -> dict[str, _EarningsWatchlistFieldValue]:
    """Build ORM updates for 'current_*' or 'previous_*' reported fields."""
    # Usage of dict: keys are EarningsWatchlistModel field names.
    if information is None:
        return {f"{prefix}{field_name}": None for field_name in _REPORTED_FIELD_NAMES}
    return {
        f"{prefix}reporting_period_end": information.reporting_period_end,
        f"{prefix}announcement_datetime": information.announcement_datetime,
        f"{prefix}eps": information.eps_actual,
        f"{prefix}eps_expected": information.eps_expected,
        f"{prefix}revenue_expected": information.revenue_expected,
        f"{prefix}revenue": information.revenue,
        f"{prefix}operating_income": information.operating_income,
        f"{prefix}gross_profit": information.gross_profit,
        f"{prefix}ebitda": information.ebitda,
    }


def _get_reported_information_from_earnings_watchlist(
    earnings_watchlist: EarningsWatchlistModel,
    prefix: str,
) -> YahooEarningsInformation | None:
    """Rebuild reported Yahoo information from 'current_*' or 'previous_*' fields."""
    reporting_period_end: date | None = getattr(
        earnings_watchlist, f"{prefix}reporting_period_end"
    )
    announcement_datetime: datetime | None = getattr(
        earnings_watchlist, f"{prefix}announcement_datetime"
    )
    eps_actual: float | None = getattr(earnings_watchlist, f"{prefix}eps")
    eps_expected: float | None = getattr(earnings_watchlist, f"{prefix}eps_expected")
    revenue_expected: float | None = getattr(
        earnings_watchlist, f"{prefix}revenue_expected"
    )
    revenue: float | None = getattr(earnings_watchlist, f"{prefix}revenue")
    operating_income: float | None = getattr(
        earnings_watchlist, f"{prefix}operating_income"
    )
    gross_profit: float | None = getattr(earnings_watchlist, f"{prefix}gross_profit")
    ebitda: float | None = getattr(earnings_watchlist, f"{prefix}ebitda")
    if (
        reporting_period_end is None
        and announcement_datetime is None
        and eps_actual is None
        and eps_expected is None
        and revenue_expected is None
        and revenue is None
        and operating_income is None
        and gross_profit is None
        and ebitda is None
    ):
        return None
    return YahooEarningsInformation(
        announcement_datetime=announcement_datetime,
        reporting_period_end=reporting_period_end,
        is_reported=True,
        eps_actual=eps_actual,
        eps_expected=eps_expected,
        revenue_expected=revenue_expected,
        revenue=revenue,
        operating_income=operating_income,
        gross_profit=gross_profit,
        ebitda=ebitda,
    )


def _get_upcoming_information_from_earnings_watchlist(
    earnings_watchlist: EarningsWatchlistModel,
) -> YahooEarningsInformation | None:
    """Rebuild upcoming Yahoo-shaped information from the 'upcoming_*' fields."""
    announcement_datetime: datetime | None = (
        earnings_watchlist.upcoming_announcement_datetime
    )
    reporting_period_end: date | None = earnings_watchlist.upcoming_reporting_period_end
    eps_expected: float | None = earnings_watchlist.upcoming_eps_expected
    revenue_expected: float | None = earnings_watchlist.upcoming_revenue_expected
    if (
        announcement_datetime is None
        and reporting_period_end is None
        and eps_expected is None
        and revenue_expected is None
    ):
        return None
    return YahooEarningsInformation(
        announcement_datetime=announcement_datetime,
        reporting_period_end=reporting_period_end,
        is_reported=False,
        eps_actual=None,
        eps_expected=eps_expected,
        revenue_expected=revenue_expected,
        revenue=None,
        operating_income=None,
        gross_profit=None,
        ebitda=None,
    )


def _get_reported_information_from_upcoming(
    upcoming: YahooEarningsInformation,
) -> YahooEarningsInformation:
    """Map a rolled upcoming schedule into the latest reported-results shape."""
    return YahooEarningsInformation(
        announcement_datetime=upcoming.announcement_datetime,
        reporting_period_end=upcoming.reporting_period_end,
        is_reported=True,
        eps_actual=None,
        eps_expected=upcoming.eps_expected,
        revenue_expected=upcoming.revenue_expected,
        revenue=None,
        operating_income=None,
        gross_profit=None,
        ebitda=None,
    )


def _merge_reported_actuals(
    shell: YahooEarningsInformation,
    reported: YahooEarningsInformation | None,
) -> YahooEarningsInformation:
    """Fill a rolled latest release with Yahoo actuals when the period matches."""
    if reported is None:
        return shell
    if (
        shell.reporting_period_end is not None
        and reported.reporting_period_end is not None
        and shell.reporting_period_end != reported.reporting_period_end
    ):
        return shell
    return YahooEarningsInformation(
        announcement_datetime=(
            shell.announcement_datetime or reported.announcement_datetime
        ),
        reporting_period_end=(
            reported.reporting_period_end or shell.reporting_period_end
        ),
        is_reported=True,
        eps_actual=reported.eps_actual,
        eps_expected=(
            reported.eps_expected
            if reported.eps_expected is not None
            else shell.eps_expected
        ),
        revenue_expected=(
            reported.revenue_expected
            if reported.revenue_expected is not None
            else shell.revenue_expected
        ),
        revenue=reported.revenue,
        operating_income=reported.operating_income,
        gross_profit=reported.gross_profit,
        ebitda=reported.ebitda,
    )


def _should_roll_on_as_of(
    upcoming: YahooEarningsInformation | None,
    as_of: date,
) -> bool:
    """Return whether 'as_of' is the Market Watch T+1 morning for the upcoming call.

    Compares Paris display calendar date (not UTC '.date()') so US after-hours
    calls that cross the UTC midnight boundary still roll on the intended local day.
    """
    if upcoming is None or upcoming.announcement_datetime is None:
        return False
    return (
        convert_to_display_timezone(value=upcoming.announcement_datetime).date()
        == as_of
    )


def _get_upcoming_current_and_previous_for_ingest(
    existing_earnings_watchlist: EarningsWatchlistModel | None,
    *,
    snapshot: YahooEarningsSnapshot,
    as_of: date,
) -> _UpcomingCurrentAndPreviousForIngest:
    """Choose upcoming, current, and previous information, including the T+1 roll."""
    yahoo_upcoming: YahooEarningsInformation | None = snapshot.upcoming
    yahoo_current: YahooEarningsInformation | None = snapshot.current
    yahoo_previous: YahooEarningsInformation | None = snapshot.previous
    if existing_earnings_watchlist is None:
        return _UpcomingCurrentAndPreviousForIngest(
            upcoming=yahoo_upcoming,
            current=yahoo_current,
            previous=yahoo_previous,
        )

    stored_upcoming: YahooEarningsInformation | None = (
        _get_upcoming_information_from_earnings_watchlist(
            earnings_watchlist=existing_earnings_watchlist
        )
    )
    stored_current: YahooEarningsInformation | None = (
        _get_reported_information_from_earnings_watchlist(
            earnings_watchlist=existing_earnings_watchlist, prefix="current_"
        )
    )
    stored_previous: YahooEarningsInformation | None = (
        _get_reported_information_from_earnings_watchlist(
            earnings_watchlist=existing_earnings_watchlist, prefix="previous_"
        )
    )

    if (
        _should_roll_on_as_of(upcoming=stored_upcoming, as_of=as_of)
        and stored_upcoming is not None
    ):
        rolled_current: YahooEarningsInformation = _merge_reported_actuals(
            shell=_get_reported_information_from_upcoming(upcoming=stored_upcoming),
            reported=yahoo_current,
        )
        return _UpcomingCurrentAndPreviousForIngest(
            upcoming=yahoo_upcoming,
            current=rolled_current,
            previous=stored_current,
        )

    # Everyday update refreshes the upcoming schedule and leaves reported
    # results stored.
    refreshed_upcoming: YahooEarningsInformation | None = (
        yahoo_upcoming if yahoo_upcoming is not None else stored_upcoming
    )
    return _UpcomingCurrentAndPreviousForIngest(
        upcoming=refreshed_upcoming,
        current=stored_current,
        previous=stored_previous,
    )


class _EarningsWatchlistUpdateMode(StrEnum):
    """Whether a Yahoo watchlist pass may apply the T+1 roll."""

    INGEST = "ingest"
    REFRESH = "refresh"


def _get_company_and_upcoming_field_defaults(
    catalog_entry: EarningsWatchlistCatalogEntry,
    upcoming: YahooEarningsInformation | None,
) -> dict[str, _EarningsWatchlistFieldValue]:
    """Build company / index / 'upcoming_*' defaults for one watchlist upsert."""
    # Usage of dict: keys are EarningsWatchlistModel field names.
    upcoming_updates: _EarningsUpcomingFieldUpdates = _get_upcoming_field_updates(
        information=upcoming
    )
    return {
        "company": catalog_entry["company"],
        "equity_index": catalog_entry["equity_index"],
        "upcoming_announcement_datetime": upcoming_updates[
            "upcoming_announcement_datetime"
        ],
        "upcoming_reporting_period_end": upcoming_updates[
            "upcoming_reporting_period_end"
        ],
        "upcoming_eps_expected": upcoming_updates["upcoming_eps_expected"],
        "upcoming_revenue_expected": upcoming_updates["upcoming_revenue_expected"],
    }


def _get_ingest_field_defaults(
    catalog_entry: EarningsWatchlistCatalogEntry,
    *,
    snapshot: YahooEarningsSnapshot,
    as_of: date,
    existing_earnings_watchlist: EarningsWatchlistModel | None,
) -> dict[str, _EarningsWatchlistFieldValue]:
    """Build ingest defaults, including reported results on first populate or T+1."""
    earnings_information: _UpcomingCurrentAndPreviousForIngest = (
        _get_upcoming_current_and_previous_for_ingest(
            existing_earnings_watchlist=existing_earnings_watchlist,
            snapshot=snapshot,
            as_of=as_of,
        )
    )
    stored_upcoming: YahooEarningsInformation | None = (
        _get_upcoming_information_from_earnings_watchlist(
            earnings_watchlist=existing_earnings_watchlist
        )
        if existing_earnings_watchlist is not None
        else None
    )
    # Usage of dict: keys are EarningsWatchlistModel field names.
    defaults: dict[str, _EarningsWatchlistFieldValue] = (
        _get_company_and_upcoming_field_defaults(
            catalog_entry=catalog_entry,
            upcoming=earnings_information.upcoming,
        )
    )
    # First populate and the T+1 roll write reported results. Everyday updates do not.
    if existing_earnings_watchlist is None or _should_roll_on_as_of(
        upcoming=stored_upcoming, as_of=as_of
    ):
        defaults.update(
            _get_reported_field_updates(
                prefix="current_", information=earnings_information.current
            )
        )
        defaults.update(
            _get_reported_field_updates(
                prefix="previous_", information=earnings_information.previous
            )
        )
    return defaults


def _upsert_earnings_watchlist_company_from_catalog_entry(
    catalog_entry: EarningsWatchlistCatalogEntry,
    *,
    snapshot: YahooEarningsSnapshot,
    as_of: date,
    update_mode: _EarningsWatchlistUpdateMode,
) -> None:
    """Create or update one watchlist company from Yahoo for ingest or refresh."""
    if update_mode is _EarningsWatchlistUpdateMode.REFRESH:
        defaults: dict[str, _EarningsWatchlistFieldValue] = (
            _get_company_and_upcoming_field_defaults(
                catalog_entry=catalog_entry,
                upcoming=snapshot.upcoming,
            )
        )
    else:
        existing_earnings_watchlist: EarningsWatchlistModel | None = (
            EarningsWatchlistModel.objects.filter(
                ticker=catalog_entry["ticker"]
            ).first()
        )
        defaults = _get_ingest_field_defaults(
            catalog_entry=catalog_entry,
            snapshot=snapshot,
            as_of=as_of,
            existing_earnings_watchlist=existing_earnings_watchlist,
        )
    EarningsWatchlistModel.objects.update_or_create(
        ticker=catalog_entry["ticker"],
        defaults=defaults,
    )


def _get_empty_earnings_ingestion_result(
    equity_index: EquityIndexChoices,
    as_of: date,
) -> EarningsIngestionResult:
    """Return a zeroed per-index tally for an earnings update pass."""
    return EarningsIngestionResult(
        equity_index=equity_index,
        companies_updated=0,
        tickers_failed=[],
        as_of=as_of.isoformat(),
    )


class _YahooEarningsCatalogScrape(NamedTuple):
    """One Yahoo earnings scrape outcome for a catalog company."""

    catalog_entry: EarningsWatchlistCatalogEntry
    snapshot: YahooEarningsSnapshot | None
    error: Exception | None


def _scrape_yahoo_earnings_for_catalog_entry(
    catalog_entry: EarningsWatchlistCatalogEntry,
) -> _YahooEarningsCatalogScrape:
    """Scrape Yahoo earnings for one catalog company without writing to the DB."""
    try:
        snapshot: YahooEarningsSnapshot = get_yahoo_finance_earnings_snapshot(
            ticker=catalog_entry["ticker"]
        )
    except Exception as exc:
        logger.exception(
            "Failed to scrape earnings for ticker %s",
            catalog_entry["ticker"],
        )
        return _YahooEarningsCatalogScrape(
            catalog_entry=catalog_entry,
            snapshot=None,
            error=exc,
        )
    return _YahooEarningsCatalogScrape(
        catalog_entry=catalog_entry,
        snapshot=snapshot,
        error=None,
    )


def _update_earnings_watchlist_companies_from_yahoo(
    as_of: date,
    equity_index: EquityIndexChoices | None,
    update_mode: _EarningsWatchlistUpdateMode,
) -> list[EarningsIngestionResult]:
    """Scrape Yahoo in parallel, then upsert catalog companies sequentially."""
    catalog_entries: list[EarningsWatchlistCatalogEntry] = (
        list_earnings_watchlist_catalog_entries(equity_index=equity_index)
    )
    scraped_catalog_entries: list[_YahooEarningsCatalogScrape] = map_concurrently(
        function=_scrape_yahoo_earnings_for_catalog_entry,
        items=catalog_entries,
    )
    # Usage of dict: keys are equity indexes; values are running update tallies.
    results_by_index: dict[EquityIndexChoices, EarningsIngestionResult] = {}
    for scraped_catalog_entry in scraped_catalog_entries:
        catalog_entry: EarningsWatchlistCatalogEntry = (
            scraped_catalog_entry.catalog_entry
        )
        catalog_equity_index: EquityIndexChoices = catalog_entry["equity_index"]
        if catalog_equity_index not in results_by_index:
            results_by_index[catalog_equity_index] = (
                _get_empty_earnings_ingestion_result(
                    equity_index=catalog_equity_index,
                    as_of=as_of,
                )
            )
        if scraped_catalog_entry.error is not None:
            results_by_index[catalog_equity_index]["tickers_failed"].append(
                catalog_entry["ticker"]
            )
            continue
        snapshot: YahooEarningsSnapshot | None = scraped_catalog_entry.snapshot
        if snapshot is None:
            results_by_index[catalog_equity_index]["tickers_failed"].append(
                catalog_entry["ticker"]
            )
            continue
        try:
            _upsert_earnings_watchlist_company_from_catalog_entry(
                catalog_entry=catalog_entry,
                snapshot=snapshot,
                as_of=as_of,
                update_mode=update_mode,
            )
            results_by_index[catalog_equity_index]["companies_updated"] += 1
        except Exception:
            logger.exception(
                "Failed to upsert earnings for ticker %s",
                catalog_entry["ticker"],
            )
            results_by_index[catalog_equity_index]["tickers_failed"].append(
                catalog_entry["ticker"]
            )
    return list(results_by_index.values())


def _ensure_watchlist_companies_exist_for_catalog(
    catalog_entries: list[EarningsWatchlistCatalogEntry],
) -> None:
    """Create empty watchlist companies for catalog tickers that are not stored yet."""
    existing_tickers: set[str] = set(
        EarningsWatchlistModel.objects.filter(
            ticker__in=[entry["ticker"] for entry in catalog_entries]
        ).values_list("ticker", flat=True)
    )
    missing_earnings_watchlists: list[EarningsWatchlistModel] = [
        EarningsWatchlistModel(
            company=entry["company"],
            ticker=entry["ticker"],
            equity_index=entry["equity_index"],
        )
        for entry in catalog_entries
        if entry["ticker"] not in existing_tickers
    ]
    if missing_earnings_watchlists:
        EarningsWatchlistModel.objects.bulk_create(objs=missing_earnings_watchlists)


def _refresh_earnings_watchlist_weights(
    as_of: date,
    equity_index: EquityIndexChoices | None = None,
) -> list[EarningsIngestionResult]:
    """Refresh latest index weights on watchlist companies from weight scrapers."""
    indexes: list[EquityIndexChoices] = (
        [equity_index] if equity_index is not None else list(EquityIndexChoices)
    )
    results: list[EarningsIngestionResult] = []
    for index in indexes:
        catalog_entries: list[EarningsWatchlistCatalogEntry] = (
            list_earnings_watchlist_catalog_entries(equity_index=index)
        )
        _ensure_watchlist_companies_exist_for_catalog(catalog_entries=catalog_entries)
        weight_by_ticker: dict[str, float] = WEIGHT_SCRAP_MAP[index]()
        companies_updated: int = 0
        tickers_failed: list[str] = []
        for catalog_entry in catalog_entries:
            ticker: str = catalog_entry["ticker"]
            weight_pct: float | None = weight_by_ticker.get(ticker)
            if weight_pct is None:
                tickers_failed.append(ticker)
                continue
            updated: int = EarningsWatchlistModel.objects.filter(ticker=ticker).update(
                company=catalog_entry["company"],
                equity_index=catalog_entry["equity_index"],
                weight_pct=float(weight_pct),
            )
            if updated:
                companies_updated += 1
        results.append(
            EarningsIngestionResult(
                equity_index=index,
                companies_updated=companies_updated,
                tickers_failed=tickers_failed,
                as_of=as_of.isoformat(),
            )
        )
    return results


def _list_failed_tickers_from_earnings_results(
    results: list[EarningsIngestionResult],
) -> list[str]:
    """Flatten failed tickers from earnings ingest or refresh results."""
    return [ticker for result in results for ticker in result["tickers_failed"]]


def _get_earnings_watchlist_run_result(
    as_of: date,
    earnings_results: list[EarningsIngestionResult],
    weight_results: list[EarningsIngestionResult],
) -> EarningsWatchlistRunResult:
    """Build the shared ingest / refresh return payload."""
    return EarningsWatchlistRunResult(
        as_of=as_of.isoformat(),
        earnings_results=earnings_results,
        weight_results=weight_results,
        tickers_failed=_list_failed_tickers_from_earnings_results(
            results=earnings_results + weight_results
        ),
    )


def _run_earnings_watchlist_update(
    as_of: date | None,
    equity_index: EquityIndexChoices | None,
    update_mode: _EarningsWatchlistUpdateMode,
) -> EarningsWatchlistRunResult:
    """Run a Yahoo earnings pass and a weight refresh for one update mode."""
    effective_as_of: date = as_of or get_market_watch_as_of_date()
    run_result: EarningsWatchlistRunResult = _get_earnings_watchlist_run_result(
        as_of=effective_as_of,
        earnings_results=_update_earnings_watchlist_companies_from_yahoo(
            as_of=effective_as_of,
            equity_index=equity_index,
            update_mode=update_mode,
        ),
        weight_results=_refresh_earnings_watchlist_weights(
            as_of=effective_as_of, equity_index=equity_index
        ),
    )
    bump_earnings_watchlist_companies_cache()
    bump_versioned_redis_cache(
        namespace=VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.SECTOR_ANALYSIS_PAGE
        ]
    )
    return run_result


def refresh_earnings_watchlist(
    as_of: date | None = None,
    equity_index: EquityIndexChoices | None = None,
) -> EarningsWatchlistRunResult:
    """Update upcoming estimates and index weights, leaving reported results stored."""
    return _run_earnings_watchlist_update(
        as_of=as_of,
        equity_index=equity_index,
        update_mode=_EarningsWatchlistUpdateMode.REFRESH,
    )


def ingest_earnings_watchlist(
    as_of: date | None = None,
    equity_index: EquityIndexChoices | None = None,
) -> EarningsWatchlistRunResult:
    """Update earnings with the T+1 roll, then refresh index weights.

    The first populate and T+1 mornings write 'current_*' and 'previous_*'.
    Other days only refresh 'upcoming_*' before weights are updated.
    """
    return _run_earnings_watchlist_update(
        as_of=as_of,
        equity_index=equity_index,
        update_mode=_EarningsWatchlistUpdateMode.INGEST,
    )
