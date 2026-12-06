"""Catalog, query, and API payload helpers for the earnings watchlist."""

import json
from datetime import date, datetime
from typing import TypedDict

from django.db.models import Q
from pydantic import TypeAdapter

from core.models import LocationChoices
from market_overview.models.common import EquityIndexChoices
from market_overview.models.earnings import EarningsWatchlistModel
from market_overview.services.cache import (
    get_cached_earnings_watchlist_companies,
    set_cached_earnings_watchlist_companies,
)
from market_overview.services.config import (
    EARNINGS_WATCHLIST_JSON,
    EQUITY_INDEX_BY_LOCATION,
    LOCATION_BY_EQUITY_INDEX,
)


def get_lock_key_for_earnings_watchlist_ingestion(*, as_of: date) -> str:
    """Return the Redis lock key for earnings watchlist ingest on 'as_of'.

    Date-scoped so T-1 and T-2 morning runs can proceed together.
    """
    return f"lock:earnings_watchlist_ingestion:{as_of.isoformat()}"


def get_lock_key_for_earnings_watchlist_refresh() -> str:
    """Return the Redis lock key for earnings watchlist refresh (update and weights)."""
    return "lock:earnings_watchlist_refresh"


class EarningsWatchlistCatalogEntry(TypedDict):
    """One company in the static earnings watchlist catalog."""

    company: str
    ticker: str
    equity_index: EquityIndexChoices


_CATALOG_JSON_ADAPTER: TypeAdapter[list[EarningsWatchlistCatalogEntry]] = TypeAdapter[
    list[EarningsWatchlistCatalogEntry]
](type=list[EarningsWatchlistCatalogEntry])


def list_earnings_watchlist_catalog_entries(
    equity_index: EquityIndexChoices | None = None,
) -> list[EarningsWatchlistCatalogEntry]:
    """Load earnings watchlist catalog entries, optionally for one equity index."""
    with open(file=EARNINGS_WATCHLIST_JSON) as catalog_file:
        catalog_entries: list[EarningsWatchlistCatalogEntry] = (
            _CATALOG_JSON_ADAPTER.validate_python(json.load(fp=catalog_file))
        )
    if equity_index is None:
        return catalog_entries
    return [entry for entry in catalog_entries if entry["equity_index"] == equity_index]


def list_earnings_watchlist_models_for_location(
    location: LocationChoices,
) -> list[EarningsWatchlistModel]:
    """Return stored earnings watchlists for one region, heaviest index weight first."""
    equity_index: EquityIndexChoices | None = EQUITY_INDEX_BY_LOCATION.get(location)
    if equity_index is None:
        raise ValueError(f"No equity index mapped for location {location.value}.")
    earnings_watchlists: list[EarningsWatchlistModel] = list(
        EarningsWatchlistModel.objects.filter(equity_index=equity_index.value)
    )
    earnings_watchlists.sort(
        key=lambda earnings_watchlist: (
            earnings_watchlist.weight_pct is None,
            -(earnings_watchlist.weight_pct or 0.0),
            earnings_watchlist.company,
        )
    )
    return earnings_watchlists


def list_earnings_watchlist_models_for_announcement_window(
    start_utc: datetime,
    end_utc: datetime,
) -> list[EarningsWatchlistModel]:
    """Return earnings watchlists whose upcoming announcement falls in a window."""
    return list(
        EarningsWatchlistModel.objects.filter(
            Q(
                upcoming_announcement_datetime__gte=start_utc,
                upcoming_announcement_datetime__lte=end_utc,
            )
        )
    )


def get_location_for_earnings_watchlist(
    earnings_watchlist: EarningsWatchlistModel,
) -> LocationChoices:
    """Return the market location for one earnings watchlist's equity index."""
    equity_index: EquityIndexChoices = EquityIndexChoices(
        value=earnings_watchlist.equity_index,
    )
    location: LocationChoices | None = LOCATION_BY_EQUITY_INDEX.get(equity_index)
    if location is None:
        raise ValueError(
            f"No location mapped for equity index {earnings_watchlist.equity_index!r}."
        )
    return location


class EarningsUpcomingInformation(TypedDict):
    """Stored upcoming schedule for one watchlist company on the GET API."""

    announcement_datetime: str | None
    reporting_period_end: str | None
    eps_expected: float | None
    revenue_expected: float | None


class EarningsReportedInformation(TypedDict):
    """Stored reported results for one watchlist company on the GET API."""

    reporting_period_end: str | None
    eps: float | None
    eps_expected: float | None
    revenue_expected: float | None
    revenue: float | None
    operating_income: float | None
    gross_profit: float | None
    ebitda: float | None


