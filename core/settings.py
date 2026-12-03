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
from celery.schedules import crontab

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
    "data_visualization.apps.DataVisualizationConfig",
    "economic_overview.apps.EconomicOverviewConfig",
    "central_banks_overview.apps.CentralBanksOverviewConfig",
    "market_analysis.apps.MarketAnalysisConfig",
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
# Flower UI for a daily glance at Beat / worker task outcomes (Docker maps :5555).
FLOWER_URL: str = env.str(var="FLOWER_URL", default="http://localhost:5555")

# Max worker threads for parallel HTTP scrapes.
SCRAPER_MAX_WORKERS: int = env.int(var="SCRAPER_MAX_WORKERS", default=10)

# ============================================================================
# Celery Beat Schedule (Periodic Tasks)
# ============================================================================
# Beat crontab times are Europe/Paris local time (TIME_ZONE). Stored datetimes stay UTC.
# ============================================================================

# Usage of dict: Celery Beat entries use nested task/schedule/kwargs keys.
CELERY_BEAT_SCHEDULE: dict[str, dict[str, object]] = {
    # ========================================================================
    # DATA INGESTION TASKS (Daily/Regular)
    # ========================================================================
    # These tasks fetch and ingest market data from external sources
    # Domain Beat day steps. Morning at 08:00 (T-1 and T-2 where needed);
    # afternoon at 14:00 redoes the as-of set. All morning / afternoon entries
    # fire together; Redis locks keep overlapping runs safe. Management owns
    # only the HTTP day / historical ingest endpoints.
    "scheduled-market-prices-ingestion-morning": {
        "task": "market_overview.tasks.scheduled_market_prices_ingestion",
        "schedule": crontab(hour="8", minute="0"),
        "kwargs": {"two_bdays_ago": False},
    },
    "scheduled-market-prices-ingestion-two-bdays-ago": {
        "task": "market_overview.tasks.scheduled_market_prices_ingestion",
        "schedule": crontab(hour="8", minute="0"),
        "kwargs": {"two_bdays_ago": True},
    },
    "scheduled-stir-prices-ingestion-morning": {
        "task": "central_banks_overview.tasks.scheduled_stir_prices_ingestion",
        "schedule": crontab(hour="8", minute="0"),
        "kwargs": {"two_bdays_ago": False},
    },
    "scheduled-stir-prices-ingestion-two-bdays-ago": {
        "task": "central_banks_overview.tasks.scheduled_stir_prices_ingestion",
        "schedule": crontab(hour="8", minute="0"),
        "kwargs": {"two_bdays_ago": True},
    },
    "scheduled-economic-data-and-schedule-update": {
        "task": "economic_overview.tasks.scheduled_economic_data_and_schedule_update",
        "schedule": crontab(hour="8", minute="0"),
    },
    # Bond auction calendars - refresh upcoming US / FR / JP announcements.
    "scheduled-bond-auction-calendar-ingestion": {
        "task": "market_overview.tasks.scheduled_bond_auction_calendar_ingestion",
        "schedule": crontab(hour="8", minute="0"),
    },
    # Bond auction results - T-1 / T-2 plus a multi-week lookback for lagged
    # official workbooks. Date-scoped locks so both can run together.
    "scheduled-bond-auction-results-ingestion": {
        "task": "market_overview.tasks.scheduled_bond_auction_results_ingestion",
        "schedule": crontab(hour="8", minute="0"),
        "kwargs": {"two_bdays_ago": False},
    },
    "scheduled-bond-auction-results-ingestion-two-bdays-ago": {
        "task": "market_overview.tasks.scheduled_bond_auction_results_ingestion",
        "schedule": crontab(hour="8", minute="0"),
        "kwargs": {"two_bdays_ago": True},
    },
    # Sector analysis - rebuilds SPX / CAC / Nikkei sector moves from single names.
    "scheduled-sector-analysis-ingestion-morning": {
        "task": "market_overview.tasks.scheduled_sector_analysis_ingestion",
        "schedule": crontab(hour="8", minute="0"),
        "kwargs": {"two_bdays_ago": False},
    },
    "scheduled-sector-analysis-ingestion-two-bdays-ago": {
        "task": "market_overview.tasks.scheduled_sector_analysis_ingestion",
        "schedule": crontab(hour="8", minute="0"),
        "kwargs": {"two_bdays_ago": True},
    },
    # Earnings watchlist - T-1 / T-2 (same Market Watch as-of calendar as prices).
    "scheduled-earnings-watchlist-ingestion-morning": {
        "task": "market_overview.tasks.scheduled_earnings_watchlist_ingestion",
        "schedule": crontab(hour="8", minute="0"),
        "kwargs": {"two_bdays_ago": False},
    },
    "scheduled-earnings-watchlist-ingestion-two-bdays-ago": {
        "task": "market_overview.tasks.scheduled_earnings_watchlist_ingestion",
        "schedule": crontab(hour="8", minute="0"),
        "kwargs": {"two_bdays_ago": True},
    },
    # Central Bank Meetings and STIR Futures Cleanup.
    "scheduled-update-cb-meetings-and-stir-futures-prices-cleanup": {
        "task": (
            "central_banks_overview.tasks."
            "scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings"
        ),
        "schedule": crontab(hour="8", minute="0"),
    },
    # Afternoon redo of the as-of day set (all at 14:00).
    "scheduled-market-prices-ingestion-afternoon": {
        "task": "market_overview.tasks.scheduled_market_prices_ingestion",
        "schedule": crontab(hour="14", minute="0"),
        "kwargs": {"two_bdays_ago": False},
    },
    "scheduled-stir-prices-ingestion-afternoon": {
        "task": "central_banks_overview.tasks.scheduled_stir_prices_ingestion",
        "schedule": crontab(hour="14", minute="0"),
        "kwargs": {"two_bdays_ago": False},
    },
    "scheduled-economic-data-and-schedule-update-afternoon": {
        "task": "economic_overview.tasks.scheduled_economic_data_and_schedule_update",
        "schedule": crontab(hour="14", minute="0"),
    },
    "scheduled-bond-auction-results-ingestion-afternoon": {
        "task": "market_overview.tasks.scheduled_bond_auction_results_ingestion",
        "schedule": crontab(hour="14", minute="0"),
        "kwargs": {"two_bdays_ago": False},
    },
    "scheduled-sector-analysis-ingestion-afternoon": {
        "task": "market_overview.tasks.scheduled_sector_analysis_ingestion",
        "schedule": crontab(hour="14", minute="0"),
        "kwargs": {"two_bdays_ago": False},
    },
    "scheduled-earnings-watchlist-ingestion-afternoon": {
        "task": "market_overview.tasks.scheduled_earnings_watchlist_ingestion",
        "schedule": crontab(hour="14", minute="0"),
        "kwargs": {"two_bdays_ago": False},
    },
    # Weekly lookback reingest so revised prints overwrite recent periods.
    # Runs every Monday at 08:30 (Europe/Paris).
    "scheduled-economic-data-lookback-reingest": {
        "task": "economic_overview.tasks.scheduled_economic_data_lookback_reingest",
        "schedule": crontab(day_of_week="1", hour="8", minute="30"),
    },
    # ========================================================================
    # MAINTENANCE TASKS (Monthly) — all on calendar day 1 at 08:30
    # ========================================================================
    # Monthly run to update values of indicators without an official release
    # calendar (including weekends).
    "scheduled-economic-monthly-publication-update": {
        "task": "economic_overview.tasks.scheduled_economic_monthly_publication_update",
        "schedule": crontab(day_of_month="1", hour="8", minute="30"),
    },
    # Monthly run to ingest industry profitability data (SBS / AIES / METI).
    "scheduled-industry-profitability-ingest": {
        "task": "economic_overview.tasks.scheduled_industry_profitability_ingest",
        "schedule": crontab(day_of_month="1", hour="8", minute="30"),
    },
    # Monthly run to ingest customs trade rankings for every trade type.
    "scheduled-trade-ranking-ingest": {
        "task": "economic_overview.tasks.scheduled_trade_ranking_ingest",
        "schedule": crontab(day_of_month="1", hour="8", minute="30"),
    },
    # Price Update Logs Cleanup - Deletes logs older than 1 month
    "scheduled-price-update-logs-cleanup": {
        "task": "market_overview.tasks.scheduled_price_update_logs_cleanup",
        "schedule": crontab(day_of_month="1", hour="8", minute="30"),
    },
    # STIR Futures Price Update Logs Cleanup - Deletes logs older than 1 month
    "scheduled-stir-futures-price-update-logs-cleanup": {
        "task": (
            "central_banks_overview.tasks.scheduled_stir_futures_price_update_logs_cleanup"
        ),
        "schedule": crontab(day_of_month="1", hour="8", minute="30"),
    },
    # Economic Data Update Logs Cleanup - Deletes logs older than 1 month
    "scheduled-economic-data-update-logs-cleanup": {
        "task": "economic_overview.tasks.scheduled_economic_data_update_logs_cleanup",
        "schedule": crontab(day_of_month="1", hour="8", minute="30"),
    },
    # Holidays Ingestion - Ingests holidays for all supported countries
    "scheduled-holidays-ingestion": {
        "task": "market_overview.tasks.scheduled_holidays_ingestion",
        "schedule": crontab(day_of_month="1", hour="8", minute="30"),
    },
}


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
    "ENUM_NAME_OVERRIDES": {
        "AssetClassChoices": ("market_overview.models.market_prices.AssetClassChoices"),
        "AssetTypeChoices": "market_overview.models.market_prices.AssetTypeChoices",
        "LocationChoices": "market_overview.models.common.LocationChoices",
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
            "name": ApiTags.MARKET_ANALYSIS.value,
            "description": "Market analysis AI agent related endpoints",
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
