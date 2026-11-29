"""Shared result types and helpers for market price and bond-auction scrapers."""

import re
from datetime import date
from typing import NotRequired, TypedDict

from dateutil.relativedelta import relativedelta

from market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from market_overview.models.common import LocationChoices
from market_overview.services.config import (
    BOND_AUCTION_ANNOUNCED_TENOR_PATTERN,
    BOND_AUCTION_DEFAULT_MATURITY_DELTA,
    BOND_AUCTION_MATURITY_DELTA_BY_ANNOUNCED_UNIT,
)


class ScrapingResult(TypedDict):
    """Scraped market price or miss comment from one price source."""

    price: float | None
    comment: str | None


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


class YieldTermRate(TypedDict):
    """One term on a scraped yield curve."""

    term: str
    rate: float


class YieldCurveScrapResult(TypedDict):
    """Scraped yield curve or an error message."""

    rates: list[YieldTermRate]
    error: str | None


def _get_yield_curve_rate(curve: YieldCurveScrapResult, term: str) -> float | None:
    """Return the rate for 'term' on 'curve', or None if missing."""
    for point in curve["rates"]:
        if point["term"] == term:
            return point["rate"]
    return None


def get_yield_from_curve_by_ticker(
    ticker: str,
    # Usage of dict: keys are futures ticker symbols; values are contract term labels.
    ticker_to_term: dict[str, str],
    curve: YieldCurveScrapResult,
) -> ScrapingResult:
    """Map 'ticker' through 'ticker_to_term' onto a scraped yield curve."""
    # Usage of dict: keys are source ticker codes; values are curve term labels.
    term: str | None = ticker_to_term.get(ticker)
    if term is None:
        return ScrapingResult(price=None, comment="Ticker not found in mapping.")
    if curve["error"]:
        return ScrapingResult(price=None, comment=curve["error"])
    if not curve["rates"]:
        return ScrapingResult(price=None, comment="Yield curve not found.")
    return ScrapingResult(
        price=_get_yield_curve_rate(curve=curve, term=term), comment=""
    )
