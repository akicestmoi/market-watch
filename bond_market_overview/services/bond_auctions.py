"""Ingest and query sovereign bond auctions for US, France, and Japan."""

from datetime import date, timedelta
from enum import StrEnum
from typing import NamedTuple, Protocol, Required, TypedDict

from django.db.models import QuerySet

from bond_market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionModel,
    BondAuctionStatusChoices,
    BondAuctionTenorBucketChoices,
)
from bond_market_overview.services.scrapers.bond_auctions.aft import (
    list_aft_bond_auctions,
)
from bond_market_overview.services.scrapers.bond_auctions.common import (
    ScrapedBondAuction,
)
from bond_market_overview.services.scrapers.bond_auctions.mof import (
    list_mof_bond_auctions,
)
from bond_market_overview.services.scrapers.bond_auctions.ust import (
    list_us_treasury_bond_auctions,
)
from core.models import LocationChoices
from core.services.cache import (
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME,
    VersionedRedisCacheName,
    bump_versioned_redis_cache,
)
from core.services.calendar import get_previous_business_day
from core.services.concurrency import map_concurrently

# MOF workbooks and Fiscal Data often lag auction day by weeks; keep a wide window.
_RESULTS_LOOKBACK_BUSINESS_DAYS: int = 45
_CALENDAR_FORWARD_DAYS: int = 90
_STATUSES_MISSING_RESULTS: frozenset[BondAuctionStatusChoices] = frozenset(
    {
        BondAuctionStatusChoices.SCHEDULED,
        BondAuctionStatusChoices.ANNOUNCED,
    }
)

# Day centers for nearest-maturity bucketing (365-day years).
_TENOR_DAY_ANCHORS: list[tuple[BondAuctionTenorBucketChoices, int]] = [
    (BondAuctionTenorBucketChoices.ONE_MONTH, 30),
    (BondAuctionTenorBucketChoices.THREE_MONTH, 91),
    (BondAuctionTenorBucketChoices.SIX_MONTH, 182),
    (BondAuctionTenorBucketChoices.TWELVE_MONTH, 365),
    (BondAuctionTenorBucketChoices.TWO_YEAR, 730),
    (BondAuctionTenorBucketChoices.THREE_YEAR, 1095),
    (BondAuctionTenorBucketChoices.FIVE_YEAR, 1825),
    (BondAuctionTenorBucketChoices.SEVEN_YEAR, 2555),
    (BondAuctionTenorBucketChoices.TEN_YEAR, 3650),
    (BondAuctionTenorBucketChoices.TWENTY_YEAR, 7300),
    # Representative center for the '>20Y' bucket (about 30 years).
    (BondAuctionTenorBucketChoices.OVER_TWENTY_YEAR, 10950),
]


def get_tenor_bucket_from_remaining_days(
    remaining_days: int,
) -> BondAuctionTenorBucketChoices:
    """Map remaining maturity in days to the nearest fixed tenor bucket."""
    if remaining_days <= 0:
        return BondAuctionTenorBucketChoices.ONE_MONTH

    # _TENOR_DAY_ANCHORS is a fixed non-empty table; index 0 seeds the nearest search.
    nearest_bucket: BondAuctionTenorBucketChoices = _TENOR_DAY_ANCHORS[0][0]
    nearest_distance: int = abs(remaining_days - _TENOR_DAY_ANCHORS[0][1])
    for bucket, anchor_days in _TENOR_DAY_ANCHORS[1:]:
        distance: float = abs(remaining_days - anchor_days)
        if distance < nearest_distance:
            nearest_bucket = bucket
            nearest_distance = distance
    return nearest_bucket


def get_tenor_bucket_for_auction(
    *,
    auction_date: date,
    maturity_date: date,
) -> BondAuctionTenorBucketChoices:
    """Bucket by nearest remaining maturity between auction and maturity dates."""
    remaining_days: int = (maturity_date - auction_date).days
    return get_tenor_bucket_from_remaining_days(remaining_days=remaining_days)


class _BondAuctionScraper(Protocol):
    """Callable that scrapes bond auctions for one location in a date window."""

    def __call__(self, *, start_date: date, end_date: date) -> list[ScrapedBondAuction]:
        """Return scraped auctions in the inclusive date window."""
        ...


