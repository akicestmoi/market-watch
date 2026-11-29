"""Multi-location PMI calendars (BIS, S&P Global / Trading Economics)."""

from enum import StrEnum

# BIS statistics release calendar (FRED mirrors these series without future dates).
BIS_RELEASE_CALENDAR_API_URL: str = "https://data.bis.org/api/v0/releasecalendar"
BIS_EER_CATEGORY_NAME: str = "Effective exchange rates"
BIS_CREDIT_CATEGORY_NAME: str = "Credit to the non-financial sector"
BIS_EER_MONTHLY_RELEASE_TYPE: str = "Nominal / real monthly data"

# S&P Global PMI final-release calendar (UTC times on the public page).
SP_GLOBAL_PMI_RELEASE_DATES_URL: str = (
    "https://www.pmi.spglobal.com/Public/Release/ReleaseDates?language=en"
)


class SpGlobalPmiType(StrEnum):
    """Final S&P Global PMI release type."""

    MANUFACTURING = "manufacturing"
    SERVICES = "services"
    COMPOSITE = "composite"


# Seeded technical_name → release type.
SP_GLOBAL_PMI_TYPE_BY_TECHNICAL_NAME: dict[str, SpGlobalPmiType] = {
    "S&P Global Manufacturing PMI": SpGlobalPmiType.MANUFACTURING,
    "S&P Global Services PMI": SpGlobalPmiType.SERVICES,
    "S&P Global Composite PMI": SpGlobalPmiType.COMPOSITE,
}
# Calendar title fragment on the S&P Global release-dates page. Composite lands
# with Services, so its title still uses the Services label.
SP_GLOBAL_PMI_CALENDAR_LABEL_BY_TYPE: dict[SpGlobalPmiType, str] = {
    SpGlobalPmiType.MANUFACTURING: "Manufacturing",
    SpGlobalPmiType.SERVICES: "Services",
    SpGlobalPmiType.COMPOSITE: "Services",
}
# Manufacturing = 1st weekday; Services / Composite = 3rd weekday.
SP_GLOBAL_PMI_WEEKDAY_INDEX_BY_TYPE: dict[SpGlobalPmiType, int] = {
    SpGlobalPmiType.MANUFACTURING: 1,
    SpGlobalPmiType.SERVICES: 3,
    SpGlobalPmiType.COMPOSITE: 3,
}
# Standard final-release UTC clocks from the S&P Global PMI calendar page.
# Usage of dict: (location, PMI type) → (hour, minute) in UTC.
SP_GLOBAL_PMI_UTC_CLOCK_BY_LOCATION_AND_TYPE: dict[
    tuple[str, SpGlobalPmiType], tuple[int, int]
] = {
    ("US", SpGlobalPmiType.MANUFACTURING): (14, 45),
    ("US", SpGlobalPmiType.SERVICES): (14, 45),
    ("US", SpGlobalPmiType.COMPOSITE): (14, 45),
    ("FR", SpGlobalPmiType.MANUFACTURING): (8, 50),
    ("FR", SpGlobalPmiType.SERVICES): (8, 50),
    ("FR", SpGlobalPmiType.COMPOSITE): (8, 50),
    ("JP", SpGlobalPmiType.MANUFACTURING): (0, 30),
    ("JP", SpGlobalPmiType.SERVICES): (0, 30),
    ("JP", SpGlobalPmiType.COMPOSITE): (0, 30),
}

# ---------------------------------------------------------------------------
# Trading Economics — S&P Global PMI (Composite / Manufacturing / Services)
# ---------------------------------------------------------------------------
"""Public TE chart pages for S&P Global PMI; ~3y history without a paid API key."""

TRADING_ECONOMICS_SITE_ORIGIN: str = "https://tradingeconomics.com"
TRADING_ECONOMICS_CHARTS_API_ORIGIN: str = "https://charts-api.tradingeconomics.com"
TRADING_ECONOMICS_CHART_OBFUSCATION_KEY: str = "tradingeconomics-charts-core-api-key"
TRADING_ECONOMICS_CHART_SPAN: str = "max"
# Usage of dict: keys are seed tickers; values are TE indicator page paths.
TRADING_ECONOMICS_PMI_PATH_BY_TICKER: dict[str, str] = {
    "us_sp_composite_pmi": "/united-states/composite-pmi",
    "us_sp_manufacturing_pmi": "/united-states/manufacturing-pmi",
    "us_sp_services_pmi": "/united-states/services-pmi",
    "fr_sp_composite_pmi": "/france/composite-pmi",
    "fr_sp_manufacturing_pmi": "/france/manufacturing-pmi",
    "fr_sp_services_pmi": "/france/services-pmi",
    "jp_sp_composite_pmi": "/japan/composite-pmi",
    "jp_sp_manufacturing_pmi": "/japan/manufacturing-pmi",
    "jp_sp_services_pmi": "/japan/services-pmi",
}
