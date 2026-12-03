"""Japan source config (Cabinet Office, e-Stat, MLIT, METI, MOF, BoJ)."""

from typing import NamedTuple, NotRequired, TypedDict

from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)

# ---------------------------------------------------------------------------
# Japan Cabinet Office (ESRI / SNA)
# ---------------------------------------------------------------------------
"""Cabinet Office quarterly SNA CSVs and SDDS Plus debt / GGO Excel."""

JP_CAO_YEAR_ARCHIVE_URL: str = (
    "https://www.esri.cao.go.jp/en/sna/data/sokuhou/files/{year}/toukei_{year}.html"
)
JP_CAO_SITE_ORIGIN: str = "https://www.esri.cao.go.jp"
JP_CAO_SDDS_PLUS_PAGE_URL: str = (
    "https://www.esri.cao.go.jp/en/sna/sddsplus/sddsplus_top.html"
)
# Filename prefix of the real SA expenditure CSV on the quarterly-estimates menu
# (e.g. 'gaku-jk' matches 'gaku-jk2622.csv'). Columns are 0-based.
JP_CAO_REAL_SA_CSV_FILENAME_PREFIX: str = "gaku-jk"
JP_CAO_REAL_SA_COLUMN_BY_TICKER: dict[str, int] = {
    "gaku-jk": 1,  # GDP (expenditure approach)
    "gaku-jk-hh": 3,  # Consumption of Households
    "gaku-jk-pni": 6,  # Business capex
    "gaku-jk-gov": 8,  # Government Spending
    "gaku-jk-nx": 11,  # Net Exports (goods & services)
    "gaku-jk-ex": 12,  # Exports
    "gaku-jk-im": 13,  # Imports
}