SOURCE_SCRAP_MAP: dict[LocationChoices, _BondAuctionScraper] = {
    LocationChoices.US: list_us_treasury_bond_auctions,
    LocationChoices.FR: list_aft_bond_auctions,
    LocationChoices.JP: list_mof_bond_auctions,
}


class BondAuctionRecord(TypedDict):
    """Domain JSON shape for one stored bond auction."""

    location: str
    auction_date: str
    maturity_date: str
    security_identifier: str
    announced_tenor_label: str | None
    tenor_bucket: str
    bond_type: str
    status: str
    announced_amount: float | None
    amount_bid: float | None
    amount_allotted: float | None
    stop_price: float | None
    average_price: float | None
    low_price: float | None
    stop_out_rate_pct: float | None
    realized_rate_pct: float | None
    low_rate_pct: float | None
    bid_to_cover: float | None
    yield_tail_bps: float | None


class BondAuctionResult(TypedDict):
    """One completed-auction metric value for a tenor series chart."""

    auction_date: str
    security_identifier: str
    value: float


class BondAuctionIngestionResult(TypedDict):
    """Per-location tallies returned after a bond-auction ingest run."""

    location: str
    auctions_upserted: int
    start_date: str
    end_date: str
    missing_bond_labels: list[str]


class BondAuctionIngestionRunResult(TypedDict):
    """Aggregate payload returned after ingesting one or more locations."""

    start_date: Required[str]
    end_date: Required[str]
    results: Required[list[BondAuctionIngestionResult]]


class BondAuctionResultMetricChoices(StrEnum):
    """Metric keys accepted by the bond-auction results series helper."""

    BID_TO_COVER = "bid_to_cover"
    STOP_OUT_RATE_PCT = "stop_out_rate_pct"
    REALIZED_RATE_PCT = "realized_rate_pct"
    YIELD_TAIL_BPS = "yield_tail_bps"
    # US only: highest accepted rate minus lowest accepted rate, in basis points.
    BID_WIDTH_BPS = "bid_width_bps"


def get_lock_key_for_bond_auction_ingestion(
    location: LocationChoices | None = None,
) -> str:
    """Return the Redis lock key for full / manual bond-auction ingest."""
    if location is None:
        return "lock:bond_auction_ingestion"
    return f"lock:bond_auction_ingestion:{location.value}"


def get_lock_key_for_bond_auction_calendar_ingestion() -> str:
    """Return the Redis lock key for the morning calendar ingest task.

    Kept distinct from results and manual ingest so a long results scrape cannot
    skip the calendar refresh (and vice versa).
    """
    return "lock:bond_auction_calendar_ingestion"


def get_lock_key_for_bond_auction_results_ingestion(
    as_of: date | None = None,
) -> str:
    """Return the Redis lock key for the morning results lookback ingest task.

    When 'as_of' is set, the key is date-scoped so parallel runs for different
    as-of dates do not block each other.
    """
    if as_of is None:
        return "lock:bond_auction_results_ingestion"
    return f"lock:bond_auction_results_ingestion:{as_of.isoformat()}"


def get_lookback_start_for_bond_auction_results(as_of: date) -> date:
    """Return the start date for the short T+1 results lookback window."""
    lookback_start: date = as_of
    for _ in range(_RESULTS_LOOKBACK_BUSINESS_DAYS - 1):
        lookback_start = get_previous_business_day(as_of=lookback_start)
    return lookback_start


def get_window_end_for_bond_auction_calendar(as_of: date) -> date:
    """Return the forward end date used by the morning calendar ingest."""
    return as_of + timedelta(days=_CALENDAR_FORWARD_DAYS)


def _get_bond_auction_record(auction: BondAuctionModel) -> BondAuctionRecord:
    """Map one ORM auction into the domain JSON record."""
    return BondAuctionRecord(
        location=auction.location,
        auction_date=auction.auction_date.isoformat(),
        maturity_date=auction.maturity_date.isoformat(),
        security_identifier=auction.security_identifier,
        announced_tenor_label=auction.announced_tenor_label,
        tenor_bucket=auction.tenor_bucket,
        bond_type=auction.bond_type,
        status=auction.status,
        announced_amount=auction.announced_amount,
        amount_bid=auction.amount_bid,
        amount_allotted=auction.amount_allotted,
        stop_price=auction.stop_price,
        average_price=auction.average_price,
        low_price=auction.low_price,
        stop_out_rate_pct=auction.stop_out_rate_pct,
        realized_rate_pct=auction.realized_rate_pct,
        low_rate_pct=auction.low_rate_pct,
        bid_to_cover=auction.bid_to_cover,
        yield_tail_bps=auction.yield_tail_bps,
    )


