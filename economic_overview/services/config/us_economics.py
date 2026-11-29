"""United States source config (FRED, BEA, Census, ISM, surveys)."""

from typing import NamedTuple

# ---------------------------------------------------------------------------
# FRED (Federal Reserve of St. Louis)
# ---------------------------------------------------------------------------
"""FRED series endpoint, release calendar, and derived household / GG tickers."""

FRED_OBSERVATIONS_URL: str = "https://api.stlouisfed.org/fred/series/observations"
FRED_OBSERVATION_START: str = "2010-01-01"

# FRED release calendar API URL.
FRED_RELEASE_DATES_URL: str = "https://api.stlouisfed.org/fred/release/dates"
# Seeded indicator 'technical_name' → FRED release id (from 'fred/series/release').
FRED_RELEASE_ID_BY_TECHNICAL_NAME: dict[str, int] = {
    "Gross Domestic Product": 53,
    "Consumer Price Index": 10,
    "Advance Monthly Sales for Retail and Food Services": 9,
    "G.17 Industrial Production and Capacity Utilization": 13,
    "Employment Situation": 50,
    "Employment Situation (CPS)": 50,
    "Current Employment Statistics (CES)": 50,
    "House Price Index": 171,
    "Surveys of Consumers": 91,
    # Former GFDEBTN (Treasury Bulletin / release 80) had few future dates.
    "Z.1 Financial Accounts": 52,
    "Personal Income and Outlays": 54,
    "Personal Saving": 54,
    "PCE Price Index": 54,
    "Household Debt Service Ratios": 89,
    "U.S. International Transactions": 49,
    "BIS Effective Exchange Rate Indices": 319,
    "Credit to Non-Financial Sector": 325,
    "H.8 Assets and Liabilities of Commercial Banks in the United States": 22,
    "G.19 Consumer Credit": 14,
    "Main Economic Indicators": 300,
    "Employment Cost Index": 11,
    "Balance of Payments": 300,
    "International Reserves": 21,
    "Labour Compensation": 300,
    "Capacity Utilization": 13,
    "New Residential Construction": 97,
    "Producer Price Index": 46,
    "Manufacturers New Orders": 9,
    "Household & NPISH loans": 52,
}
# Official US Eastern wall-clock for principal FRED releases (hour, minute).
# Sources: BLS / BEA / Fed Board release conventions. Unmapped ids stay date-only
# at America/New_York midnight (no invented intraday time).
FRED_RELEASE_EASTERN_TIME_BY_RELEASE_ID: dict[int, tuple[int, int]] = {
    9: (8, 30),  # Census retail / durable goods
    10: (8, 30),  # CPI
    11: (8, 30),  # Employment Cost Index
    13: (9, 15),  # G.17 industrial production / capacity
    14: (15, 0),  # G.19 consumer credit
    22: (16, 15),  # H.8 bank balance sheet
    46: (8, 30),  # PPI
    49: (8, 30),  # International transactions
    50: (8, 30),  # Employment Situation
    52: (12, 0),  # Z.1 Financial Accounts
    53: (8, 30),  # GDP
    54: (8, 30),  # Personal Income and Outlays / PCE
    89: (12, 0),  # Household Debt Service
    91: (10, 0),  # University of Michigan Surveys of Consumers
    97: (8, 30),  # New Residential Construction
}