# Filename prefix of the nominal SA GDP CSV on the quarterly-estimates menu
# (annualized levels; Nominal GDP / vsGDP denominator).
JP_CAO_NOMINAL_SA_CSV_FILENAME_PREFIX: str = "gaku-mk"
# Seed ticker for hidden Nominal GDP (same CSV column 1).
JP_CAO_NOMINAL_GDP_TICKER: str = "gaku-mk"
JP_CAO_DEBT_OUTSTANDING_TICKER: str = "ggd_total"
# SDDS Plus General Government Operations (GGO) — quarterly NSA billion yen.
# Non-financial ops (revenue / expense / interest / net lending) lag financial
# transactions; skip 'NA' cells rather than trusting the workbook header span.
JP_CAO_GGO_XLSX_URL: str = "https://www.esri.cao.go.jp/en/sna/sddsplus/tables/ggo.xlsx"
JP_CAO_GGO_NET_LENDING_TICKER: str = "ggo_net_lending"
JP_CAO_GGO_REVENUE_TICKER: str = "ggo_revenue"
JP_CAO_GGO_EXPENSE_TICKER: str = "ggo_expense"
JP_CAO_GGO_INTEREST_TICKER: str = "ggo_interest"
JP_CAO_GGO_TAXES_TICKER: str = "ggo_taxes"
JP_CAO_GGO_SOCIAL_CONTRIBUTIONS_TICKER: str = "ggo_social_contributions"
# Other revenue: Revenue − Taxes − Social contributions (grants + other revenue).
JP_CAO_GGO_OTHER_REVENUE_TICKER: str = "ggo_other_revenue"
# Financial account transactions (quarterly NSA, same workbook).
JP_CAO_GGO_NET_ACQUISITION_FINANCIAL_ASSETS_TICKER: str = (
    "ggo_net_acquisition_financial_assets"
)
JP_CAO_GGO_NET_INCURRENCE_LIABILITIES_TICKER: str = "ggo_net_incurrence_liabilities"
# Financing account: net incurrence of liabilities − net acquisition of
# financial assets (positive = net borrowing).
JP_CAO_GGO_FINANCING_ACCOUNT_TICKER: str = "ggo_financing_account"
JP_CAO_GGO_ROW_LABEL_BY_TICKER: dict[str, str] = {
    JP_CAO_GGO_NET_LENDING_TICKER: "Net lending/borrowing",
    JP_CAO_GGO_REVENUE_TICKER: "Revenue",
    JP_CAO_GGO_TAXES_TICKER: "Taxes",
    JP_CAO_GGO_SOCIAL_CONTRIBUTIONS_TICKER: "Social contributions",
    JP_CAO_GGO_EXPENSE_TICKER: "Expenses",
    JP_CAO_GGO_INTEREST_TICKER: "Interest",
    JP_CAO_GGO_NET_ACQUISITION_FINANCIAL_ASSETS_TICKER: (
        "Net acquisition of financial assets"
    ),
    JP_CAO_GGO_NET_INCURRENCE_LIABILITIES_TICKER: "Net incurrence of liabilities",
}
JP_CAO_GGO_TICKERS: frozenset[str] = frozenset(JP_CAO_GGO_ROW_LABEL_BY_TICKER)
# Supporting Table 7 — general-government total outlays by function (COFOG),
# one sheet per fiscal year, billion yen. The annual-estimates folder is named
# after the release year, so the scraper probes recent years newest-first.
JP_CAO_COFOG_XLSX_URL_TEMPLATE: str = (
    "https://www.esri.cao.go.jp/en/sna/data/kakuhou/files/{year}/tables/"
    "{year}s7_en.xlsx"
)
JP_CAO_COFOG_URL_LOOKBACK_YEARS: int = 5
# Workbooks are well above this size; HTML error pages served with 200 are not.
JP_CAO_COFOG_MIN_XLSX_BYTES: int = 10_000
# Row 4 column B holds the fiscal year of each sheet.
JP_CAO_COFOG_FISCAL_YEAR_ROW: int = 4
JP_CAO_COFOG_FIRST_DATA_ROW: int = 9
# 0-based outlay columns summed into total outlays: final consumption (B),
# subsidies (E), social benefits (F), other current transfers (G), GFCF (H),
# changes in inventories (I), capital transfers (J). Columns C / D split final
# consumption into individual / collective and are skipped.
JP_CAO_COFOG_OUTLAY_COLUMNS: list[int] = [1, 4, 5, 6, 7, 8, 9]
# Seed ticker → top-level row key ('Total' or the one-digit COFOG code).
JP_CAO_COFOG_ROW_KEY_BY_TICKER: dict[str, str] = {
    "esri_cofog_total": "Total",
    "esri_cofog_gf01": "1",
    "esri_cofog_gf02": "2",
    "esri_cofog_gf03": "3",
    "esri_cofog_gf04": "4",
    "esri_cofog_gf05": "5",
    "esri_cofog_gf06": "6",
    "esri_cofog_gf07": "7",
    "esri_cofog_gf08": "8",
    "esri_cofog_gf09": "9",
    "esri_cofog_gf10": "10",
}
# End-of-quarter month (3/6/9/12) → quarter-start month for debt outstanding dates.
JP_CAO_GGD_QUARTER_START_MONTH_BY_END_MONTH: dict[int, int] = {
    3: 1,
    6: 4,
    9: 7,
    12: 10,
}

# Consumer Confidence Survey SA sheet (shouhi2.xlsx) — headline CCI + Employment.
JP_CAO_SHOUHI_SA_XLSX_URL: str = (
    "https://www.esri.cao.go.jp/en/stat/shouhi/shouhi2.xlsx"
)
JP_CAO_CONSUMER_CONFIDENCE_TICKER: str = "shouhi_cci_sa"
JP_CAO_EMPLOYMENT_CONFIDENCE_TICKER: str = "shouhi_employment_sa"
# 1-based Excel columns on the seasonally adjusted sheet.
JP_CAO_SHOUHI_CCI_COLUMN: int = 5
JP_CAO_SHOUHI_EMPLOYMENT_COLUMN: int = 11
JP_CAO_SHOUHI_COLUMN_BY_TICKER: dict[str, int] = {
    JP_CAO_CONSUMER_CONFIDENCE_TICKER: JP_CAO_SHOUHI_CCI_COLUMN,
    JP_CAO_EMPLOYMENT_CONFIDENCE_TICKER: JP_CAO_SHOUHI_EMPLOYMENT_COLUMN,
}

