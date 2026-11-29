"""Static URLs and location lists for market price / holiday services."""

import re
from collections.abc import Mapping
from types import MappingProxyType

from dateutil.relativedelta import relativedelta

from market_overview.models.common import EquityIndexChoices, LocationChoices

# ---------------------------------------------------------------------------
# Interest-rate / yield scrapers
# ---------------------------------------------------------------------------
"""Source URLs for overnight rates, sovereign yields, and money-market series."""

GLOBAL_RATES_URL: str = "https://www.global-rates.com/en/interest-rates"
NY_FED_RATE_URL: str = "https://markets.newyorkfed.org/read?productCode=50&limit=25&startPosition=0&sort=postDt:-1&format=xml"
DEPT_TREASURY_RATE_URL: str = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xmlview?data=daily_treasury_yield_curve"
WEBSTAT_RATE_URL: str = "https://webstat.banque-france.fr/export/csv/fr/catalog"
BUNDESBANK_RATE_URL: str = "https://api.statistiken.bundesbank.de/rest/download/BBSSY"
BOJ_MUTAN_RATE_URL: str = (
    "https://www.boj.or.jp/statistics/market/short/mutan/d_release"
)
BB_YIELD_CURVE_URL: str = "https://www.bb.jbts.co.jp/en/historical/main_rate.html"

# ---------------------------------------------------------------------------
# Public holidays
# ---------------------------------------------------------------------------
"""Nager.Date holiday API and locations used for market calendars."""

HOLIDAY_COUNTRIES: list[LocationChoices] = [
    LocationChoices.US,
    LocationChoices.FR,
    LocationChoices.JP,
]
HOLIDAY_API_URL: str = "https://date.nager.at/api/v3/publicholidays/"

# ---------------------------------------------------------------------------
# Sector analysis (single names + index weight proxies)
# ---------------------------------------------------------------------------
"""Catalog path and public weight-proxy URLs for SPX / CAC 40 / Nikkei 225."""

SINGLE_NAMES_JSON: str = "market_overview/data_sources/single_names.json"
EARNINGS_WATCHLIST_JSON: str = "market_overview/data_sources/earnings_watchlist.json"
IVV_HOLDINGS_CSV_URL: str = (
    "https://www.ishares.com/us/products/239726/"
    "ishares-core-s-p-500-etf/latest-holdings.csv"
)
NIKKEI_WEIGHT_CSV_URL: str = (
    "https://indexes.nikkei.co.jp/nkave/archives/file/"
    "nikkei_stock_average_weight_en.csv"
)
CAC40_WEIGHTS_PAGE_URL: str = "https://whichindex.com/indexes/cac-40/"

CAC_YAHOO_TICKER_BY_INDEX_SYMBOL: Mapping[str, str] = MappingProxyType(
    mapping={
        "MT": "MT.AS",
    }
)

EQUITY_INDEX_BY_LOCATION: Mapping[LocationChoices, EquityIndexChoices] = (
    MappingProxyType(
        mapping={
            LocationChoices.US: EquityIndexChoices.SPX,
            LocationChoices.FR: EquityIndexChoices.CAC40,
            LocationChoices.JP: EquityIndexChoices.NIKKEI225,
        }
    )
)

LOCATION_BY_EQUITY_INDEX: Mapping[EquityIndexChoices, LocationChoices] = (
    MappingProxyType(
        mapping={
            EquityIndexChoices.SPX: LocationChoices.US,
            EquityIndexChoices.CAC40: LocationChoices.FR,
            EquityIndexChoices.NIKKEI225: LocationChoices.JP,
        }
    )
)

# ---------------------------------------------------------------------------
# Bond auctions (US Fiscal Data, Japan MOF, France AFT)
# ---------------------------------------------------------------------------
"""Official auction calendar and result source URLs for US / FR / JP."""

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
