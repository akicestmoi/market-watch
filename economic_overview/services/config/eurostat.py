"""Eurostat Statistics API values, series templates, and publication calendar.

Configured series IDs match 'economic_data.json' tickers (e.g. 'namq_10_gdp').
Geo comes from the indicator 'location' (same codes as Eurostat), except our 'EU'
location uses Eurostat geo 'EA21' ('EUROSTAT_GEO_FOR_EU_LOCATION', overridable
per template via 'eu_geo' / 'eu_params'). 'dataset' is the Statistics API path
segment (may differ from 'series_id' for unit variants).
"""

from dataclasses import dataclass
from typing import Required, TypedDict

# Corporate Gross Fixed Capital Formation (BUSINESS): S.11 + S.12 GFCF from nasq_10_nf_tr.
EUROSTAT_CORPORATE_GFCF_TICKER: str = "nasq_10_nf_tr_gfcf_corp"
EUROSTAT_CORPORATE_GFCF_SECTOR_TICKERS: tuple[str, str] = (
    "nasq_10_nf_tr_gfcf_s11",
    "nasq_10_nf_tr_gfcf_s12",
)
# Net operating surplus (S.11 / B2N): Eurostat does not publish quarterly B2N for
# S.11, so we store B2A3G − P51C (NSA). For S.11, B3G is zero so B2A3G ≈ B2G and
# B2A3G − P51C ≈ B2N.
EUROSTAT_NET_OPERATING_SURPLUS_TICKER: str = "nasq_10_nf_tr_nos"
EUROSTAT_NET_OPERATING_SURPLUS_GROSS_TICKER: str = "nasq_10_nf_tr_b2a3g_nsa"
EUROSTAT_NET_OPERATING_SURPLUS_CFC_TICKER: str = "nasq_10_nf_tr_p51c_nsa"
# Real GDP Net Exports: chain-linked exports (P6) minus imports (P7). BoP
# 'bop_c6_q_gs' stays on Trade Balance under Current Account (nominal).
EUROSTAT_NET_EXPORTS_TICKER: str = "namq_10_gdp_nx"
EUROSTAT_NET_EXPORTS_EXPORT_TICKER: str = "namq_10_gdp_ex"
EUROSTAT_NET_EXPORTS_IMPORT_TICKER: str = "namq_10_gdp_im"
# General-government revenue SCA building blocks (gov_10q_ggnfa).
EUROSTAT_GG_TAX_REVENUE_TICKER: str = "gov_10q_ggnfa_taxes_sca"
EUROSTAT_GG_TAX_REVENUE_COMPONENT_TICKERS: list[str] = [
    "gov_10q_ggnfa_d2rec_sca",
    "gov_10q_ggnfa_d5rec_sca",
    "gov_10q_ggnfa_d91rec_sca",
]
EUROSTAT_GG_SOCIAL_CONTRIBUTIONS_TICKER: str = "gov_10q_ggnfa_d61rec_sca"
EUROSTAT_GG_REVENUE_SCA_TICKER: str = "gov_10q_ggnfa_revenue_sca"
EUROSTAT_GG_OTHER_REVENUE_TICKER: str = "gov_10q_ggnfa_other_revenue_sca"
# Financial-account liability residual: F − F.3 − F.4 (LIAB TRN, consolidated).
EUROSTAT_GG_OTHER_LIABILITY_TRANSACTIONS_TICKER: str = "gov_10q_ggfa_other_liab_trn"
EUROSTAT_GG_TOTAL_LIABILITY_TRANSACTIONS_TICKER: str = "gov_10q_ggfa_f_liab_trn"
EUROSTAT_GG_DEBT_SECURITY_TRANSACTIONS_TICKER: str = "gov_10q_ggfa_f3_liab_trn"
EUROSTAT_GG_LOAN_TRANSACTIONS_TICKER: str = "gov_10q_ggfa_f4_liab_trn"
EUROSTAT_GG_ASSET_TRANSACTIONS_TICKER: str = "gov_10q_ggfa_f_ass_trn"
# Financing account: Net Liabilities − Net Assets = F LIAB TRN − F ASS TRN.
EUROSTAT_GG_FINANCING_ACCOUNT_TICKER: str = "gg_financing_account"
# Real household GDHI: current-price B6G deflated by HH+NPISH FCE PD20.
EUROSTAT_NOMINAL_HH_GDHI_TICKER: str = "nasq_10_nf_tr_b6g"
EUROSTAT_HH_FCE_DEFLATOR_TICKER: str = "namq_10_gdp_p31_hh_npish_pd"
EUROSTAT_REAL_HH_GDHI_TICKER: str = "nasq_10_nf_tr_b6g_real"
# Household gross saving (B8G) and saving / adjusted GDHI ratio.
EUROSTAT_NOMINAL_HH_SAVING_TICKER: str = "nasq_10_nf_tr_b8g"
# D8net — change in pension entitlements (added to B6G for official ratios).
EUROSTAT_HH_PENSION_ADJ_TICKER: str = "nasq_10_nf_tr_d8"
EUROSTAT_HH_SAVING_RATIO_TICKER: str = "nasq_10_nf_tr_hh_saving_ratio"
# Household final consumption expenditure (P.31 ≈ ESA P.3 for S14_S15).
EUROSTAT_NOMINAL_HH_CONSUMPTION_TICKER: str = "nasq_10_nf_tr_p31"
EUROSTAT_HH_CONSUMPTION_RATIO_TICKER: str = "nasq_10_nf_tr_hh_consumption_ratio"
# Household loan liabilities (F4). EU debt *ratio* uses published ECB QSA.
EUROSTAT_NOMINAL_HH_DEBT_TICKER: str = "nasq_10_f_bs_f4_liab"
# Inequality (revenue) — Gini (ilc_di12) and Palma from ilc_di01 decile SHARE.
EUROSTAT_GINI_TICKER: str = "ilc_di12"
EUROSTAT_PALMA_TICKER: str = "ilc_di01_palma"
EUROSTAT_PALMA_TOP_DECILE_TICKER: str = "ilc_di01_d10"
EUROSTAT_PALMA_BOTTOM_DECILE_TICKERS: list[str] = [
    "ilc_di01_d1",
    "ilc_di01_d2",
    "ilc_di01_d3",
    "ilc_di01_d4",
]


