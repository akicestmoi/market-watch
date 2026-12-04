"""Static paths and URLs for market-analysis article extraction."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import NamedTuple

from central_banks_overview.models import CentralBankChoices
from economic_overview.models.common import EconomicDataLocationChoices
from market_analysis.models import ArticleRegionChoices, NewsSourceChoices

# ---------------------------------------------------------------------------
# LLM market-recap context windows
# ---------------------------------------------------------------------------

MAX_MARKET_CONTEXT_DAYS: int = 40
MARKET_CONTEXT_IGNORE_MARKERS: list[str] = ["EURIBOR"]
CENTRAL_BANKS_FOR_CONTEXT: tuple[CentralBankChoices, ...] = (
    CentralBankChoices.FRB,
    CentralBankChoices.ECB,
    CentralBankChoices.BOJ,
)
# Bond-auction demand vs the prior completed auctions for the same tenor.
AUCTION_STRENGTH_LOOKBACK_COUNT: int = 10
AUCTION_STRENGTH_DEVIATION_RATIO: float = 0.15
# Sector LLM context: top equity contributors per sector.
SECTOR_CONTEXT_TOP_EQUITY_COUNT: int = 3
# Forward calendar fed to the daily-recap LLM (anticipation / positioning).
UPCOMING_EVENTS_LOOKAHEAD_DAYS: int = 7
# Equity-index streak length before we surface a retracement-risk note.
MARKET_STREAK_MIN_SESSIONS: int = 3
# How many prior sessions to scan when measuring directional streaks.
MARKET_STREAK_LOOKBACK_SESSIONS: int = 10

# Historical materiality windows (trading observations; exclude the current change).
# Short / mid / long: 15 / 60 / 252.
MATERIALITY_WINDOW_SHORT: int = 15
MATERIALITY_WINDOW_RECENT: int = 60
MATERIALITY_WINDOW_YEAR: int = 252
# Calendar lookback large enough to cover ~252 trading days (+ buffer).
MATERIALITY_HISTORY_CALENDAR_DAYS: int = 400
# Absolute DoD thresholds (same conventions as the market-analysis skill).
MATERIALITY_ABSOLUTE_THRESHOLD_PCT: float = 1.25
MATERIALITY_ABSOLUTE_THRESHOLD_BPS: float = 5.0
MATERIALITY_ABSOLUTE_THRESHOLD_PTS: float = 5.0
# abs(z) / abs-percentile cutoffs for is_material (applied on 15 / 60 / 252).
MATERIALITY_Z_SCORE_UNUSUAL: float = 2.0
MATERIALITY_PERCENTILE_UNUSUAL: float = 95.0
# Prior daily recaps injected as narrative memory (strictly before reporting date).
PREVIOUS_RECAP_LOOKBACK_DAYS: int = 7
PREVIOUS_RECAP_LIMIT: int = 5
# Yield-curve shape / 2s10s call-out thresholds (bps).
YIELD_CURVE_SHAPE_MIN_ABS_CHANGE_BPS: float = 5.0
YIELD_CURVE_SPREAD_CALLOUT_MIN_ABS_CHANGE_BPS: float = 7.0
YIELD_CURVE_BUTTERFLY_MIN_ABS_CHANGE_BPS: float = 5.0


class InflationSeriesKey(NamedTuple):
    """One always-on consumer-inflation series for the LLM inflation context."""

    location: EconomicDataLocationChoices
    ticker: str


# Headline + core consumer inflation (and US PCE) always fed to the LLM as
# observed-print background for release narrative.
INFLATION_CONTEXT_SERIES: tuple[InflationSeriesKey, ...] = (
    InflationSeriesKey(location=EconomicDataLocationChoices.US, ticker="CPIAUCSL"),
    InflationSeriesKey(location=EconomicDataLocationChoices.US, ticker="CPILFESL"),
    InflationSeriesKey(location=EconomicDataLocationChoices.US, ticker="PCEPI"),
    InflationSeriesKey(location=EconomicDataLocationChoices.EU, ticker="prc_hicp_minr"),
    InflationSeriesKey(
        location=EconomicDataLocationChoices.EU,
        ticker="prc_hicp_minr_x_nrg_food",
    ),
    InflationSeriesKey(location=EconomicDataLocationChoices.FR, ticker="011814630"),
    InflationSeriesKey(location=EconomicDataLocationChoices.FR, ticker="011814143"),
    InflationSeriesKey(
        location=EconomicDataLocationChoices.JP,
        ticker="0703010601010090000",
    ),
    InflationSeriesKey(
        location=EconomicDataLocationChoices.JP,
        ticker="0703010601010090040",
    ),
)

# ---------------------------------------------------------------------------
# News source registry
# ---------------------------------------------------------------------------
"""JSON catalog of scrapable news outlets."""

NEWS_SOURCES_JSON: str = "market_analysis/data_sources/news_sources.json"

# ---------------------------------------------------------------------------
# Article list URLs
# ---------------------------------------------------------------------------
"""Day / listing URLs and HTTP timeout for article extraction."""

BOURSIER_DAY_URL_TEMPLATE: str = (
    "https://www.boursier.com/actualites/news-du-jour/{yyyymmdd}"
)
SWISSINFO_LIST_URL: str = "https://www.swissinfo.ch/eng/bloomberg/"
TOKYO_CLOSING_BELL_LIST_URL: str = "https://tokyoclosingbell.com/"
TBS_BASE_URL: str = "https://newsdig.tbs.co.jp"
TBS_JAPAN_MARKETS_LIST_URL: str = (
    f"{TBS_BASE_URL}/list/withbloomberg/search"
    "?fulltext=%E6%97%A5%E6%9C%AC%E5%B8%82%E6%B3%81"
)
TBS_US_MARKETS_LIST_URL: str = (
    f"{TBS_BASE_URL}/list/withbloomberg/search"
    "?fulltext=%E7%B1%B3%E5%9B%BD%E5%B8%82%E6%B3%81"
)
BOURSORAMA_BASE_URL: str = "https://www.boursorama.com"
BOURSORAMA_MARCHES_LIST_URL: str = f"{BOURSORAMA_BASE_URL}/bourse/actualites/marches/"
BOURSORAMA_ACTUALITES_LIST_URL: str = f"{BOURSORAMA_BASE_URL}/bourse/actualites/"
ZONEBOURSE_BASE_URL: str = "https://www.zonebourse.com"
ZONEBOURSE_ACTUALITES_LIST_URL: str = f"{ZONEBOURSE_BASE_URL}/actualite-bourse/"
ZONEBOURSE_INDICES_LIST_URL: str = f"{ZONEBOURSE_BASE_URL}/actualite-bourse/indices/"
# CAC 40 news feed keeps Paris / Europe close wires that fall off the generic
# indices listing when US headlines dominate.
ZONEBOURSE_CAC40_NEWS_LIST_URL: str = (
    f"{ZONEBOURSE_BASE_URL}/cours/indice/CAC-40-4941/actualite/"
)
NEWSQUAWK_HEADLINES_LIST_URL: str = "https://www.newsquawk.com/headlines"
THE_EDGE_BASE_URL: str = "https://theedgemalaysia.com"
THE_EDGE_GLOBAL_MARKETS_LIST_URL: str = (
    f"{THE_EDGE_BASE_URL}/flash-categories/Global%2BMarkets"
)
CNBC_STOCK_MARKET_DAILY_RECAP_LIST_URL: str = (
    "https://www.cnbc.com/stock-market-daily-recap/"
)
HTTP_REQUEST_TIMEOUT_SECONDS: int = 180

# Close-wrap title cues by catalog source + region (substring, case-insensitive).
MARKET_CLOSE_TITLE_CUES_BY_SOURCE_REGION: Mapping[
    tuple[NewsSourceChoices, ArticleRegionChoices], list[str]
] = MappingProxyType(
    mapping={
        (NewsSourceChoices.BOURSORAMA, ArticleRegionChoices.FR): [
            "bourse de paris clôture",
            "bourse de paris cloture",
            "bourse de paris termine",
            "cac 40 termine",
            "cac 40 finit",
        ],
        (NewsSourceChoices.BOURSORAMA, ArticleRegionChoices.EU): [
            "les bourses européennes clôturent",
            "les bourses europeennes cloturent",
            "les bourses européennes terminent",
            "les bourses europeennes terminent",
            "l'europe finit",
            "les marchés européens",
            "les marches europeens",
        ],
        (NewsSourceChoices.ZONEBOURSE, ArticleRegionChoices.US): [
            "wall street clôture",
            "wall street cloture",
            "wall street termine",
            "point marchés-wall street",
            "point marches-wall street",
            "point marchés - wall street",
            "nasdaq plonge",
            "nasdaq creuse",
            "nasdaq décroche",
            "nasdaq decroche",
        ],
        (NewsSourceChoices.ZONEBOURSE, ArticleRegionChoices.EU): [
            "les bourses européennes",
            "les bourses europeennes",
            "l'europe finit",
            "les marchés européens",
            "les marches europeens",
            "point marchés-l'europe",
            "point marches-l'europe",
            "point marchés-europe",
            "point marches-europe",
            "point marchés - l'europe",
        ],
        (NewsSourceChoices.ZONEBOURSE, ArticleRegionChoices.FR): [
            "bourse de paris clôture",
            "bourse de paris cloture",
            "bourse de paris termine",
            "bourse de paris finit",
            "cac 40 termine",
            "cac 40 finit",
            "cac 40 : la bourse de paris clôture",
            "cac 40 : la bourse de paris cloture",
            "paris termine",
            "point marchés-paris",
            "point marches-paris",
            "point marchés - paris",
        ],
    }
)

# Prefer these wires when several Boursorama candidates match.
BOURSORAMA_PROVIDER_RANK: Mapping[str, int] = MappingProxyType(
    mapping={
        "reuters": 0,
        "afp": 1,
        "zonebourse": 2,
        "boursorama": 3,
    }
)

# Titles that look like opens / previews / non-daily wraps.
MARKET_WRAP_TITLE_EXCLUDE_CUES: list[str] = [
    "ouvre",
    "s'apprête",
    "s'apprete",
    "vue en",
    "valeurs à suivre",
    "valeurs a suivre",
    "semaine à venir",
    "semaine a venir",
    "bric-à-brac",
    "bric-a-brac",
    "vidéo point marchés",
    "video point marches",
    "octobre",
    "novembre",
    "décembre",
    "decembre",
    "janvier",
    "février",
    "fevrier",
    "mensuel",
    "hebdomadaire",
]
