"""HTTP routes for economic overview features."""

from django.urls import URLPattern, path

from economic_overview.views.economic_data import (
    EconomicDataDetailedView,
    GenerateBaseEconomicIndicatorInformationView,
    IngestDayEconomicDataView,
    IngestHistoricalEconomicDataView,
    IngestLatestEconomicDataView,
    IngestSpecificEconomicDataView,
)
from economic_overview.views.industry_profitability import (
    IngestIndustryProfitabilityView,
)
from economic_overview.views.logs import GetEconomicDataUpdateLogsView
from economic_overview.views.publication_update import (
    ListScheduleNotSyncedIndicatorsView,
    RunMonthlyPublicationUpdateView,
    SyncNotSyncedIndicatorsView,
    UpdatePublicationScheduleView,
)
from economic_overview.views.trade_rankings import IngestTradeRankingsView

urlpatterns: list[URLPattern] = [
    path(route="indicator", view=EconomicDataDetailedView.as_view()),
    path(
        route="indicator/generate-base-information",
        view=GenerateBaseEconomicIndicatorInformationView.as_view(),
    ),
    path(
        route="indicator/get-data-update-logs",
        view=GetEconomicDataUpdateLogsView.as_view(),
    ),
    path(route="indicator/ingest", view=IngestLatestEconomicDataView.as_view()),
    path(
        route="indicator/ingest-for-day",
        view=IngestDayEconomicDataView.as_view(),
    ),
    path(
        route="indicator/ingest-historical",
        view=IngestHistoricalEconomicDataView.as_view(),
    ),
    path(
        route="indicator/ingest-specific", view=IngestSpecificEconomicDataView.as_view()
    ),
    path(
        route="indicator/monthly-publication-update",
        view=RunMonthlyPublicationUpdateView.as_view(),
    ),
    path(
        route="indicator/schedules-not-synced",
        view=ListScheduleNotSyncedIndicatorsView.as_view(),
    ),
    path(
        route="indicator/sync-not-synced",
        view=SyncNotSyncedIndicatorsView.as_view(),
    ),
    path(
        route="industry-profitability/ingest",
        view=IngestIndustryProfitabilityView.as_view(),
    ),
    path(route="schedule/update", view=UpdatePublicationScheduleView.as_view()),
    path(route="trade-rankings/ingest", view=IngestTradeRankingsView.as_view()),
]
