"""ECB, WID, IMF, and OECD series config."""

from typing import NamedTuple, NotRequired, TypedDict

from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)

# ---------------------------------------------------------------------------
# ECB Data Portal (SDMX 2.1)
# ---------------------------------------------------------------------------
"""ECB QSA household debt-to-income and DWA wealth-distribution series."""


class EcbSeriesConfig(NamedTuple):
    """One ECB SDMX series: dataflow, key template, and optional Q4→annual keep."""

    dataflow: str
    series_key_template: str
    # When true, keep only Q4 observations and store them as calendar-year points.
    keep_q4_as_annual: bool = False


ECB_SDMX_DATA_URL_TEMPLATE: str = (
    "https://data-api.ecb.europa.eu/service/data/{dataflow}/{series_key}"
)
ECB_QSA_DATAFLOW: str = "QSA"
ECB_DWA_DATAFLOW: str = "DWA"
# Our 'EU' location → euro-area fixed composition code used in QSA keys.
ECB_REF_AREA_FOR_EU_LOCATION: str = "I9"
ECB_DWA_WEALTH_GINI_TICKER: str = "ecb_dwa_wealth_gini"
ECB_DWA_TOP10_WEALTH_SHARE_TICKER: str = "ecb_dwa_top10_wealth_share"
# Ticker → SDMX series; '{ref_area}' is filled from indicator location.
ECB_SERIES_BY_TICKER: dict[str, EcbSeriesConfig] = {
    # Household loans outstanding ÷ gross disposable income (annualised), %.
    "qsa_hh_loans_to_gdi": EcbSeriesConfig(
        dataflow=ECB_QSA_DATAFLOW,
        series_key_template=(
            "Q.N.{ref_area}.W0.S1M.S1.N.L.LE.F4.T._Z.XDC_R_B6G_CY._T.S.V.N._T"
        ),
    ),
    ECB_DWA_WEALTH_GINI_TICKER: EcbSeriesConfig(
        dataflow=ECB_DWA_DATAFLOW,
        series_key_template="Q.{ref_area}.S14._Z._Z.NWA._Z.GI.S.N",
        keep_q4_as_annual=True,
    ),
    ECB_DWA_TOP10_WEALTH_SHARE_TICKER: EcbSeriesConfig(
        dataflow=ECB_DWA_DATAFLOW,
        series_key_template="Q.{ref_area}.S14._Z._Z.NWA.T10.PT.S.N",
        keep_q4_as_annual=True,
    ),
}
ECB_HTTP_MAX_ATTEMPTS: int = 3

# ---------------------------------------------------------------------------
# World Inequality Database (WID)
# ---------------------------------------------------------------------------
"""WID bulk country CSV — net personal wealth Gini and top-10 share."""


class WidSeriesConfig(NamedTuple):
    """One WID bulk-CSV series: variable code, percentile, and value scale."""

    variable: str
    percentile: str
    # Multiply scraped levels when the source unit differs from our stored scale.
    value_scale: float


WID_BULK_CSV_URL_TEMPLATE: str = (
    "https://wid.world/bulk_download/WID_data_{country_code}.csv"
)
WID_WEALTH_GINI_TICKER: str = "wid_wealth_gini"
WID_TOP10_WEALTH_SHARE_TICKER: str = "wid_top10_wealth_share"
# WID publishes 0–1 shares / Gini; store ×100 to match ECB DWA 0–100 scales.
WID_SERIES_BY_TICKER: dict[str, WidSeriesConfig] = {
    WID_WEALTH_GINI_TICKER: WidSeriesConfig(
        variable="ghweal992j",
        percentile="p0p100",
        value_scale=100.0,
    ),
    WID_TOP10_WEALTH_SHARE_TICKER: WidSeriesConfig(
        variable="shweal992j",
        percentile="p90p100",
        value_scale=100.0,
    ),
}


# ---------------------------------------------------------------------------
# IMF (DataMapper + SDMX)
# ---------------------------------------------------------------------------
"""IMF Fiscal Monitor / WEO via DataMapper; international liquidity via SDMX 3.0."""

