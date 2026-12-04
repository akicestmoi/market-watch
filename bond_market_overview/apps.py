"""Django app config for bond market overview."""

from importlib import import_module

from django.apps import AppConfig

_MODEL_MODULES: list[str] = [
    "bond_market_overview.models.bond_auctions",
    "bond_market_overview.models.bond_holders",
]


class BondMarketOverviewConfig(AppConfig):
    """App configuration for bond market overview."""

    # django-stubs: AppConfig.default_auto_field is typed as str | _Getter[str].
    default_auto_field: str = "django.db.models.BigAutoField"  # pyright: ignore[reportIncompatibleVariableOverride]
    name: str = "bond_market_overview"

    def ready(self) -> None:
        """Import model modules so Django registers every model."""
        for module_name in _MODEL_MODULES:
            import_module(name=module_name)
