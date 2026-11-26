"""Scrape US Treasury bill, note, and bond auctions.

Fiscal Data 'auctions_query' covers historical and recently settled results.
TreasuryDirect 'upcoming' fills the announced forward book that Fiscal Data
often lags on (needed so Economic Events matches the TE bonds calendar).
"""

import logging
from datetime import date
from typing import NamedTuple, NotRequired, TypedDict

import requests
from cachetools.func import ttl_cache
from pydantic import TypeAdapter, ValidationError

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from market_overview.models.common import LocationChoices
from market_overview.services.config import (
    US_TREASURY_AUCTIONS_API_URL,
    US_TREASURY_DIRECT_UPCOMING_URL,
)
from market_overview.services.scrapers.common import (
    ScrapedBondAuction,
    get_bid_to_cover,
)

logger = logging.getLogger(__name__)

_US_AUCTION_PAGE_SIZE = 100
_INCLUDED_SECURITY_TYPES = frozenset({"Bill", "Note", "Bond"})

_US_AUCTION_FIELDS = (
    "cusip,security_type,security_term,auction_date,maturity_date,"
    "offering_amt,total_tendered,total_accepted,bid_to_cover_ratio,"
    "high_yield,avg_med_yield,low_yield,"
    "high_discnt_rate,avg_med_discnt_rate,low_discnt_rate,"
    "high_price,avg_med_price,low_price,"
    "inflation_index_security,floating_rate"
)


class _UsTreasuryAuctionRecord(TypedDict, total=False):
    """One Fiscal Data auctions_query row after JSON validation."""

    cusip: NotRequired[str | None]
    security_type: NotRequired[str | None]
    security_term: NotRequired[str | None]
    auction_date: NotRequired[str | None]
    maturity_date: NotRequired[str | None]
    offering_amt: NotRequired[str | None]
    total_tendered: NotRequired[str | None]
    total_accepted: NotRequired[str | None]
    bid_to_cover_ratio: NotRequired[str | None]
    high_yield: NotRequired[str | None]
    avg_med_yield: NotRequired[str | None]
    low_yield: NotRequired[str | None]
    high_discnt_rate: NotRequired[str | None]
    avg_med_discnt_rate: NotRequired[str | None]
    low_discnt_rate: NotRequired[str | None]
    high_price: NotRequired[str | None]
    avg_med_price: NotRequired[str | None]
    low_price: NotRequired[str | None]
    inflation_index_security: NotRequired[str | None]
    floating_rate: NotRequired[str | None]


class _UsTreasuryAuctionsPayload(TypedDict, total=False):
    """Fiscal Data auctions_query response envelope."""

    data: NotRequired[list[_UsTreasuryAuctionRecord]]


_US_TREASURY_AUCTIONS_ADAPTER = TypeAdapter(_UsTreasuryAuctionsPayload)


class _UsTreasuryDirectUpcomingRecord(TypedDict, total=False):
    """One TreasuryDirect upcoming-auction row after JSON validation."""

    cusip: NotRequired[str | None]
    type: NotRequired[str | None]
    securityType: NotRequired[str | None]
    securityTerm: NotRequired[str | None]
    competitiveAuctionCloseDate: NotRequired[str | None]
    maturityDate: NotRequired[str | None]
    offeringAmount: NotRequired[str | None]
    floatingRate: NotRequired[str | None]


_US_TREASURY_DIRECT_UPCOMING_ADAPTER = TypeAdapter(
    list[_UsTreasuryDirectUpcomingRecord]
)


def _parse_optional_float(raw_value: str | None) -> float | None:
    """Parse a Fiscal Data number string; treat null/blank as missing."""
    if raw_value is None:
        return None
    stripped = raw_value.strip()
    if stripped == "" or stripped.lower() == "null":
        return None
    try:
        return float(stripped)
    except ValueError:
        return None


def _parse_required_date(raw_value: str | None, field_name: str) -> date:
    """Parse a required YYYY-MM-DD (or ISO datetime) auction date string."""
    if raw_value is None or raw_value.strip() == "" or raw_value.lower() == "null":
        raise ValueError(f"US Treasury auction missing required {field_name}.")
    # TreasuryDirect uses 'YYYY-MM-DDT00:00:00'; Fiscal Data uses 'YYYY-MM-DD'.
    return date.fromisoformat(raw_value.strip()[:10])


