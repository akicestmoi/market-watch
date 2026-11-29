"""Shared AFT / US Treasury parse helpers used by results and schedule scrapers."""

from __future__ import annotations

import re
from datetime import date

from market_overview.models.bond_auctions import BondAuctionBondTypeChoices
from market_overview.services.scrapers.bond_auctions.downloads import (
    UsTreasuryAuctionRecord,
)
from market_overview.services.scrapers.common import (
    estimate_maturity_date_from_announced_tenor_label,
)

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