class EurostatQueryParams(TypedDict, total=False):
    """Eurostat Statistics API query filters for one series (API key names)."""

    freq: Required[str]
    sinceTimePeriod: Required[str]
    unit: str
    geo: str
    coicop18: str
    na_item: str
    s_adj: str
    sector: str
    indic_bt: str
    nace_r2: str
    age: str
    sex: str
    purchase: str
    bop_item: str
    partner: str
    stk_flow: str
    currency: str
    sector10: str
    sectpart: str
    indic: str
    indic_em: str
    direct: str
    finpos: str
    lcstruct: str
    cofog99: str
    sector2: str
    co_nco: str
    quant_inc: str
    statinfo: str


class EurostatQueryParamsOverride(TypedDict, total=False):
    """Partial Eurostat query overrides merged onto a full template 'params'."""

    unit: str
    geo: str
    coicop18: str
    na_item: str
    s_adj: str
    sector: str
    indic_bt: str
    nace_r2: str
    age: str
    sex: str
    purchase: str
    bop_item: str
    partner: str
    stk_flow: str
    currency: str
    sector10: str
    sectpart: str
    indic: str
    indic_em: str
    direct: str
    finpos: str
    lcstruct: str
    cofog99: str
    sector2: str
    co_nco: str
    quant_inc: str
    statinfo: str


class _EurostatApiDefaultParams(TypedDict):
    """Default Eurostat Statistics API query args."""

    format: str
    lang: str


class EurostatTickerParams(TypedDict):
    """Resolved request ready for the Statistics API."""

    dataset: str
    params: EurostatQueryParams


