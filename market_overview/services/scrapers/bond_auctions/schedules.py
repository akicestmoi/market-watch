"""Scheduled / announced bond-auction calendars (AFT, MOF, US TreasuryDirect)."""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import NamedTuple

from bs4 import BeautifulSoup, Tag

from market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionStatusChoices,
)
from market_overview.models.common import LocationChoices
from market_overview.services.config import AFT_AUCTION_CALENDAR_URL
from market_overview.services.scrapers.bond_auctions.common import (
    INCLUDED_US_TREASURY_SECURITY_TYPES,
    estimate_maturity_from_oat_header,
    get_aft_bond_type,
    get_us_bond_type,
    get_us_security_identifier,
    is_inflation_linked_aft_header,
    parse_aft_date,
    parse_optional_float,
    parse_required_us_auction_date,
)
from market_overview.services.scrapers.bond_auctions.downloads import (
    UsTreasuryDirectUpcomingRecord,
    fetch_aft_page_html,
    fetch_mof_calendar_page_html,
    list_mof_calendar_month_urls,
    list_us_treasury_direct_upcoming_records,
)
from market_overview.services.scrapers.common import (
    ScrapedBondAuction,
    estimate_maturity_date_from_announced_tenor_label,
)

logger: logging.Logger = logging.getLogger(name=__name__)

_CALENDAR_DATE_PATTERN: re.Pattern[str] = re.compile(
    pattern=r"(?P<month>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.?\s+"
    r"(?P<day>\d{1,2}),\s*(?P<year>\d{4})",
    flags=re.IGNORECASE,
)
# Issue number is optional: late-month rows often stay as bare "2-year" until
# MOF publishes the series number closer to the auction.
_CALENDAR_ISSUE_PATTERN: re.Pattern[str] = re.compile(
    pattern=r"(?P<label>.+?)(?:\s*\((?P<issue>\d+)\))?\s*$",
    flags=re.IGNORECASE,
)
_SKIP_CALENDAR_LABEL_FRAGMENTS: tuple[str, ...] = (
    "liquidity enhancement",
    "inflation",
    "floating",
    "price-competitive",
)


