"""Shared types and helpers for US, French, and Japanese auction scrapers."""

from __future__ import annotations

import re
from datetime import date
from typing import NotRequired, TypedDict

from dateutil.relativedelta import relativedelta

from bond_market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from bond_market_overview.services.config import (
    BOND_AUCTION_ANNOUNCED_TENOR_PATTERN,
    BOND_AUCTION_DEFAULT_MATURITY_DELTA,
    BOND_AUCTION_MATURITY_DELTA_BY_ANNOUNCED_UNIT,
)
from market_overview.models.common import LocationChoices

_AFT_DATE_PATTERN: re.Pattern[str] = re.compile(pattern=r"(\d{2})/(\d{2})/(\d{4})")
_AFT_INFLATION_LABEL_FRAGMENTS: tuple[str, ...] = (
    "oati",
    "oat€i",
    "oat€ i",
    "inflation",
)

INCLUDED_US_TREASURY_SECURITY_TYPES: frozenset[str] = frozenset(
    {"Bill", "Note", "Bond"}
)


class ScrapedBondAuction(TypedDict):
    """One auction scraped from an official US, French, or Japanese source."""

    location: LocationChoices
    auction_date: date
    maturity_date: date
    security_identifier: str
    announced_tenor_label: str | None
    bond_type: BondAuctionBondTypeChoices
    status: BondAuctionStatusChoices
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
    # Optional scrape-only notes unused by upsert today.
    source_note: NotRequired[str]


class UsTreasuryAuctionRecord(TypedDict, total=False):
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


def _normalize_announced_tenor_unit(unit: str) -> str:
    """Map a free-form tenor unit word to week / month / year."""
    normalized: str = unit.lower()
    if normalized in {"week", "weeks", "wk", "w"}:
        return "W"
    if normalized in {"month", "months", "mo", "m"}:
        return "M"
    return "Y"


def estimate_maturity_date_from_announced_tenor_label(
    auction_date: date,
    announced_tenor_label: str,
) -> date:
    """Add the announced tenor to the auction day; default to 10 years when unknown."""
    match: re.Match[str] | None = BOND_AUCTION_ANNOUNCED_TENOR_PATTERN.search(
        string=announced_tenor_label.strip(),
    )
    if match is None:
        return auction_date + BOND_AUCTION_DEFAULT_MATURITY_DELTA
    count: int = int(match.group("count"))
    unit: str = _normalize_announced_tenor_unit(unit=match.group("unit"))
    delta: relativedelta = BOND_AUCTION_MATURITY_DELTA_BY_ANNOUNCED_UNIT.get(
        (unit, count),
        BOND_AUCTION_DEFAULT_MATURITY_DELTA,
    )
    return auction_date + delta


def get_bid_to_cover(
    *,
    published_bid_to_cover: float | None,
    amount_bid: float | None,
    amount_allotted: float | None,
) -> float | None:
    """Prefer the published ratio; otherwise bid face value over allotted face value."""
    if published_bid_to_cover is not None:
        return published_bid_to_cover
    if amount_bid is None or amount_allotted is None or amount_allotted == 0:
        return None
    return amount_bid / amount_allotted


def get_yield_tail_bps(
    *,
    stop_out_rate_pct: float | None,
    realized_rate_pct: float | None,
) -> float | None:
    """Return stop-out minus realized rate in basis points when both rates exist."""
    if stop_out_rate_pct is None or realized_rate_pct is None:
        return None
    return (stop_out_rate_pct - realized_rate_pct) * 100.0


def parse_aft_date(raw_text: str) -> date | None:
    """Parse an AFT day/month/year cell such as '05/11/2026'."""
    match: re.Match[str] | None = _AFT_DATE_PATTERN.search(string=raw_text)
    if match is None:
        return None
    day: str
    month: str
    year: str
    day, month, year = match.groups()
    return date(year=int(year), month=int(month), day=int(day))


def is_inflation_linked_aft_header(header: str) -> bool:
    """Return True for OATi / OAT€i inflation-linked auction columns."""
    normalized: str = header.lower().replace(" ", "")
    return any(
        fragment.replace(" ", "") in normalized
        for fragment in _AFT_INFLATION_LABEL_FRAGMENTS
    )


def estimate_maturity_from_oat_header(header: str, auction_date: date) -> date | None:
    """Read an OAT maturity embedded in headers like 'OAT 25/11/2036 3.70%'."""
    maturity: date | None = parse_aft_date(raw_text=header)
    if maturity is not None:
        return maturity
    return estimate_maturity_date_from_announced_tenor_label(
        auction_date=auction_date, announced_tenor_label=header
    )


def get_aft_bond_type(
    header: str, issue_text: str | None
) -> BondAuctionBondTypeChoices:
    """Classify AFT columns as zero-coupon BTF bills versus coupon OATs."""
    haystack: str = f"{header} {issue_text or ''}".lower()
    if "btf" in haystack or "week" in haystack:
        return BondAuctionBondTypeChoices(value="ZERO_COUPON")
    return BondAuctionBondTypeChoices(value="BOND")


def parse_optional_float(raw_value: str | None) -> float | None:
    """Parse a Fiscal Data number string; treat null/blank as missing."""
    if raw_value is None:
        return None
    stripped: str = raw_value.strip()
    if stripped == "" or stripped.lower() == "null":
        return None
    try:
        return float(stripped)
    except ValueError:
        return None


def parse_required_us_auction_date(raw_value: str | None, field_name: str) -> date:
    """Parse a required YYYY-MM-DD (or ISO datetime) auction date string."""
    if raw_value is None or raw_value.strip() == "" or raw_value.lower() == "null":
        raise ValueError(f"US Treasury auction missing required {field_name}.")
    # TreasuryDirect uses 'YYYY-MM-DDT00:00:00'; Fiscal Data uses 'YYYY-MM-DD'.
    return date.fromisoformat(raw_value.strip()[:10])


def get_us_bond_type(security_type: str) -> BondAuctionBondTypeChoices:
    """Map Fiscal Data security type to zero-coupon bill versus coupon bond."""
    if security_type == "Bill":
        return BondAuctionBondTypeChoices(value="ZERO_COUPON")
    return BondAuctionBondTypeChoices(value="BOND")


def get_us_security_identifier(
    record: UsTreasuryAuctionRecord,
    *,
    auction_date: date,
    maturity_date: date,
    security_term: str | None,
) -> str:
    """Prefer CUSIP; otherwise build a deterministic fallback identity key."""
    cusip: str = (record.get("cusip") or "").strip()
    if cusip and cusip.lower() != "null":
        return cusip
    term_part: str = (security_term or "unknown").strip().replace(" ", "")
    return f"US-{auction_date.isoformat()}-{term_part}-{maturity_date.isoformat()}"