class EarningsWatchlistCompany(TypedDict):
    """One stored earnings watchlist company for GET / domain lookup."""

    company: str
    ticker: str
    equity_index: EquityIndexChoices
    weight_pct: float | None
    upcoming: EarningsUpcomingInformation
    current: EarningsReportedInformation
    previous: EarningsReportedInformation


_EARNINGS_WATCHLIST_COMPANIES_ADAPTER: TypeAdapter[list[EarningsWatchlistCompany]] = (
    TypeAdapter[list[EarningsWatchlistCompany]](type=list[EarningsWatchlistCompany])
)


def _get_upcoming_information_payload_from_earnings_watchlist(
    earnings_watchlist: EarningsWatchlistModel,
) -> EarningsUpcomingInformation:
    """Build JSON-ready upcoming fields from one stored earnings watchlist."""
    announcement_datetime: datetime | None = (
        earnings_watchlist.upcoming_announcement_datetime
    )
    reporting_period_end: date | None = earnings_watchlist.upcoming_reporting_period_end
    return EarningsUpcomingInformation(
        announcement_datetime=(
            announcement_datetime.isoformat() if announcement_datetime else None
        ),
        reporting_period_end=(
            reporting_period_end.isoformat() if reporting_period_end else None
        ),
        eps_expected=earnings_watchlist.upcoming_eps_expected,
        revenue_expected=earnings_watchlist.upcoming_revenue_expected,
    )


def _get_reported_information_payload_from_earnings_watchlist(
    earnings_watchlist: EarningsWatchlistModel,
    prefix: str,
) -> EarningsReportedInformation:
    """
    Build JSON-ready 'current_*' or 'previous_*' fields from one earnings
    watchlist.
    """
    reporting_period_end: date | None = getattr(
        earnings_watchlist, f"{prefix}reporting_period_end"
    )
    return EarningsReportedInformation(
        reporting_period_end=(
            reporting_period_end.isoformat() if reporting_period_end else None
        ),
        eps=getattr(earnings_watchlist, f"{prefix}eps"),
        eps_expected=getattr(earnings_watchlist, f"{prefix}eps_expected"),
        revenue_expected=getattr(earnings_watchlist, f"{prefix}revenue_expected"),
        revenue=getattr(earnings_watchlist, f"{prefix}revenue"),
        operating_income=getattr(earnings_watchlist, f"{prefix}operating_income"),
        gross_profit=getattr(earnings_watchlist, f"{prefix}gross_profit"),
        ebitda=getattr(earnings_watchlist, f"{prefix}ebitda"),
    )


def _get_company_from_earnings_watchlist(
    earnings_watchlist: EarningsWatchlistModel,
) -> EarningsWatchlistCompany:
    """Map one stored earnings watchlist to the GET company payload."""
    return EarningsWatchlistCompany(
        company=earnings_watchlist.company,
        ticker=earnings_watchlist.ticker,
        equity_index=EquityIndexChoices(value=earnings_watchlist.equity_index),
        weight_pct=earnings_watchlist.weight_pct,
        upcoming=_get_upcoming_information_payload_from_earnings_watchlist(
            earnings_watchlist=earnings_watchlist
        ),
        current=_get_reported_information_payload_from_earnings_watchlist(
            earnings_watchlist=earnings_watchlist, prefix="current_"
        ),
        previous=_get_reported_information_payload_from_earnings_watchlist(
            earnings_watchlist=earnings_watchlist, prefix="previous_"
        ),
    )


def list_earnings_watchlist_companies_for_location(
    location: LocationChoices,
) -> list[EarningsWatchlistCompany]:
    """Return stored watchlist companies for one region (GET / domain lookup).

    Results are Redis-cached; ingest and refresh bump the cache version on write.
    """
    cached: list[EarningsWatchlistCompany] | None = (
        get_cached_earnings_watchlist_companies(
            location=location,
            adapter=_EARNINGS_WATCHLIST_COMPANIES_ADAPTER,
        )
    )
    if cached is not None:
        return cached
    companies: list[EarningsWatchlistCompany] = [
        _get_company_from_earnings_watchlist(earnings_watchlist=earnings_watchlist)
        for earnings_watchlist in list_earnings_watchlist_models_for_location(
            location=location
        )
    ]
    set_cached_earnings_watchlist_companies(location=location, payload=companies)
    return companies