IMF_DATAMAPPER_INDICATOR_URL_TEMPLATE: str = (
    "https://www.imf.org/external/datamapper/api/v1/{indicator}"
)
# Seed location code → IMF area / COUNTRY code (ISO alpha-3; DataMapper uses
# 'EURO' for the euro-area aggregate).
IMF_AREA_CODE_BY_LOCATION: dict[str, str] = {
    "US": "USA",
    "FR": "FRA",
    "JP": "JPN",
    "DE": "DEU",
    "ES": "ESP",
    "IT": "ITA",
    "EU": "EURO",
}
# Primary net lending / borrowing (primary balance), % of GDP.
IMF_PRIMARY_BALANCE_TICKER: str = "GGXONLB_G01_GDP_PT"

# International Liquidity (IL): total reserves excluding gold, USD, monthly.
# Same concept as discontinued FRED 'TRESEG*M052N' redistributions of IMF IFS.
IMF_FX_RESERVES_TICKER: str = "RXF11_REVS"
IMF_SDMX_IL_DATA_URL_TEMPLATE: str = (
    "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/IL/+/"
    "{ref_area}.{indicator}.USD.M"
)
IMF_SDMX_IL_START_PERIOD: str = "1990-01"


# ---------------------------------------------------------------------------
# OECD (SDMX)
# ---------------------------------------------------------------------------
"""OECD Economic Outlook and Short-Term Economic Statistics SDMX APIs."""

OECD_EO_SDMX_DATA_URL_TEMPLATE: str = (
    "https://sdmx.oecd.org/public/rest/data/OECD.ECO.MAD,DSD_EO@DF_EO/"
    "{ref_area}.{measure}.A"
)
# Production / sales / orders (MEI-style short-term indicators).
OECD_INDSERV_SDMX_DATA_URL_TEMPLATE: str = (
    "https://sdmx.oecd.org/public/rest/data/"
    "OECD.SDD.STES,DSD_STES@DF_INDSERV/{series_key}"
)
# Seed location code → OECD REF_AREA dimension.
OECD_REF_AREA_BY_LOCATION: dict[str, str] = {
    "US": "USA",
    "FR": "FRA",
    "JP": "JPN",
    "DE": "DEU",
    "ES": "ESP",
    "IT": "ITA",
}
# Output gap as a percent of potential GDP (Economic Outlook measure GAP).
OECD_OUTPUT_GAP_TICKER: str = "eo_gap"
OECD_OUTPUT_GAP_MEASURE: str = "GAP"
OECD_SDMX_START_PERIOD: str = "1990"
OECD_SDMX_MONTHLY_START_PERIOD: str = "2010-01"
# Japan retail trade volume excl. motor vehicles (G47), index 2015=100, SCA.
OECD_JP_RETAIL_VOLUME_TICKER: str = "JPN.M.TOVM.IX.G47.Y._Z._Z.N"


class OecdSeriesConfig(TypedDict):
    """OECD SDMX series: URL template, frequency, and key-building fields."""

    url_template: str
    frequency: EconomicPublicationFrequencyChoices
    start_period: str
    # Economic Outlook keys use '{ref_area}.{measure}.A'.
    measure: NotRequired[str]
    # INDSERV / fixed-key series; may include '{ref_area}' or be a full key.
    series_key_template: NotRequired[str]
    # Optional DBnomics mirror URL when the OECD SDMX dataflow is unavailable.
    fallback_url_template: NotRequired[str]


OECD_SERIES_BY_TICKER: dict[str, OecdSeriesConfig] = {
    OECD_OUTPUT_GAP_TICKER: OecdSeriesConfig(
        measure=OECD_OUTPUT_GAP_MEASURE,
        url_template=OECD_EO_SDMX_DATA_URL_TEMPLATE,
        frequency=EconomicPublicationFrequencyChoices.ANNUAL,
        start_period=OECD_SDMX_START_PERIOD,
    ),
    OECD_JP_RETAIL_VOLUME_TICKER: OecdSeriesConfig(
        url_template=OECD_INDSERV_SDMX_DATA_URL_TEMPLATE,
        series_key_template=OECD_JP_RETAIL_VOLUME_TICKER,
        frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        start_period=OECD_SDMX_MONTHLY_START_PERIOD,
    ),
}
