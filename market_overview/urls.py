"""HTTP routes for assets, prices, holidays, sector analysis, and ingestion logs."""

from django.urls import URLPattern, path

from market_overview.views.assets import (
    AssetDetailsView,
    GenerateBaseAssetsDataView,
    GetAssetNamesView,
)
from market_overview.views.bond_auctions import (
    GetBondAuctionsView,
    IngestBondAuctionsView,
    IngestHistoricalBondAuctionsView,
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
    IngestHistoricalSectorAnalysisView,
    IngestSectorAnalysisView,
)

urlpatterns: list[URLPattern] = [
    path(
        route="asset/generate-base-assets-data",
        view=GenerateBaseAssetsDataView.as_view(),
    ),
    path(route="asset/get-asset-names", view=GetAssetNamesView.as_view()),
    path(route="asset", view=AssetDetailsView.as_view()),
    path(route="prices/ingest", view=IngestMarketPricesView.as_view()),
    path(
        route="prices/batch-ingest",
        view=BatchIngestMarketPricesView.as_view(),
    ),
    path(route="prices", view=GetMarketPriceView.as_view()),
    path(route="prices/list-all", view=ListMarketPricesView.as_view()),
    path(
        route="prices/get-assets-without-prices",
        view=GetAssetsWithoutPricesView.as_view(),
    ),
    path(route="prices/bulk-update", view=BulkUpdateAssetsPricesView.as_view()),
    path(
        route="prices/bulk-update-from-csv",
        view=CsvBulkUpdateAssetsPricesView.as_view(),
    ),
    path(route="prices/get-price-update-logs", view=GetPriceUpdateLogsView.as_view()),
    path(route="prices/mark-as-holiday", view=MarkAsHolidayView.as_view()),
    path(route="holidays/ingest", view=IngestHolidaysView.as_view()),
    path(route="holidays", view=HolidaysDetailsView.as_view()),
    path(
        route="sector-analysis/generate-base-catalog",
        view=GenerateBaseSingleNameCatalogView.as_view(),
    ),
    path(route="sector-analysis/ingest", view=IngestSectorAnalysisView.as_view()),
    path(
        route="sector-analysis/ingest-historical",
        view=IngestHistoricalSectorAnalysisView.as_view(),
    ),
    path(route="sector-analysis", view=GetSectorAnalysisView.as_view()),
    path(route="earnings/ingest", view=IngestEarningsWatchlistView.as_view()),
    path(route="earnings/refresh", view=RefreshEarningsWatchlistView.as_view()),
    path(route="earnings", view=GetEarningsWatchlistView.as_view()),
    path(route="bond-auctions/ingest", view=IngestBondAuctionsView.as_view()),
    path(
        route="bond-auctions/ingest-historical",
        view=IngestHistoricalBondAuctionsView.as_view(),
    ),
    path(route="bond-auctions", view=GetBondAuctionsView.as_view()),
]
