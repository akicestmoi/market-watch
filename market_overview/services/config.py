"""Static URLs and location lists for market price / holiday services."""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from core.models import LocationChoices
from market_overview.models.common import EquityIndexChoices

# ---------------------------------------------------------------------------
# Interest-rate / yield scrapers
# ---------------------------------------------------------------------------
"""Source URLs for overnight rates, sovereign yields, and money-market series."""

GLOBAL_RATES_URL: str = "https://www.global-rates.com/en/interest-rates"
NY_FED_RATE_URL: str = "https://markets.newyorkfed.org/read?productCode=50&limit=25&startPosition=0&sort=postDt:-1&format=xml"
DEPT_TREASURY_RATE_URL: str = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xmlview?data=daily_treasury_yield_curve"
DEPT_TREASURY_CURRENT_CURVE_URL: str = (
    "https://home.treasury.gov/api/rates/daily_treasury_yield_curve/current.json"
)
WEBSTAT_RATE_URL: str = "https://webstat.banque-france.fr/export/csv/fr/catalog"
BUNDESBANK_RATE_URL: str = "https://api.statistiken.bundesbank.de/rest/download/BBSSY"
BOJ_MUTAN_RATE_URL: str = (
    "https://www.boj.or.jp/statistics/market/short/mutan/d_release"
)
BB_YIELD_CURVE_URL: str = "https://www.bb.jbts.co.jp/en/historical/main_rate.html"

# ---------------------------------------------------------------------------
# Public holidays
# ---------------------------------------------------------------------------
"""Nager.Date holiday API URL for market calendars."""

HOLIDAY_API_URL: str = "https://date.nager.at/api/v3/publicholidays/"

# ---------------------------------------------------------------------------
# Sector analysis (index members + index weight proxies)
# ---------------------------------------------------------------------------
"""Index-members path and public weight-proxy URLs for SPX / CAC 40 / Nikkei 225."""

INDEX_MEMBERS_JSON: str = "market_overview/data_sources/index_members.json"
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


class InvestmentStrategyChoices(StrEnum):
    """Cyclical / sensitive / defensive bucket for equity-sector charts and reads."""

    CYCLICAL = "Cyclical"
    SENSITIVE = "Sensitive"
    DEFENSIVE = "Defensive"
    OTHER = "Other"


INVESTMENT_STRATEGY_DISPLAY_ORDER: list[InvestmentStrategyChoices] = [
    InvestmentStrategyChoices.CYCLICAL,
    InvestmentStrategyChoices.SENSITIVE,
    InvestmentStrategyChoices.DEFENSIVE,
    InvestmentStrategyChoices.OTHER,
]


class EquitySectorChoices(StrEnum):
    """Official equity-index sector labels used in sector analysis."""

    BASIC_MATERIALS = "Basic Materials"
    CAPITAL_GOODS_OTHERS = "Capital Goods/Others"
    COMMUNICATION_SERVICES = "Communication Services"
    CONSUMER_DISCRETIONARY = "Consumer Discretionary"
    CONSUMER_GOODS = "Consumer Goods"
    CONSUMER_STAPLES = "Consumer Staples"
    ENERGY = "Energy"
    FINANCIALS = "Financials"
    HEALTH_CARE = "Health Care"
    HEALTHCARE = "Healthcare"
    INDUSTRIALS = "Industrials"
    INFORMATION_TECHNOLOGY = "Information Technology"
    INFORMATION_AND_COMMUNICATIONS = "Information and Communications"
    MATERIALS = "Materials"
    REAL_ESTATE = "Real Estate"
    TECHNOLOGY = "Technology"
    TRANSPORTATION_AND_UTILITIES = "Transportation and Utilities"
    UTILITIES = "Utilities"