def _should_skip_us_treasury_auction(record: _UsTreasuryAuctionRecord) -> bool:
    """Return True for TIPS, FRNs, and non bill/note/bond security types."""
    security_type = (record.get("security_type") or "").strip()
    if security_type not in _INCLUDED_SECURITY_TYPES:
        return True
    if (record.get("inflation_index_security") or "").strip().lower() == "yes":
        return True
    if (record.get("floating_rate") or "").strip().lower() == "yes":
        return True
    return False


def _get_us_bond_type(security_type: str) -> BondAuctionBondTypeChoices:
    """Map Fiscal Data security type to zero-coupon bill versus coupon bond."""
    if security_type == "Bill":
        return BondAuctionBondTypeChoices("ZERO_COUPON")
    return BondAuctionBondTypeChoices("BOND")


class _UsAuctionRates(NamedTuple):
    """Highest accepted, average/median accepted, and low rates for one US auction."""

    stop_out_rate_pct: float | None
    realized_rate_pct: float | None
    low_rate_pct: float | None


class _UsAuctionPrices(NamedTuple):
    """Highest, average/median, and low prices for one US Treasury auction."""

    stop_price: float | None
    average_price: float | None
    low_price: float | None


def _get_us_auction_rates(
    record: _UsTreasuryAuctionRecord,
    *,
    bond_type: BondAuctionBondTypeChoices,
) -> _UsAuctionRates:
    """Pick high, average/median, and low rates from yield or bill discount fields.

    Fiscal Data's 'high_*' fields are the highest accepted competitive rate
    (the single-price clearing level). 'avg_med_*' is the average or median
    accepted rate when Treasury publishes one.
    """
    if bond_type == BondAuctionBondTypeChoices.ZERO_COUPON:
        return _UsAuctionRates(
            stop_out_rate_pct=_parse_optional_float(record.get("high_discnt_rate")),
            realized_rate_pct=_parse_optional_float(record.get("avg_med_discnt_rate")),
            low_rate_pct=_parse_optional_float(record.get("low_discnt_rate")),
        )
    return _UsAuctionRates(
        stop_out_rate_pct=_parse_optional_float(record.get("high_yield")),
        realized_rate_pct=_parse_optional_float(record.get("avg_med_yield")),
        low_rate_pct=_parse_optional_float(record.get("low_yield")),
    )


def _get_us_auction_prices(
    record: _UsTreasuryAuctionRecord,
) -> _UsAuctionPrices:
    """Pick high, average/median, and low clean prices from Fiscal Data."""
    return _UsAuctionPrices(
        stop_price=_parse_optional_float(record.get("high_price")),
        average_price=_parse_optional_float(record.get("avg_med_price")),
        low_price=_parse_optional_float(record.get("low_price")),
    )


def _get_us_auction_status(
    record: _UsTreasuryAuctionRecord,
) -> BondAuctionStatusChoices:
    """Infer lifecycle status from whether Fiscal Data already published results."""
    amount_allotted = _parse_optional_float(record.get("total_accepted"))
    bid_to_cover = _parse_optional_float(record.get("bid_to_cover_ratio"))
    if amount_allotted is not None or bid_to_cover is not None:
        return BondAuctionStatusChoices("COMPLETED")
    announced_amount = _parse_optional_float(record.get("offering_amt"))
    if announced_amount is not None:
        return BondAuctionStatusChoices("ANNOUNCED")
    return BondAuctionStatusChoices("SCHEDULED")


def _get_us_security_identifier(
    record: _UsTreasuryAuctionRecord,
    *,
    auction_date: date,
    maturity_date: date,
    security_term: str | None,
) -> str:
    """Prefer CUSIP; otherwise build a deterministic fallback identity key."""
    cusip = (record.get("cusip") or "").strip()
    if cusip and cusip.lower() != "null":
        return cusip
    term_part = (security_term or "unknown").strip().replace(" ", "")
    return f"US-{auction_date.isoformat()}-{term_part}-{maturity_date.isoformat()}"