@dataclass(frozen=True)
class EurostatSeriesTemplate:
    """One Eurostat series keyed by our configured series ID (seed ticker).

    Frozen dataclass: needs 'EurostatSeriesTemplate(...)'.
    Optional 'eu_geo' / 'eu_params' override the shared EU→euro-area mapping when a
    dataset only publishes under a newer EA code or different partner filter.
    """

    series_id: str
    dataset: str
    params: EurostatQueryParams
    eu_geo: str | None = None
    eu_params: EurostatQueryParamsOverride | None = None


EUROSTAT_STATISTICS_API_BASE_URL: str = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
)
EUROSTAT_API_DEFAULT_PARAMS: _EurostatApiDefaultParams = _EurostatApiDefaultParams(
    format="JSON",
    lang="en",
)
# Eurostat 'geo' for our 'EU' location (euro area, 21 members from 2026);
# other locations use their code as-is. Per-template 'eu_geo' can override.
EUROSTAT_GEO_FOR_EU_LOCATION: str = "EA21"

EUROSTAT_SERIES_TEMPLATES: list[EurostatSeriesTemplate] = [
    # HICP ECOICOP v2 monthly index 2025=100 (EU seed → geo EA21; DE/ES/IT use location).
    EurostatSeriesTemplate(
        series_id="prc_hicp_minr",
        dataset="prc_hicp_minr",
        params=EurostatQueryParams(
            freq="M",
            sinceTimePeriod="2015-01",
            unit="I25",
            coicop18="TOTAL",
        ),
    ),
    # HICP excl. energy and food (TOT_X_NRG_FOOD) — core inflation index.
    EurostatSeriesTemplate(
        series_id="prc_hicp_minr_x_nrg_food",
        dataset="prc_hicp_minr",
        params=EurostatQueryParams(
            freq="M",
            sinceTimePeriod="2010-01",
            unit="I25",
            coicop18="TOT_X_NRG_FOOD",
        ),
    ),
    # Real GDP, chain-linked volumes 2020, million euro, SCA.
    EurostatSeriesTemplate(
        series_id="namq_10_gdp",
        dataset="namq_10_gdp",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CLV20_MEUR",
            na_item="B1GQ",
            s_adj="SCA",
        ),
    ),
    # Annual real GDP growth rate (chain-linked volumes, % change on previous year).
    EurostatSeriesTemplate(
        series_id="nama_10_gdp_pch",
        dataset="nama_10_gdp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="CLV_PCH_PRE",
            na_item="B1GQ",
        ),
    ),
    # Nominal GDP, current prices, million euro, SCA (hidden % of GDP denominator).
    EurostatSeriesTemplate(
        series_id="namq_10_gdp_cp",
        dataset="namq_10_gdp",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CP_MEUR",
            na_item="B1GQ",
            s_adj="SCA",
        ),
    ),
    # General government consolidated gross debt, million euro (vsGDP in UI).
    EurostatSeriesTemplate(
        series_id="gov_10q_ggdebt_mio",
        dataset="gov_10q_ggdebt",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="GD",
            sector="S13",
        ),
    ),
    # Industrial production volume index (2021=100), SCA.
    EurostatSeriesTemplate(
        series_id="sts_inpr_m",
        dataset="sts_inpr_m",
        params=EurostatQueryParams(
            freq="M",
            sinceTimePeriod="2015-01",
            unit="I21",
            indic_bt="PRD",
            nace_r2="B-D",
            s_adj="SCA",
        ),
    ),
    # Retail trade volume of sales index (2021=100), SCA.
    EurostatSeriesTemplate(
        series_id="sts_trtu_m",
        dataset="sts_trtu_m",
        params=EurostatQueryParams(
            freq="M",
            sinceTimePeriod="2015-01",
            unit="I21",
            indic_bt="VOL_SLS",
            nace_r2="G47",
            s_adj="SCA",
        ),
    ),
    # Retail trade net turnover / value index (2021=100), SCA.
    EurostatSeriesTemplate(
        series_id="sts_trtu_m_nettur",
        dataset="sts_trtu_m",
        params=EurostatQueryParams(
            freq="M",
            sinceTimePeriod="2015-01",
            unit="I21",
            indic_bt="NETTUR",
            nace_r2="G47",
            s_adj="SCA",
        ),
    ),
    # Unemployment rate, % of active population, SA.
    EurostatSeriesTemplate(
        series_id="une_rt_m",
        dataset="une_rt_m",
        params=EurostatQueryParams(
            freq="M",
            sinceTimePeriod="2015-01",
            unit="PC_ACT",
            s_adj="SA",
            age="TOTAL",
            sex="T",
        ),
    ),
    # Total employment (resident LFS concept), thousand persons, SA.
    EurostatSeriesTemplate(
        series_id="lfsi_emp_q",
        dataset="lfsi_emp_q",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="THS_PER",
            s_adj="SA",
            sex="T",
            age="Y15-74",
            indic_em="EMP_LFS",
        ),
    ),
    # Existing-dwellings house price index, 2015=100, quarterly.
    EurostatSeriesTemplate(
        series_id="prc_hpi_q",
        dataset="prc_hpi_q",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="I15_Q",
            purchase="DW_EXST",
        ),
    ),
    # Gross capital share of non-financial corporations (B2G_B3G / B1G × 100).
    EurostatSeriesTemplate(
        series_id="nasq_10_ki_gross_capital_share",
        dataset="nasq_10_ki",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="PC",
            s_adj="NSA",
            sector="S11",
            na_item="B2G_B3G_RAT_S11",
        ),
    ),
    # Industrial capacity utilisation (%), European Commission BCS.
    EurostatSeriesTemplate(
        series_id="ei_bsin_q_r2_icu",
        dataset="ei_bsin_q_r2",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            indic="BS-ICU-PC",
            s_adj="SA",
        ),
    ),
    # Current-account balance, % of GDP (annual MIP tip table).
    EurostatSeriesTemplate(
        series_id="tipsbp20_ca_pct",
        dataset="tipsbp20",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="PC_GDP",
            bop_item="CA",
            partner="WRL_REST",
            stk_flow="BAL",
            sector10="S1",
            sectpart="S1",
            s_adj="NSA",
        ),
        eu_params=EurostatQueryParamsOverride(partner="EXT_EA21"),
    ),
    # GDP components — household consumption (chain-linked volumes).
    EurostatSeriesTemplate(
        series_id="namq_10_gdp_hh",
        dataset="namq_10_gdp",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CLV20_MEUR",
            na_item="P31_S14",
            s_adj="SCA",
        ),
    ),
    # GDP components — government consumption.
    EurostatSeriesTemplate(
        series_id="namq_10_gdp_gov",
        dataset="namq_10_gdp",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CLV20_MEUR",
            na_item="P3_S13",
            s_adj="SCA",
        ),
    ),
    # GDP components — GFCF (Macro Business Investment; all-economy).
    EurostatSeriesTemplate(
        series_id="namq_10_gdp_gfcf",
        dataset="namq_10_gdp",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CLV20_MEUR",
            na_item="P51G",
            s_adj="SCA",
        ),
    ),
    # Corporate GFCF — non-financial corporations (S.11), current prices.
    # Seed ticker 'nasq_10_nf_tr_gfcf_corp' sums this with S.12 (see eurostat scraper).
    EurostatSeriesTemplate(
        series_id="nasq_10_nf_tr_gfcf_s11",
        dataset="nasq_10_nf_tr",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CP_MEUR",
            sector="S11",
            na_item="P51G",
            s_adj="NSA",
            direct="PAID",
        ),
    ),
    # Corporate GFCF — financial corporations (S.12), current prices.
    EurostatSeriesTemplate(
        series_id="nasq_10_nf_tr_gfcf_s12",
        dataset="nasq_10_nf_tr",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CP_MEUR",
            sector="S12",
            na_item="P51G",
            s_adj="NSA",
            direct="PAID",
        ),
    ),
    # GDP components — exports of goods and services.
    EurostatSeriesTemplate(
        series_id="namq_10_gdp_ex",
        dataset="namq_10_gdp",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CLV20_MEUR",
            na_item="P6",
            s_adj="SCA",
        ),
    ),
    # GDP components — imports of goods and services.
    EurostatSeriesTemplate(
        series_id="namq_10_gdp_im",
        dataset="namq_10_gdp",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CLV20_MEUR",
            na_item="P7",
            s_adj="SCA",
        ),
    ),
    # Current account balance, million euro (quarterly BoP).
    EurostatSeriesTemplate(
        series_id="bop_c6_q_ca",
        dataset="bop_c6_q",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            bop_item="CA",
            partner="WRL_REST",
            stk_flow="BAL",
            currency="MIO_EUR",
            sector10="S1",
            sectpart="S1",
        ),
    ),
    # Goods + services trade balance (BoP), million euro — Current Account component.
    EurostatSeriesTemplate(
        series_id="bop_c6_q_gs",
        dataset="bop_c6_q",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            bop_item="GS",
            partner="WRL_REST",
            stk_flow="BAL",
            currency="MIO_EUR",
            sector10="S1",
            sectpart="S1",
        ),
    ),
    # Primary income balance (BoP), million euro.
    EurostatSeriesTemplate(
        series_id="bop_c6_q_in1",
        dataset="bop_c6_q",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            bop_item="IN1",
            partner="WRL_REST",
            stk_flow="BAL",
            currency="MIO_EUR",
            sector10="S1",
            sectpart="S1",
        ),
    ),
    # Secondary income balance (BoP), million euro.
    EurostatSeriesTemplate(
        series_id="bop_c6_q_in2",
        dataset="bop_c6_q",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            bop_item="IN2",
            partner="WRL_REST",
            stk_flow="BAL",
            currency="MIO_EUR",
            sector10="S1",
            sectpart="S1",
        ),
    ),
    # Quarterly general-government non-financial accounts (gov_10q_ggnfa).
    # Internal tickers are aliases into one dataset: sector=S13, unit=MIO_EUR,
    # s_adj=NSA, na_item = B9 / TR / TE / D41PAY (ESA D.41p interest payable).
    EurostatSeriesTemplate(
        series_id="gov_10q_ggnfa_balance",
        dataset="gov_10q_ggnfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="B9",
            sector="S13",
            s_adj="NSA",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10q_ggnfa_revenue",
        dataset="gov_10q_ggnfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="TR",
            sector="S13",
            s_adj="NSA",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10q_ggnfa_expenditure",
        dataset="gov_10q_ggnfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            s_adj="NSA",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10q_ggnfa_interest_mio",
        dataset="gov_10q_ggnfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="D41PAY",
            sector="S13",
            s_adj="NSA",
        ),
    ),
    # Seasonally adjusted revenue building blocks (SCA) for FR tax / social /
    # other drill-down. Taxes = D2REC + D5REC + D91REC; Other = TR − taxes − D61.
    EurostatSeriesTemplate(
        series_id="gov_10q_ggnfa_revenue_sca",
        dataset="gov_10q_ggnfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="TR",
            sector="S13",
            s_adj="SCA",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10q_ggnfa_d2rec_sca",
        dataset="gov_10q_ggnfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="D2REC",
            sector="S13",
            s_adj="SCA",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10q_ggnfa_d5rec_sca",
        dataset="gov_10q_ggnfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="D5REC",
            sector="S13",
            s_adj="SCA",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10q_ggnfa_d91rec_sca",
        dataset="gov_10q_ggnfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="D91REC",
            sector="S13",
            s_adj="SCA",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10q_ggnfa_d61rec_sca",
        dataset="gov_10q_ggnfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="D61REC",
            sector="S13",
            s_adj="SCA",
        ),
    ),
    # Annual COFOG expenditure by function (Table 3.301 / gov_10a_exp), S.13.
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_total",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="TOTAL",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_gf01",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="GF01",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_gf02",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="GF02",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_gf03",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="GF03",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_gf04",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="GF04",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_gf05",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="GF05",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_gf06",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="GF06",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_gf07",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="GF07",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_gf08",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="GF08",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_gf09",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="GF09",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10a_exp_gf10",
        dataset="gov_10a_exp",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            unit="MIO_EUR",
            na_item="TE",
            sector="S13",
            cofog99="GF10",
        ),
    ),
    # Quarterly general-government financial accounts (gov_10q_ggfa), consolidated.
    EurostatSeriesTemplate(
        series_id="gov_10q_ggfa_f_liab_trn",
        dataset="gov_10q_ggfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="F",
            sector="S13",
            finpos="LIAB",
            stk_flow="TRN",
            sector2="S1_S2",
            co_nco="CO",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10q_ggfa_f3_liab_trn",
        dataset="gov_10q_ggfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="F3",
            sector="S13",
            finpos="LIAB",
            stk_flow="TRN",
            sector2="S1_S2",
            co_nco="CO",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10q_ggfa_f4_liab_trn",
        dataset="gov_10q_ggfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="F4",
            sector="S13",
            finpos="LIAB",
            stk_flow="TRN",
            sector2="S1_S2",
            co_nco="CO",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="gov_10q_ggfa_f_ass_trn",
        dataset="gov_10q_ggfa",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            na_item="F",
            sector="S13",
            finpos="ASS",
            stk_flow="TRN",
            sector2="S1_S2",
            co_nco="CO",
        ),
    ),
    # Persons employed (domestic concept), thousands.
    EurostatSeriesTemplate(
        series_id="namq_10_pe",
        dataset="namq_10_pe",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="THS_PER",
            na_item="EMP_DC",
            s_adj="SCA",
        ),
    ),
    # NFC operating surplus gross (B2A3G≈B2G for S.11) — NSA component of NOS.
    EurostatSeriesTemplate(
        series_id="nasq_10_nf_tr_b2a3g_nsa",
        dataset="nasq_10_nf_tr",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CP_MEUR",
            sector="S11",
            na_item="B2A3G",
            s_adj="NSA",
            direct="PAID",
        ),
    ),
    # NFC consumption of fixed capital — NSA component of NOS.
    EurostatSeriesTemplate(
        series_id="nasq_10_nf_tr_p51c_nsa",
        dataset="nasq_10_nf_tr",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CP_MEUR",
            sector="S11",
            na_item="P51C",
            s_adj="NSA",
            direct="PAID",
        ),
    ),
    # Household + NPISH gross disposable income (B6G), million euro, SCA.
    EurostatSeriesTemplate(
        series_id="nasq_10_nf_tr_b6g",
        dataset="nasq_10_nf_tr",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CP_MEUR",
            sector="S14_S15",
            na_item="B6G",
            s_adj="SCA",
            direct="RECV",
        ),
    ),
    # Household + NPISH gross saving (B8G), million euro, SCA.
    EurostatSeriesTemplate(
        series_id="nasq_10_nf_tr_b8g",
        dataset="nasq_10_nf_tr",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CP_MEUR",
            sector="S14_S15",
            na_item="B8G",
            s_adj="SCA",
            direct="RECV",
        ),
    ),
    # HH+NPISH adjustment for change in pension entitlements (D8), million euro.
    EurostatSeriesTemplate(
        series_id="nasq_10_nf_tr_d8",
        dataset="nasq_10_nf_tr",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CP_MEUR",
            sector="S14_S15",
            na_item="D8",
            s_adj="SCA",
            direct="RECV",
        ),
    ),
    # HH+NPISH final consumption expenditure (P.31), million euro, SCA.
    EurostatSeriesTemplate(
        series_id="nasq_10_nf_tr_p31",
        dataset="nasq_10_nf_tr",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="CP_MEUR",
            sector="S14_S15",
            na_item="P31",
            s_adj="SCA",
            direct="PAID",
        ),
    ),
    # Household + NPISH loan liabilities (F4), million euro.
    EurostatSeriesTemplate(
        series_id="nasq_10_f_bs_f4_liab",
        dataset="nasq_10_f_bs",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="MIO_EUR",
            sector="S14_S15",
            na_item="F4",
            finpos="LIAB",
        ),
    ),
    # HH+NPISH final consumption expenditure implicit deflator (2020=100).
    EurostatSeriesTemplate(
        series_id="namq_10_gdp_p31_hh_npish_pd",
        dataset="namq_10_gdp",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="PD20_EUR",
            na_item="P31_S14_S15",
            s_adj="SCA",
        ),
    ),
    # Domestic producer prices, industry excl. construction (NACE B-E36), 2021=100.
    EurostatSeriesTemplate(
        series_id="sts_inppd_m",
        dataset="sts_inppd_m",
        params=EurostatQueryParams(
            freq="M",
            sinceTimePeriod="2010-01",
            unit="I21",
            indic_bt="PRC_PRR_DOM",
            nace_r2="B-E36",
            s_adj="NSA",
        ),
    ),
    # Domestic industrial PPI excl. energy MIG (mining + manufacturing).
    EurostatSeriesTemplate(
        series_id="sts_inppd_m_x_mig_nrg",
        dataset="sts_inppd_m",
        params=EurostatQueryParams(
            freq="M",
            sinceTimePeriod="2015-01",
            unit="I21",
            indic_bt="PRC_PRR_DOM",
            nace_r2="B_C_X_MIG_NRG",
            s_adj="NSA",
        ),
    ),
    # Labour cost index, wages and salaries.
    EurostatSeriesTemplate(
        series_id="lc_lci_r2_q",
        dataset="lc_lci_r2_q",
        params=EurostatQueryParams(
            freq="Q",
            sinceTimePeriod="2010-Q1",
            unit="I20",
            nace_r2="B-S",
            s_adj="SCA",
            lcstruct="D11",
        ),
    ),
    # Gini coefficient of equivalised disposable income (0–100), all ages.
    EurostatSeriesTemplate(
        series_id="ilc_di12",
        dataset="ilc_di12",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            age="TOTAL",
            statinfo="GINI_HND",
        ),
    ),
    # Income decile shares of equivalised disposable income (Palma inputs).
    EurostatSeriesTemplate(
        series_id="ilc_di01_d1",
        dataset="ilc_di01",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            quant_inc="D1",
            statinfo="SHARE",
            unit="EUR",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="ilc_di01_d2",
        dataset="ilc_di01",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            quant_inc="D2",
            statinfo="SHARE",
            unit="EUR",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="ilc_di01_d3",
        dataset="ilc_di01",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            quant_inc="D3",
            statinfo="SHARE",
            unit="EUR",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="ilc_di01_d4",
        dataset="ilc_di01",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            quant_inc="D4",
            statinfo="SHARE",
            unit="EUR",
        ),
    ),
    EurostatSeriesTemplate(
        series_id="ilc_di01_d10",
        dataset="ilc_di01",
        params=EurostatQueryParams(
            freq="A",
            sinceTimePeriod="2010",
            quant_inc="D10",
            statinfo="SHARE",
            unit="EUR",
        ),
    ),
]

