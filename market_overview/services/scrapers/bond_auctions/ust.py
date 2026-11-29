"""Scrape US Treasury bill, note, and bond auction results."""

from __future__ import annotations

import logging
from datetime import date
from typing import NamedTuple

from market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from market_overview.models.common import LocationChoices
from market_overview.services.scrapers.bond_auctions.common import (
    INCLUDED_US_TREASURY_SECURITY_TYPES,
    get_us_bond_type,
    get_us_security_identifier,
    parse_optional_float,
    parse_required_us_auction_date,
)
from market_overview.services.scrapers.bond_auctions.downloads import (
    UsTreasuryAuctionRecord,
    list_us_treasury_auction_pages,
)
from market_overview.services.scrapers.bond_auctions.schedules import (
    list_us_treasury_direct_upcoming_auctions,
)
from market_overview.services.scrapers.common import (
    ScrapedBondAuction,
    get_bid_to_cover,
)

logger: logging.Logger = logging.getLogger(name=__name__)


def _should_skip_us_treasury_auction(record: UsTreasuryAuctionRecord) -> bool:
    """Return True for TIPS, FRNs, and non bill/note/bond security types."""
    security_type: str = (record.get("security_type") or "").strip()
    if security_type not in INCLUDED_US_TREASURY_SECURITY_TYPES:
        return True
    if (record.get("inflation_index_security") or "").strip().lower() == "yes":
        return True
    if (record.get("floating_rate") or "").strip().lower() == "yes":
        return True
    return False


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


class _UsAuctionAmounts(NamedTuple):
    """Offering, tendered, and accepted amounts for one US Treasury auction."""

    offering_amount: float | None
    amount_bid: float | None
    amount_allotted: float | None


class _UsAuctionDates(NamedTuple):
    """Auction and maturity dates for one US Treasury auction."""

    auction_date: date
    maturity_date: date


def _get_us_auction_rates(
    record: UsTreasuryAuctionRecord,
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
            stop_out_rate_pct=parse_optional_float(
                raw_value=record.get("high_discnt_rate")
            ),
            realized_rate_pct=parse_optional_float(
                raw_value=record.get("avg_med_discnt_rate")
            ),
            low_rate_pct=parse_optional_float(raw_value=record.get("low_discnt_rate")),
        )
    return _UsAuctionRates(
        stop_out_rate_pct=parse_optional_float(raw_value=record.get("high_yield")),
        realized_rate_pct=parse_optional_float(raw_value=record.get("avg_med_yield")),
        low_rate_pct=parse_optional_float(raw_value=record.get("low_yield")),
    )


def _get_us_auction_prices(
    record: UsTreasuryAuctionRecord,
) -> _UsAuctionPrices:
    """Pick high, average/median, and low clean prices from Fiscal Data."""
    return _UsAuctionPrices(
        stop_price=parse_optional_float(raw_value=record.get("high_price")),
        average_price=parse_optional_float(raw_value=record.get("avg_med_price")),
        low_price=parse_optional_float(raw_value=record.get("low_price")),
    )


def _get_us_auction_status(
    record: UsTreasuryAuctionRecord,
) -> BondAuctionStatusChoices:
    """Infer lifecycle status from whether Fiscal Data already published results."""
    amount_allotted: float | None = parse_optional_float(
        raw_value=record.get("total_accepted")
    )
    bid_to_cover: float | None = parse_optional_float(
        raw_value=record.get("bid_to_cover_ratio")
    )
    if amount_allotted is not None or bid_to_cover is not None:
        return BondAuctionStatusChoices(value="COMPLETED")
    announced_amount: float | None = parse_optional_float(
        raw_value=record.get("offering_amt")
    )
    if announced_amount is not None:
        return BondAuctionStatusChoices(value="ANNOUNCED")
    return BondAuctionStatusChoices(value="SCHEDULED")