class _BondAuctionLookupKwargs(TypedDict):
    """ORM lookup fields for one bond-auction upsert."""

    location: LocationChoices
    auction_date: date
    security_identifier: str


class _BondAuctionUpsertDefaults(TypedDict, total=False):
    """ORM 'defaults' fields for one bond-auction upsert."""

    maturity_date: date
    tenor_bucket: BondAuctionTenorBucketChoices
    bond_type: BondAuctionBondTypeChoices
    status: BondAuctionStatusChoices
    announced_tenor_label: str
    announced_amount: float
    amount_bid: float
    amount_allotted: float
    stop_price: float
    average_price: float
    low_price: float
    stop_out_rate_pct: float
    realized_rate_pct: float
    low_rate_pct: float
    bid_to_cover: float
    yield_tail_bps: float


def _get_upsert_defaults(
    scraped_auction: ScrapedBondAuction,
) -> _BondAuctionUpsertDefaults:
    """Build ORM defaults for one scraped auction, skipping null result overwrites."""
    tenor_bucket: BondAuctionTenorBucketChoices = get_tenor_bucket_for_auction(
        auction_date=scraped_auction["auction_date"],
        maturity_date=scraped_auction["maturity_date"],
    )
    defaults: _BondAuctionUpsertDefaults = _BondAuctionUpsertDefaults(
        maturity_date=scraped_auction["maturity_date"],
        tenor_bucket=tenor_bucket,
        bond_type=scraped_auction["bond_type"],
        status=scraped_auction["status"],
    )
    if scraped_auction["announced_tenor_label"] is not None:
        defaults["announced_tenor_label"] = scraped_auction["announced_tenor_label"]
    if scraped_auction["announced_amount"] is not None:
        defaults["announced_amount"] = scraped_auction["announced_amount"]
    if scraped_auction["amount_bid"] is not None:
        defaults["amount_bid"] = scraped_auction["amount_bid"]
    if scraped_auction["amount_allotted"] is not None:
        defaults["amount_allotted"] = scraped_auction["amount_allotted"]
    if scraped_auction["stop_price"] is not None:
        defaults["stop_price"] = scraped_auction["stop_price"]
    if scraped_auction["average_price"] is not None:
        defaults["average_price"] = scraped_auction["average_price"]
    if scraped_auction["low_price"] is not None:
        defaults["low_price"] = scraped_auction["low_price"]
    if scraped_auction["stop_out_rate_pct"] is not None:
        defaults["stop_out_rate_pct"] = scraped_auction["stop_out_rate_pct"]
    if scraped_auction["realized_rate_pct"] is not None:
        defaults["realized_rate_pct"] = scraped_auction["realized_rate_pct"]
    if scraped_auction["low_rate_pct"] is not None:
        defaults["low_rate_pct"] = scraped_auction["low_rate_pct"]
    if scraped_auction["bid_to_cover"] is not None:
        defaults["bid_to_cover"] = scraped_auction["bid_to_cover"]
    if scraped_auction["yield_tail_bps"] is not None:
        defaults["yield_tail_bps"] = scraped_auction["yield_tail_bps"]
    return defaults


def _get_japan_auction_issue_number(security_identifier: str) -> str | None:
    """Return the MOF issue number when the id is an issued JGB or T-bill."""
    suffix: str
    if security_identifier.startswith("TBILL-"):
        suffix = security_identifier.removeprefix("TBILL-")
    elif security_identifier.startswith("JGB-"):
        suffix = security_identifier.rsplit(sep="-", maxsplit=1)[-1]
    else:
        return None
    if suffix.isdigit():
        return suffix
    return None


def _list_same_tenor_bond_auctions(
    scraped_auction: ScrapedBondAuction,
) -> list[BondAuctionModel]:
    """Return stored auctions on the same day with the same announced tenor."""
    announced_tenor_label: str | None = scraped_auction["announced_tenor_label"]
    if announced_tenor_label is None:
        return []
    return list(
        BondAuctionModel.objects.filter(
            location=scraped_auction["location"],
            auction_date=scraped_auction["auction_date"],
            announced_tenor_label=announced_tenor_label,
        )
    )


