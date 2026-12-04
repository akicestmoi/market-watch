"""Static source URLs and series maps for bond auctions and bond holders."""

import re
from datetime import date
from decimal import Decimal
from typing import NamedTuple

from dateutil.relativedelta import relativedelta

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderTypeChoices,
)
from market_overview.models.common import LocationChoices

US_TREASURY_AUCTIONS_API_URL: str = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
    "v1/accounting/od/auctions_query"
)
# Announced, not-yet-held auctions (Fiscal Data auctions_query lags the forward book).
US_TREASURY_DIRECT_UPCOMING_URL: str = (
    "https://www.treasurydirect.gov/TA_WS/securities/upcoming"
)
MOF_JGB_AUCTION_RESULTS_XLS_URL: str = (
    "https://www.mof.go.jp/english/policy/jgbs/auction/past_auction_results/"
    "Auction_Results_for_JGBs.xls"
)
MOF_TBILL_AUCTION_RESULTS_XLS_URL: str = (
    "https://www.mof.go.jp/english/policy/jgbs/auction/past_auction_results/"
    "Auction_Results_for_T-bills.xls"
)
MOF_AUCTION_CALENDAR_INDEX_URL: str = (
    "https://www.mof.go.jp/english/policy/jgbs/auction/calendar/index.htm"
)
MOF_AUCTION_CALENDAR_MONTH_URL_TEMPLATE: str = (
    "https://www.mof.go.jp/english/policy/jgbs/auction/calendar/{yy}{mm}e.htm"
)
AFT_LATEST_AUCTIONS_URL: str = "https://www.aft.gouv.fr/en/dernieres-adjudications"
AFT_AUCTION_CALENDAR_URL: str = (
    "https://www.aft.gouv.fr/en/auction-indicative-calendars"
)
# French key-figures page that links the cumulative OAT/BTAN auction-history workbook.
AFT_OAT_KEY_FIGURES_URL: str = "https://www.aft.gouv.fr/fr/principaux-chiffres-oat"

BOND_AUCTION_LOCATIONS: list[LocationChoices] = [
    LocationChoices.US,
    LocationChoices.FR,
    LocationChoices.JP,
]

BOND_AUCTION_ANNOUNCED_TENOR_PATTERN: re.Pattern[str] = re.compile(
    pattern=r"(?P<count>\d+)\s*[- ]?\s*"
    r"(?P<unit>week|weeks|wk|w|month|months|mo|m|year|years|yr|y)\b",
    flags=re.IGNORECASE,
)

# Usage of dict: (normalized unit, count) → relative maturity delta from
# the auction day.
BOND_AUCTION_MATURITY_DELTA_BY_ANNOUNCED_UNIT: dict[tuple[str, int], relativedelta] = {
    ("W", 4): relativedelta(weeks=4),
    ("W", 8): relativedelta(weeks=8),
    ("W", 13): relativedelta(months=3),
    ("W", 26): relativedelta(months=6),
    ("W", 52): relativedelta(years=1),
    ("M", 1): relativedelta(weeks=4),
    ("M", 2): relativedelta(weeks=8),
    ("M", 3): relativedelta(months=3),
    ("M", 6): relativedelta(months=6),
    ("M", 12): relativedelta(years=1),
    ("Y", 1): relativedelta(years=1),
    ("Y", 2): relativedelta(years=2),
    ("Y", 3): relativedelta(years=3),
    ("Y", 5): relativedelta(years=5),
    ("Y", 7): relativedelta(years=7),
    ("Y", 10): relativedelta(years=10),
    ("Y", 15): relativedelta(years=15),
    ("Y", 20): relativedelta(years=20),
    ("Y", 30): relativedelta(years=30),
    ("Y", 40): relativedelta(years=40),
}

BOND_AUCTION_DEFAULT_MATURITY_DELTA: relativedelta = relativedelta(years=10)

