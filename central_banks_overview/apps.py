"""Django app config for central banks overview."""

from django.apps import AppConfig


class CentralBanksOverviewConfig(AppConfig):
    """App configuration for central banks overview."""

    # django-stubs: AppConfig.default_auto_field is typed as str | _Getter[str].
    default_auto_field: str = "django.db.models.BigAutoField"  # pyright: ignore[reportIncompatibleVariableOverride]
    name: str = "central_banks_overview"
