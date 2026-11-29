"""Django app config for data visualization."""

from django.apps import AppConfig


class DataVisualizationConfig(AppConfig):
    """App configuration for data visualization."""

    # django-stubs: AppConfig.default_auto_field is typed as str | _Getter[str].
    default_auto_field: str = "django.db.models.BigAutoField"  # pyright: ignore[reportIncompatibleVariableOverride]
    name: str = "data_visualization"