# Sovereign debt ownership (quarterly holder stocks).
BOND_HOLDER_LOCATIONS: list[LocationChoices] = [
    LocationChoices.US,
    LocationChoices.FR,
    LocationChoices.JP,
]
BOND_HOLDER_HISTORY_START: date = date(year=2000, month=1, day=1)
BOND_HOLDER_HTTP_TIMEOUT_SECONDS: int = 90
BOND_HOLDER_HTTP_USER_AGENT: str = "market-watch"
FRED_BOND_HOLDER_OBSERVATIONS_URL: str = (
    "https://api.stlouisfed.org/fred/series/observations"
)
# FRED Z.1 levels are published in millions of US dollars.
FRED_BOND_HOLDER_MILLIONS_TO_USD: Decimal = Decimal(value=1_000_000)
DET2_CSV_URL_PREFIX: str = (
    "https://webstat.banque-france.fr/export/csv/en/catalog/det2/"
)
DET2_SERIES_KEY_TEMPLATE: str = (
    "DET2.Q.N.FR.{area}.S13111.{sector}.N.L.LE.F3.{maturity}._Z.XDC._T.M.V.N._T"
)
BOJ_BOND_HOLDER_DATA_URL: str = "https://www.stat-search.boj.or.jp/api/v1/getDataCode"
# BoJ Flow of Funds stocks are published in 100 million yen.
BOJ_BOND_HOLDER_UNIT_TO_YEN: Decimal = Decimal(value=100_000_000)
BOJ_BOND_HOLDER_CODE_BATCH_SIZE: int = 6
BOJ_BOND_HOLDER_DATABASE: str = "FF"
BOJ_BOND_HOLDER_START_CODE: str = "200001"


class Det2HolderSeries(NamedTuple):
    """Banque de France area and sector codes for one French holder leaf."""

    area: str
    sector: str


class BojBondHolderCodes(NamedTuple):
    """BoJ Flow of Funds codes for bonds (JGB and FILP) and Treasury bills."""

    bond_code: str
    bill_code: str | None


FRED_SERIES_ID_BY_HOLDER_TYPE: dict[BondHolderTypeChoices, str] = {
    BondHolderTypeChoices.US_FEDERAL_RESERVE: "BOGZ1LM713061103Q",
    BondHolderTypeChoices.US_REST_OF_WORLD: "BOGZ1LM263061105Q",
    BondHolderTypeChoices.US_HOUSEHOLDS: "BOGZ1LM153061105Q",
    BondHolderTypeChoices.US_NONFINANCIAL_CORPORATE: "BOGZ1LM103061103Q",
    BondHolderTypeChoices.US_NONFINANCIAL_NONCORPORATE: "BOGZ1LM113061003Q",
    BondHolderTypeChoices.US_STATE_AND_LOCAL_GOVERNMENTS: "BOGZ1LM213061103Q",
    BondHolderTypeChoices.US_CHARTERED_BANKS: "BOGZ1LM763061100Q",
    BondHolderTypeChoices.US_FOREIGN_BANKING_OFFICES: "BOGZ1LM753061103Q",
    BondHolderTypeChoices.US_BANKS_IN_AFFILIATED_AREAS: "BOGZ1LM743061103Q",
    BondHolderTypeChoices.US_CREDIT_UNIONS: "BOGZ1LM473061105Q",
    BondHolderTypeChoices.US_PROPERTY_CASUALTY_INSURERS: "BOGZ1LM513061105Q",
    BondHolderTypeChoices.US_LIFE_INSURERS: "BOGZ1LM543061105Q",
    BondHolderTypeChoices.US_PRIVATE_PENSION_FUNDS: "BOGZ1LM573061105Q",
    BondHolderTypeChoices.US_FEDERAL_GOVERNMENT_PENSIONS: "BOGZ1LM343061105Q",
    BondHolderTypeChoices.US_STATE_AND_LOCAL_PENSIONS: "BOGZ1LM223061143Q",
    BondHolderTypeChoices.US_MONEY_MARKET_FUNDS: "BOGZ1FL633061105Q",
    BondHolderTypeChoices.US_MUTUAL_FUNDS: "BOGZ1LM653061105Q",
    BondHolderTypeChoices.US_CLOSED_END_FUNDS: "BOGZ1LM553061103Q",
    BondHolderTypeChoices.US_ETFS: "BOGZ1LM563061103Q",
    BondHolderTypeChoices.US_GSES: "BOGZ1LM403061105Q",
    BondHolderTypeChoices.US_ABS_ISSUERS: "BOGZ1FL673061103Q",
    BondHolderTypeChoices.US_BROKERS_AND_DEALERS: "BOGZ1LM663061105Q",
    BondHolderTypeChoices.US_HOLDING_COMPANIES: "BOGZ1LM733061103Q",
    BondHolderTypeChoices.US_OTHER_FINANCIAL_BUSINESS: "BOGZ1FL503061123Q",
}

DET2_MATURITY_CODE_BY_INSTRUMENT_TYPE: dict[BondHolderInstrumentTypeChoices, str] = {
    BondHolderInstrumentTypeChoices.BILL: "S",
    BondHolderInstrumentTypeChoices.BOND: "L",
    BondHolderInstrumentTypeChoices.ALL: "T",
}

