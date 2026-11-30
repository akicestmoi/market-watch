"""HTTP routes for management operator APIs."""

from django.urls import URLPattern, path

from management.views.ingest import IngestHistoricalView, IngestView

urlpatterns: list[URLPattern] = [
    path(route="ingest", view=IngestView.as_view()),
    path(route="ingest-historical", view=IngestHistoricalView.as_view()),
]
