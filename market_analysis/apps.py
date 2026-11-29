"""Django app config for market analysis."""

from django.apps import AppConfig


class MarketAnalysisConfig(AppConfig):
    """App configuration for market analysis."""

    # django-stubs: AppConfig.default_auto_field is typed as str | _Getter[str].
    default_auto_field: str = "django.db.models.BigAutoField"  # pyright: ignore[reportIncompatibleVariableOverride]
    name: str = "market_analysis"
    # django-stubs: AppConfig.verbose_name is typed as _StrOrPromise.
    verbose_name: str = "Market Analysis"  # pyright: ignore[reportIncompatibleVariableOverride]
