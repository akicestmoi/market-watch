"""HTTP routes for the landing page, market/economic/CB recaps, charts, and management UI."""

from collections.abc import Sequence

from django.urls import URLPattern, URLResolver, path

from data_visualization.views.bond_market import bond_market_view
from data_visualization.views.central_banks_recap import central_banks_recap_view
from data_visualization.views.economic_charts import economic_charts_view
from data_visualization.views.economic_events import economic_events_view
from data_visualization.views.economic_recap import economic_recap_view
from data_visualization.views.home import home_view
from data_visualization.views.management import management_view
from data_visualization.views.market_charts import market_charts_view
from data_visualization.views.market_recap import market_recap_view
from data_visualization.views.sector_analysis import sector_analysis_view

urlpatterns: Sequence[URLPattern | URLResolver] = [
    path(route="", view=home_view, name="home"),
    path(route="market-recap/", view=market_recap_view, name="market-recap"),
    path(route="sector-analysis/", view=sector_analysis_view, name="sector-analysis"),
    path(route="market-charts/", view=market_charts_view, name="market-charts"),
    path(route="bond-market/", view=bond_market_view, name="bond-market"),
    path(route="economic-events/", view=economic_events_view, name="economic-events"),
    path(route="economic-recap/", view=economic_recap_view, name="economic-recap-view"),
    path(
        route="economic-charts/", view=economic_charts_view, name="economic-charts-view"
    ),
    path(
        route="central-banks-recap/",
        view=central_banks_recap_view,
        name="central-banks-recap",
    ),
    path(route="management/", view=management_view, name="management"),
]
