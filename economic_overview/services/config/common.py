"""Static URLs, dataset templates, and ticker maps for economic ingestion / schedules."""

from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)

ECONOMIC_DATA_JSON: str = "economic_overview/data_sources/economic_data.json"

# How many newest scraped periods to re-upsert on the weekly lookback reingest.
ECONOMIC_DATA_LOOKBACK_PERIODS_BY_FREQUENCY: dict[
    EconomicPublicationFrequencyChoices, int
] = {
    EconomicPublicationFrequencyChoices.MONTHLY: 6,
    EconomicPublicationFrequencyChoices.QUARTERLY: 2,
    EconomicPublicationFrequencyChoices.ANNUAL: 2,
}

# Series labels that offer vsGDP (outstanding / matching-price-basis GDP).
# Former separate '(% of GDP)' twin rows — default_mode is vsGDP in the catalog.
VS_GDP_SERIES_LABELS: frozenset[str] = frozenset(
    {
        "Current Account",
        "Trade Balance",
        "Primary Income Balance",
        "Secondary Income Balance",
        "Government Budget Balance",
        "Government Debt",
        "Government Expenditure",
        "Government Interest Expenditure",
        "Government Revenue",
        "Annual Government Expenditures",
        "Government Financing Account",
        "Net Liabilities",
        "Net Assets",
        "Acquisition of Financial Assets",
        "Net Debt Securities",
        "Gross New Borrowing",
        "Principal Repayments",
        "Net Loan Borrowing",
        "Other Liability Transactions",
    }
)

# Printed levels at current prices (vsGDP / bubble use Nominal GDP).
NOMINAL_PRICE_BASIS_SERIES_LABELS: frozenset[str] = frozenset(
    {
        "Nominal GDP",
        "Current Account",
        "Trade Balance",
        "Primary Income Balance",
        "Secondary Income Balance",
        "Government Budget Balance",
        "Government Debt",
        "Government Expenditure",
        "Government Interest Expenditure",
        "Government Revenue",
        "Annual Government Expenditures",
        "Government Financing Account",
        "Net Liabilities",
        "Net Assets",
        "Acquisition of Financial Assets",
        "Net Debt Securities",
        "Gross New Borrowing",
        "Principal Repayments",
        "Net Loan Borrowing",
        "Other Liability Transactions",
        "Foreign Exchange Reserves",
        "Nominal Disposable Household Income",
        "Nominal Household Consumption",
        "Nominal Household Saving",
        "Nominal Household Debt",
        "Corporate Debt",
        "Net Operating Surplus",
        "Government Budget Balance",
        "Retail Sales",
    }
)

# Printed levels in volume / chain-linked / constant prices (vsGDP / Rel use Real GDP).
REAL_PRICE_BASIS_SERIES_LABELS: frozenset[str] = frozenset(
    {
        "Real GDP",
        "Household Consumption",
        "Government Consumption",
        "Business Investment",
        "Net Exports",
        "Exports",
        "Imports",
        "Real Disposable Household Income",
        "Estimated Annual GDP Growth",
        "Real Retail Sales",
    }
)

# Recap-only derived annual GDP growth (Current = trailing-4Q estimate,
# Previous = sourced national annual growth). Estimate is not scraped.
ANNUAL_GDP_GROWTH_SERIES_LABEL: str = "Estimated Annual GDP Growth"
ANNUAL_GDP_GROWTH_TICKER: str = "derived_annual_gdp_growth"
# Hidden annual series feeding Estimated Annual GDP Growth 'Previous'.
REALIZED_ANNUAL_GDP_GROWTH_SERIES_LABEL: str = "Realized Annual GDP Growth"
# US BEA annual real GDP % change (via FRED); same release as Real GDP.
US_REALIZED_ANNUAL_GDP_GROWTH_TICKER: str = "A191RL1A225NBEA"
# FR INSEE annual national accounts GDP volume growth.
FR_REALIZED_ANNUAL_GDP_GROWTH_TICKER: str = "011779995"
# Eurostat annual real GDP % change vs previous year (DE / ES / IT).
EUROSTAT_REALIZED_ANNUAL_GDP_GROWTH_TICKER: str = "nama_10_gdp_pch"
# Japan: no separate annual scrape — recap derives Previous from Real GDP.
JP_REALIZED_ANNUAL_GDP_GROWTH_TICKER: str = "derived_jp_calendar_year_gdp_growth"

# Seeded tickers with no upstream scrape (derived in recap / charts only).
# Empty-ticker stubs are skipped separately in data ingestion.
INDICATOR_TICKERS_TO_SKIP_DURING_INGEST: frozenset[str] = frozenset(
    {
        ANNUAL_GDP_GROWTH_TICKER,
        JP_REALIZED_ANNUAL_GDP_GROWTH_TICKER,
    }
)

# Tickers whose stored printed level is an annualized rate (US BEA SAAR, JP CAO
# annualized SA), not the raw period sum. FR / Eurostat GDP stacks are period
# levels and are intentionally absent.
ANNUALIZED_ABS_LEVEL_TICKERS: frozenset[str] = frozenset(
    {
        # United States — FRED / BEA SAAR amounts
        "GDPC1",
        "GDP",
        "PCECC96",
        "GCEC1",
        "GPDIC1",
        "EXPGSC1",
        "IMPGSC1",
        "NETEXP",
        "BOGZ1FA105019005Q",
        # IEABC / IEABCGS / IEABCPI / IEABCSI are BoP period flows (M$, SA),
        # not SAAR — intentionally absent.
        "AD01RC1Q027SBEA",
        "GRECPT",
        "W054RC1Q027SBEA",
        "W782RC1Q027SBEA",
        "gg_other_revenue",
        "GEXPND",
        "A180RC1Q027SBEA",
        # Z.1 S.13 financial-account transactions (SAAR) and their derivations.
        "BOGZ1FA374190005Q",
        "BOGZ1FA374122005Q",
        "BOGZ1FA374123005Q",
        "BOGZ1FA374090005Q",
        "z1_gg_other_liability_transactions",
        "z1_gg_financing_account",
        "W326RC1Q027SBEA",
        "DPI",
        "DPIC96",
        "PCE",
        "PMSAVE",
        # Japan — Cabinet Office annualized SA amounts
        "gaku-jk",
        "gaku-jk-hh",
        "gaku-jk-gov",
        "gaku-jk-pni",
        "gaku-jk-ex",
        "gaku-jk-im",
        "gaku-jk-nx",
        "gaku-mk",
        "kakei_nominal_di",
        "kakei_nominal_saving",
        "kakei_nominal_consumption",
        "kakei_real_di",
    }
)