def _collapse_japan_placeholder_bond_auction(
    scraped_auction: ScrapedBondAuction,
) -> bool:
    """Fold a tenor-only Japan id into the issued auction.

    Returns False when this scrape is the tenor-only copy and the issued
    auction is already stored, so the caller should not insert it again.
    """
    siblings: list[BondAuctionModel] = _list_same_tenor_bond_auctions(
        scraped_auction=scraped_auction
    )
    issue_number: str | None = _get_japan_auction_issue_number(
        security_identifier=scraped_auction["security_identifier"]
    )
    if issue_number is None:
        return not any(
            _get_japan_auction_issue_number(
                security_identifier=sibling.security_identifier
            )
            is not None
            for sibling in siblings
        )
    placeholder: BondAuctionModel | None = next(
        (
            sibling
            for sibling in siblings
            if sibling.security_identifier != scraped_auction["security_identifier"]
            and _get_japan_auction_issue_number(
                security_identifier=sibling.security_identifier
            )
            is None
        ),
        None,
    )
    if placeholder is None:
        return True
    issued_exists: bool = any(
        sibling.security_identifier == scraped_auction["security_identifier"]
        for sibling in siblings
    )
    if issued_exists:
        placeholder.delete()
        return True
    placeholder.security_identifier = scraped_auction["security_identifier"]
    placeholder.save(update_fields=["security_identifier", "last_modified"])
    return True


def _drop_placeholder_bond_auctions_with_issued_sibling() -> None:
    """Delete tenor-only Japan auctions that already have an issued sibling."""
    japan_auctions: list[BondAuctionModel] = list(
        BondAuctionModel.objects.filter(location=LocationChoices.JP)
    )
    for auction in japan_auctions:
        if (
            _get_japan_auction_issue_number(
                security_identifier=auction.security_identifier
            )
            is not None
            or auction.announced_tenor_label is None
        ):
            continue
        issued_sibling_exists: bool = any(
            _get_japan_auction_issue_number(
                security_identifier=sibling.security_identifier
            )
            is not None
            for sibling in japan_auctions
            if sibling.pk != auction.pk
            and sibling.auction_date == auction.auction_date
            and sibling.announced_tenor_label == auction.announced_tenor_label
        )
        if issued_sibling_exists:
            auction.delete()


def _upsert_scraped_bond_auction(scraped_auction: ScrapedBondAuction) -> None:
    """Insert or advance one auction on its natural identity key.

    A later calendar-only scrape must not downgrade an existing completed
    result back to scheduled / announced. A Japan tenor-only id (for example
    'TBILL-3-month') is the same auction as the later issued id ('TBILL-1425').
    """
    if not _collapse_japan_placeholder_bond_auction(scraped_auction=scraped_auction):
        return
    lookup_kwargs: _BondAuctionLookupKwargs = _BondAuctionLookupKwargs(
        location=scraped_auction["location"],
        auction_date=scraped_auction["auction_date"],
        security_identifier=scraped_auction["security_identifier"],
    )
    defaults: _BondAuctionUpsertDefaults = _get_upsert_defaults(
        scraped_auction=scraped_auction
    )
    existing_auction: BondAuctionModel | None = BondAuctionModel.objects.filter(
        **lookup_kwargs
    ).first()
    if (
        existing_auction is not None
        and existing_auction.status == BondAuctionStatusChoices.COMPLETED.value
        and scraped_auction["status"]
        in {
            BondAuctionStatusChoices.SCHEDULED,
            BondAuctionStatusChoices.ANNOUNCED,
        }
    ):
        defaults.pop("status", None)
    BondAuctionModel.objects.update_or_create(
        defaults=defaults,
        location=scraped_auction["location"],
        auction_date=scraped_auction["auction_date"],
        security_identifier=scraped_auction["security_identifier"],
    )


class _LocationScrapedBondAuctions(NamedTuple):
    """One location's scraped bond auctions from a concurrent ingest scrape."""

    location: LocationChoices
    auctions: list[ScrapedBondAuction]


def _format_scraped_bond_auction_missing_results_label(
    *,
    scraped_auction: ScrapedBondAuction,
) -> str:
    """Return a short label for one scraped auction that still lacks results."""
    return (
        f"{scraped_auction['location'].value} "
        f"{scraped_auction['auction_date'].isoformat()} "
        f"{scraped_auction['security_identifier']}"
    )


