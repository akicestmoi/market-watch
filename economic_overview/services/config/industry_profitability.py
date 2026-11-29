"""Industry profitability source config (Eurostat SBS / BEA / MOF / ESRI)."""

from economic_overview.models.common import (
    EconomicDataLocationChoices,
    IndicatorBaseCurrencyChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.industry_profitability import (
    IndustryClassificationChoices,
)

# ---------------------------------------------------------------------------
# Industry profitability (Eurostat SBS / BEA / MOF / ESRI)
# ---------------------------------------------------------------------------

INDUSTRY_CLASSIFICATION_BY_LOCATION: dict[
    EconomicDataLocationChoices, IndustryClassificationChoices
] = {
    EconomicDataLocationChoices.FR: IndustryClassificationChoices.NACE_REV2_DIVISION,
    EconomicDataLocationChoices.US: IndustryClassificationChoices.BEA_INDUSTRY,
    EconomicDataLocationChoices.JP: IndustryClassificationChoices.MOF_CORPORATE_INDUSTRY,
}

# Japan GVA contribution uses ESRI SNA economic-activity lines (not MOF).
INDUSTRY_CONTRIBUTION_CLASSIFICATION_BY_LOCATION: dict[
    EconomicDataLocationChoices, IndustryClassificationChoices
] = {
    EconomicDataLocationChoices.FR: IndustryClassificationChoices.NACE_REV2_DIVISION,
    EconomicDataLocationChoices.US: IndustryClassificationChoices.BEA_INDUSTRY,
    EconomicDataLocationChoices.JP: IndustryClassificationChoices.ESRI_ECONOMIC_ACTIVITY,
}

INDUSTRY_PROFITABILITY_LOCATIONS: list[EconomicDataLocationChoices] = [
    EconomicDataLocationChoices.US,
    EconomicDataLocationChoices.FR,
    EconomicDataLocationChoices.JP,
]

# Shared earliest calendar / fiscal year kept for industry profitability charts.
INDUSTRY_PROFITABILITY_START_YEAR: int = 2010

# Eurostat SBS — historical annexes (2010–2020) + overview (2021+), amounts in m€.
EUROSTAT_SBS_OVERVIEW_DATASET: str = "sbs_ovw_act"
EUROSTAT_SBS_OVERVIEW_TURNOVER_INDICATOR: str = "NETTUR_MEUR"
EUROSTAT_SBS_OVERVIEW_GOS_INDICATOR: str = "GOS_MEUR"
EUROSTAT_SBS_OVERVIEW_GVA_INDICATOR: str = "AV_MEUR"
EUROSTAT_SBS_HISTORICAL_TURNOVER_INDICATOR: str = "V12110"
EUROSTAT_SBS_HISTORICAL_GOS_INDICATOR: str = "V12170"
EUROSTAT_SBS_HISTORICAL_GVA_INDICATOR: str = "V12150"
EUROSTAT_SBS_HISTORICAL_DATASETS: list[str] = [
    "sbs_na_ind_r2",
    "sbs_na_con_r2",
    "sbs_na_dt_r2",
    "sbs_na_1a_se_r2",
]
EUROSTAT_SBS_HISTORICAL_START_YEAR: int = INDUSTRY_PROFITABILITY_START_YEAR
EUROSTAT_SBS_HISTORICAL_END_YEAR: int = 2020
EUROSTAT_SBS_OVERVIEW_START_YEAR: int = 2021

# BEA GDP-by-industry — gross output (15), GOS (6), value added (1); billions USD.
BEA_GDP_BY_INDUSTRY_DATASET: str = "GDPbyIndustry"
BEA_GDP_BY_INDUSTRY_GO_TABLE_ID: str = "15"
BEA_GDP_BY_INDUSTRY_GOS_TABLE_ID: str = "6"
BEA_GDP_BY_INDUSTRY_VA_TABLE_ID: str = "1"
BEA_GDP_BY_INDUSTRY_GOS_COMPONENT: str = "Gross operating surplus"
# Parents / special aggregates excluded so charts use the finest published lines.
BEA_GDP_BY_INDUSTRY_EXCLUDED_CODES: frozenset[str] = frozenset(
    {
        "GDP",
        "PVT",
        "PGOOD",
        "PSERV",
        "FIRE",
        "ICT",
        "PROF",
        "ORE",
        "HS",
        "II",
        "NABI",
        "G",
        "GF",
        "GFE",
        "GFG",
        "GFGD",
        "GFGN",
        "GSL",
        "GSLE",
        "GSLG",
        "31G",
        "31ND",
        "33DG",
        "44RT",
        "48TW",
        "6",
        "7",
        "11",
        "21",
        "51",
        "52",
        "53",
        "54",
        "56",
        "62",
        "71",
        "72",
    }
)

# MOF Financial Statements Statistics of Corporations via e-Stat (年度次).
# Table 1 — non-finance industries; sales (045) + operating profit (048); 百万円.
ESTAT_API_BASE_URL: str = "https://api.e-stat.go.jp/rest/3.0/app/json"
MOF_CORPORATE_STATS_DATA_ID: str = "0003060791"
MOF_CORPORATE_TURNOVER_ITEM_CODE: str = "045"
MOF_CORPORATE_OPERATING_PROFIT_ITEM_CODE: str = "048"
MOF_CORPORATE_ALL_SIZES_CODE: str = "26"
# Totals kept out of ranking charts (leaf industries only).
MOF_CORPORATE_AGGREGATE_INDUSTRY_CODES: frozenset[str] = frozenset(
    {
        "104",  # 全産業（除く金融保険業）
        "108",  # 製造業
        "144",  # 非製造業
    }
)

# ESRI quarterly value added by economic activity (名目原系列, 単位:10億円).
JP_CAO_SEISANQNA_TOP_URL: str = (
    "https://www.esri.cao.go.jp/jp/sna/sonota/seisanqna/seisanqna_top.html"
)
# Convert ESRI 10億円 amounts into million yen to match MOF 'base_unit' M.
ESRI_GVA_TEN_OKU_YEN_TO_MILLION: float = 1000.0

INDUSTRY_PROFITABILITY_UNIT_BY_LOCATION: dict[
    EconomicDataLocationChoices, IndicatorBaseUnitChoices
] = {
    EconomicDataLocationChoices.FR: IndicatorBaseUnitChoices.M,
    EconomicDataLocationChoices.US: IndicatorBaseUnitChoices.B,
    EconomicDataLocationChoices.JP: IndicatorBaseUnitChoices.M,
}
INDUSTRY_PROFITABILITY_CURRENCY_BY_LOCATION: dict[
    EconomicDataLocationChoices, IndicatorBaseCurrencyChoices
] = {
    EconomicDataLocationChoices.FR: IndicatorBaseCurrencyChoices.EUR,
    EconomicDataLocationChoices.US: IndicatorBaseCurrencyChoices.USD,
    EconomicDataLocationChoices.JP: IndicatorBaseCurrencyChoices.JPY,
}