# Seed tickers whose stored values are not seasonally adjusted. Built from
# Eurostat templates with 's_adj=NSA', plus the combined corporate-GFCF seed
# ticker (S11 + S12). All other infra-annual recap series are treated as SA.
NON_SEASONALLY_ADJUSTED_TICKERS: frozenset[str] = frozenset(
    {
        *(
            template.series_id
            for template in EUROSTAT_SERIES_TEMPLATES
            if template.params.get("s_adj") == "NSA"
        ),
        "nasq_10_nf_tr_gfcf_corp",
        "nasq_10_nf_tr_nos",
        # Core CPI indexes that are not seasonally adjusted.
        "011814035",  # INSEE CPI excl. energy (NSA)
        "0703010601010090040",  # Japan core-core CPI (NSA)
        # BIS credit to NFC via FRED (end-of-quarter stocks / % of GDP).
        "CRDQUSANABIS",
        "CRDQJPANABIS",
        "CRDQFRANABIS",
        "CRDQDEANABIS",
        "CRDQESANABIS",
        "CRDQITANABIS",
        "QUSNAM770A",
        "QFRNAM770A",
        "QDENAM770A",
        "QESNAM770A",
        "QITNAM770A",
        "QJPNAM770A",
        # US manufacturing PPI (industry index is NSA on FRED).
        "PCUOMFGOMFG",
        # US final-demand PPI less energy (NSA on FRED).
        "WPUFD49107",
        # France INSEE industrial PPI excl. energy (French market).
        "010764315",
        # Japan BOJ Corporate Goods / Services Producer Price Indexes.
        "PRCG20_2200000000",
        "PRCS20_5200000000",
    }
)