class EquitySubsectorChoices(StrEnum):
    """Official equity-index subsector labels used in sector analysis."""

    ADVERTISING = "Advertising"
    AEROSPACE_AND_DEFENSE = "Aerospace & Defense"
    AGRICULTURAL_AND_FARM_MACHINERY = "Agricultural & Farm Machinery"
    AGRICULTURAL_PRODUCTS_AND_SERVICES = "Agricultural Products & Services"
    AIR_FREIGHT_AND_LOGISTICS = "Air Freight & Logistics"
    AIR_TRANSPORT = "Air Transport"
    APPAREL_RETAIL = "Apparel Retail"
    APPAREL_ACCESSORIES_AND_LUXURY_GOODS = "Apparel, Accessories & Luxury Goods"
    APPLICATION_SOFTWARE = "Application Software"
    ASSET_MANAGEMENT_AND_CUSTODY_BANKS = "Asset Management & Custody Banks"
    AUTOMOBILE_MANUFACTURERS = "Automobile Manufacturers"
    AUTOMOBILES = "Automobiles"
    AUTOMOBILES_AND_AUTO_PARTS = "Automobiles & Auto parts"
    AUTOMOTIVE_PARTS_AND_EQUIPMENT = "Automotive Parts & Equipment"
    AUTOMOTIVE_RETAIL = "Automotive Retail"
    BANKING = "Banking"
    BEVERAGES = "Beverages"
    BIOTECHNOLOGY = "Biotechnology"
    BROADCASTING = "Broadcasting"
    BROADLINE_RETAIL = "Broadline Retail"
    BUILDING_MATERIALS = "Building Materials"
    BUILDING_PRODUCTS = "Building Products"
    CABLE_AND_SATELLITE = "Cable & Satellite"
    CARGO_GROUND_TRANSPORTATION = "Cargo Ground Transportation"
    CASINOS_AND_GAMING = "Casinos & Gaming"
    CHEMICALS = "Chemicals"
    COMMERCIAL_REIT = "Commercial REIT"
    COMMODITY_CHEMICALS = "Commodity Chemicals"
    COMMUNICATIONS_EQUIPMENT = "Communications Equipment"
    COMPUTER_AND_ELECTRONICS_RETAIL = "Computer & Electronics Retail"
    CONSTRUCTION = "Construction"
    CONSTRUCTION_AND_ENGINEERING = "Construction & Engineering"
    CONSTRUCTION_MACHINERY_AND_HEAVY_TRANSPORTATION_EQUIPMENT = (
        "Construction Machinery & Heavy Transportation Equipment"
    )
    CONSTRUCTION_MATERIALS = "Construction Materials"
    CONSUMER_ELECTRONICS = "Consumer Electronics"
    CONSUMER_FINANCE = "Consumer Finance"
    CONSUMER_STAPLES_MERCHANDISE_RETAIL = "Consumer Staples Merchandise Retail"
    COPPER = "Copper"
    DATA_CENTER_REITS = "Data Center REITs"
    DATA_PROCESSING_AND_OUTSOURCED_SERVICES = "Data Processing & Outsourced Services"
    DEFENSE_ELECTRONICS = "Defense Electronics"
    DISTILLERS_AND_VINTNERS = "Distillers & Vintners"
    DISTRIBUTORS = "Distributors"
    DIVERSIFIED_BANKS = "Diversified Banks"
    DIVERSIFIED_SUPPORT_SERVICES = "Diversified Support Services"
    ELECTRIC_MACHINERY = "Electric Machinery"
    ELECTRIC_POWER = "Electric Power"
    ELECTRIC_UTILITIES = "Electric Utilities"
    ELECTRICAL_COMPONENTS_AND_EQUIPMENT = "Electrical Components & Equipment"
    ELECTRICAL_EQUIPMENT = "Electrical Equipment"
    ELECTRONIC_COMPONENTS = "Electronic Components"
    ELECTRONIC_EQUIPMENT_AND_INSTRUMENTS = "Electronic Equipment & Instruments"
    ELECTRONIC_MANUFACTURING_SERVICES = "Electronic Manufacturing Services"
    ENVIRONMENTAL_AND_FACILITIES_SERVICES = "Environmental & Facilities Services"
    ENVIRONMENTAL_SERVICES = "Environmental Services"
    FERTILIZERS_AND_AGRICULTURAL_CHEMICALS = "Fertilizers & Agricultural Chemicals"
    FINANCIAL_EXCHANGES = "Financial Exchanges"
    FINANCIAL_EXCHANGES_AND_DATA = "Financial Exchanges & Data"
    FISHERY = "Fishery"
    FOOD_DISTRIBUTORS = "Food Distributors"
    FOOD_PRODUCTS = "Food Products"
    FOOD_RETAIL = "Food Retail"
    FOODS = "Foods"
    FOOTWEAR = "Footwear"
    GAS = "Gas"
    GAS_UTILITIES = "Gas Utilities"
    GLASS_AND_CERAMICS = "Glass & Ceramics"
    GOLD = "Gold"
    HEALTH_CARE_DISTRIBUTORS = "Health Care Distributors"
    HEALTH_CARE_EQUIPMENT = "Health Care Equipment"
    HEALTH_CARE_FACILITIES = "Health Care Facilities"
    HEALTH_CARE_REITS = "Health Care REITs"
    HEALTH_CARE_SERVICES = "Health Care Services"
    HEALTH_CARE_SUPPLIES = "Health Care Supplies"
    HEALTH_CARE_TECHNOLOGY = "Health Care Technology"
    HEAVY_ELECTRICAL_EQUIPMENT = "Heavy Electrical Equipment"
    HOME_IMPROVEMENT_RETAIL = "Home Improvement Retail"
    HOMEBUILDING = "Homebuilding"
    HOMEFURNISHING_RETAIL = "Homefurnishing Retail"
    HOTEL_AND_RESORT_REITS = "Hotel & Resort REITs"
    HOTELS = "Hotels"
    HOTELS_RESORTS_AND_CRUISE_LINES = "Hotels, Resorts & Cruise Lines"
    HOUSEHOLD_APPLIANCES = "Household Appliances"
    HOUSEHOLD_PRODUCTS = "Household Products"
    HUMAN_RESOURCE_AND_EMPLOYMENT_SERVICES = "Human Resource & Employment Services"
    IT_CONSULTING_AND_OTHER_SERVICES = "IT Consulting & Other Services"
    IT_SERVICES = "IT Services"
    INDEPENDENT_POWER_PRODUCERS_AND_ENERGY_TRADERS = (
        "Independent Power Producers & Energy Traders"
    )
    INDUSTRIAL_CONGLOMERATES = "Industrial Conglomerates"
    INDUSTRIAL_GASES = "Industrial Gases"
    INDUSTRIAL_MACHINERY_AND_SUPPLIES_AND_COMPONENTS = (
        "Industrial Machinery & Supplies & Components"
    )
    INDUSTRIAL_REITS = "Industrial REITs"
    INFORMATION_AND_COMMUNICATIONS = "Information and Communications"
    INSURANCE = "Insurance"
    INSURANCE_BROKERS = "Insurance Brokers"
    INTEGRATED_OIL_AND_GAS = "Integrated Oil & Gas"
    INTEGRATED_TELECOMMUNICATION_SERVICES = "Integrated Telecommunication Services"
    INTERACTIVE_HOME_ENTERTAINMENT = "Interactive Home Entertainment"
    INTERACTIVE_MEDIA_AND_SERVICES = "Interactive Media & Services"
    INTERNET_SERVICES_AND_INFRASTRUCTURE = "Internet Services & Infrastructure"
    INVESTMENT_BANKING_AND_BROKERAGE = "Investment Banking & Brokerage"
    LAND_TRANSPORT = "Land Transport"
    LEISURE_PRODUCTS = "Leisure Products"
    LIFE_AND_HEALTH_INSURANCE = "Life & Health Insurance"
    LIFE_SCIENCES_TOOLS = "Life Sciences Tools"
    LIFE_SCIENCES_TOOLS_AND_SERVICES = "Life Sciences Tools & Services"
    LUXURY_GOODS = "Luxury Goods"
    MACHINERY = "Machinery"
    MANAGED_HEALTH_CARE = "Managed Health Care"
    MARINE_TRANSPORT = "Marine Transport"
    MEDICAL_EQUIPMENT = "Medical Equipment"
    METAL_GLASS_AND_PLASTIC_CONTAINERS = "Metal, Glass & Plastic Containers"
    MINING = "Mining"
    MOVIES_AND_ENTERTAINMENT = "Movies & Entertainment"
    MULTI_FAMILY_RESIDENTIAL_REITS = "Multi-Family Residential REITs"
    MULTI_SECTOR_HOLDINGS = "Multi-Sector Holdings"
    MULTI_UTILITIES = "Multi-Utilities"
    MULTI_LINE_INSURANCE = "Multi-line Insurance"
    NONFERROUS_METALS = "Nonferrous Metals"
    OFFICE_REITS = "Office REITs"
    OIL_AND_GAS_EQUIPMENT_AND_SERVICES = "Oil & Gas Equipment & Services"
    OIL_AND_GAS_EXPLORATION_AND_PRODUCTION = "Oil & Gas Exploration & Production"
    OIL_AND_GAS_INTEGRATED = "Oil & Gas Integrated"
    OIL_AND_GAS_REFINING_AND_MARKETING = "Oil & Gas Refining & Marketing"
    OIL_AND_GAS_STORAGE_AND_TRANSPORTATION = "Oil & Gas Storage & Transportation"
    OTHER_FINANCIAL_SERVICES = "Other Financial Services"
    OTHER_MANUFACTURING = "Other Manufacturing"
    OTHER_SPECIALIZED_REITS = "Other Specialized REITs"
    OTHER_SPECIALTY_RETAIL = "Other Specialty Retail"
    PACKAGED_FOODS_AND_MEATS = "Packaged Foods & Meats"
    PAPER_AND_PLASTIC_PACKAGING_PRODUCTS_AND_MATERIALS = (
        "Paper & Plastic Packaging Products & Materials"
    )
    PASSENGER_AIRLINES = "Passenger Airlines"
    PASSENGER_GROUND_TRANSPORTATION = "Passenger Ground Transportation"
    PERSONAL_CARE = "Personal Care"
    PERSONAL_CARE_PRODUCTS = "Personal Care Products"
    PETROLEUM = "Petroleum"
    PHARMACEUTICALS = "Pharmaceuticals"
    PRECISION_INSTRUMENTS = "Precision Instruments"
    PROPERTY_AND_CASUALTY_INSURANCE = "Property & Casualty Insurance"
    PUBLISHING = "Publishing"
    PULP_AND_PAPER = "Pulp & Paper"
    RAIL_TRANSPORTATION = "Rail Transportation"
    RAILWAY_AND_BUS = "Railway & Bus"
    REAL_ESTATE = "Real Estate"
    REAL_ESTATE_SERVICES = "Real Estate Services"
    REGIONAL_BANKS = "Regional Banks"
    REINSURANCE = "Reinsurance"
    RESEARCH_AND_CONSULTING_SERVICES = "Research & Consulting Services"
    RESTAURANTS = "Restaurants"
    RETAIL = "Retail"
    RETAIL_REITS = "Retail REITs"
    RUBBER = "Rubber"
    SECURITIES = "Securities"
    SELF_STORAGE_REITS = "Self-Storage REITs"
    SEMICONDUCTOR_MATERIALS_AND_EQUIPMENT = "Semiconductor Materials & Equipment"
    SEMICONDUCTORS = "Semiconductors"
    SERVICES = "Services"
    SHIPBUILDING = "Shipbuilding"
    SINGLE_FAMILY_RESIDENTIAL_REITS = "Single-Family Residential REITs"
    SOFT_DRINKS_AND_NON_ALCOHOLIC_BEVERAGES = "Soft Drinks & Non-alcoholic Beverages"
    SOFTWARE = "Software"
    SPECIALIZED_CONSUMER_SERVICES = "Specialized Consumer Services"
    SPECIALTY_CHEMICALS = "Specialty Chemicals"
    STEEL = "Steel"
    SYSTEMS_SOFTWARE = "Systems Software"
    TECHNOLOGY_DISTRIBUTORS = "Technology Distributors"
    TECHNOLOGY_HARDWARE_STORAGE_AND_PERIPHERALS = (
        "Technology Hardware, Storage & Peripherals"
    )
    TELECOM_SERVICES = "Telecom Services"
    TELECOM_TOWER_REITS = "Telecom Tower REITs"
    TESTING_AND_CERTIFICATION = "Testing & Certification"
    TEXTILES_AND_APPAREL = "Textiles & Apparel"
    THRIFTS_AND_MORTGAGE_FINANCE = "Thrifts & Mortgage Finance"
    TIMBER_REITS = "Timber REITs"
    TIRES = "Tires"
    TOBACCO = "Tobacco"
    TRADING_COMPANIES = "Trading Companies"
    TRADING_COMPANIES_AND_DISTRIBUTORS = "Trading Companies & Distributors"
    TRANSACTION_AND_PAYMENT_PROCESSING_SERVICES = (
        "Transaction & Payment Processing Services"
    )
    WATER_UTILITIES = "Water Utilities"
    WIRELESS_TELECOMMUNICATION_SERVICES = "Wireless Telecommunication Services"


