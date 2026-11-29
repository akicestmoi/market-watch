"""Merchandise + energy customs trade rankings config."""

from dataclasses import dataclass

from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
    IndicatorBaseCurrencyChoices,
)
from economic_overview.models.trade_ranking import TradeTypeChoices

# ---------------------------------------------------------------------------
# Merchandise + energy customs trade rankings (charts only)
# ---------------------------------------------------------------------------

TRADE_SOURCE_BY_LOCATION: dict[
    EconomicDataLocationChoices, EconomicDataSourceChoices
] = {
    EconomicDataLocationChoices.FR: EconomicDataSourceChoices.EUROSTAT,
    EconomicDataLocationChoices.US: EconomicDataSourceChoices.CENSUS,
    EconomicDataLocationChoices.JP: EconomicDataSourceChoices.JP_CUSTOMS,
}

TRADE_RANKING_LOCATIONS: list[EconomicDataLocationChoices] = [
    EconomicDataLocationChoices.US,
    EconomicDataLocationChoices.FR,
    EconomicDataLocationChoices.JP,
]

# How many series to show on the left of trade ranking line charts.
TRADE_RANKING_LINE_TOP_N: int = 5
# On scheduled refresh, re-scrape only the last N completed years (revisions).
TRADE_RANKING_REFRESH_YEARS: int = 2


@dataclass(frozen=True)
class TradeRankingProfile:
    """Static ingest / chart caps and optional product filter for one trade type."""

    history_years: int
    ingest_top_n: int
    display_top_n: int
    # None = full HS2 / source merchandise universe; otherwise restrict to these codes.
    product_codes: list[str] | None
    # Display labels for 'product_codes' (empty when the universe is unrestricted).
    product_label_by_code: dict[str, str]


# Shared energy HS set (JP 概況品 → HS map in JP_CUSTOMS_PRODUCT_CODE_ALIASES).
_RESTRICTED_TRADE_PRODUCT_LABEL_BY_CODE: dict[str, str] = {
    "2709": "Crude petroleum oil",
    "2710": "Refined petroleum oils and preparations",
    "271111": "Liquefied natural gas (LNG)",
    "271121": "Natural gas, gaseous/pipeline",
    "270112": "Bituminous coal",
    "271600": "Electricity",
    "271112": "Liquefied propane",
    "270119": "Other non-anthracite, non-bituminous coal",
    "271113": "Liquefied butanes",
    "270799": "Other coal-tar distillation oils/products",
}

TRADE_RANKING_PROFILE_BY_TYPE: dict[TradeTypeChoices, TradeRankingProfile] = {
    TradeTypeChoices.MERCHANDISE: TradeRankingProfile(
        history_years=5,
        ingest_top_n=20,
        display_top_n=20,
        product_codes=None,
        product_label_by_code={},
    ),
    TradeTypeChoices.ENERGY: TradeRankingProfile(
        history_years=10,
        ingest_top_n=10,
        display_top_n=10,
        product_codes=list(_RESTRICTED_TRADE_PRODUCT_LABEL_BY_CODE.keys()),
        product_label_by_code=dict(_RESTRICTED_TRADE_PRODUCT_LABEL_BY_CODE),
    ),
}

TRADE_RANKING_CURRENCY_BY_LOCATION: dict[
    EconomicDataLocationChoices, IndicatorBaseCurrencyChoices
] = {
    EconomicDataLocationChoices.FR: IndicatorBaseCurrencyChoices.EUR,
    EconomicDataLocationChoices.US: IndicatorBaseCurrencyChoices.USD,
    EconomicDataLocationChoices.JP: IndicatorBaseCurrencyChoices.JPY,
}