# Eurostat publication schedule API URL.
EUROSTAT_PUBLICATION_SCHEDULE_URL: str = (
    "https://ec.europa.eu/eurostat/o/calendars/eventsJson"
)
# FullCalendar feed is range-bounded; ~13 months covers monthly euro-indicators.
EUROSTAT_PUBLICATION_LOOKAHEAD_DAYS: int = 400

# Seeded 'technical_name' → Eurostat release-calendar event title when they differ.
EUROSTAT_CALENDAR_TITLE_BY_TECHNICAL_NAME: dict[str, str] = {
    "Domestic producer prices": "Industrial producer prices, domestic market",
    "Retail trade turnover": "Retail trade",
    # Country STS volume releases follow the recurring 'Retail trade' slots;
    # the 'volume index overview' title is a one-off that drops off the window.
    "Retail trade volume": "Retail trade",
    "Gross Domestic Product": "GDP main aggregates and employment",
    "Quarterly national accounts": "GDP main aggregates and employment",
    "GDP and main aggregates": "GDP main aggregates and employment",
    "Employment": "GDP main aggregates and employment",
    "Quarterly employment and labour force": "Labour force survey - data",
    "Quarterly non-financial accounts for general government": (
        "Quarterly government deficit"
    ),
    "Quarterly sector accounts": (
        "First release sector accounts (households and businesses)"
    ),
    "Business and consumer surveys": (
        "Economic Sentiment Indicator & Business and Consumer Survey results"
    ),
    "Non-financial corporations": (
        "First release sector accounts (households and businesses)"
    ),
    "Non-financial transactions — corporate GFCF": (
        "First release sector accounts (households and businesses)"
    ),
    "General government total liability transactions (F LIAB TRN)": (
        "Quarterly government deficit"
    ),
    "General government total asset transactions (F ASS TRN)": (
        "Quarterly government deficit"
    ),
    "General government debt-security liability transactions (F.3)": (
        "Quarterly government deficit"
    ),
    "General government loan liability transactions (F.4)": (
        "Quarterly government deficit"
    ),
    "General government social contributions received (D.61)": (
        "Quarterly government deficit"
    ),
    "General government expenditure by function (TOTAL)": (
        "General government deficit and debt"
    ),
    "General government expenditure by function (GF01)": (
        "General government deficit and debt"
    ),
    "General government expenditure by function (GF02)": (
        "General government deficit and debt"
    ),
    "General government expenditure by function (GF03)": (
        "General government deficit and debt"
    ),
    "General government expenditure by function (GF04)": (
        "General government deficit and debt"
    ),
    "General government expenditure by function (GF05)": (
        "General government deficit and debt"
    ),
    "General government expenditure by function (GF06)": (
        "General government deficit and debt"
    ),
    "General government expenditure by function (GF07)": (
        "General government deficit and debt"
    ),
    "General government expenditure by function (GF08)": (
        "General government deficit and debt"
    ),
    "General government expenditure by function (GF09)": (
        "General government deficit and debt"
    ),
    "General government expenditure by function (GF10)": (
        "General government deficit and debt"
    ),
}