def _upsert_scraped_bond_auctions_for_location(
    *,
    auction_location: LocationChoices,
    scraped_auctions: list[ScrapedBondAuction],
    start_date: date,
    end_date: date,
) -> BondAuctionIngestionResult:
    """Upsert one location's scrapes and list those still scheduled or announced."""
    missing_bond_labels: list[str] = []
    for scraped_auction in scraped_auctions:
        _upsert_scraped_bond_auction(scraped_auction=scraped_auction)
        if scraped_auction["status"] in _STATUSES_MISSING_RESULTS:
            missing_bond_labels.append(
                _format_scraped_bond_auction_missing_results_label(
                    scraped_auction=scraped_auction
                )
            )
    _drop_placeholder_bond_auctions_with_issued_sibling()
    return BondAuctionIngestionResult(
        location=auction_location.value,
        auctions_upserted=len(scraped_auctions),
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
        missing_bond_labels=missing_bond_labels,
    )


def ingest_bond_auctions(
    *,
    location: LocationChoices | None = None,
    start_date: date,
    end_date: date,
) -> BondAuctionIngestionRunResult:
    """Scrape and upsert bond auctions for one location or every supported location."""
    if end_date < start_date:
        raise ValueError(
            f"end_date {end_date.isoformat()} is before start_date "
            f"{start_date.isoformat()}."
        )
    locations: list[LocationChoices] = (
        [location] if location is not None else LocationChoices.main_coverage()
    )

    def _scrape_location(
        auction_location: LocationChoices,
    ) -> _LocationScrapedBondAuctions:
        scrap_auctions: _BondAuctionScraper = SOURCE_SCRAP_MAP[auction_location]
        return _LocationScrapedBondAuctions(
            location=auction_location,
            auctions=scrap_auctions(start_date=start_date, end_date=end_date),
        )

    scraped_by_location: list[_LocationScrapedBondAuctions] = map_concurrently(
        function=_scrape_location, items=locations
    )
    results: list[BondAuctionIngestionResult] = [
        _upsert_scraped_bond_auctions_for_location(
            auction_location=location_scraped.location,
            scraped_auctions=location_scraped.auctions,
            start_date=start_date,
            end_date=end_date,
        )
        for location_scraped in scraped_by_location
    ]
    bump_versioned_redis_cache(
        namespace=VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
            VersionedRedisCacheName.BOND_MARKET_PAGE
        ]
    )
    return BondAuctionIngestionRunResult(
        start_date=start_date.isoformat(),
        end_date=end_date.isoformat(),
        results=results,
    )


def list_bond_auctions(
    *,
    location: LocationChoices | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    status: BondAuctionStatusChoices | None = None,
) -> list[BondAuctionRecord]:
    """List stored bond auctions filtered by location, date window, and status."""
    queryset: QuerySet[BondAuctionModel] = BondAuctionModel.objects.all()
    if location is not None:
        queryset = queryset.filter(location=location)
    if start_date is not None:
        queryset = queryset.filter(auction_date__gte=start_date)
    if end_date is not None:
        queryset = queryset.filter(auction_date__lte=end_date)
    if status is not None:
        queryset = queryset.filter(status=status)
    return [
        _get_bond_auction_record(auction=auction)
        for auction in queryset.order_by("auction_date", "security_identifier")
    ]


def list_bond_auctions_on_date(
    location: LocationChoices,
    auction_date: date,
) -> list[BondAuctionRecord]:
    """List stored auctions for one location on one auction day."""
    return list_bond_auctions(
        location=location, start_date=auction_date, end_date=auction_date
    )


def list_bond_auction_models_for_date_window(
    start_date: date,
    end_date: date,
) -> list[BondAuctionModel]:
    """Return ORM auctions whose auction day falls in the inclusive window."""
    return list(
        BondAuctionModel.objects.filter(
            auction_date__gte=start_date,
            auction_date__lte=end_date,
            location__in=LocationChoices.get_main_coverage_values(),
            status__in=[
                BondAuctionStatusChoices.SCHEDULED,
                BondAuctionStatusChoices.ANNOUNCED,
                BondAuctionStatusChoices.COMPLETED,
            ],
        ).order_by("auction_date", "location", "security_identifier")
    )


