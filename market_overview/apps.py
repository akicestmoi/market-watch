"""Django app config for market overview."""

from importlib import import_module

from django.apps import AppConfig

_MODEL_MODULES: list[str] = [
    "market_overview.models.common",
    "market_overview.models.market_prices",
    "market_overview.models.holidays",
    "market_overview.models.sector_analysis",
    "market_overview.models.earnings",
    "market_overview.models.bond_auctions",
]


class MarketOverviewConfig(AppConfig):
    """App configuration for market overview."""

    # django-stubs: AppConfig.default_auto_field is typed as str | _Getter[str].
    default_auto_field: str = "django.db.models.BigAutoField"  # pyright: ignore[reportIncompatibleVariableOverride]
    name: str = "market_overview"

    def ready(self) -> None:
        """Import model modules so Django registers every model."""
        for module_name in _MODEL_MODULES:
            import_module(name=module_name)