def _map_us_treasury_auction_record(
    record: _UsTreasuryAuctionRecord,
) -> ScrapedBondAuction | None:
    """Map one Fiscal Data row into a scraped bond auction, or skip it."""
    if _should_skip_us_treasury_auction(record):
        return None
    try:
        auction_date = _parse_required_date(record.get("auction_date"), "auction_date")
        maturity_date = _parse_required_date(
            record.get("maturity_date"), "maturity_date"
        )
    except ValueError as error:
        logger.warning("Skipping US Treasury auction with bad dates: %s", error)
        return None

    security_type = (record.get("security_type") or "").strip()
    bond_type = _get_us_bond_type(security_type)
    security_term = (record.get("security_term") or "").strip() or None
    amount_bid = _parse_optional_float(record.get("total_tendered"))
    amount_allotted = _parse_optional_float(record.get("total_accepted"))
    rates = _get_us_auction_rates(record, bond_type=bond_type)
    prices = _get_us_auction_prices(record)
    return ScrapedBondAuction(
        location=LocationChoices("US"),
        auction_date=auction_date,
        maturity_date=maturity_date,
        security_identifier=_get_us_security_identifier(
            record,
            auction_date=auction_date,
            maturity_date=maturity_date,
            security_term=security_term,
        ),
        announced_tenor_label=security_term,
        bond_type=bond_type,
        status=_get_us_auction_status(record),
        announced_amount=_parse_optional_float(record.get("offering_amt")),
        amount_bid=amount_bid,
        amount_allotted=amount_allotted,
        stop_price=prices.stop_price,
        average_price=prices.average_price,
        low_price=prices.low_price,
        stop_out_rate_pct=rates.stop_out_rate_pct,
        realized_rate_pct=rates.realized_rate_pct,
        low_rate_pct=rates.low_rate_pct,
        bid_to_cover=get_bid_to_cover(
            published_bid_to_cover=_parse_optional_float(
                record.get("bid_to_cover_ratio")
            ),
            amount_bid=amount_bid,
            amount_allotted=amount_allotted,
        ),
        # US has no yield-tail series; the page charts bid width (high − low) instead.
        yield_tail_bps=None,
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _list_us_treasury_auction_pages(
    start_date: date,
    end_date: date,
) -> list[_UsTreasuryAuctionRecord]:
    """Fetch every Fiscal Data auctions_query page in the date window."""
    records: list[_UsTreasuryAuctionRecord] = []
    page_number = 1
    while True:
        # Usage of dict: built for requests.get(params=...); keys are API query names.
        params: dict[str, str | int] = {
            "fields": _US_AUCTION_FIELDS,
            "filter": (
                f"auction_date:gte:{start_date.isoformat()},"
                f"auction_date:lte:{end_date.isoformat()}"
            ),
            "sort": "auction_date",
            "page[number]": page_number,
            "page[size]": _US_AUCTION_PAGE_SIZE,
        }
        response = requests.get(
            US_TREASURY_AUCTIONS_API_URL,
            params=params,
            timeout=60,
        )
        if response.status_code >= 400:
            raise ValueError(
                "US Treasury auctions API returned "
                f"{response.status_code}: {response.text[:300]}"
            )
        try:
            payload = _US_TREASURY_AUCTIONS_ADAPTER.validate_python(response.json())
        except ValidationError as error:
            raise ValueError(
                f"US Treasury auctions API returned an unexpected JSON shape: {error}"
            ) from error
        page_records = payload.get("data") or []
        records.extend(page_records)
        if len(page_records) < _US_AUCTION_PAGE_SIZE:
            break
        page_number += 1
    return records


def _should_skip_us_treasury_direct_upcoming(
    record: _UsTreasuryDirectUpcomingRecord,
) -> bool:
    """Return True for TIPS, FRNs, and non bill/note/bond TreasuryDirect rows."""
    security_type = (record.get("type") or record.get("securityType") or "").strip()
    if security_type not in _INCLUDED_SECURITY_TYPES:
        return True
    if (record.get("floatingRate") or "").strip().lower() == "yes":
        return True
    return False


def _map_us_treasury_direct_upcoming_record(
    record: _UsTreasuryDirectUpcomingRecord,
    *,
    start_date: date,
    end_date: date,
) -> ScrapedBondAuction | None:
    """Map one TreasuryDirect upcoming row into a scheduled/announced auction."""
    if _should_skip_us_treasury_direct_upcoming(record):
        return None
    try:
        auction_date = _parse_required_date(
            record.get("competitiveAuctionCloseDate"),
            "competitiveAuctionCloseDate",
        )
        maturity_date = _parse_required_date(
            record.get("maturityDate"),
            "maturityDate",
        )
    except ValueError as error:
        logger.warning("Skipping TreasuryDirect upcoming auction: %s", error)
        return None
    if auction_date < start_date or auction_date > end_date:
        return None
    security_type = (record.get("type") or record.get("securityType") or "").strip()
    security_term = (record.get("securityTerm") or "").strip() or None
    announced_amount = _parse_optional_float(record.get("offeringAmount"))
    return ScrapedBondAuction(
        location=LocationChoices("US"),
        auction_date=auction_date,
        maturity_date=maturity_date,
        security_identifier=_get_us_security_identifier(
            {"cusip": record.get("cusip")},
            auction_date=auction_date,
            maturity_date=maturity_date,
            security_term=security_term,
        ),
        announced_tenor_label=security_term,
        bond_type=_get_us_bond_type(security_type),
        status=(
            BondAuctionStatusChoices("ANNOUNCED")
            if announced_amount is not None
            else BondAuctionStatusChoices("SCHEDULED")
        ),
        announced_amount=announced_amount,
        amount_bid=None,
        amount_allotted=None,
        stop_price=None,
        average_price=None,
        low_price=None,
        stop_out_rate_pct=None,
        realized_rate_pct=None,
        low_rate_pct=None,
        bid_to_cover=None,
        yield_tail_bps=None,
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _list_us_treasury_direct_upcoming_auctions(
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Fetch announced, not-yet-held auctions from TreasuryDirect."""
    response = requests.get(
        US_TREASURY_DIRECT_UPCOMING_URL,
        params={"format": "json"},
        timeout=60,
        headers={"User-Agent": "market-watch/1.0"},
    )
    if response.status_code >= 400:
        raise ValueError(
            "TreasuryDirect upcoming auctions API returned "
            f"{response.status_code}: {response.text[:300]}"
        )
    try:
        records = _US_TREASURY_DIRECT_UPCOMING_ADAPTER.validate_python(response.json())
    except ValidationError as error:
        raise ValueError(
            "TreasuryDirect upcoming auctions API returned an unexpected "
            f"JSON shape: {error}"
        ) from error
    scraped_auctions: list[ScrapedBondAuction] = []
    for record in records:
        scraped_auction = _map_us_treasury_direct_upcoming_record(
            record,
            start_date=start_date,
            end_date=end_date,
        )
        if scraped_auction is not None:
            scraped_auctions.append(scraped_auction)
    return scraped_auctions


def list_us_treasury_bond_auctions(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """List US Treasury bill/note/bond auctions in the inclusive date window."""
    if end_date < start_date:
        raise ValueError(
            f"end_date {end_date.isoformat()} is before start_date "
            f"{start_date.isoformat()}."
        )
    # Usage of dict: keys are CUSIP / fallback security ids for merge.
    scraped_by_identity: dict[str, ScrapedBondAuction] = {}
    for record in _list_us_treasury_auction_pages(start_date, end_date):
        scraped_auction = _map_us_treasury_auction_record(record)
        if scraped_auction is not None:
            scraped_by_identity[scraped_auction["security_identifier"]] = (
                scraped_auction
            )
    for scraped_auction in _list_us_treasury_direct_upcoming_auctions(
        start_date, end_date
    ):
        # Fiscal Data results win when both sources know the same CUSIP.
        scraped_by_identity.setdefault(
            scraped_auction["security_identifier"],
            scraped_auction,
        )
    return list(scraped_by_identity.values())