# Eurostat Comext annual HS × partner (DS-045409).
EUROSTAT_COMEXT_STATISTICS_API_BASE_URL: str = (
    "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data"
)
EUROSTAT_COMEXT_DATASET: str = "DS-045409"
EUROSTAT_COMEXT_VALUE_INDICATOR: str = "VALUE_IN_EUROS"
EUROSTAT_COMEXT_FLOW_IMPORT: str = "1"
EUROSTAT_COMEXT_FLOW_EXPORT: str = "2"
EUROSTAT_COMEXT_WORLD_PARTNER: str = "WORLD"
EUROSTAT_COMEXT_TOTAL_PRODUCT: str = "TOTAL"
# Partner aggregates excluded from partner rankings (country ISO-2 kept separately).
EUROSTAT_COMEXT_EXCLUDED_PARTNER_CODES: frozenset[str] = frozenset(
    {
        "WORLD",
        "EXT_EU",
        "EXT_EU27_2020",
        "INT_EU",
        "INT_EU27_2020",
        "EU27_2020",
        "EU28",
        "EUR_NEU",
        "EXT_EA",
        "EXT_EA19",
        "EXT_EA20",
        "EXT_EA21",
        "INT_EA",
        "INT_EA19",
        "INT_EA20",
        "INT_EA21",
        "OECD",
        "ASEAN",
        "EFTA",
        "EEA30_2020",
        "QP",  # High seas
        "QQ",  # Stores and provisions
        "QA",
        "QS",
        "QR",
        "QU",  # Countries and territories not specified
        "QV",  # …not specified (intra-Union)
        "QW",  # …not specified (extra-Union)
        "QX",
        "QY",
        "QZ",  # …not specified (extra-Union, commercial/military)
    }
)

# Census International Trade HS time series (December YTD = annual).
CENSUS_INTLTRADE_IMPORTS_HS_URL: str = (
    "https://api.census.gov/data/timeseries/intltrade/imports/hs"
)
CENSUS_INTLTRADE_EXPORTS_HS_URL: str = (
    "https://api.census.gov/data/timeseries/intltrade/exports/hs"
)
# World / all-countries total for HS product rankings.
CENSUS_INTLTRADE_WORLD_CTY_CODE: str = "-"
# Aggregate / non-country partner codes excluded from partner rankings.
# Country partners are 4-digit numeric codes (e.g. 5700 China); groups use
# 00xx / xXXX patterns (OECD, APEC, EU, continental totals, …).
CENSUS_INTLTRADE_EXCLUDED_CTY_CODES: frozenset[str] = frozenset(
    {
        "-",
        "0000",
        "0001",  # OPEC
        "0003",  # European Union
        "0014",  # Pacific Rim
        "0017",  # CAFTA-DR
        "0020",  # USMCA / NAFTA
        "0021",  # Twenty Latin American Republics
        "0022",  # OECD
        "0023",  # NATO
        "0024",  # LAFTA
        "0025",  # Euro area
        "0026",  # APEC
        "1XXX",
        "2XXX",
        "3XXX",
        "4XXX",
        "5XXX",
        "6XXX",
        "7XXX",
        "8XXX",
    }
)

# Japan Customs via e-Stat 「概況品別国別表」(Principal Commodity by Country).
# Values are annual Value-Year (cat02=120), unit 1,000 yen; scraper scales to JPY.
# Table ids change when Customs republishes multi-year bundles — update here.
JP_CUSTOMS_VALUE_YEAR_CAT02: str = "120"
JP_CUSTOMS_PRODUCT_CLASS_LEVEL: str = "2"
JP_CUSTOMS_VALUE_SCALE: float = 1000.0
JP_CUSTOMS_ESTAT_STATS_DATA_IDS: list[str] = [
    # Kept for older imports / docs; scrapers use the flow-specific table map.
    "0003425295",
    "0003425296",
]
# (statsDataId, TradeFlowChoices value) for years covered by each bundle.
JP_CUSTOMS_PRINCIPAL_COMMODITY_TABLES: list[tuple[str, str]] = [
    ("0003425295", "EXPORT"),  # 2021–2025 export
    ("0003425296", "IMPORT"),  # 2021–2025 import
]

# Japan Customs 概況品 codes → canonical HS product codes (labels come from the profile).
# Finer than merchandise level-2 aggregates; see docs/DATA_SOURCES.md for gaps
# (no JP line for pipeline gas 271121, electricity 271600, or butanes 271113 alone).
JP_CUSTOMS_PRODUCT_CODE_ALIASES = {
    "30301000": "2709",  # PETROLEUM (crude)
    "30303000": "2710",  # PETROLEUM PRODUCTS
    "30501030": "271111",  # LIQUEFIED NATURAL GAS
    "30101030": "270112",  # COAL OF COKING ≈ bituminous
    "30101050": "270119",  # COAL N.E.S.
    "30501010": "271112",  # LIQUEFIED PETROLEUM GAS → propane (LPG bundle)
    "50300000": "270799",  # MINERAL TAR,CRUDE CHEMICAL (2706–2707)
}