# US household ratios derived from FRED levels.
FRED_HH_SAVING_AMOUNT_TICKER: str = "PMSAVE"
FRED_HH_SAVING_INCOME_TICKER: str = "DSPI"
FRED_HH_SAVING_RATIO_TICKER: str = "hh_saving_ratio"
# PCECTR is discontinued on FRED; derive PCE / DSPI instead.
FRED_HH_CONSUMPTION_AMOUNT_TICKER: str = "PCE"
FRED_HH_CONSUMPTION_INCOME_TICKER: str = "DSPI"
FRED_HH_CONSUMPTION_RATIO_TICKER: str = "hh_consumption_ratio"
# Loans-only household & NPISH liabilities (aligns with Eurostat F4 / BOJ L200).
FRED_HH_DEBT_AMOUNT_TICKER: str = "HNOLL"
FRED_HH_DEBT_INCOME_TICKER: str = "DPI"
FRED_HH_DEBT_RATIO_TICKER: str = "hh_debt_ratio"
# US general-government revenue drill-down (BEA NIPA via FRED, SAAR billions).
FRED_GOVERNMENT_REVENUE_TICKER: str = "GRECPT"
FRED_GOVERNMENT_TAX_REVENUE_TICKER: str = "W054RC1Q027SBEA"
FRED_GOVERNMENT_SOCIAL_CONTRIBUTIONS_TICKER: str = "W782RC1Q027SBEA"
# Other revenue: GRECPT − current tax receipts − social insurance contributions.
FRED_GOVERNMENT_OTHER_REVENUE_TICKER: str = "gg_other_revenue"
# Z.1 S.13 consolidated general-government financial-account transactions
# (FRED BOGZ1FA37*, millions SAAR → stored billions SAAR like GRECPT / GDP).
FRED_GOVERNMENT_TOTAL_LIABILITY_TRANSACTIONS_TICKER: str = "BOGZ1FA374190005Q"
FRED_GOVERNMENT_DEBT_SECURITY_TRANSACTIONS_TICKER: str = "BOGZ1FA374122005Q"
FRED_GOVERNMENT_LOAN_TRANSACTIONS_TICKER: str = "BOGZ1FA374123005Q"
FRED_GOVERNMENT_ASSET_TRANSACTIONS_TICKER: str = "BOGZ1FA374090005Q"
# Derived US financing tickers differ from the Eurostat ones because
# 'ANNUALIZED_ABS_LEVEL_TICKERS' is keyed by ticker and these are SAAR.
FRED_GOVERNMENT_OTHER_LIABILITY_TRANSACTIONS_TICKER: str = (
    "z1_gg_other_liability_transactions"
)
FRED_GOVERNMENT_FINANCING_ACCOUNT_TICKER: str = "z1_gg_financing_account"


class FredGovernmentBreakdownResidual(NamedTuple):
    """Residual after subtracting breakdown components from a total FRED series."""

    total_ticker: str
    component_tickers: list[str]


FRED_GOVERNMENT_BREAKDOWN_RESIDUAL_BY_TICKER: dict[
    str, FredGovernmentBreakdownResidual
] = {
    FRED_GOVERNMENT_OTHER_REVENUE_TICKER: FredGovernmentBreakdownResidual(
        total_ticker=FRED_GOVERNMENT_REVENUE_TICKER,
        component_tickers=[
            FRED_GOVERNMENT_TAX_REVENUE_TICKER,
            FRED_GOVERNMENT_SOCIAL_CONTRIBUTIONS_TICKER,
        ],
    ),
    FRED_GOVERNMENT_OTHER_LIABILITY_TRANSACTIONS_TICKER: FredGovernmentBreakdownResidual(
        total_ticker=FRED_GOVERNMENT_TOTAL_LIABILITY_TRANSACTIONS_TICKER,
        component_tickers=[
            FRED_GOVERNMENT_DEBT_SECURITY_TRANSACTIONS_TICKER,
            FRED_GOVERNMENT_LOAN_TRANSACTIONS_TICKER,
        ],
    ),
    FRED_GOVERNMENT_FINANCING_ACCOUNT_TICKER: FredGovernmentBreakdownResidual(
        total_ticker=FRED_GOVERNMENT_TOTAL_LIABILITY_TRANSACTIONS_TICKER,
        component_tickers=[FRED_GOVERNMENT_ASSET_TRANSACTIONS_TICKER],
    ),
}
# HNOLL / Z.1 NFC gross fixed investment / Z.1 S.13 transactions are published
# in millions of USD; store in billions like DPI / other US printed amounts.
FRED_NFC_GROSS_FIXED_INVESTMENT_TICKER: str = "BOGZ1FA105019005Q"
FRED_VALUE_SCALE_BY_TICKER: dict[str, float] = {
    FRED_HH_DEBT_AMOUNT_TICKER: 0.001,
    FRED_NFC_GROSS_FIXED_INVESTMENT_TICKER: 0.001,
    FRED_GOVERNMENT_TOTAL_LIABILITY_TRANSACTIONS_TICKER: 0.001,
    FRED_GOVERNMENT_DEBT_SECURITY_TRANSACTIONS_TICKER: 0.001,
    FRED_GOVERNMENT_LOAN_TRANSACTIONS_TICKER: 0.001,
    FRED_GOVERNMENT_ASSET_TRANSACTIONS_TICKER: 0.001,
}
# Z.1 Table S.11.1.i.q (FRED BOGZ1FU* redistributes FA/FU codes):
# (net operating surplus + CFC) / gross value added × 100.
# NFC capital-share denominator (Z.1 gross value added for S.11).
FRED_NFC_CAPITAL_SHARE_DENOMINATOR_TICKER: str = "BOGZ1FU106902501Q"  # FA106902501
FRED_NFC_CFC_TICKER: str = "BOGZ1FU106300003Q"  # FA106300003
FRED_NFC_NOS_TICKER: str = "BOGZ1FU106402101Q"  # FA106402101
FRED_GROSS_CAPITAL_SHARE_TICKER: str = "gross_capital_share"
# Z.1 general-government consolidated gross debt ≈ debt securities + loans
# (Maastricht-style instruments; peer of Eurostat gov_10q_ggdebt / INSEE debt).
FRED_GOVERNMENT_DEBT_SECURITIES_TICKER: str = "BOGZ1FL374122005Q"
FRED_GOVERNMENT_DEBT_LOANS_TICKER: str = "BOGZ1FL374123005Q"
FRED_GOVERNMENT_DEBT_TICKER: str = "gg_debt_securities_loans"