# Indexes of Business Conditions — historical CI Leading / Coincident workbook.
# Release page lists a dated 'MMddci.xlsx' historical file that changes each print.
JP_CAO_DI_PAGE_URL: str = "https://www.esri.cao.go.jp/jp/stat/di/di.html"
JP_CAO_DI_FILES_ORIGIN: str = "https://www.esri.cao.go.jp/jp/stat/di/"
JP_CAO_LEADING_INDEX_TICKER: str = "jp_cao_leading_ci"
JP_CAO_COINCIDENT_INDEX_TICKER: str = "jp_cao_coincident_ci"
# 1-based Excel columns on '指数 Indexes' (Composite Indexes, 2020=100).
JP_CAO_DI_LEADING_COLUMN: int = 4
JP_CAO_DI_COINCIDENT_COLUMN: int = 5
JP_CAO_DI_COLUMN_BY_TICKER: dict[str, int] = {
    JP_CAO_LEADING_INDEX_TICKER: JP_CAO_DI_LEADING_COLUMN,
    JP_CAO_COINCIDENT_INDEX_TICKER: JP_CAO_DI_COINCIDENT_COLUMN,
}
# Dated historical workbook filenames look like '1126ci.xlsx' (not ci1/ci2/…).
JP_CAO_DI_HISTORICAL_XLSX_NAME_PATTERN: str = r"(\d{4}ci\.xlsx)"

# Machinery Orders — private excl. ships/power, monthly SA via e-Stat.
JP_CAO_MACHINERY_ORDERS_TICKER: str = "machinery_orders_private_ex_volatile_sa"
JP_CAO_MACHINERY_ORDERS_STATS_DATA_ID: str = "0003355222"
JP_CAO_MACHINERY_ORDERS_DEMAND_CODE: str = "160"  # 民間需要(船舶・電力を除く)
JP_CAO_MACHINERY_ORDERS_SA_SERIES_CODE: str = "100"  # 季調系列
# e-Stat unit is 100万円 (million yen); stored values are billion yen.
JP_CAO_MACHINERY_ORDERS_MILLION_YEN_PER_BILLION: float = 1000.0

# Household disposable income / saving quarterly flash (kakei_*.xlsx).
JP_CAO_KAKEI_FILES_PAGE_URL: str = (
    "https://www.esri.cao.go.jp/jp/sna/data/data_list/kakei/files/files_kakei.html"
)
JP_CAO_KAKEI_FILES_ORIGIN: str = (
    "https://www.esri.cao.go.jp/jp/sna/data/data_list/kakei/files/"
)
# English fragment that identifies the seasonally adjusted levels sheet.
JP_CAO_KAKEI_SA_SHEET_MARKER: str = "Seasonally adjusted series"
# 1-based Excel columns on the SA sheet (English header row).
# Saving ratio (%) is published truncated in col N — derive from L / I instead.
JP_CAO_KAKEI_COLUMN_BY_TICKER: dict[str, int] = {
    "kakei_nominal_di": 9,  # I — Nominal disposable income (billion yen, SAAR)
    "kakei_nominal_consumption": 11,  # K — Consumption of households (billion yen, SAAR)
    "kakei_nominal_saving": 12,  # L — Saving (billion yen, SAAR)
    "kakei_real_di": 16,  # P — Real disposable income (chained, billion yen SAAR)
}
JP_CAO_NOMINAL_HH_SAVING_TICKER: str = "kakei_nominal_saving"
JP_CAO_NOMINAL_HH_CONSUMPTION_TICKER: str = "kakei_nominal_consumption"
JP_CAO_HH_CONSUMPTION_RATIO_TICKER: str = "kakei_consumption_ratio"
JP_CAO_HH_SAVING_RATIO_TICKER: str = "kakei_saving_ratio"
JP_CAO_NOMINAL_HH_DI_TICKER: str = "kakei_nominal_di"


