"""HTTP routes for sovereign bond auctions and bond holders."""

from django.urls import URLPattern, path

from bond_market_overview.views.bond_auctions import (
    GetBondAuctionsView,
    IngestBondAuctionsView,
    IngestHistoricalBondAuctionsView,
)
from bond_market_overview.views.bond_holders import (
    GetBondHoldersView,
    IngestBondHoldersView,
    IngestHistoricalBondHoldersView,
)

urlpatterns: list[URLPattern] = [
    path(route="bond-auctions", view=GetBondAuctionsView.as_view()),
    path(route="bond-auctions/ingest", view=IngestBondAuctionsView.as_view()),
    path(
        route="bond-auctions/ingest-historical",
        view=IngestHistoricalBondAuctionsView.as_view(),
    ),
    path(route="bond-holders", view=GetBondHoldersView.as_view()),
    path(route="bond-holders/ingest", view=IngestBondHoldersView.as_view()),
    path(
        route="bond-holders/ingest-historical",
        view=IngestHistoricalBondHoldersView.as_view(),
    ),
]
