"""Ingest and list sovereign-debt holder amounts for the United States, France, and Japan."""

import logging
from datetime import date
from typing import NamedTuple, Protocol, Required, TypedDict

from django.db.models import QuerySet

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderModel,
    BondHolderUpdateLogModel,
)
from bond_market_overview.services.config import (
    BOND_HOLDER_HISTORY_START,
    BOND_HOLDER_LOCATIONS,
)
from bond_market_overview.services.scrapers.bond_holders.bdf import (
    list_bdf_det2_bond_holders,
)
from bond_market_overview.services.scrapers.bond_holders.boj import (
    list_boj_ff_bond_holders,
)
from bond_market_overview.services.scrapers.bond_holders.common import (
    ScrapedBondHolder,
    get_quarter_end_date,
)
from bond_market_overview.services.scrapers.bond_holders.fred import (
    list_fred_z1_bond_holders,
)
from core.services.cache import (
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME,
    VersionedRedisCacheName,
    bump_versioned_redis_cache,
)
from core.services.calendar import get_local_today
from core.services.locks import acquire_redis_lock
from core.services.orm import upsert_with_logs
from market_overview.models.common import LocationChoices

logger: logging.Logger = logging.getLogger(name=__name__)

_BOND_HOLDER_LOCK_KEY: str = "bond_holder_ingestion"


class _BondHolderScraper(Protocol):
    """Callable that scrapes holder amounts for one country in a date window."""

    def __call__(self, *, start_date: date, end_date: date) -> list[ScrapedBondHolder]:
        """Return scraped holder amounts whose quarter-end falls in the window."""
        ...


SOURCE_SCRAP_MAP: dict[LocationChoices, _BondHolderScraper] = {
    LocationChoices.US: list_fred_z1_bond_holders,
    LocationChoices.FR: list_bdf_det2_bond_holders,
    LocationChoices.JP: list_boj_ff_bond_holders,
}


class BondHolderIngestionResult(TypedDict):
    """Per-country tallies returned after a bond-holder ingest run."""

    location: str
    holders_upserted: int
    start_date: str
    end_date: str


class BondHolderIngestionRunResult(TypedDict):
    """Aggregate payload returned after ingesting one or more countries."""

    start_date: Required[str]
    end_date: Required[str]
    results: Required[list[BondHolderIngestionResult]]


class QuarterWindow(NamedTuple):
    """Inclusive start and quarter-end of one calendar quarter."""

    start_date: date
    end_date: date


def get_quarter_window_containing_date(*, day: date) -> QuarterWindow:
    """Return the calendar quarter that contains 'day', as start and quarter-end."""
    quarter_index: int = (day.month - 1) // 3
    start_month: int = quarter_index * 3 + 1
    quarter_start: date = date(year=day.year, month=start_month, day=1)
    quarter_end: date = get_quarter_end_date(period_date=quarter_start)
    return QuarterWindow(start_date=quarter_start, end_date=quarter_end)


class BondHolderRecord(TypedDict):
    """One stored sovereign-debt holder amount."""

    location: str
    reference_date: str
    holder_type: str
    instrument_type: str
    amount: str


def _get_bond_holder_record(*, bond_holder: BondHolderModel) -> BondHolderRecord:
    """Map one ORM holder amount into the domain JSON record."""
    return BondHolderRecord(
        location=bond_holder.location,
        reference_date=bond_holder.reference_date.isoformat(),
        holder_type=bond_holder.holder_type,
        instrument_type=bond_holder.instrument_type,
        amount=format(bond_holder.amount, "f"),
    )


def list_bond_holders(
    *,
    location: LocationChoices | None = None,
    instrument_type: BondHolderInstrumentTypeChoices | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[BondHolderRecord]:
    """List stored bond-holder amounts filtered by location, instrument, and date window."""
    queryset: QuerySet[BondHolderModel] = BondHolderModel.objects.all()
    if location is not None:
        queryset = queryset.filter(location=location)
    if instrument_type is not None:
        queryset = queryset.filter(instrument_type=instrument_type)
    if start_date is not None:
        queryset = queryset.filter(reference_date__gte=start_date)
    if end_date is not None:
        queryset = queryset.filter(reference_date__lte=end_date)
    return [
        _get_bond_holder_record(bond_holder=bond_holder)
        for bond_holder in queryset.order_by(
            "reference_date",
            "location",
            "instrument_type",
            "holder_type",
        )
    ]


def _list_scraped_bond_holders_for_location(
    *,
    location: LocationChoices,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondHolder]:
    """Scrape holder amounts for one country."""
    scrap_bond_holders: _BondHolderScraper | None = SOURCE_SCRAP_MAP.get(location)
    if scrap_bond_holders is None:
        raise ValueError(f"No bond holder scraper for location {location.value}.")
    return scrap_bond_holders(start_date=start_date, end_date=end_date)


def _ingest_bond_holders_for_location(
    *,
    location: LocationChoices,
    start_date: date,
    end_date: date,
) -> BondHolderIngestionResult:
    """Scrape and upsert holder amounts for one country."""
    scraped_bond_holders: list[ScrapedBondHolder] = (
        _list_scraped_bond_holders_for_location(
            location=location,
            start_date=start_date,
            end_date=end_date,
        )
    )
    scraped_bond_holder: ScrapedBondHolder
    for scraped_bond_holder in scraped_bond_holders:
        # Usage of dict: upsert_with_logs lookup/update field keys vary by model.
        upsert_with_logs(
            model=BondHolderModel,
            log_model=BondHolderUpdateLogModel,
            lookup_kwargs={
                "location": scraped_bond_holder["location"],
                "reference_date": scraped_bond_holder["reference_date"],
                "holder_type": scraped_bond_holder["holder_type"],
                "instrument_type": scraped_bond_holder["instrument_type"],
            },
            updates={
                "logs": "Automated bond holder update.",
                "amount": scraped_bond_holder["amount"],
            },
            logging_on_fields=["amount"],
            none_skip_fields=["amount"],
        )
    logger.info(
        "Upserted %s bond holder amounts for %s.",
        len(scraped_bond_holders),
        location.value,
    )
    return BondHolderIngestionResult(
        location=location.value,
        holders_upserted=len(scraped_bond_holders),
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
    )


def ingest_bond_holders(
    *,
    location: LocationChoices | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> BondHolderIngestionRunResult:
    """Scrape official holder stocks and upsert them. Revisions overwrite.

    Omit location to ingest the United States, France, and Japan. Omit the
    dates to cover history from 2000 through today. The Redis lock stops a
    second ingest from running at the same time.
    """
    window_start: date = start_date or BOND_HOLDER_HISTORY_START
    window_end: date = end_date or get_local_today()
    if window_end < window_start:
        raise ValueError("end_date is before start_date.")
    locations: list[LocationChoices] = (
        [location] if location is not None else list(BOND_HOLDER_LOCATIONS)
    )
    results: list[BondHolderIngestionResult] = []
    with acquire_redis_lock(
        key=_BOND_HOLDER_LOCK_KEY,
        locked_detail="Bond holder ingestion already in progress.",
    ):
        ingest_location: LocationChoices
        for ingest_location in locations:
            results.append(
                _ingest_bond_holders_for_location(
                    location=ingest_location,
                    start_date=window_start,
                    end_date=window_end,
                )
            )
    bump_versioned_redis_cache(
        namespace=VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.BOND_MARKET_PAGE
        ]
    )
    return BondHolderIngestionRunResult(
        start_date=window_start.isoformat(),
        end_date=window_end.isoformat(),
        results=results,
    )