# ---------------------------------------------------------------------------
# Statistics of Japan (e-Stat Dashboard)
# ---------------------------------------------------------------------------
"""e-Stat Statistics Dashboard API (no appId). Ticker = 19-digit IndicatorCode."""


class _StatOfJpDefaultParams(TypedDict):
    """Default e-Stat Dashboard getData query args (API key names)."""

    Lang: str
    RegionCode: str
    TimeFrom: str


class StatOfJpSeriesParams(TypedDict):
    """e-Stat cycle / seasonal-adjustment filters (API key names)."""

    Cycle: str
    IsSeasonalAdjustment: str


class StatOfJpSeriesConfig(TypedDict):
    """Configured series mapped to an e-Stat IndicatorCode + filters."""

    ticker: str
    name: str
    indicator_code: str
    params: StatOfJpSeriesParams
    # Multiply scraped levels when the source unit differs from our base_unit
    # (e.g. 10 thousand persons → thousands).
    value_scale: NotRequired[float]


STAT_OF_JP_DATA_URL: str = "https://dashboard.e-stat.go.jp/api/1.0/Json/getData"
STAT_OF_JP_DEFAULT_PARAMS: _StatOfJpDefaultParams = _StatOfJpDefaultParams(
    Lang="EN",
    RegionCode="00000",
    TimeFrom="20100100",
)
# FIES Table 3 yearly-income deciles → derived Gini / Palma (total households).
FIES_GINI_TICKER: str = "fies_gini"
FIES_PALMA_TICKER: str = "fies_palma"
FIES_TABLE3_FIRST_YEAR: int = 2011
FIES_TABLE3_XLS_URL_TEMPLATE: str = (
    "https://www.stat.go.jp/english/data/sousetai/{year}n/zuhyou/s03.xls"
)
FIES_TABLE3_XLSX_URL_TEMPLATE: str = (
    "https://www.stat.go.jp/english/data/sousetai/{year}n/zuhyou/vs03.xlsx"
)

STAT_OF_JP_SERIES_BY_TICKER: dict[str, StatOfJpSeriesConfig] = {
    "0703010601010090000": StatOfJpSeriesConfig(
        ticker="0703010601010090000",
        name="Japan CPI",
        indicator_code="0703010601010090000",
        params=StatOfJpSeriesParams(Cycle="1", IsSeasonalAdjustment="1"),
    ),
    "0301010000020020010": StatOfJpSeriesConfig(
        ticker="0301010000020020010",
        name="Japan Unemployment Rate",
        indicator_code="0301010000020020010",
        params=StatOfJpSeriesParams(Cycle="1", IsSeasonalAdjustment="2"),
    ),
    # Employed persons SA; e-Stat unit is 10 thousand persons → scale to thousands.
    "0301010000010010010": StatOfJpSeriesConfig(
        ticker="0301010000010010010",
        name="Japan Employment Level",
        indicator_code="0301010000010010010",
        params=StatOfJpSeriesParams(Cycle="1", IsSeasonalAdjustment="2"),
        value_scale=10.0,
    ),
    "0502070301000090010": StatOfJpSeriesConfig(
        ticker="0502070301000090010",
        name="Japan Industrial Production",
        indicator_code="0502070301000090010",
        params=StatOfJpSeriesParams(Cycle="1", IsSeasonalAdjustment="2"),
    ),
    # All items, less fresh food and energy (Japanese core-core), NSA, 2025=100.
    "0703010601010090040": StatOfJpSeriesConfig(
        ticker="0703010601010090040",
        name="Japan Core CPI (excl. Food & Energy)",
        indicator_code="0703010601010090040",
        params=StatOfJpSeriesParams(Cycle="1", IsSeasonalAdjustment="1"),
    ),
}