def _get_us_auction_amounts(
    record: UsTreasuryAuctionRecord,
) -> _UsAuctionAmounts:
    """Read offering, tendered, and accepted amounts from one Fiscal Data row."""
    return _UsAuctionAmounts(
        offering_amount=parse_optional_float(raw_value=record.get("offering_amt")),
        amount_bid=parse_optional_float(raw_value=record.get("total_tendered")),
        amount_allotted=parse_optional_float(raw_value=record.get("total_accepted")),
    )


def _get_us_auction_dates(
    record: UsTreasuryAuctionRecord,
) -> _UsAuctionDates | None:
    """Parse auction and maturity dates, or None when either required date is bad."""
    try:
        return _UsAuctionDates(
            auction_date=parse_required_us_auction_date(
                raw_value=record.get("auction_date"), field_name="auction_date"
            ),
            maturity_date=parse_required_us_auction_date(
                raw_value=record.get("maturity_date"), field_name="maturity_date"
            ),
        )
    except ValueError as error:
        logger.warning("Skipping US Treasury auction with bad dates: %s", error)
        return None


def _map_us_treasury_auction_record(
    record: UsTreasuryAuctionRecord,
) -> ScrapedBondAuction | None:
    """Map one Fiscal Data row into a scraped bond auction, or skip it."""
    if _should_skip_us_treasury_auction(record=record):
        return None
    auction_dates: _UsAuctionDates | None = _get_us_auction_dates(record=record)
    if auction_dates is None:
        return None
    auction_date: date = auction_dates.auction_date
    maturity_date: date = auction_dates.maturity_date
    security_type: str = (record.get("security_type") or "").strip()
    bond_type: BondAuctionBondTypeChoices = get_us_bond_type(
        security_type=security_type
    )
    security_term: str | None = (record.get("security_term") or "").strip() or None
    amounts: _UsAuctionAmounts = _get_us_auction_amounts(record=record)
    rates: _UsAuctionRates = _get_us_auction_rates(record=record, bond_type=bond_type)
    prices: _UsAuctionPrices = _get_us_auction_prices(record=record)
    return ScrapedBondAuction(
        location=LocationChoices(value="US"),
        auction_date=auction_date,
        maturity_date=maturity_date,
        security_identifier=get_us_security_identifier(
            record=record,
            auction_date=auction_date,
            maturity_date=maturity_date,
            security_term=security_term,
        ),
        announced_tenor_label=security_term,
        bond_type=bond_type,
        status=_get_us_auction_status(record=record),
        announced_amount=amounts.offering_amount,
        amount_bid=amounts.amount_bid,
        amount_allotted=amounts.amount_allotted,
        stop_price=prices.stop_price,
        average_price=prices.average_price,
        low_price=prices.low_price,
        stop_out_rate_pct=rates.stop_out_rate_pct,
        realized_rate_pct=rates.realized_rate_pct,
        low_rate_pct=rates.low_rate_pct,
        bid_to_cover=get_bid_to_cover(
            published_bid_to_cover=parse_optional_float(
                raw_value=record.get("bid_to_cover_ratio")
            ),
            amount_bid=amounts.amount_bid,
            amount_allotted=amounts.amount_allotted,
        ),
        # US has no yield-tail series; the page charts bid width (high − low) instead.
        yield_tail_bps=None,
    )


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
    for record in list_us_treasury_auction_pages(
        start_date=start_date, end_date=end_date
    ):
        scraped_auction: ScrapedBondAuction | None = _map_us_treasury_auction_record(
            record=record
        )
        if scraped_auction is not None:
            scraped_by_identity[scraped_auction["security_identifier"]] = (
                scraped_auction
            )
    for scraped_auction in list_us_treasury_direct_upcoming_auctions(
        start_date=start_date, end_date=end_date
    ):
        # Fiscal Data results win when both sources know the same CUSIP.
        scraped_by_identity.setdefault(
            scraped_auction["security_identifier"],
            scraped_auction,
        )
    return list(scraped_by_identity.values())