# ---------------------------------------------------------------------------
# BEA — NIPA government expenditures by function
# ---------------------------------------------------------------------------
"""BEA API NIPA Table 3.16 (government current expenditures by function, annual)."""

BEA_API_DATA_URL: str = "https://apps.bea.gov/api/data/"

# BEA NIPA Table 3.16 — government current expenditures by function (annual).
BEA_NIPA_DATASET: str = "NIPA"
BEA_GOVERNMENT_EXPENDITURES_BY_FUNCTION_TABLE_NAME: str = "T31600"
BEA_NIPA_ANNUAL_FREQUENCY: str = "A"
BEA_NIPA_ANNUAL_YEAR: str = ",".join(str(year) for year in range(2000, 2031))
# T31600 is published in millions of dollars (UNIT_MULT=6); store billions.
BEA_NIPA_MILLIONS_TO_BILLIONS: float = 0.001
# Seed ticker → T31600 LineNumber (total government, federal + state and local).
BEA_GOVERNMENT_EXPENDITURES_LINE_BY_TICKER: dict[str, str] = {
    "bea_t31600_total": "1",
    "bea_t31600_general_public_service": "2",
    "bea_t31600_national_defense": "7",
    "bea_t31600_public_order_safety": "8",
    "bea_t31600_economic_affairs": "13",
    "bea_t31600_housing_community_services": "27",
    "bea_t31600_health": "28",
    "bea_t31600_recreation_culture": "29",
    "bea_t31600_education": "30",
    "bea_t31600_income_security": "36",
}


# ---------------------------------------------------------------------------
# Census ACS / PUMS inequality
# ---------------------------------------------------------------------------
"""ACS Gini / PUMS Palma series and release schedule."""

# US Census ACS / PUMS inequality.
CENSUS_GINI_TICKER: str = "acs_b19083"
CENSUS_PALMA_TICKER: str = "acs_pums_palma"
CENSUS_ACS_API_URL_TEMPLATE: str = "https://api.census.gov/data/{year}/acs/acs1"
CENSUS_ACS_GINI_FIRST_YEAR: int = 2010
CENSUS_PUMS_HOUSING_ZIP_URL_TEMPLATE: str = (
    "https://www2.census.gov/programs-surveys/acs/data/pums/{year}/1-Year/csv_hus.zip"
)
# PUMS housing zips are large; start with recent vintages and extend as needed.
CENSUS_PUMS_PALMA_YEARS: list[int] = [2022, 2023, 2024]

# Census ACS — annual Gini / PUMS release schedule page
# ---------------------------------------------------------------------------
"""ACS 1-year product schedule (Gini tables); PUMS often lands later / TBD."""

CENSUS_ACS_RELEASE_SCHEDULE_URL: str = (
    "https://www.census.gov/programs-surveys/acs/news/data-releases/"
    "2025/release-schedule.html"
)
# ACS public release clock is Eastern morning when Census posts a civil date.
CENSUS_ACS_EASTERN_RELEASE_HOUR: int = 12
CENSUS_ACS_EASTERN_RELEASE_MINUTE: int = 0


# ---------------------------------------------------------------------------
# University of Michigan — Surveys of Consumers
# ---------------------------------------------------------------------------
"""Michigan SCA data-archive CSV downloads (table number → Relative index)."""

MICHIGAN_SCA_DATA_ARCHIVE_URL: str = (
    "https://data.sca.isr.umich.edu/data-archive/mine.php"
)
# Usage of dict: keys are seed tickers; values are SCA table numbers on mine.php.
MICHIGAN_SCA_TABLE_BY_TICKER: dict[str, int] = {
    "sca_table_30": 30,  # Expected Change in Unemployment During the Next Year
}
# FRED release-calendar technical name (release 91) for SCA publication dates.
MICHIGAN_SCA_FRED_TECHNICAL_NAME: str = "Surveys of Consumers"