# e-Stat — government statistics release calendar (Japan)
# ---------------------------------------------------------------------------
"""Shared e-Stat 公表予定カレンダー for Cabinet Office / MIC / METI / etc."""

ESTAT_RELEASE_CALENDAR_URL: str = "https://www.e-stat.go.jp/release-calendar"
ESTAT_RELEASE_CALENDAR_LOOKAHEAD_MONTHS: int = 6


class EstatCalendarMatch(NamedTuple):
    """Keyword filters for one seeded 'technical_name' on the e-Stat calendar."""

    # Usage of tuple: fixed ordered Japanese title fragments to match on e-Stat.
    title_keywords: tuple[str, ...]
    # Usage of tuple: fixed ordered prefer fragments when several titles match.
    prefer_keywords: tuple[str, ...] = ()
    # Usage of tuple: fixed ordered fragments that disqualify a calendar title.
    exclude_keywords: tuple[str, ...] = ()


# Seeded 'technical_name' → Japanese title fragments on e-Stat detail links.
ESTAT_SCHEDULE_MATCH_BY_TECHNICAL_NAME: dict[str, EstatCalendarMatch] = {
    "Quarterly Estimates of GDP": EstatCalendarMatch(
        title_keywords=("四半期別ＧＤＰ速報",),
    ),
    "Household Disposable Income and Saving Ratio": EstatCalendarMatch(
        title_keywords=("四半期別ＧＤＰ速報",),
        prefer_keywords=("2次速報",),
    ),
    "Machinery Orders": EstatCalendarMatch(
        title_keywords=("機械受注統計調査",),
    ),
    "Consumer Confidence Survey": EstatCalendarMatch(
        title_keywords=("消費動向調査",),
        exclude_keywords=("消費動向指数",),
    ),
    "Indexes of Business Conditions": EstatCalendarMatch(
        title_keywords=("景気動向指数",),
    ),
    "Consumer Price Index": EstatCalendarMatch(
        title_keywords=("消費者物価指数",),
        prefer_keywords=("全国",),
        exclude_keywords=("東京都区部",),
    ),
    "Labour Force Survey": EstatCalendarMatch(
        title_keywords=("労働力調査",),
        prefer_keywords=("基本集計",),
    ),
    "Indices of Industrial Production": EstatCalendarMatch(
        title_keywords=("鉱工業生産・出荷・在庫指数",),
        prefer_keywords=("速報",),
        exclude_keywords=("出荷内訳",),
    ),
    # Operating-ratio workbook updates with the preliminary IIP release.
    "Indices of Production Capacity and Operating Ratio": EstatCalendarMatch(
        title_keywords=("鉱工業生産・出荷・在庫指数",),
        prefer_keywords=("速報",),
        exclude_keywords=("出荷内訳",),
    ),
    "Current Survey of Commerce": EstatCalendarMatch(
        title_keywords=("商業動態統計調査",),
        prefer_keywords=("速報",),
    ),
    # OECD MEI Japan retail volume tracks METI commerce releases.
    "Main Economic Indicators": EstatCalendarMatch(
        title_keywords=("商業動態統計調査",),
        prefer_keywords=("速報",),
    ),
}

# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# MLIT — Residential Property Price Index
# ---------------------------------------------------------------------------
"""MLIT nationwide seasonally adjusted Residential Property Price Index Excel."""