# Subsector-first map. Only classifiable activities belong here; unmapped names
# fall through to the sector map in get_investment_strategy_for_equity_activity.
INVESTMENT_STRATEGY_BY_SUBSECTOR: Mapping[
    EquitySubsectorChoices, InvestmentStrategyChoices
] = MappingProxyType(
    mapping={
        # Defensive — food, staples, healthcare, utilities, telecom operators.
        EquitySubsectorChoices.AGRICULTURAL_PRODUCTS_AND_SERVICES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.BEVERAGES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.BIOTECHNOLOGY: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.DISTILLERS_AND_VINTNERS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.ELECTRIC_POWER: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.ELECTRIC_UTILITIES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.ENVIRONMENTAL_SERVICES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.FISHERY: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.FOOD_DISTRIBUTORS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.FOOD_PRODUCTS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.FOOD_RETAIL: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.FOODS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.GAS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.GAS_UTILITIES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.HEALTH_CARE_DISTRIBUTORS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.HEALTH_CARE_EQUIPMENT: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.HEALTH_CARE_FACILITIES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.HEALTH_CARE_SERVICES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.HEALTH_CARE_SUPPLIES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.HEALTH_CARE_TECHNOLOGY: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.HOUSEHOLD_PRODUCTS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.LIFE_SCIENCES_TOOLS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.LIFE_SCIENCES_TOOLS_AND_SERVICES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.MANAGED_HEALTH_CARE: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.MEDICAL_EQUIPMENT: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.MULTI_UTILITIES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.PACKAGED_FOODS_AND_MEATS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.PERSONAL_CARE: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.PERSONAL_CARE_PRODUCTS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.PHARMACEUTICALS: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.TELECOM_SERVICES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.TOBACCO: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.WATER_UTILITIES: InvestmentStrategyChoices.DEFENSIVE,
        # Cyclical — autos, discretionary, financials, insurance, RE, materials.
        EquitySubsectorChoices.APPAREL_RETAIL: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.APPAREL_ACCESSORIES_AND_LUXURY_GOODS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.ASSET_MANAGEMENT_AND_CUSTODY_BANKS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.AUTOMOBILE_MANUFACTURERS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.AUTOMOBILES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.AUTOMOBILES_AND_AUTO_PARTS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.AUTOMOTIVE_PARTS_AND_EQUIPMENT: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.AUTOMOTIVE_RETAIL: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.BANKING: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.BROADLINE_RETAIL: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.CASINOS_AND_GAMING: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.CHEMICALS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.COMMERCIAL_REIT: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.COMMODITY_CHEMICALS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.COMPUTER_AND_ELECTRONICS_RETAIL: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.CONSTRUCTION_MATERIALS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.CONSUMER_ELECTRONICS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.CONSUMER_FINANCE: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.COPPER: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.DATA_CENTER_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.DISTRIBUTORS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.DIVERSIFIED_BANKS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.FERTILIZERS_AND_AGRICULTURAL_CHEMICALS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.FINANCIAL_EXCHANGES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.FINANCIAL_EXCHANGES_AND_DATA: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.FOOTWEAR: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.GLASS_AND_CERAMICS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.GOLD: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.HEALTH_CARE_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.HOME_IMPROVEMENT_RETAIL: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.HOMEBUILDING: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.HOMEFURNISHING_RETAIL: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.HOTEL_AND_RESORT_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.HOTELS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.HOTELS_RESORTS_AND_CRUISE_LINES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.HOUSEHOLD_APPLIANCES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.INDUSTRIAL_GASES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.INDUSTRIAL_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.INSURANCE: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.INSURANCE_BROKERS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.INVESTMENT_BANKING_AND_BROKERAGE: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.LEISURE_PRODUCTS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.LIFE_AND_HEALTH_INSURANCE: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.LUXURY_GOODS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.METAL_GLASS_AND_PLASTIC_CONTAINERS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.MINING: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.MULTI_FAMILY_RESIDENTIAL_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.MULTI_SECTOR_HOLDINGS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.MULTI_LINE_INSURANCE: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.NONFERROUS_METALS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.OFFICE_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.OTHER_FINANCIAL_SERVICES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.OTHER_SPECIALIZED_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.OTHER_SPECIALTY_RETAIL: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.PROPERTY_AND_CASUALTY_INSURANCE: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.PULP_AND_PAPER: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.REAL_ESTATE: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.REAL_ESTATE_SERVICES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.REGIONAL_BANKS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.REINSURANCE: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.RESTAURANTS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.RETAIL: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.RETAIL_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.RUBBER: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.SECURITIES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.SELF_STORAGE_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.SINGLE_FAMILY_RESIDENTIAL_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.SPECIALIZED_CONSUMER_SERVICES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.SPECIALTY_CHEMICALS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.STEEL: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.TELECOM_TOWER_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.TEXTILES_AND_APPAREL: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.THRIFTS_AND_MORTGAGE_FINANCE: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.TIMBER_REITS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.TIRES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.TRADING_COMPANIES: InvestmentStrategyChoices.CYCLICAL,
        # Sensitive — tech, semis, energy, industrials, transport, media, services.
        EquitySubsectorChoices.ADVERTISING: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.AEROSPACE_AND_DEFENSE: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.AGRICULTURAL_AND_FARM_MACHINERY: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.AIR_FREIGHT_AND_LOGISTICS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.AIR_TRANSPORT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.APPLICATION_SOFTWARE: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.BROADCASTING: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.BUILDING_MATERIALS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.BUILDING_PRODUCTS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.CABLE_AND_SATELLITE: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.CARGO_GROUND_TRANSPORTATION: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.COMMUNICATIONS_EQUIPMENT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.CONSTRUCTION: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.CONSTRUCTION_AND_ENGINEERING: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.DEFENSE_ELECTRONICS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.DIVERSIFIED_SUPPORT_SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.ELECTRIC_MACHINERY: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.ELECTRICAL_COMPONENTS_AND_EQUIPMENT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.ELECTRICAL_EQUIPMENT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.ELECTRONIC_COMPONENTS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.ELECTRONIC_MANUFACTURING_SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.HEAVY_ELECTRICAL_EQUIPMENT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.IT_CONSULTING_AND_OTHER_SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.IT_SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.INDUSTRIAL_CONGLOMERATES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.INTEGRATED_OIL_AND_GAS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.INTERACTIVE_HOME_ENTERTAINMENT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.INTERACTIVE_MEDIA_AND_SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.LAND_TRANSPORT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.MACHINERY: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.MARINE_TRANSPORT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.MOVIES_AND_ENTERTAINMENT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.OIL_AND_GAS_EQUIPMENT_AND_SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.OIL_AND_GAS_INTEGRATED: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.OIL_AND_GAS_REFINING_AND_MARKETING: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.OTHER_MANUFACTURING: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.PASSENGER_AIRLINES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.PASSENGER_GROUND_TRANSPORTATION: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.PETROLEUM: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.PRECISION_INSTRUMENTS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.PUBLISHING: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.RAIL_TRANSPORTATION: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.RAILWAY_AND_BUS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.RESEARCH_AND_CONSULTING_SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.SEMICONDUCTORS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.SHIPBUILDING: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.SOFTWARE: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.SYSTEMS_SOFTWARE: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.TECHNOLOGY_DISTRIBUTORS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.TESTING_AND_CERTIFICATION: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.TRADING_COMPANIES_AND_DISTRIBUTORS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.CONSTRUCTION_MACHINERY_AND_HEAVY_TRANSPORTATION_EQUIPMENT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.CONSUMER_STAPLES_MERCHANDISE_RETAIL: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.DATA_PROCESSING_AND_OUTSOURCED_SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.ELECTRONIC_EQUIPMENT_AND_INSTRUMENTS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.ENVIRONMENTAL_AND_FACILITIES_SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.HUMAN_RESOURCE_AND_EMPLOYMENT_SERVICES: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.INDEPENDENT_POWER_PRODUCERS_AND_ENERGY_TRADERS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.INDUSTRIAL_MACHINERY_AND_SUPPLIES_AND_COMPONENTS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.INTEGRATED_TELECOMMUNICATION_SERVICES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.INTERNET_SERVICES_AND_INFRASTRUCTURE: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.OIL_AND_GAS_EXPLORATION_AND_PRODUCTION: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.OIL_AND_GAS_STORAGE_AND_TRANSPORTATION: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.PAPER_AND_PLASTIC_PACKAGING_PRODUCTS_AND_MATERIALS: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.SEMICONDUCTOR_MATERIALS_AND_EQUIPMENT: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.SOFT_DRINKS_AND_NON_ALCOHOLIC_BEVERAGES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySubsectorChoices.TECHNOLOGY_HARDWARE_STORAGE_AND_PERIPHERALS: InvestmentStrategyChoices.SENSITIVE,
        EquitySubsectorChoices.TRANSACTION_AND_PAYMENT_PROCESSING_SERVICES: InvestmentStrategyChoices.CYCLICAL,
        EquitySubsectorChoices.WIRELESS_TELECOMMUNICATION_SERVICES: InvestmentStrategyChoices.DEFENSIVE,
    }
)