def _get_bond_auction_result_metric_value(
    auction: BondAuctionModel,
    metric: str,
) -> float | None:
    """Return one chart metric for a completed auction, or None when missing."""
    # Usage of dict: stored metrics → ORM field names.
    metric_field_by_name: dict[str, str] = {
        BondAuctionResultMetricChoices.BID_TO_COVER.value: "bid_to_cover",
        BondAuctionResultMetricChoices.STOP_OUT_RATE_PCT.value: "stop_out_rate_pct",
        BondAuctionResultMetricChoices.REALIZED_RATE_PCT.value: "realized_rate_pct",
        BondAuctionResultMetricChoices.YIELD_TAIL_BPS.value: "yield_tail_bps",
    }
    if metric == BondAuctionResultMetricChoices.BID_WIDTH_BPS.value:
        if auction.stop_out_rate_pct is None or auction.low_rate_pct is None:
            return None
        return (auction.stop_out_rate_pct - auction.low_rate_pct) * 100.0
    metric_field: str | None = metric_field_by_name.get(metric)
    if metric_field is None:
        raise ValueError(
            f"Unsupported bond auction result metric {metric!r}. "
            "Use bid_to_cover, stop_out_rate_pct, realized_rate_pct, "
            "yield_tail_bps, or bid_width_bps."
        )
    value: float | None = getattr(auction, metric_field)
    if value is None:
        return None
    return float(value)


def list_bond_auction_results(
    *,
    location: LocationChoices,
    tenor_bucket: BondAuctionTenorBucketChoices,
    metric: str,
    start_date: date,
    end_date: date,
) -> list[BondAuctionResult]:
    """List completed-auction metric values for one tenor series."""
    results: list[BondAuctionResult] = []
    metric_value: float | None
    for auction in BondAuctionModel.objects.filter(
        location=location,
        tenor_bucket=tenor_bucket,
        auction_date__gte=start_date,
        auction_date__lte=end_date,
        status=BondAuctionStatusChoices.COMPLETED,
    ).order_by("auction_date", "security_identifier"):
        metric_value = _get_bond_auction_result_metric_value(
            auction=auction, metric=metric
        )
        if metric_value is None:
            continue
        results.append(
            BondAuctionResult(
                auction_date=auction.auction_date.isoformat(),
                security_identifier=auction.security_identifier,
                value=metric_value,
            )
        )
    return results


def get_latest_bond_auction_date(
    location: LocationChoices,
) -> date | None:
    """Return the newest stored auction date for one location, if any."""
    latest_auction: BondAuctionModel | None = (
        BondAuctionModel.objects.filter(location=location)
        .order_by("-auction_date")
        .first()
    )
    if latest_auction is None:
        return None
    return latest_auction.auction_date


def get_previous_completed_bond_auction_for_tenor(
    *,
    location: LocationChoices,
    tenor_bucket: BondAuctionTenorBucketChoices | str,
    before: date,
) -> BondAuctionRecord | None:
    """Return the newest completed auction for one tenor strictly before 'before'."""
    previous_auction: BondAuctionModel | None = (
        BondAuctionModel.objects.filter(
            location=location,
            tenor_bucket=tenor_bucket,
            status=BondAuctionStatusChoices.COMPLETED,
            auction_date__lt=before,
        )
        .order_by("-auction_date", "security_identifier")
        .first()
    )
    if previous_auction is None:
        return None
    return _get_bond_auction_record(auction=previous_auction)


def list_latest_completed_bond_auctions_by_tenor(
    location: LocationChoices,
    as_of: date,
) -> list[BondAuctionRecord]:
    """
    Return the newest completed auction on or before 'as_of' for each tenor
    bucket.
    """
    # Usage of dict: keys are bond tenor labels; values are latest BondAuctionModel rows.
    latest_by_tenor: dict[str, BondAuctionModel] = {}
    for auction in BondAuctionModel.objects.filter(
        location=location,
        status=BondAuctionStatusChoices.COMPLETED,
        auction_date__lte=as_of,
    ).order_by("-auction_date", "security_identifier"):
        if auction.tenor_bucket not in latest_by_tenor:
            latest_by_tenor[auction.tenor_bucket] = auction
    return [
        _get_bond_auction_record(auction=latest_by_tenor[tenor_bucket])
        for tenor_bucket, _label in BondAuctionTenorBucketChoices.choices
        if tenor_bucket in latest_by_tenor
    ]