MLIT_RPPI_PAGE_URL: str = (
    "https://www.mlit.go.jp/totikensangyo/totikensangyo_tk5_000085.html"
)
MLIT_SITE_ORIGIN: str = "https://www.mlit.go.jp"
MLIT_RPPI_SHEET: str = "全国Japan季節調整"
# 1-based Excel columns on '全国Japan季節調整' (index level, not MoM / samples).
MLIT_RPPI_INDEX_COLUMN_BY_TICKER: dict[str, int] = {
    "detached_house_sa": 8,
    "condominiums_sa": 11,
}

# ---------------------------------------------------------------------------
# METI — Current Survey of Commerce (retail sales value index)
# ---------------------------------------------------------------------------
"""METI retail trade sales-value index (2020=100, SA), via e-Stat Excel."""

# Long time-series workbook 'h2slt51j.xlsx' (indices of commercial sales value).
METI_RETAIL_SALES_INDEX_XLSX_URL: str = (
    "https://www.e-stat.go.jp/stat-search/file-download"
    "?statInfId=000031387999&fileKind=0"
)
METI_RETAIL_SALES_INDEX_TICKER: str = "retail_sales_index_sa"
METI_RETAIL_SALES_INDEX_SHEET: str = "季調済指数(Seasonaly adjusted)（月次M）"
# 1-based Excel column for nationwide retail trade total ('小売業計' / 'Retail').
METI_RETAIL_SALES_INDEX_COLUMN: int = 21

# Indices of Production Capacity and Operating Ratio — monthly SA operating ratio.
# Time-series workbook updates with IIP; e-Stat getStatsData for this series lags.
METI_OPERATING_RATIO_XLSX_URL: str = (
    "https://www.e-stat.go.jp/stat-search/file-download"
    "?statInfId=000040067191&fileKind=0"
)
METI_OPERATING_RATIO_TICKER: str = "operating_ratio_mfg_sa"
METI_OPERATING_RATIO_SHEET: str = "稼働率Ｓ"
METI_OPERATING_RATIO_MANUFACTURING_LABEL: str = "製造工業"


# ---------------------------------------------------------------------------
# Ministry of Finance (Japan) — Balance of Payments
# ---------------------------------------------------------------------------
"""MOF table 6s-a-1: seasonally adjusted quarterly current-account summary CSV."""

MOF_BOP_SA_QUARTERLY_CSV_URL: str = (
    "https://www.mof.go.jp/policy/international_policy/reference/"
    "balance_of_payments/bp_trend/bpnet/sbp/s-a/6s-a-1.csv"
)
# Source unit is 100 million yen (億円); stored values are billion yen (÷ 10).
MOF_BOP_OKUYEN_PER_BILLION_YEN: float = 10.0
MOF_BOP_CURRENT_ACCOUNT_TICKER: str = "mof_bop_ca"
MOF_BOP_GOODS_SERVICES_TICKER: str = "mof_bop_gs"
MOF_BOP_PRIMARY_INCOME_TICKER: str = "mof_bop_in1"
MOF_BOP_SECONDARY_INCOME_TICKER: str = "mof_bop_in2"
# CSV column indexes after csv.reader (Current account / Goods & services /
# Primary income / Secondary income).
MOF_BOP_COLUMN_INDEX_BY_TICKER: dict[str, int] = {
    MOF_BOP_CURRENT_ACCOUNT_TICKER: 5,
    MOF_BOP_GOODS_SERVICES_TICKER: 6,
    MOF_BOP_PRIMARY_INCOME_TICKER: 11,
    MOF_BOP_SECONDARY_INCOME_TICKER: 12,
}
MOF_BOP_QUARTER_START_MONTH_BY_LABEL: dict[str, int] = {
    "1st quarter": 1,
    "2nd quarter": 4,
    "3rd quarter": 7,
    "4th quarter": 10,
}

# ---------------------------------------------------------------------------
# Bank of Japan — Tankan (Time-Series API under BOJ_TIME_SERIES_BY_TICKER)
# ---------------------------------------------------------------------------
"""Tankan judgement DIs use getDataCode db=CO (see BOJ_TIME_SERIES_BY_TICKER)."""

