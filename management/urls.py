"""HTTP routes for management operator APIs."""

from django.urls import URLPattern, path

from management.views.cache_ops import BumpAllCachesView
from management.views.data_ingestion import IngestHistoricalView, IngestView
from management.views.delayed_jobs import DelayedJobStatusView
from management.views.scheduled_tasks import (
    GenerateBaseScheduledTasksView,
    ScheduledTaskRunsListView,
)

urlpatterns: list[URLPattern] = [
    path(route="cache/bump", view=BumpAllCachesView.as_view()),
    path(
        route="delayed-jobs/<str:request_id>/",
        view=DelayedJobStatusView.as_view(),
    ),
    path(route="ingest", view=IngestView.as_view()),
    path(route="ingest-historical", view=IngestHistoricalView.as_view()),
    path(
        route="scheduled-task-runs",
        view=ScheduledTaskRunsListView.as_view(),
    ),
    path(
        route="scheduled-tasks/generate-base",
        view=GenerateBaseScheduledTasksView.as_view(),
    ),
]