# Sector fallback when the subsector is missing or not classifiable.
# Nikkei Materials / Technology stay Other when only the sector map applies.
INVESTMENT_STRATEGY_BY_SECTOR: Mapping[
    EquitySectorChoices, InvestmentStrategyChoices
] = MappingProxyType(
    mapping={
        EquitySectorChoices.BASIC_MATERIALS: InvestmentStrategyChoices.CYCLICAL,
        EquitySectorChoices.CAPITAL_GOODS_OTHERS: InvestmentStrategyChoices.OTHER,
        EquitySectorChoices.COMMUNICATION_SERVICES: InvestmentStrategyChoices.OTHER,
        EquitySectorChoices.CONSUMER_DISCRETIONARY: InvestmentStrategyChoices.CYCLICAL,
        EquitySectorChoices.CONSUMER_GOODS: InvestmentStrategyChoices.OTHER,
        EquitySectorChoices.CONSUMER_STAPLES: InvestmentStrategyChoices.DEFENSIVE,
        EquitySectorChoices.ENERGY: InvestmentStrategyChoices.SENSITIVE,
        EquitySectorChoices.FINANCIALS: InvestmentStrategyChoices.CYCLICAL,
        EquitySectorChoices.HEALTH_CARE: InvestmentStrategyChoices.DEFENSIVE,
        EquitySectorChoices.HEALTHCARE: InvestmentStrategyChoices.DEFENSIVE,
        EquitySectorChoices.INDUSTRIALS: InvestmentStrategyChoices.SENSITIVE,
        EquitySectorChoices.INFORMATION_TECHNOLOGY: InvestmentStrategyChoices.SENSITIVE,
        EquitySectorChoices.INFORMATION_AND_COMMUNICATIONS: InvestmentStrategyChoices.OTHER,
        EquitySectorChoices.MATERIALS: InvestmentStrategyChoices.CYCLICAL,
        EquitySectorChoices.REAL_ESTATE: InvestmentStrategyChoices.CYCLICAL,
        EquitySectorChoices.TECHNOLOGY: InvestmentStrategyChoices.SENSITIVE,
        EquitySectorChoices.TRANSPORTATION_AND_UTILITIES: InvestmentStrategyChoices.OTHER,
        EquitySectorChoices.UTILITIES: InvestmentStrategyChoices.DEFENSIVE,
    }
)

# Nikkei Materials / Technology mix heterogeneous activities, so sector fallback
# alone cannot classify them — keep them Other until a subsector map hits.
NIKKEI_SECTORS_FORCED_TO_OTHER_ON_SECTOR_FALLBACK: frozenset[EquitySectorChoices] = (
    frozenset(
        {
            EquitySectorChoices.MATERIALS,
            EquitySectorChoices.TECHNOLOGY,
        }
    )
)
