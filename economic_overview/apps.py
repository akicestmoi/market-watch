"""Django app config for economic overview."""

from importlib import import_module

from django.apps import AppConfig

_MODEL_MODULES: list[str] = [
    "economic_overview.models.common",
    "economic_overview.models.economic_indicators",
    "economic_overview.models.industry_profitability",
    "economic_overview.models.publication",
    "economic_overview.models.trade_ranking",
]


class EconomicOverviewConfig(AppConfig):
    """App configuration for economic overview."""

    # django-stubs: AppConfig.default_auto_field is typed as str | _Getter[str].
    default_auto_field: str = "django.db.models.BigAutoField"  # pyright: ignore[reportIncompatibleVariableOverride]
    name: str = "economic_overview"

    def ready(self) -> None:
        """Import model modules so Django registers every model."""
        for module_name in _MODEL_MODULES:
            import_module(name=module_name)