BOJ_RELEASE_SCHEDULE_XLSX_URL: str = (
    "https://www.boj.or.jp/en/statistics/outline/tkohyos.xlsx"
)
# Seeded technical_name → BoJ schedule workbook series title (column B).
# Values are exact titles or prefixes matched with startswith on column B.
BOJ_SCHEDULE_SERIES_TITLE_BY_TECHNICAL_NAME: dict[str, str] = {
    "Tankan": (
        "Tankan (Short-Term Economic Survey of Enterprises in Japan) / "
        "Summary and Outline"
    ),
    "Corporate Goods Price Index": "Corporate Goods Price Index",
    "Services Producer Price Index": "Services Producer Price Index",
    "Flow of Funds general government": "Flow of Funds Accounts (Preliminary Figures)",
    "Flow of Funds household loans": "Flow of Funds Accounts (Preliminary Figures)",
    "Derived FOF loans / ESRI DI": "Flow of Funds Accounts (Preliminary Figures)",
    # MOF BoP CSV; BoJ publishes the shared BOP release dates on this workbook.
    "Balance of Payments": "Balance of Payments (Preliminary",
}
# Official BoJ statistics clock for series marked on the schedule (* / 8:50 a.m.).
BOJ_RELEASE_TOKYO_HOUR: int = 8
BOJ_RELEASE_TOKYO_MINUTE: int = 50


# Japan BOJ Flow of Funds — household loans + GG instrument detail.
BOJ_FOF_FLAT_FILE_ZIP_URL: str = "https://www.stat-search.boj.or.jp/info/fof2_en.zip"
BOJ_FOF_QUARTERLY_CSV_NAME: str = "ff_dl_fof_quarterly_en.csv"
# Flat-file series id (without FF' prefix) for liabilities / loans / households.
BOJ_HH_LOANS_STOCK_SERIES_ID: str = "FOF_FFAS430L200"
BOJ_HH_LOANS_STOCK_TICKER: str = "fof_hh_loans"
# 億円 (100 million yen) → billion yen, to match ESRI kakei DI units.
BOJ_FOF_OKU_YEN_TO_BILLION_YEN: float = 0.1
BOJ_HH_DEBT_RATIO_TICKER: str = "hh_debt_ratio"
# ESRI disposable income ticker used as the Japan debt-ratio denominator.
JP_CAO_HH_DEBT_INCOME_TICKER: str = "kakei_nominal_di"
# General-government (FFAF420) quarterly NSA flows — RELATED instrument detail
# under GGO Net Liabilities (identity itself stays on ESRI GGO).
# 'L900' (liabilities total) includes the 'L700' financial surplus/deficit
# balancing item, so liabilities incurred are L900 − L700.
BOJ_FOF_GG_TOTAL_LIABILITIES_SERIES_ID: str = "FOF_FFAF420L900"
BOJ_FOF_GG_FINANCIAL_SURPLUS_SERIES_ID: str = "FOF_FFAF420L700"
# Internal scrape ticker used to derive other liabilities (not seeded).
BOJ_FOF_GG_NET_LIABILITIES_TICKER: str = "fof_gg_net_liabilities"
BOJ_FOF_GG_DEBT_SECURITIES_TICKER: str = "fof_gg_debt_securities"
BOJ_FOF_GG_LOANS_TICKER: str = "fof_gg_loans"
# Other liabilities: (L900 − L700) − L300 − L200.
BOJ_FOF_GG_OTHER_LIABILITIES_TICKER: str = "fof_gg_other_liabilities"
# Seed ticker → flat-file series id for FOF series read as published.
BOJ_FOF_SERIES_ID_BY_TICKER: dict[str, str] = {
    BOJ_HH_LOANS_STOCK_TICKER: BOJ_HH_LOANS_STOCK_SERIES_ID,
    BOJ_FOF_GG_DEBT_SECURITIES_TICKER: "FOF_FFAF420L300",
    BOJ_FOF_GG_LOANS_TICKER: "FOF_FFAF420L200",
}