# Residents use area W2. Non-residents use area W1 and sector S1.
DET2_HOLDER_SERIES_BY_HOLDER_TYPE: dict[BondHolderTypeChoices, Det2HolderSeries] = {
    BondHolderTypeChoices.FR_BANQUE_DE_FRANCE: Det2HolderSeries(
        area="W2", sector="S121"
    ),
    BondHolderTypeChoices.FR_DOMESTIC_BANKS: Det2HolderSeries(area="W2", sector="S122"),
    BondHolderTypeChoices.FR_MONEY_MARKET_FUNDS: Det2HolderSeries(
        area="W2", sector="S123"
    ),
    BondHolderTypeChoices.FR_INVESTMENT_FUNDS: Det2HolderSeries(
        area="W2", sector="S124"
    ),
    BondHolderTypeChoices.FR_OTHER_FINANCIAL_INTERMEDIARIES: Det2HolderSeries(
        area="W2", sector="S125"
    ),
    BondHolderTypeChoices.FR_FINANCIAL_AUXILIARIES: Det2HolderSeries(
        area="W2", sector="S126"
    ),
    BondHolderTypeChoices.FR_CAPTIVE_FINANCIAL_INSTITUTIONS: Det2HolderSeries(
        area="W2", sector="S127"
    ),
    BondHolderTypeChoices.FR_INSURANCE: Det2HolderSeries(area="W2", sector="S128"),
    BondHolderTypeChoices.FR_PENSION_FUNDS: Det2HolderSeries(area="W2", sector="S129"),
    BondHolderTypeChoices.FR_GENERAL_GOVERNMENT: Det2HolderSeries(
        area="W2", sector="S13"
    ),
    BondHolderTypeChoices.FR_NONFINANCIAL_CORPORATIONS: Det2HolderSeries(
        area="W2", sector="S11"
    ),
    BondHolderTypeChoices.FR_HOUSEHOLDS_AND_NPISH: Det2HolderSeries(
        area="W2", sector="S1M"
    ),
    BondHolderTypeChoices.FR_NON_RESIDENTS: Det2HolderSeries(area="W1", sector="S1"),
}

BOJ_CODES_BY_HOLDER_TYPE: dict[BondHolderTypeChoices, BojBondHolderCodes] = {
    BondHolderTypeChoices.JP_BANK_OF_JAPAN: BojBondHolderCodes(
        bond_code="FOF_FFAS110A311",
        bill_code="FOF_FFAS110A310",
    ),
    BondHolderTypeChoices.JP_BANKS: BojBondHolderCodes(
        bond_code="FOF_FFAS121A311",
        bill_code="FOF_FFAS121A310",
    ),
    BondHolderTypeChoices.JP_INSURANCE: BojBondHolderCodes(
        bond_code="FOF_FFAS131A311",
        bill_code="FOF_FFAS131A310",
    ),
    BondHolderTypeChoices.JP_PRIVATE_PENSION_FUNDS: BojBondHolderCodes(
        bond_code="FOF_FFAS140A311",
        bill_code="FOF_FFAS140A310",
    ),
    BondHolderTypeChoices.JP_SECURITIES_INVESTMENT_TRUSTS: BojBondHolderCodes(
        bond_code="FOF_FFAS160A311",
        bill_code="FOF_FFAS160A310",
    ),
    BondHolderTypeChoices.JP_FISCAL_LOAN_FUND: BojBondHolderCodes(
        bond_code="FOF_FFAS181A311",
        bill_code="FOF_FFAS181A310",
    ),
    BondHolderTypeChoices.JP_FINANCIAL_AUXILIARIES: BojBondHolderCodes(
        bond_code="FOF_FFAS300A311",
        bill_code="FOF_FFAS300A310",
    ),
    BondHolderTypeChoices.JP_GENERAL_GOVERNMENT: BojBondHolderCodes(
        bond_code="FOF_FFAS420A311",
        bill_code="FOF_FFAS420A310",
    ),
    BondHolderTypeChoices.JP_SOCIAL_SECURITY_FUNDS: BojBondHolderCodes(
        bond_code="FOF_FFAS423A311",
        bill_code="FOF_FFAS423A310",
    ),
    BondHolderTypeChoices.JP_HOUSEHOLDS: BojBondHolderCodes(
        bond_code="FOF_FFAS430A311",
        bill_code=None,
    ),
    BondHolderTypeChoices.JP_OVERSEAS: BojBondHolderCodes(
        bond_code="FOF_FFAS500A311",
        bill_code="FOF_FFAS500A310",
    ),
}
