"""Django app config for the core project package."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    """App configuration for the core project package."""

    # django-stubs: AppConfig.default_auto_field is typed as str | _Getter[str].
    default_auto_field: str = "django.db.models.BigAutoField"  # pyright: ignore[reportIncompatibleVariableOverride]
    name: str = "core"