# Japan BOJ Time-Series Data Search API (CGPI / SPPI monthly indexes).
BOJ_TIME_SERIES_API_URL: str = "https://www.stat-search.boj.or.jp/api/v1/getDataCode"
# Monthly CGPI / SPPI history starts well before 2010; request from 2010-01.
BOJ_TIME_SERIES_START_DATE: str = "201001"
# Tankan judgement DIs go back further; request from 1983-Q1.
BOJ_TANKAN_TIME_SERIES_START_DATE: str = "198301"


class BojTimeSeriesSeries(NamedTuple):
    """One BoJ Time-Series getDataCode series (db + code, no CO'/PR0x' prefix)."""

    db: str
    code: str
    frequency: EconomicPublicationFrequencyChoices
    start_date: str


BOJ_TIME_SERIES_BY_TICKER: dict[str, BojTimeSeriesSeries] = {
    # Corporate Goods Price Index — all commodities (CY2020=100).
    "PRCG20_2200000000": BojTimeSeriesSeries(
        db="PR01",
        code="PRCG20_2200000000",
        frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        start_date=BOJ_TIME_SERIES_START_DATE,
    ),
    # Services Producer Price Index — all items (CY2020=100).
    "PRCS20_5200000000": BojTimeSeriesSeries(
        db="PR02",
        code="PRCS20_5200000000",
        frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        start_date=BOJ_TIME_SERIES_START_DATE,
    ),
    # Tankan Business Conditions DI — Manufacturing × size (actual).
    "TK99F1000601GCQ01000": BojTimeSeriesSeries(
        db="CO",
        code="TK99F1000601GCQ01000",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        start_date=BOJ_TANKAN_TIME_SERIES_START_DATE,
    ),
    "TK99F1000601GCQ02000": BojTimeSeriesSeries(
        db="CO",
        code="TK99F1000601GCQ02000",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        start_date=BOJ_TANKAN_TIME_SERIES_START_DATE,
    ),
    "TK99F1000601GCQ03000": BojTimeSeriesSeries(
        db="CO",
        code="TK99F1000601GCQ03000",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        start_date=BOJ_TANKAN_TIME_SERIES_START_DATE,
    ),
    # Tankan Business Conditions DI — Nonmanufacturing × size (actual).
    "TK99F2000601GCQ01000": BojTimeSeriesSeries(
        db="CO",
        code="TK99F2000601GCQ01000",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        start_date=BOJ_TANKAN_TIME_SERIES_START_DATE,
    ),
    "TK99F2000601GCQ02000": BojTimeSeriesSeries(
        db="CO",
        code="TK99F2000601GCQ02000",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        start_date=BOJ_TANKAN_TIME_SERIES_START_DATE,
    ),
    "TK99F2000601GCQ03000": BojTimeSeriesSeries(
        db="CO",
        code="TK99F2000601GCQ03000",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        start_date=BOJ_TANKAN_TIME_SERIES_START_DATE,
    ),
    # Tankan Employment Conditions DI — All industries × size (actual).
    "TK99F0000608GCQ01000": BojTimeSeriesSeries(
        db="CO",
        code="TK99F0000608GCQ01000",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        start_date=BOJ_TANKAN_TIME_SERIES_START_DATE,
    ),
    "TK99F0000608GCQ02000": BojTimeSeriesSeries(
        db="CO",
        code="TK99F0000608GCQ02000",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        start_date=BOJ_TANKAN_TIME_SERIES_START_DATE,
    ),
    "TK99F0000608GCQ03000": BojTimeSeriesSeries(
        db="CO",
        code="TK99F0000608GCQ03000",
        frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        start_date=BOJ_TANKAN_TIME_SERIES_START_DATE,
    ),
}
