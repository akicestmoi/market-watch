"""
Django settings for core project.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/topics/settings/

For the full list of settings and their values, see
https://docs.djangoproject.com/en/6.1/ref/settings/
"""

import os
from pathlib import Path

import environ

from core.open_api.schema import ApiTags

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR: Path = Path(__file__).resolve().parent.parent

# Initialize environ and read .env file
env: environ.Env = environ.Env()
# django-environ: read_env kwargs/overrides are typed loosely in published stubs.
env.read_env(  # pyright: ignore[reportUnknownMemberType]
    env_file=os.path.join(BASE_DIR, ".env"),
)

# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY: str = env.str(var="SECRET_KEY")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG: bool = True
ALLOWED_HOSTS: list[str] = ["localhost", "127.0.0.1", "0.0.0.0", "webapp"]
APPEND_SLASH: bool = False

# Application definition
INSTALLED_APPS: list[str] = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "rest_framework",
    "drf_spectacular",
    "core.apps.CoreConfig",
    "management.apps.ManagementConfig",
    "market_overview.apps.MarketOverviewConfig",
    "bond_market_overview.apps.BondMarketOverviewConfig",
    "data_visualization.apps.DataVisualizationConfig",
    "economic_overview.apps.EconomicOverviewConfig",
    "central_banks_overview.apps.CentralBanksOverviewConfig",
    "llm_analysis.apps.LlmAnalysisConfig",
]
MIDDLEWARE: list[str] = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF: str = "core.urls"
# Usage of dict: Django TEMPLATES setting bags use nested framework keys.
TEMPLATES: list[dict[str, object]] = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
WSGI_APPLICATION: str = "core.wsgi.application"

# Database
# https://docs.djangoproject.com/en/6.1/ref/databases/
# Usage of dict: Django DATABASES setting bags use nested engine keys.
DATABASES: dict[str, dict[str, object]] = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env.str(var="POSTGRES_DB"),
        "USER": env.str(var="POSTGRES_USER"),
        "PASSWORD": env.str(var="POSTGRES_PASSWORD"),
        "HOST": env.str(var="DB_HOST"),
        "PORT": env.str(var="DB_PORT"),
        "CONN_MAX_AGE": 0,
        "OPTIONS": {
            "pool": {
                "min_size": 1,
                "max_size": 4,
                "max_lifetime": 280,
            },
        },
    }
}

# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

# Usage of dict: Django AUTH_PASSWORD_VALIDATORS entries use NAME keys.
AUTH_PASSWORD_VALIDATORS: list[dict[str, str]] = [
    {
        "NAME": (
            "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
        ),
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/
LANGUAGE_CODE: str = "en-us"

# Display / Celery local time (Europe/Paris). Datetimes are stored UTC-aware (USE_TZ).
TIME_ZONE: str = "Europe/Paris"
USE_I18N: bool = True
USE_TZ: bool = True

# LLM Configuration
# https://developers.openai.com/api/docs/models/gpt-6-luna
OPENAI_API_KEY: str = env.str(var="OPENAI_API_KEY")
LLM_MODEL_NAME: str = "openai:gpt-6-luna"

# API Keys
# FRED (St. Louis Fed) — required for US economic series ingestion.
# https://fred.stlouisfed.org/docs/api/api_key.html
FRED_API_KEY: str = env.str(var="FRED_API_KEY")
# BEA (US Bureau of Economic Analysis) — GDP-by-industry and related tables.
# https://apps.bea.gov/API/signup/
BEA_API_KEY: str = env.str(var="BEA_API_KEY")
# US Census Bureau Data API — ACS detailed tables (e.g. Gini B19083).
# https://api.census.gov/data/key_signup.html
CENSUS_API_KEY: str = env.str(var="CENSUS_API_KEY")
# e-Stat API application ID — MOF corporate survey and other Japan tables.
# https://www.e-stat.go.jp/api/
ESTAT_APP_ID: str = env.str(var="ESTAT_APP_ID")

# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/ref/settings/#std-setting-STORAGES

STATIC_URL: str = "static/"
STATIC_ROOT: str = os.path.join(BASE_DIR, "staticfiles")
# Usage of dict: Django STORAGES setting bags use nested BACKEND keys.
STORAGES: dict[str, dict[str, str]] = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.ManifestStaticFilesStorage",
    },
}

# Celery Configuration
CELERY_BROKER_URL: str = env.str(var="CELERY_BROKER_URL")
CELERY_RESULT_BACKEND: str = env.str(var="CELERY_RESULT_BACKEND")
CELERY_ACCEPT_CONTENT: list[str] = ["json"]
CELERY_TASK_SERIALIZER: str = "json"
CELERY_RESULT_SERIALIZER: str = "json"
CELERY_TIMEZONE: str = TIME_ZONE
# Local Beat schedule SQLite (+ WAL/SHM sidecars) under '.celery/', not the repo root.
_CELERY_RUNTIME_DIR: Path = BASE_DIR / ".celery"
_CELERY_RUNTIME_DIR.mkdir(exist_ok=True)
CELERY_BEAT_SCHEDULE_FILENAME: str = str(_CELERY_RUNTIME_DIR / "celerybeat-schedule")

# Max worker threads for parallel HTTP scrapes.
SCRAPER_MAX_WORKERS: int = env.int(var="SCRAPER_MAX_WORKERS", default=10)

# ============================================================================
# Celery Beat Schedule (Periodic Tasks)
# ============================================================================
# Beat crontab times are Europe/Paris local time (TIME_ZONE). Stored datetimes stay UTC.
# ============================================================================

