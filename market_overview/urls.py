"""HTTP routes for assets, prices, holidays, sector analysis, and ingestion logs."""

from django.urls import path

from market_overview.views.assets import (
    AssetDetailsView,
    GenerateBaseAssetsDataView,
    GetAssetNamesView,
)
from market_overview.views.bond_auctions import (
    GetBondAuctionsView,
    IngestBondAuctionsView,
)
from market_overview.views.earnings import (
    GetEarningsWatchlistView,
    IngestEarningsWatchlistView,
    RefreshEarningsWatchlistView,
)
from market_overview.views.holidays import HolidaysDetailsView, IngestHolidaysView
from market_overview.views.logs import GetPriceUpdateLogsView
from market_overview.views.market_prices import (
    BatchIngestMarketPricesView,
    BulkUpdateAssetsPricesView,
    CsvBulkUpdateAssetsPricesView,
    GetAssetsWithoutPricesView,
    GetMarketPriceView,
    IngestMarketPricesView,
    ListMarketPricesView,
    MarkAsHolidayView,
)
from market_overview.views.sector_analysis import (
    GenerateBaseSingleNameCatalogView,
    GetSectorAnalysisView,
    IngestSectorAnalysisView,
)

urlpatterns = [
    path("asset/generate-base-assets-data", GenerateBaseAssetsDataView.as_view()),
    path("asset/get-asset-names", GetAssetNamesView.as_view()),
    path("asset", AssetDetailsView.as_view()),
    path("prices/ingest", IngestMarketPricesView.as_view()),
    path(
        "prices/batch-ingest",
        BatchIngestMarketPricesView.as_view(),
    ),
    path("prices", GetMarketPriceView.as_view()),
    path("prices/list-all", ListMarketPricesView.as_view()),
    path("prices/get-assets-without-prices", GetAssetsWithoutPricesView.as_view()),
    path("prices/bulk-update", BulkUpdateAssetsPricesView.as_view()),
    path("prices/bulk-update-from-csv", CsvBulkUpdateAssetsPricesView.as_view()),
    path("prices/get-price-update-logs", GetPriceUpdateLogsView.as_view()),
    path("prices/mark-as-holiday", MarkAsHolidayView.as_view()),
    path("holidays/ingest", IngestHolidaysView.as_view()),
    path("holidays", HolidaysDetailsView.as_view()),
    path(
        "sector-analysis/generate-base-catalog",
        GenerateBaseSingleNameCatalogView.as_view(),
    ),
    path("sector-analysis/ingest", IngestSectorAnalysisView.as_view()),
    path("sector-analysis", GetSectorAnalysisView.as_view()),
    path("earnings/ingest", IngestEarningsWatchlistView.as_view()),
    path("earnings/refresh", RefreshEarningsWatchlistView.as_view()),
    path("earnings", GetEarningsWatchlistView.as_view()),
    path("bond-auctions/ingest", IngestBondAuctionsView.as_view()),
    path("bond-auctions", GetBondAuctionsView.as_view()),
]
