"""Project URL configuration for admin, domain apps, and API docs."""

from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns: list[URLPattern | URLResolver] = [
    path(route="admin/", view=admin.site.urls),
    path(route="analysis/", view=include(arg="market_analysis.urls")),
    path(
        route="api/docs/",
        view=SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
    path(route="api/schema/", view=SpectacularAPIView.as_view(), name="schema"),
    path(route="bond-markets/", view=include(arg="bond_market_overview.urls")),
    path(route="central-banks/", view=include(arg="central_banks_overview.urls")),
    path(route="economics/", view=include(arg="economic_overview.urls")),
    path(route="management/", view=include(arg="management.urls")),
    path(route="markets/", view=include(arg="market_overview.urls")),
    # Catch-all HTML pages last so domain / API prefixes win.
    path(route="", view=include(arg="data_visualization.urls")),
]