# ---------------------------------------------------------------------------
# NAHB — Housing Market Index
# ---------------------------------------------------------------------------
"""NAHB/Wells Fargo National HMI history workbook resolved from the HMI page."""

NAHB_HMI_PAGE_URL: str = (
    "https://www.nahb.org/news-and-economics/housing-economics/indices/"
    "housing-market-index"
)
NAHB_SITE_ORIGIN: str = "https://www.nahb.org"
NAHB_HMI_TICKER: str = "nahb_hmi"
NAHB_HMI_RELEASE_DATES_URL: str = (
    "https://www.nahb.org/news-and-economics/housing-economics/indices/"
    "nahb-wells-fargo-housing-market-index-release-dates"
)
# Official HMI embargo clock (NAHB release-dates page).
NAHB_HMI_EASTERN_RELEASE_HOUR: int = 10
NAHB_HMI_EASTERN_RELEASE_MINUTE: int = 0


# ---------------------------------------------------------------------------
# ISM — Manufacturing / Services PMI
# ---------------------------------------------------------------------------
"""ISM composite PMI: PR Newswire titles (recent) + forecasts.org NAPM (legacy)."""

ISM_PRNEWSWIRE_LIST_URL: str = (
    "https://www.prnewswire.com/news/institute-for-supply-management/"
)
ISM_PRNEWSWIRE_PAGE_SIZE: int = 100
ISM_PRNEWSWIRE_MAX_PAGES: int = 10
ISM_FORECASTS_NAPM_URL: str = "https://www.forecasts.org/data/data/NAPM.htm"
ISM_MANUFACTURING_PMI_TICKER: str = "ism_manufacturing_pmi"
ISM_SERVICES_PMI_TICKER: str = "ism_services_pmi"
ISM_RELEASE_CALENDAR_URL: str = (
    "https://www.ismworld.org/supply-management-news-and-reports/reports/"
    "rob-report-calendar/"
)
# Official ISM Report On Business clock (ISM release calendar).
ISM_EASTERN_RELEASE_HOUR: int = 10
ISM_EASTERN_RELEASE_MINUTE: int = 0
# Published 2026 day-of-month slots from ISM's release calendar (live HTML is
# often blocked from this host; keep the official table here, no invented days).
# Usage of dict: month number → manufacturing day / services day.
ISM_2026_RELEASE_DAY_BY_MONTH: dict[int, tuple[int, int]] = {
    1: (5, 7),
    2: (2, 4),
    3: (2, 4),
    4: (1, 6),
    5: (1, 5),
    6: (1, 3),
    7: (1, 6),
    8: (3, 5),
    9: (1, 3),
    10: (1, 5),
    11: (2, 4),
    12: (1, 3),
}


# BLS Employment Cost Index schedule (FRED release 11 often has no future rows).
# Official dates/times from https://www.bls.gov/schedule/news_release/eci.htm
# Usage of tuple: (year, month, day) release civil dates at 08:30 ET.
BLS_ECI_EASTERN_RELEASE_DATES: list[tuple[int, int, int]] = [
    (2027, 1, 29),
    (2027, 4, 30),
    (2027, 7, 30),
    (2027, 10, 29),
]
BLS_ECI_EASTERN_RELEASE_HOUR: int = 8
BLS_ECI_EASTERN_RELEASE_MINUTE: int = 30

# ---------------------------------------------------------------------------
# Conference Board — Measure of CEO Confidence
# ---------------------------------------------------------------------------
"""CEO Confidence quarters scraped from Conference Board PR Newswire releases."""

CONFERENCE_BOARD_PRNEWSWIRE_ORIGIN: str = "https://www.prnewswire.com"
CONFERENCE_BOARD_PRNEWSWIRE_LIST_URL: str = (
    f"{CONFERENCE_BOARD_PRNEWSWIRE_ORIGIN}/news/the-conference-board/"
)
CONFERENCE_BOARD_PRNEWSWIRE_PAGE_SIZE: int = 100
CONFERENCE_BOARD_PRNEWSWIRE_MAX_PAGES: int = 12
CONFERENCE_BOARD_CEO_CONFIDENCE_TICKER: str = "ceo_confidence"
CONFERENCE_BOARD_CEO_CONFIDENCE_PAGE_URL: str = (
    "https://www.conference-board.org/topics/CEO-Confidence/"
)
# PR Newswire / Conference Board CEO Confidence embargo clock.
CONFERENCE_BOARD_CEO_CONFIDENCE_EASTERN_RELEASE_HOUR: int = 6
CONFERENCE_BOARD_CEO_CONFIDENCE_EASTERN_RELEASE_MINUTE: int = 0
