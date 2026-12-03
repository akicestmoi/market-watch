"""HTTP routes for CB data, meetings, STIR prices, and probability matrices."""

from django.urls import path
from django.urls.resolvers import URLPattern

from central_banks_overview.views.central_banks_data import (
    CentralBankDataIngestionView,
    ListCentralBankDataView,
)
from central_banks_overview.views.central_banks_meetings import (
    CentralBankMeetingDatesIngestionView,
    GetCentralBankMeetingDatesView,
)
from central_banks_overview.views.probability_matrix import (
    GetCentralBankProbabilityMatrixView,
)
from central_banks_overview.views.stir_futures_prices import (
    BulkUpdateStirFuturesPricesView,
    CsvBulkUpdateStirFuturesPricesView,
    EstrPriceIngestionViaPdfView,
    ListStirFuturesPricesView,
    StirFuturesPriceIngestionView,
)

urlpatterns: list[URLPattern] = [
    path(route="data", view=ListCentralBankDataView.as_view()),
    path(route="data/ingest", view=CentralBankDataIngestionView.as_view()),
    path(route="meeting-dates", view=GetCentralBankMeetingDatesView.as_view()),
    path(
        route="meeting-dates/ingest",
        view=CentralBankMeetingDatesIngestionView.as_view(),
    ),
    path(route="stir-futures", view=ListStirFuturesPricesView.as_view()),
    path(route="stir-futures/ingest", view=StirFuturesPriceIngestionView.as_view()),
    path(
        route="stir-futures/ingest-estr-pdf",
        view=EstrPriceIngestionViaPdfView.as_view(),
    ),
    path(
        route="stir-futures/bulk-update", view=BulkUpdateStirFuturesPricesView.as_view()
    ),
    path(
        route="stir-futures/bulk-update-from-csv",
        view=CsvBulkUpdateStirFuturesPricesView.as_view(),
    ),
    path(
        route="probability-matrix", view=GetCentralBankProbabilityMatrixView.as_view()
    ),
]