def _list_aft_calendar_auctions_from_html(
    html: str,
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse AFT indicative calendar HTML for scheduled OAT/BTF auction days."""
    soup: BeautifulSoup = BeautifulSoup(markup=html, features="html.parser")
    scraped_auctions: list[ScrapedBondAuction] = []
    for row in soup.find_all(name="tr"):
        if not isinstance(row, Tag):
            continue
        cells: list[str] = [
            cell.get_text(separator=" ", strip=True)
            for cell in row.find_all(name=["td", "th"])
        ]
        if len(cells) < 2:
            continue
        # The first cell is the auction calendar date for the row.
        auction_date: date | None = parse_aft_date(raw_text=cells[0])
        if auction_date is None:
            continue
        if auction_date < start_date or auction_date > end_date:
            continue
        # The second cell is the OAT/BTF label used as tenor and identity text.
        label: str = cells[1].strip()
        if label == "" or is_inflation_linked_aft_header(header=label):
            continue
        maturity_date: date | None = estimate_maturity_from_oat_header(
            header=label, auction_date=auction_date
        )
        if maturity_date is None:
            continue
        scraped_auctions.append(
            ScrapedBondAuction(
                location=LocationChoices(value="FR"),
                auction_date=auction_date,
                maturity_date=maturity_date,
                security_identifier=(
                    f"FR-{auction_date.isoformat()}-"
                    f"{label.replace(' ', '_')}-"
                    f"{maturity_date.isoformat()}"
                ),
                announced_tenor_label=label,
                bond_type=get_aft_bond_type(header=label, issue_text=None),
                status=BondAuctionStatusChoices(value="SCHEDULED"),
                announced_amount=None,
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
        )
    return scraped_auctions


def list_aft_scheduled_auctions(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """List scheduled AFT auctions from the indicative calendar page."""
    calendar_html: str | None = fetch_aft_page_html(url=AFT_AUCTION_CALENDAR_URL)
    if calendar_html is None:
        return []
    return _list_aft_calendar_auctions_from_html(
        html=calendar_html,
        start_date=start_date,
        end_date=end_date,
    )


def _parse_mof_calendar_date(raw_text: str) -> date | None:
    """Parse MOF calendar cells like 'Apr. 2, 2026'."""
    match: re.Match[str] | None = _CALENDAR_DATE_PATTERN.search(string=raw_text)
    if match is None:
        return None
    return datetime.strptime(
        f"{match.group('month')} {match.group('day')} {match.group('year')}",
        "%b %d %Y",
    ).date()


def _should_skip_mof_calendar_label(label: str) -> bool:
    """Skip liquidity-enhancement, inflation-linked, and floating calendar lines."""
    normalized: str = label.lower()
    return any(fragment in normalized for fragment in _SKIP_CALENDAR_LABEL_FRAGMENTS)


class _MofCalendarIssueIdentity(NamedTuple):
    """Security identity parsed from one MOF calendar issue cell."""

    security_identifier: str
    announced_tenor_label: str
    bond_type: BondAuctionBondTypeChoices


def _get_mof_calendar_issue_identity(
    issue_cell: str,
) -> _MofCalendarIssueIdentity | None:
    """Parse the security id, tenor label, and bond type from a calendar issue cell."""
    if _should_skip_mof_calendar_label(label=issue_cell):
        return None
    # Borrowing-section rows put another calendar date in the issue column.
    if _parse_mof_calendar_date(raw_text=issue_cell) is not None:
        return None
    issue_match: re.Match[str] | None = _CALENDAR_ISSUE_PATTERN.search(
        string=issue_cell
    )
    if issue_match is None:
        return None
    announced_tenor_label: str = issue_match.group("label").strip()
    if not announced_tenor_label:
        return None
    issue_number: str | None = (issue_match.group("issue") or "").strip() or None
    is_treasury_bill: bool = "treasury discount bills" in announced_tenor_label.lower()
    if is_treasury_bill:
        tenor_part: str = announced_tenor_label.split("(")[0].strip()
        # Keep the maturity fragment inside parentheses when present, e.g. 3-month.
        maturity_match: re.Match[str] | None = re.search(
            pattern=r"\(([^)]+)\)",
            string=announced_tenor_label,
            flags=re.IGNORECASE,
        )
        announced_tenor_label = (
            maturity_match.group(1).strip()
            if maturity_match is not None
            else tenor_part
        )
        if issue_number is not None:
            security_identifier: str = f"TBILL-{issue_number}"
        else:
            security_identifier = f"TBILL-{announced_tenor_label}"
        bond_type: BondAuctionBondTypeChoices = BondAuctionBondTypeChoices(
            value="ZERO_COUPON"
        )
    else:
        if issue_number is not None:
            security_identifier = f"JGB-{announced_tenor_label}-{issue_number}"
        else:
            security_identifier = f"JGB-{announced_tenor_label}"
        bond_type = BondAuctionBondTypeChoices(value="BOND")
    return _MofCalendarIssueIdentity(
        security_identifier=security_identifier,
        announced_tenor_label=announced_tenor_label,
        bond_type=bond_type,
    )


def _get_scheduled_auction_from_mof_calendar_cells(
    cells: list[str],
    *,
    start_date: date,
    end_date: date,
) -> ScrapedBondAuction | None:
    """Map one MOF calendar table row into a scheduled auction when in range."""
    if len(cells) < 2:
        return None
    # The first cell is the scheduled auction date on the MOF calendar.
    auction_date: date | None = _parse_mof_calendar_date(raw_text=cells[0])
    if auction_date is None:
        return None
    if auction_date < start_date or auction_date > end_date:
        return None
    # The second cell is the issue / tenor label that becomes the security id.
    issue_identity: _MofCalendarIssueIdentity | None = _get_mof_calendar_issue_identity(
        issue_cell=cells[1]
    )
    if issue_identity is None:
        return None
    return ScrapedBondAuction(
        location=LocationChoices(value="JP"),
        auction_date=auction_date,
        maturity_date=estimate_maturity_date_from_announced_tenor_label(
            auction_date=auction_date,
            announced_tenor_label=issue_identity.announced_tenor_label,
        ),
        security_identifier=issue_identity.security_identifier,
        announced_tenor_label=issue_identity.announced_tenor_label,
        bond_type=issue_identity.bond_type,
        status=BondAuctionStatusChoices(value="SCHEDULED"),
        announced_amount=None,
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


def _list_mof_calendar_auctions_from_html(
    html: str,
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Parse one MOF monthly calendar HTML page into scheduled auctions."""
    soup: BeautifulSoup = BeautifulSoup(markup=html, features="html.parser")
    scraped_auctions: list[ScrapedBondAuction] = []
    for row in soup.find_all(name="tr"):
        if not isinstance(row, Tag):
            continue
        scraped_auction: ScrapedBondAuction | None = (
            _get_scheduled_auction_from_mof_calendar_cells(
                cells=[
                    cell.get_text(separator=" ", strip=True)
                    for cell in row.find_all(name=["td", "th"])
                ],
                start_date=start_date,
                end_date=end_date,
            )
        )
        if scraped_auction is not None:
            scraped_auctions.append(scraped_auction)
    return scraped_auctions


def list_mof_calendar_auctions(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Fetch MOF monthly calendars that overlap the inclusive date window."""
    scraped_auctions: list[ScrapedBondAuction] = []
    for url in list_mof_calendar_month_urls(start_date=start_date, end_date=end_date):
        calendar_html: str | None = fetch_mof_calendar_page_html(url=url)
        if calendar_html is None:
            continue
        scraped_auctions.extend(
            _list_mof_calendar_auctions_from_html(
                html=calendar_html,
                start_date=start_date,
                end_date=end_date,
            )
        )
    return scraped_auctions


def _should_skip_us_treasury_direct_upcoming(
    record: UsTreasuryDirectUpcomingRecord,
) -> bool:
    """Return True for TIPS, FRNs, and non bill/note/bond TreasuryDirect rows."""
    security_type: str = (
        record.get("type") or record.get("securityType") or ""
    ).strip()
    if security_type not in INCLUDED_US_TREASURY_SECURITY_TYPES:
        return True
    if (record.get("floatingRate") or "").strip().lower() == "yes":
        return True
    return False


def _map_us_treasury_direct_upcoming_record(
    record: UsTreasuryDirectUpcomingRecord,
    *,
    start_date: date,
    end_date: date,
) -> ScrapedBondAuction | None:
    """Map one TreasuryDirect upcoming row into a scheduled/announced auction."""
    if _should_skip_us_treasury_direct_upcoming(record=record):
        return None
    try:
        auction_date: date = parse_required_us_auction_date(
            raw_value=record.get("competitiveAuctionCloseDate"),
            field_name="competitiveAuctionCloseDate",
        )
        maturity_date: date = parse_required_us_auction_date(
            raw_value=record.get("maturityDate"),
            field_name="maturityDate",
        )
    except ValueError as error:
        logger.warning("Skipping TreasuryDirect upcoming auction: %s", error)
        return None
    if auction_date < start_date or auction_date > end_date:
        return None
    security_type: str = (
        record.get("type") or record.get("securityType") or ""
    ).strip()
    security_term: str | None = (record.get("securityTerm") or "").strip() or None
    announced_amount: float | None = parse_optional_float(
        raw_value=record.get("offeringAmount")
    )
    return ScrapedBondAuction(
        location=LocationChoices(value="US"),
        auction_date=auction_date,
        maturity_date=maturity_date,
        security_identifier=get_us_security_identifier(
            record={"cusip": record.get("cusip")},
            auction_date=auction_date,
            maturity_date=maturity_date,
            security_term=security_term,
        ),
        announced_tenor_label=security_term,
        bond_type=get_us_bond_type(security_type=security_type),
        status=(
            BondAuctionStatusChoices(value="ANNOUNCED")
            if announced_amount is not None
            else BondAuctionStatusChoices(value="SCHEDULED")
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


def list_us_treasury_direct_upcoming_auctions(
    start_date: date,
    end_date: date,
) -> list[ScrapedBondAuction]:
    """Map TreasuryDirect upcoming records into scheduled/announced auctions."""
    scraped_auctions: list[ScrapedBondAuction] = []
    for record in list_us_treasury_direct_upcoming_records():
        scraped_auction: ScrapedBondAuction | None = (
            _map_us_treasury_direct_upcoming_record(
                record=record,
                start_date=start_date,
                end_date=end_date,
            )
        )
        if scraped_auction is not None:
            scraped_auctions.append(scraped_auction)
    return scraped_auctions