# Filled in ManagementConfig.ready() from scheduled_tasks.json (cron slots only).
# Kept empty here so settings does not import ORM-backed scheduled-task services.
# Usage of dict: Celery Beat entries use nested task/schedule/kwargs keys.
CELERY_BEAT_SCHEDULE: dict[str, dict[str, object]] = {}

# Default primary key field type
# https://docs.djangoproject.com/en/6.1/ref/settings/#default-auto-field
DEFAULT_AUTO_FIELD: str = "django.db.models.BigAutoField"

# REST Framework Configuration
# Usage of dict: DRF settings keys are framework string names.
REST_FRAMEWORK: dict[str, object] = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 100,
}

# drf-spectacular Configuration
# Usage of dict: spectacular settings mix strings, bools, and nested tag lists.
SPECTACULAR_SETTINGS: dict[str, object] = {
    "TITLE": "Market Watch API",
    "DESCRIPTION": (
        "Personal API to monitor markets based on market data and "
        "economic indicators scraping."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": "/api/",
    "COMPONENT_SPLIT_REQUEST": True,
    "COMPONENT_NO_READ_ONLY_REQUIRED": True,
    "SORT_OPERATIONS": False,
    "POSTPROCESSING_HOOKS": [
        "drf_spectacular.hooks.postprocess_schema_enums",
        "core.open_api.spectacular.postprocess_parameter_enum_names",
    ],
    # Stable OpenAPI enum component names for DRF ChoiceFields / model choices.
    # Location has three choice sets (full / ordered / main coverage) — each needs
    # its own entry so spectacular does not invent Location*Enum collision names.
    "ENUM_NAME_OVERRIDES": {
        "AssetClassChoices": ("market_overview.models.market_prices.AssetClassChoices"),
        "AssetTypeChoices": ("market_overview.models.market_prices.AssetTypeChoices"),
        "BondHolderInstrumentTypeChoices": (
            "bond_market_overview.models.bond_holders.BondHolderInstrumentTypeChoices"
        ),
        "CentralBankChoices": "central_banks_overview.models.CentralBankChoices",
        "ChatMessageRoleChoices": ["user", "assistant"],
        "EconomicDataCategoryChoices": (
            "economic_overview.models.economic_indicators.EconomicDataCategoryChoices"
        ),
        "EconomicDataSourceChoices": (
            "economic_overview.models.common.EconomicDataSourceChoices"
        ),
        "EconomicDataSubcategoryChoices": (
            "economic_overview.models.economic_indicators"
            ".EconomicDataSubcategoryChoices"
        ),
        "EconomicPublicationFrequencyChoices": (
            "economic_overview.models.economic_indicators"
            ".EconomicPublicationFrequencyChoices"
        ),
        "EconomicRecapHorizonChoices": (
            "llm_analysis.models.EconomicRecapHorizonChoices"
        ),
        "EquityIndexChoices": "market_overview.models.common.EquityIndexChoices",
        "IndicatorExpansionRelationChoices": (
            "economic_overview.models.economic_indicators"
            ".IndicatorExpansionRelationChoices"
        ),
        "IndicatorMeasureTypeChoices": (
            "economic_overview.models.economic_indicators.IndicatorMeasureTypeChoices"
        ),
        "LocationChoices": "core.models.LocationChoices",
        "LocationMainCoverageChoices": (
            "core.models.LocationChoices.main_coverage_choices"
        ),
        "LocationOrderedChoices": "core.models.LocationChoices.ordered_choices",
        "NewsSourceChoices": "llm_analysis.models.NewsSourceChoices",
        "PriceSourceChoices": (
            "market_overview.models.market_prices.PriceSourceChoices"
        ),
        "PublicationScheduleModeChoices": (
            "economic_overview.models.economic_indicators"
            ".PublicationScheduleModeChoices"
        ),
        "ScheduleSyncStatusChoices": (
            "economic_overview.models.economic_indicators.ScheduleSyncStatusChoices"
        ),
        "StirFuturesSourceChoices": (
            "central_banks_overview.models.StirFuturesSourceChoices"
        ),
        "TradeTypeChoices": ("economic_overview.models.trade_ranking.TradeTypeChoices"),
    },
    "TAGS": [
        {
            "name": ApiTags.ASSETS.value,
            "description": "Asset data related endpoints",
        },
        {
            "name": ApiTags.ASSET_PRICES.value,
            "description": "Market data related endpoints",
        },
        {
            "name": ApiTags.ECONOMIC_INDICATOR_INFORMATION.value,
            "description": "Economic indicator information related endpoints",
        },
        {
            "name": ApiTags.ECONOMIC_DATA.value,
            "description": "Economic data related endpoints",
        },
        {
            "name": ApiTags.PUBLICATION_SCHEDULE.value,
            "description": "Economic publication schedule related endpoints",
        },
        {
            "name": ApiTags.CENTRAL_BANKS.value,
            "description": "Central banks related endpoints",
        },
        {
            "name": ApiTags.LOGS.value,
            "description": "Endpoints to get change logs",
        },
        {
            "name": ApiTags.HOLIDAYS.value,
            "description": "Holidays related endpoints",
        },
        {
            "name": ApiTags.LLM_ANALYSIS.value,
            "description": "LLM analysis endpoints for market recaps and economic analysis",
        },
        {
            "name": ApiTags.MANAGEMENT.value,
            "description": "Operator cross-domain ingest and management endpoints",
        },
    ],
}

# Logging Configuration
# Usage of dict: Django LOGGING setting bags use nested handler/logger keys.
LOGGING: dict[str, object] = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "clean": {
            "format": "{levelname} {asctime} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "clean",
            "level": "INFO",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "django.server": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
