"""Tests for price API views."""

from datetime import date, timedelta
from io import BytesIO
from unittest.mock import MagicMock, patch

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from core.models import LocationChoices, OperationOutcomeChoices
from core.services.calendar import get_local_today
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceUpdateLogModel,
    SpecialComment,
)
from market_overview.services.market_data import (
    BulkUpdateAssetsPricesItem,
)
from market_overview.services.price_ingestion import (
    BatchPriceIngestionItem,
    BatchPriceIngestionResult,
    MarketData,
)


class TestMarketPricesIngestionViews(APITestCase):
    """Test cases for Market Prices Ingestion Views."""

    INGEST_MARKET_PRICES_URL: str = "/ingest"
    INGEST_MISSING_PRICES_URL: str = "/ingest-missing"
    INGEST_SPECIFIC_ASSET_MARKET_PRICES_URL: str = "/batch-ingest"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/markets/prices"
        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        self.start_date: date = get_local_today() - timedelta(days=30)
        self.end_date: date = get_local_today()
        self.price_date: date = get_local_today() - timedelta(days=1)

    @patch(target="market_overview.views.market_prices.get_market_data")
    @patch(target="market_overview.views.market_prices.ingest_market_data")
    def test_ingest_market_prices_success(
        self, mock_ingest: MagicMock, mock_get_market_data: MagicMock
    ) -> None:
        """
        GIVEN a valid date
        WHEN ingesting market prices
        THEN the market prices are successfully ingested
        """
        mock_get_market_data.return_value = []
        mock_ingest.return_value = {
            "asset_not_updated": [],
            "asset_not_updated_holiday": [],
        }

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_MARKET_PRICES_URL}",
            data={"date": self.price_date.isoformat()},
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Market prices successfully ingested",
            "status": "success",
            "asset_not_updated": [],
            "asset_not_updated_holiday": [],
            "date": self.price_date.isoformat(),
        }
        mock_get_market_data.assert_called_once_with(target_date=self.price_date)
        mock_ingest.assert_called_once()

    def test_ingest_market_prices_missing_date(self) -> None:
        """
        GIVEN a request without a date parameter
        WHEN ingesting market prices
        THEN a 400 Bad Request error is returned
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_MARKET_PRICES_URL}",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"date": ["This field is required."]},
        }

    @patch(target="market_overview.views.market_prices.get_market_data")
    @patch(target="market_overview.views.market_prices.ingest_market_data")
    def test_ingest_market_prices_partial_success(
        self, mock_ingest: MagicMock, mock_get_market_data: MagicMock
    ) -> None:
        """
        GIVEN market data where some assets have prices and some do not
        WHEN ingesting market prices
        THEN the assets with prices are updated and assets without prices
        are listed in asset_not_updated
        """

        asset_without_price: AssetModel = AssetModel.objects.create(
            short_name="ASSET_WITHOUT_PRICE",
            full_name="Asset without price",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )

        mock_get_market_data.return_value = [
            MarketData(asset=self.asset, price=100.0, date=self.price_date, comment=""),
            MarketData(
                asset=asset_without_price,
                price=None,
                date=self.price_date,
                comment="No price",
            ),
        ]
        mock_ingest.return_value = {
            "asset_not_updated": ["ASSET_WITHOUT_PRICE"],
            "asset_not_updated_holiday": [],
        }

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_MARKET_PRICES_URL}",
            data={"date": self.price_date.isoformat()},
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Market prices successfully ingested",
            "status": "partial",
            "asset_not_updated": ["ASSET_WITHOUT_PRICE"],
            "asset_not_updated_holiday": [],
            "date": self.price_date.isoformat(),
        }

    def test_ingest_market_prices_invalid_date_format(self) -> None:
        """
        GIVEN a request with an invalid date format
        WHEN ingesting market prices
        THEN a 400 Bad Request error is returned
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_MARKET_PRICES_URL}",
            data={"date": "invalid-date"},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "date": [
                    "Date has wrong format. Use one of these formats instead: "
                    "YYYY-MM-DD."
                ]
            },
        }

    @patch(
        target=(
            "market_overview.views.market_prices."
            "batch_ingest_specific_asset_market_prices"
        )
    )
    def test_ingest_specific_asset_prices_success(
        self, mock_batch_ingest: MagicMock
    ) -> None:
        """
        GIVEN a valid asset short name and date range
        WHEN ingesting specific asset market prices
        THEN the asset prices are successfully ingested
        """
        mock_batch_ingest.return_value = [
            BatchPriceIngestionResult(
                short_name="TEST",
                status=OperationOutcomeChoices.SUCCESS,
                error=None,
                asset_not_updated=[],
                asset_not_updated_holiday=[],
            )
        ]

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ASSET_MARKET_PRICES_URL}",
            data=[
                {
                    "short_name": "TEST",
                    "start_date": self.start_date.isoformat(),
                    "end_date": self.end_date.isoformat(),
                }
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Asset prices ingestion completed",
            "status": "success",
            "results": [
                BatchPriceIngestionResult(
                    short_name="TEST",
                    status=OperationOutcomeChoices.SUCCESS,
                    error=None,
                    asset_not_updated=[],
                    asset_not_updated_holiday=[],
                )
            ],
        }

    def test_ingest_specific_asset_prices_asset_not_found(self) -> None:
        """
        GIVEN a non-existent asset short name
        WHEN ingesting specific asset market prices
        THEN a 201 Created response is returned with error status in results
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ASSET_MARKET_PRICES_URL}",
            data=[
                {
                    "short_name": "NONEXISTENT",
                    "start_date": self.start_date.isoformat(),
                    "end_date": self.end_date.isoformat(),
                }
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Asset prices ingestion completed",
            "status": "partial",
            "results": [
                BatchPriceIngestionResult(
                    short_name="NONEXISTENT",
                    status=OperationOutcomeChoices.ERROR,
                    error="Asset: NONEXISTENT does not exist in database.",
                    asset_not_updated=[],
                    asset_not_updated_holiday=[],
                )
            ],
        }

    def test_ingest_specific_asset_prices_start_date_after_end_date(
        self,
    ) -> None:
        """
        GIVEN a start date that is after the end date
        WHEN ingesting specific asset market prices
        THEN a 400 Bad Request error is returned
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ASSET_MARKET_PRICES_URL}",
            data=[
                {
                    "short_name": "TEST",
                    "start_date": self.end_date.isoformat(),
                    "end_date": self.start_date.isoformat(),
                }
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "0": {
                    "non_field_errors": [
                        "end_date must be greater than or equal to start_date."
                    ],
                }
            },
        }

    def test_ingest_specific_asset_prices_missing_parameters(self) -> None:
        """
        GIVEN a request without required date parameters
        WHEN ingesting specific asset market prices
        THEN a 400 Bad Request error is returned
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ASSET_MARKET_PRICES_URL}",
            data=[
                {
                    "short_name": "TEST",
                }
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "0": {
                    "start_date": [
                        "This field is required.",
                    ],
                }
            },
        }

    @patch(
        target=(
            "market_overview.views.market_prices."
            "batch_ingest_specific_asset_market_prices"
        )
    )
    def test_ingest_specific_asset_prices_with_asset_not_updated(
        self, mock_batch_ingest: MagicMock
    ) -> None:
        """
        GIVEN market data where some dates have prices and some do not
        WHEN ingesting specific asset market prices
        THEN the dates without prices are listed in asset_not_updated
        """
        mock_batch_ingest.return_value = [
            BatchPriceIngestionResult(
                short_name="TEST",
                status=OperationOutcomeChoices.PARTIAL,
                error=None,
                asset_not_updated=["TEST"],
                asset_not_updated_holiday=[],
            )
        ]

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ASSET_MARKET_PRICES_URL}",
            data=[
                {
                    "short_name": "TEST",
                    "start_date": self.start_date.isoformat(),
                    "end_date": self.end_date.isoformat(),
                }
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Asset prices ingestion completed",
            "status": "partial",
            "results": [
                BatchPriceIngestionResult(
                    short_name="TEST",
                    status=OperationOutcomeChoices.PARTIAL,
                    error=None,
                    asset_not_updated=["TEST"],
                    asset_not_updated_holiday=[],
                )
            ],
        }

    @patch(
        target=(
            "market_overview.views.market_prices."
            "batch_ingest_specific_asset_market_prices"
        )
    )
    def test_ingest_specific_asset_prices_multiple_assets(
        self, mock_batch_ingest: MagicMock
    ) -> None:
        """
        GIVEN multiple valid assets with date ranges
        WHEN ingesting specific asset market prices
        THEN all asset prices are successfully ingested
        """
        AssetModel.objects.create(
            short_name="TEST2",
            full_name="Test Asset 2",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )

        mock_batch_ingest.return_value = [
            BatchPriceIngestionResult(
                short_name="TEST",
                status=OperationOutcomeChoices.SUCCESS,
                error=None,
                asset_not_updated=[],
                asset_not_updated_holiday=[],
            ),
            BatchPriceIngestionResult(
                short_name="TEST2",
                status=OperationOutcomeChoices.SUCCESS,
                error=None,
                asset_not_updated=[],
                asset_not_updated_holiday=[],
            ),
        ]

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ASSET_MARKET_PRICES_URL}",
            data=[
                {
                    "short_name": "TEST",
                    "start_date": self.start_date.isoformat(),
                    "end_date": self.end_date.isoformat(),
                },
                {
                    "short_name": "TEST2",
                    "start_date": self.start_date.isoformat(),
                    "end_date": self.end_date.isoformat(),
                },
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Asset prices ingestion completed",
            "status": "success",
            "results": [
                BatchPriceIngestionResult(
                    short_name="TEST",
                    status=OperationOutcomeChoices.SUCCESS,
                    error=None,
                    asset_not_updated=[],
                    asset_not_updated_holiday=[],
                ),
                BatchPriceIngestionResult(
                    short_name="TEST2",
                    status=OperationOutcomeChoices.SUCCESS,
                    error=None,
                    asset_not_updated=[],
                    asset_not_updated_holiday=[],
                ),
            ],
        }
        mock_batch_ingest.assert_called_once_with(
            batch_ingestion_items=[
                {
                    "short_name": "TEST",
                    "start_date": self.start_date,
                    "end_date": self.end_date,
                },
                {
                    "short_name": "TEST2",
                    "start_date": self.start_date,
                    "end_date": self.end_date,
                },
            ]
        )

    @patch(
        target=(
            "market_overview.views.market_prices."
            "batch_ingest_specific_asset_market_prices"
        )
    )
    def test_ingest_specific_asset_prices_partial_failure(
        self, mock_batch_ingest: MagicMock
    ) -> None:
        """
        GIVEN multiple assets where one exists and one doesn't
        WHEN ingesting specific asset market prices
        THEN the existing asset is processed and the non-existent one returns an error
        """
        mock_batch_ingest.return_value = [
            BatchPriceIngestionResult(
                short_name="TEST",
                status=OperationOutcomeChoices.SUCCESS,
                error=None,
                asset_not_updated=[],
                asset_not_updated_holiday=[],
            ),
            BatchPriceIngestionResult(
                short_name="NONEXISTENT",
                status=OperationOutcomeChoices.ERROR,
                error="Asset: NONEXISTENT does not exist in database.",
                asset_not_updated=[],
                asset_not_updated_holiday=[],
            ),
        ]

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ASSET_MARKET_PRICES_URL}",
            data=[
                {
                    "short_name": "TEST",
                    "start_date": self.start_date.isoformat(),
                    "end_date": self.end_date.isoformat(),
                },
                {
                    "short_name": "NONEXISTENT",
                    "start_date": self.start_date.isoformat(),
                    "end_date": self.end_date.isoformat(),
                },
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Asset prices ingestion completed",
            "status": "partial",
            "results": [
                BatchPriceIngestionResult(
                    short_name="TEST",
                    status=OperationOutcomeChoices.SUCCESS,
                    error=None,
                    asset_not_updated=[],
                    asset_not_updated_holiday=[],
                ),
                BatchPriceIngestionResult(
                    short_name="NONEXISTENT",
                    status=OperationOutcomeChoices.ERROR,
                    error="Asset: NONEXISTENT does not exist in database.",
                    asset_not_updated=[],
                    asset_not_updated_holiday=[],
                ),
            ],
        }

    @patch(
        target=(
            "market_overview.views.market_prices."
            "batch_ingest_specific_asset_market_prices"
        )
    )
    def test_ingest_specific_asset_prices_without_end_date(
        self, mock_batch_ingest: MagicMock
    ) -> None:
        """
        GIVEN a valid asset with only start_date (no end_date)
        WHEN ingesting specific asset market prices
        THEN the asset price is ingested for the start_date only
        """
        mock_batch_ingest.return_value = [
            BatchPriceIngestionResult(
                short_name="TEST",
                status=OperationOutcomeChoices.SUCCESS,
                error=None,
                asset_not_updated=[],
                asset_not_updated_holiday=[],
            )
        ]

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ASSET_MARKET_PRICES_URL}",
            data=[
                {
                    "short_name": "TEST",
                    "start_date": self.start_date.isoformat(),
                }
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Asset prices ingestion completed",
            "status": "success",
            "results": [
                BatchPriceIngestionResult(
                    short_name="TEST",
                    status=OperationOutcomeChoices.SUCCESS,
                    error=None,
                    asset_not_updated=[],
                    asset_not_updated_holiday=[],
                )
            ],
        }
        mock_batch_ingest.assert_called_once_with(
            batch_ingestion_items=[
                {
                    "short_name": "TEST",
                    "start_date": self.start_date,
                    "end_date": None,
                },
            ]
        )

    def test_ingest_specific_asset_prices_empty_list(self) -> None:
        """
        GIVEN an empty list
        WHEN ingesting specific asset market prices
        THEN a 400 Bad Request error is returned
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_SPECIFIC_ASSET_MARKET_PRICES_URL}",
            data=[],
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "non_field_errors": [
                    "List cannot be empty.",
                ],
            },
        }

    @patch(
        target=(
            "market_overview.services.price_ingestion."
            "batch_ingest_specific_asset_market_prices"
        )
    )
    def test_ingest_missing_prices(self, mock_batch_ingest: MagicMock) -> None:
        """
        GIVEN one asset missing a price
        WHEN POST /markets/prices/ingest-missing is called with no dates
        THEN only that asset is scraped and the missing row is listed
        """
        missing_date: date = self.price_date - timedelta(days=5)
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=missing_date,
            price=None,
        )
        mock_batch_ingest.return_value = [
            BatchPriceIngestionResult(
                short_name="TEST",
                status=OperationOutcomeChoices.SUCCESS,
                error=None,
                asset_not_updated=[],
                asset_not_updated_holiday=[],
            )
        ]

        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_MISSING_PRICES_URL}",
            data={},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Missing prices ingestion completed.",
            "status": "success",
            "assets": [
                {
                    "date": missing_date.isoformat(),
                    "comment": "",
                    "short_name": "TEST",
                    "full_name": "Test Asset",
                    "maturity": None,
                }
            ],
            "results": [
                BatchPriceIngestionResult(
                    short_name="TEST",
                    status=OperationOutcomeChoices.SUCCESS,
                    error=None,
                    asset_not_updated=[],
                    asset_not_updated_holiday=[],
                )
            ],
        }
        mock_batch_ingest.assert_called_once_with(
            batch_ingestion_items=[
                BatchPriceIngestionItem(
                    short_name="TEST",
                    start_date=missing_date,
                    end_date=missing_date,
                )
            ]
        )

    @patch(
        target=(
            "market_overview.services.price_ingestion."
            "batch_ingest_specific_asset_market_prices"
        )
    )
    def test_ingest_missing_prices_empty(self, mock_batch_ingest: MagicMock) -> None:
        """
        GIVEN no assets missing a price
        WHEN POST /markets/prices/ingest-missing is called
        THEN the response is success and no scrape is started
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_MISSING_PRICES_URL}",
            data={},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "No assets are missing a price.",
            "status": "success",
            "assets": [],
            "results": [],
        }
        mock_batch_ingest.assert_not_called()

    def test_ingest_missing_prices_rejects_inverted_dates(self) -> None:
        """
        GIVEN an end date before the start date
        WHEN POST /markets/prices/ingest-missing is called
        THEN a 400 response is returned
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_MISSING_PRICES_URL}",
            data={"start_date": "2026-12-05", "end_date": "2026-12-01"},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "non_field_errors": [
                    "end_date must be greater than or equal to start_date.",
                ],
            },
        }


class TestMarketPricesViews(APITestCase):
    """Test cases for Market Prices Views."""

    LIST_MARKET_PRICES_URL: str = "/list-all"
    GET_ASSETS_WITHOUT_PRICES_URL: str = "/get-assets-without-prices"
    BULK_UPDATE_ASSETS_PRICES_URL: str = "/bulk-update"
    BULK_UPDATE_ASSETS_PRICES_FROM_CSV_URL: str = "/bulk-update-from-csv"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/markets/prices"
        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        self.price_date: date = date(year=2025, month=11, day=14)
        self.previous_date: date = date(year=2025, month=11, day=13)
        self.location: LocationChoices = LocationChoices.US
        self.reference_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset,
            date=self.price_date,
            price=100.0,
        )
        self.previous_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset,
            date=self.previous_date,
            price=90.0,
        )

    def test_get_market_price_success(self) -> None:
        """
        GIVEN a market price that exists for an asset and date
        WHEN getting the market price
        THEN the market price is returned
        """
        params: dict[str, str] = {
            "date": self.price_date.isoformat(),
            "short_name": "TEST",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        price: MarketPriceModel = MarketPriceModel.objects.get(
            asset=self.asset, date=self.price_date
        )
        assert response.json() == {
            "id": price.pk,
            "comment": "",
            "date": self.price_date.isoformat(),
            "price": 100.0,
            "asset": {
                "asset_class": "EQUITY_INDEX",
                "asset_id": 1,
                "asset_type": "EQUITY_INDEX",
                "full_name": "Test Asset",
                "location": None,
                "maturity": None,
                "short_name": "TEST",
                "source": "",
                "ticker": "",
            },
        }

    def test_get_market_price_not_found(self) -> None:
        """
        GIVEN an asset that does not exist
        WHEN getting its market price
        THEN a 404 Not Found error is returned
        """
        params: dict[str, str] = {
            "date": self.price_date.isoformat(),
            "short_name": "NONEXISTENT",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_get_market_price_missing_parameters(self) -> None:
        """
        GIVEN an asset and price
        WHEN getting its market price without parameters
        THEN a 400 Bad Request error is returned
        """
        params: dict[str, str] = {
            "short_name": "TEST",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"date": ["This field is required."]}
        }

        params = {
            "date": self.price_date.isoformat(),
        }
        response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"short_name": ["This field is required."]}
        }

        response = self.client.get(path=f"{self.base_url}")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "short_name": ["This field is required."],
                "date": ["This field is required."],
            }
        }

    def test_list_market_prices_success(self) -> None:
        """
        GIVEN a market price that exists for an asset and date
        WHEN listing the market prices
        THEN the market prices are returned
        """
        params: dict[str, str] = {
            "date": self.price_date.isoformat(),
        }
        response: Response = self.client.get(
            path=f"{self.base_url}{self.LIST_MARKET_PRICES_URL}", data=params
        )

        assert response.status_code == status.HTTP_200_OK
        price: MarketPriceModel = MarketPriceModel.objects.get(
            asset=self.asset, date=self.price_date
        )
        assert response.json() == [
            {
                "id": price.pk,
                "comment": "",
                "date": self.price_date.isoformat(),
                "price": 100.0,
                "asset": {
                    "asset_class": "EQUITY_INDEX",
                    "asset_id": 1,
                    "asset_type": "EQUITY_INDEX",
                    "full_name": "Test Asset",
                    "location": None,
                    "maturity": None,
                    "short_name": "TEST",
                    "source": "",
                    "ticker": "",
                },
            }
        ]

    def test_list_market_prices_empty(self) -> None:
        """
        GIVEN a date that has no market prices
        WHEN listing the market prices
        THEN an empty list is returned
        """
        params: dict[str, str] = {
            "date": (self.price_date + timedelta(days=1)).isoformat(),
        }
        response: Response = self.client.get(
            path=f"{self.base_url}{self.LIST_MARKET_PRICES_URL}", data=params
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []

    def test_list_market_prices_missing_date(self) -> None:
        """
        GIVEN an asset and price
        WHEN listing the market prices without a date parameter
        THEN a 400 Bad Request error is returned
        """
        params: dict[str, str] = {
            "short_name": "TEST",
        }
        response: Response = self.client.get(
            path=f"{self.base_url}{self.LIST_MARKET_PRICES_URL}", data=params
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"date": ["This field is required."]}
        }

    def test_list_market_prices_multiple_assets(self) -> None:
        """
        GIVEN a date that has multiple prices
        WHEN listing the market prices
        THEN all market prices for the date are returned
        """
        asset2: AssetModel = AssetModel.objects.create(
            short_name="TEST2",
            full_name="Test Asset 2",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        MarketPriceModel.objects.create(
            asset=asset2,
            date=self.price_date,
            price=200.0,
        )

        params: dict[str, str] = {
            "date": self.price_date.isoformat(),
        }
        response: Response = self.client.get(
            path=f"{self.base_url}{self.LIST_MARKET_PRICES_URL}", data=params
        )

        assert response.status_code == status.HTTP_200_OK
        price1: MarketPriceModel = MarketPriceModel.objects.get(
            asset=self.asset, date=self.price_date
        )
        price2: MarketPriceModel = MarketPriceModel.objects.get(
            asset=asset2, date=self.price_date
        )
        assert response.json() == [
            {
                "id": price1.pk,
                "comment": "",
                "date": self.price_date.isoformat(),
                "price": 100.0,
                "asset": {
                    "asset_class": "EQUITY_INDEX",
                    "asset_id": 1,
                    "asset_type": "EQUITY_INDEX",
                    "full_name": "Test Asset",
                    "location": None,
                    "maturity": None,
                    "short_name": "TEST",
                    "source": "",
                    "ticker": "",
                },
            },
            {
                "id": price2.pk,
                "comment": "",
                "date": self.price_date.isoformat(),
                "price": 200.0,
                "asset": {
                    "asset_class": "EQUITY_INDEX",
                    "asset_id": 2,
                    "asset_type": "EQUITY_INDEX",
                    "full_name": "Test Asset 2",
                    "location": None,
                    "maturity": None,
                    "short_name": "TEST2",
                    "source": "",
                    "ticker": "",
                },
            },
        ]

    def test_get_assets_without_prices_success(self) -> None:
        """
        GIVEN an asset with a price date that has no prices
        WHEN getting the assets without prices
        THEN the asset is returned
        """
        none_price_date: date = self.price_date - timedelta(days=5)
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date,
            price=None,
        )

        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_ASSETS_WITHOUT_PRICES_URL}"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": none_price_date.isoformat(),
                "comment": "",
                "short_name": "TEST",
                "full_name": "Test Asset",
                "maturity": None,
            }
        ]

    def test_get_assets_without_prices_with_date_filter(self) -> None:
        """
        GIVEN assets without prices on different dates
        WHEN getting the assets without prices with start_date and end_date filters
        THEN only assets within the date range are returned
        """
        none_price_date_1: date = self.price_date - timedelta(days=5)
        none_price_date_2: date = none_price_date_1 + timedelta(days=1)
        none_price_date_3: date = none_price_date_1 + timedelta(days=3)

        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date_1,
            price=None,
        )
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date_2,
            price=None,
        )
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date_3,
            price=None,
        )

        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_ASSETS_WITHOUT_PRICES_URL}?start_date={
                none_price_date_1.isoformat()
            }&end_date={none_price_date_2.isoformat()}"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": none_price_date_2.isoformat(),
                "short_name": "TEST",
                "full_name": "Test Asset",
                "maturity": None,
                "comment": "",
            },
            {
                "date": none_price_date_1.isoformat(),
                "short_name": "TEST",
                "full_name": "Test Asset",
                "maturity": None,
                "comment": "",
            },
        ]

    def test_get_assets_without_prices_excludes_holidays_by_default(self) -> None:
        """
        GIVEN assets without prices including bank holidays
        WHEN getting the assets without prices without include_holidays parameter
        THEN bank holidays are excluded from results
        """
        none_price_date: date = self.price_date - timedelta(days=5)
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date,
            price=None,
            comment=SpecialComment.BANK_HOLIDAY,
        )
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date + timedelta(days=1),
            price=None,
            comment="",
        )

        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_ASSETS_WITHOUT_PRICES_URL}"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": (none_price_date + timedelta(days=1)).isoformat(),
                "short_name": "TEST",
                "full_name": "Test Asset",
                "maturity": None,
                "comment": "",
            }
        ]

    def test_get_assets_without_prices_includes_holidays_when_requested(self) -> None:
        """
        GIVEN assets without prices including bank holidays
        WHEN getting the assets without prices with include_holidays=True
        THEN bank holidays are included in results
        """
        none_price_date: date = self.price_date - timedelta(days=5)
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date,
            price=None,
            comment=SpecialComment.BANK_HOLIDAY,
        )
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date + timedelta(days=1),
            price=None,
            comment="",
        )

        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_ASSETS_WITHOUT_PRICES_URL}?include_holidays=true"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": (none_price_date + timedelta(days=1)).isoformat(),
                "short_name": "TEST",
                "full_name": "Test Asset",
                "maturity": None,
                "comment": "",
            },
            {
                "date": none_price_date.isoformat(),
                "short_name": "TEST",
                "full_name": "Test Asset",
                "maturity": None,
                "comment": SpecialComment.BANK_HOLIDAY,
            },
        ]

    def test_get_assets_without_prices_with_start_date_only(self) -> None:
        """
        GIVEN assets without prices on different dates
        WHEN getting the assets without prices with only start_date
        THEN only assets on or after start_date are returned
        """
        none_price_date_1: date = self.price_date - timedelta(days=5)
        none_price_date_2: date = none_price_date_1 + timedelta(days=3)

        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date_1,
            price=None,
        )
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date_2,
            price=None,
        )

        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_ASSETS_WITHOUT_PRICES_URL}?start_date={
                (none_price_date_1 + timedelta(days=1)).isoformat()
            }"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": none_price_date_2.isoformat(),
                "short_name": "TEST",
                "full_name": "Test Asset",
                "maturity": None,
                "comment": "",
            }
        ]

    def test_get_assets_without_prices_with_end_date_only(self) -> None:
        """
        GIVEN assets without prices on different dates
        WHEN getting the assets without prices with only end_date
        THEN only assets on or before end_date are returned
        """
        none_price_date_1: date = self.price_date - timedelta(days=5)
        none_price_date_2: date = none_price_date_1 + timedelta(days=3)

        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date_1,
            price=None,
        )
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date_2,
            price=None,
        )

        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_ASSETS_WITHOUT_PRICES_URL}?end_date={
                (none_price_date_1 + timedelta(days=1)).isoformat()
            }"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": none_price_date_1.isoformat(),
                "short_name": "TEST",
                "full_name": "Test Asset",
                "maturity": None,
                "comment": "",
            }
        ]

    def test_get_assets_without_prices_with_combined_filters(self) -> None:
        """
        GIVEN assets without prices on different dates including holidays
        WHEN getting the assets without prices with all filters
        THEN only assets matching all criteria are returned
        """
        none_price_date_1: date = self.price_date - timedelta(days=5)
        none_price_date_2: date = none_price_date_1 + timedelta(days=1)
        none_price_date_3: date = none_price_date_1 + timedelta(days=3)

        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date_1,
            price=None,
            comment=SpecialComment.BANK_HOLIDAY,
        )
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date_2,
            price=None,
            comment="",
        )
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=none_price_date_3,
            price=None,
            comment="",
        )

        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_ASSETS_WITHOUT_PRICES_URL}?start_date={
                none_price_date_1.isoformat()
            }&end_date={none_price_date_2.isoformat()}&include_holidays=true"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "date": none_price_date_2.isoformat(),
                "short_name": "TEST",
                "full_name": "Test Asset",
                "maturity": None,
                "comment": "",
            },
            {
                "date": none_price_date_1.isoformat(),
                "short_name": "TEST",
                "full_name": "Test Asset",
                "maturity": None,
                "comment": SpecialComment.BANK_HOLIDAY,
            },
        ]

    def test_bulk_update_assets_prices_success(self) -> None:
        """
        GIVEN a list of updates
        WHEN bulk updating the assets prices
        THEN the prices are updated
        """
        updates: list[BulkUpdateAssetsPricesItem] = [
            {
                "date": self.price_date,
                "short_name": "TEST",
                "price": 150.0,
                "logs": "Test update",
            }
        ]

        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_URL}",
            data=updates,
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        updated_price: MarketPriceModel = MarketPriceModel.objects.get(
            asset=self.asset, date=self.price_date
        )
        assert response.json() == [
            {
                "id": updated_price.pk,
                "comment": "Test update",
                "date": self.price_date.isoformat(),
                "price": 150.0,
                "asset": {
                    "asset_class": "EQUITY_INDEX",
                    "asset_id": 1,
                    "asset_type": "EQUITY_INDEX",
                    "full_name": "Test Asset",
                    "location": None,
                    "maturity": None,
                    "short_name": "TEST",
                    "source": "",
                    "ticker": "",
                },
            }
        ]

    def test_bulk_update_assets_prices_empty_list(self) -> None:
        """
        GIVEN an empty list of updates
        WHEN bulk updating the assets prices
        THEN an empty list is returned
        """
        updates: list[BulkUpdateAssetsPricesItem] = []

        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_URL}",
            data=updates,
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []

    def test_bulk_update_assets_prices_nonexistent_asset(self) -> None:
        """
        GIVEN a list of updates for a nonexistent asset
        WHEN bulk updating the assets prices
        THEN a 404 Not Found error is returned
        """
        updates: list[BulkUpdateAssetsPricesItem] = [
            {
                "date": self.price_date,
                "short_name": "NONEXISTENT",
                "price": 150.0,
                "logs": "Test update",
            }
        ]

        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_URL}",
            data=updates,
            format="json",
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json()["message"].startswith(
            "No MarketPriceModel found matching {'date':"
        )

    def test_bulk_update_assets_prices_nonexistent_market_price(self) -> None:
        """
        GIVEN a list of updates for a nonexistent market price
        (date + asset combination)
        WHEN bulk updating the assets prices
        THEN a 404 Not Found error is returned
        """
        updates: list[BulkUpdateAssetsPricesItem] = [
            {
                "date": self.price_date + timedelta(days=1),
                "short_name": "TEST",
                "price": 150.0,
                "logs": "Test update",
            }
        ]

        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_URL}",
            data=updates,
            format="json",
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json()["message"].startswith(
            "No MarketPriceModel found matching {'date':"
        )

    def test_bulk_cannot_update_existing_prices_to_none(self) -> None:
        """
        GIVEN non-null existing price
        WHEN bulk updating the assets prices to None
        THEN a 400 Bad Request error is returned
        """
        # Usage of dict: invalid bulk wire payload for serializer error coverage.
        updates: list[dict[str, object]] = [
            {
                "date": self.price_date.isoformat(),
                "short_name": "TEST",
                "price": None,
                "logs": "Test update",
            }
        ]
        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_URL}",
            data=updates,
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "0": {
                    "price": [
                        "This field may not be null.",
                    ],
                },
            },
        }

    def test_bulk_update_assets_prices_with_default_logs(self) -> None:
        """
        GIVEN a list of updates with no logs
        WHEN bulk updating the assets prices
        THEN a log is created with the default message and comment is updated
        """
        updates: list[BulkUpdateAssetsPricesItem] = [
            {
                "date": self.price_date,
                "short_name": "TEST",
                "price": 150.0,
                "logs": None,
            }
        ]

        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_URL}",
            data=updates,
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        log: PriceUpdateLogModel = PriceUpdateLogModel.objects.get(
            market_price__asset=self.asset, market_price__date=self.price_date
        )
        assert (
            log.logs
            == "Bulk update of assets prices. Updated price from 100.0 to 150.0."
        )
        updated_price: MarketPriceModel = MarketPriceModel.objects.get(
            asset=self.asset, date=self.price_date
        )
        assert updated_price.comment == "Bulk update of assets prices."

    def test_bulk_update_assets_prices_with_custom_logs(self) -> None:
        """
        GIVEN a list of updates with a custom logs message
        WHEN bulk updating the assets prices
        THEN a log is created with the custom message and comment is updated
        """
        updates: list[BulkUpdateAssetsPricesItem] = [
            {
                "date": self.price_date,
                "short_name": "TEST",
                "price": 150.0,
                "logs": "Custom log message",
            }
        ]

        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_URL}",
            data=updates,
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        log: PriceUpdateLogModel = PriceUpdateLogModel.objects.get(
            market_price__asset=self.asset, market_price__date=self.price_date
        )
        assert log.logs == "Custom log message Updated price from 100.0 to 150.0."
        updated_price: MarketPriceModel = MarketPriceModel.objects.get(
            asset=self.asset, date=self.price_date
        )
        assert updated_price.comment == "Custom log message"

    def test_bulk_update_assets_prices_multiple_updates(self) -> None:
        """
        GIVEN a list of updates on different dates and different assets
        WHEN bulk updating the assets prices
        THEN all prices are correctlyupdated
        """
        second_asset: AssetModel = AssetModel.objects.create(
            short_name="TEST2",
            full_name="Test Asset 2",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        MarketPriceModel.objects.create(
            asset=second_asset,
            date=self.price_date,
            price=100.0,
        )

        updates: list[BulkUpdateAssetsPricesItem] = [
            {
                "date": self.price_date,
                "short_name": "TEST",
                "price": 150.0,
                "logs": "Update 1",
            },
            {
                "date": self.previous_date,
                "short_name": "TEST",
                "price": 200.0,
                "logs": "Update 2",
            },
            {
                "date": self.price_date,
                "short_name": "TEST2",
                "price": 80.0,
                "logs": "Update 3",
            },
        ]

        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_URL}",
            data=updates,
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert len(response.json()) == 3
        price1: MarketPriceModel = MarketPriceModel.objects.get(
            asset=self.asset, date=self.price_date
        )
        assert price1.price == 150.0
        assert price1.comment == "Update 1"
        price2: MarketPriceModel = MarketPriceModel.objects.get(
            asset=self.asset, date=self.previous_date
        )
        assert price2.price == 200.0
        assert price2.comment == "Update 2"
        price3: MarketPriceModel = MarketPriceModel.objects.get(
            asset=second_asset, date=self.price_date
        )
        assert price3.price == 80.0
        assert price3.comment == "Update 3"

    def test_csv_bulk_update_success(self) -> None:
        """
        GIVEN a CSV file with a list of updates
        WHEN bulk updating the assets prices from the CSV file
        THEN the prices are correctly updated
        """
        csv_content: str = "date,short_name,price,logs\n"
        csv_content += f"{self.price_date.isoformat()},TEST,200.0,CSV update\n"
        csv_file: BytesIO = BytesIO(initial_bytes=csv_content.encode(encoding="utf-8"))

        response: Response = self.client.post(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_FROM_CSV_URL}",
            data={"csv_file": csv_file},
            format="multipart",
        )
        assert response.status_code == status.HTTP_200_OK
        updated_price: MarketPriceModel = MarketPriceModel.objects.get(
            asset=self.asset, date=self.price_date
        )
        assert updated_price.price == 200.0

    def test_csv_bulk_update_invalid_format(self) -> None:
        """
        GIVEN a CSV file with an invalid format
        WHEN bulk updating the assets prices from the CSV file
        THEN a 400 Bad Request error is returned
        """
        csv_content: str = "invalid,columns\n"
        csv_content += f"{self.price_date.isoformat()},TEST\n"
        csv_file: BytesIO = BytesIO(initial_bytes=csv_content.encode(encoding="utf-8"))

        response: Response = self.client.post(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_FROM_CSV_URL}",
            data={"csv_file": csv_file},
            format="multipart",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json().get("detail", {}).get("exception") == (
            "CSV file must have the following columns: date, logs, price, short_name."
        )

    def test_csv_bulk_update_empty_file(self) -> None:
        """
        GIVEN an empty CSV file
        WHEN bulk updating the assets prices from the CSV file
        THEN a 400 Bad Request error is returned
        """
        csv_file: BytesIO = BytesIO(initial_bytes=b"")

        response: Response = self.client.post(
            path=f"{self.base_url}{self.BULK_UPDATE_ASSETS_PRICES_FROM_CSV_URL}",
            data={"csv_file": csv_file},
            format="multipart",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "csv_file": [
                    "The submitted file is empty.",
                ],
            }
        }


class TestDeleteMarketPricesView(APITestCase):
    """Test cases for Delete Market Prices View."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/markets/prices"
        self.asset1: AssetModel = AssetModel.objects.create(
            short_name="TEST1",
            full_name="Test Asset 1",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        self.asset2: AssetModel = AssetModel.objects.create(
            short_name="TEST2",
            full_name="Test Asset 2",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        self.date1: date = date(year=2025, month=1, day=15)
        self.date2: date = date(year=2025, month=2, day=15)
        self.date3: date = date(year=2025, month=3, day=15)

        # Create market prices
        self.price1: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset1,
            date=self.date1,
            price=100.0,
        )
        self.price2: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset1,
            date=self.date2,
            price=110.0,
        )
        self.price3: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset1,
            date=self.date3,
            price=120.0,
        )
        self.price4: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset2,
            date=self.date1,
            price=200.0,
        )
        self.price5: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset2,
            date=self.date2,
            price=210.0,
        )

    def test_delete_market_prices_no_ids(self) -> None:
        """
        GIVEN no ids provided
        WHEN deleting market prices
        THEN no prices are deleted and deleted_count is 0
        """
        response: Response = self.client.delete(path=f"{self.base_url}")

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Market prices successfully deleted.",
            "deleted_count": 0,
        }
        assert MarketPriceModel.objects.count() == 5

    def test_delete_market_prices_no_matching_ids(self) -> None:
        """
        GIVEN a delete request with non-existent IDs
        WHEN deleting market prices
        THEN 0 records are deleted and success response is returned
        """
        response: Response = self.client.delete(
            path=f"{self.base_url}?ids=999999,999998"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Market prices successfully deleted.",
            "deleted_count": 0,
        }
        assert MarketPriceModel.objects.count() == 5

    def test_delete_market_prices_by_ids(self) -> None:
        """
        GIVEN existing market prices
        WHEN deleting by IDs
        THEN the specified prices are deleted
        """
        response: Response = self.client.delete(
            path=f"{self.base_url}?ids={self.price1.pk},{self.price2.pk}"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Market prices successfully deleted.",
            "deleted_count": 2,
        }
        assert not MarketPriceModel.objects.filter(pk=self.price1.pk).exists()
        assert not MarketPriceModel.objects.filter(pk=self.price2.pk).exists()

    def test_delete_market_prices_ids_with_other_parameters(self) -> None:
        """
        GIVEN IDs and other parameters
        WHEN deleting market prices
        THEN data matching ids is deleted (other params ignored)
        """
        response: Response = self.client.delete(
            path=f"{self.base_url}?ids={self.price1.pk},{self.price2.pk}&start_date=2024-01-01"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Market prices successfully deleted.",
            "deleted_count": 2,
        }
        assert not MarketPriceModel.objects.filter(pk=self.price1.pk).exists()
        assert not MarketPriceModel.objects.filter(pk=self.price2.pk).exists()


class TestMarkAsHolidayView(APITestCase):
    """Test cases for Mark As Holiday View."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/markets/prices/mark-as-holiday"
        self.asset1: AssetModel = AssetModel.objects.create(
            short_name="TEST1",
            full_name="Test Asset 1",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        self.asset2: AssetModel = AssetModel.objects.create(
            short_name="TEST2",
            full_name="Test Asset 2",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        self.date1: date = date(year=2025, month=1, day=15)
        self.date2: date = date(year=2025, month=2, day=15)

        # Create market prices
        self.price1: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset1,
            date=self.date1,
            price=100.0,
        )
        self.price2: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset1,
            date=self.date2,
            price=110.0,
        )
        self.price3: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset2,
            date=self.date1,
            price=200.0,
        )

    def test_mark_as_holiday_success_single_item(self) -> None:
        """
        GIVEN market prices exist
        WHEN marking a single price as holiday
        THEN the price is marked as holiday with correct comment
        """
        response: Response = self.client.post(
            path=self.base_url,
            data=[{"short_name": "TEST1", "date": self.date1.isoformat()}],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Market prices marked as holiday.",
            "updated_count": 1,
            "not_found": [],
        }
        self.price1.refresh_from_db()
        assert self.price1.comment == SpecialComment.BANK_HOLIDAY
        assert self.price1.price is None

    def test_mark_as_holiday_success_multiple_items(self) -> None:
        """
        GIVEN market prices exist for multiple assets
        WHEN marking multiple prices as holiday
        THEN all prices are marked as holiday
        """
        response: Response = self.client.post(
            path=self.base_url,
            data=[
                {"short_name": "TEST1", "date": self.date1.isoformat()},
                {"short_name": "TEST2", "date": self.date1.isoformat()},
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Market prices marked as holiday.",
            "updated_count": 2,
            "not_found": [],
        }
        self.price1.refresh_from_db()
        self.price3.refresh_from_db()
        assert self.price1.comment == SpecialComment.BANK_HOLIDAY
        assert self.price1.price is None
        assert self.price3.comment == SpecialComment.BANK_HOLIDAY
        assert self.price3.price is None

    def test_mark_as_holiday_partial_success(self) -> None:
        """
        GIVEN some prices exist and some do not
        WHEN marking prices as holiday
        THEN existing prices are updated and not_found contains missing items
        """
        response: Response = self.client.post(
            path=self.base_url,
            data=[
                {"short_name": "TEST1", "date": self.date1.isoformat()},
                {"short_name": "NONEXISTENT", "date": self.date1.isoformat()},
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Market prices marked as holiday.",
            "updated_count": 1,
            "not_found": [f"NONEXISTENT on {self.date1}"],
        }
        self.price1.refresh_from_db()
        assert self.price1.comment == SpecialComment.BANK_HOLIDAY
        assert self.price1.price is None

    def test_mark_as_holiday_not_found(self) -> None:
        """
        GIVEN no matching prices exist
        WHEN marking prices as holiday
        THEN not_found contains all items and updated_count is 0
        """
        response: Response = self.client.post(
            path=self.base_url,
            data=[
                {"short_name": "NONEXISTENT1", "date": self.date1.isoformat()},
                {"short_name": "NONEXISTENT2", "date": self.date2.isoformat()},
            ],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Market prices marked as holiday.",
            "updated_count": 0,
            "not_found": [
                f"NONEXISTENT1 on {self.date1}",
                f"NONEXISTENT2 on {self.date2}",
            ],
        }

    def test_mark_as_holiday_empty_list(self) -> None:
        """
        GIVEN an empty list
        WHEN marking prices as holiday
        THEN a 400 Bad Request error is returned
        """
        response: Response = self.client.post(
            path=self.base_url,
            data=[],
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "List cannot be empty" in str(response.json())

    def test_mark_as_holiday_missing_short_name(self) -> None:
        """
        GIVEN a request with missing short_name
        WHEN marking prices as holiday
        THEN a 400 Bad Request error is returned
        """
        response: Response = self.client.post(
            path=self.base_url,
            data=[{"date": self.date1.isoformat()}],
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "short_name" in str(response.json())

    def test_mark_as_holiday_missing_date(self) -> None:
        """
        GIVEN a request with missing date
        WHEN marking prices as holiday
        THEN a 400 Bad Request error is returned
        """
        response: Response = self.client.post(
            path=self.base_url,
            data=[{"short_name": "TEST1"}],
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "date" in str(response.json())

    def test_mark_as_holiday_does_not_affect_other_prices(self) -> None:
        """
        GIVEN market prices exist for multiple dates
        WHEN marking one price as holiday
        THEN other prices remain unchanged
        """
        original_price2: float | None = self.price2.price
        original_comment2: str | None = self.price2.comment

        response: Response = self.client.post(
            path=self.base_url,
            data=[{"short_name": "TEST1", "date": self.date1.isoformat()}],
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        self.price2.refresh_from_db()
        assert self.price2.price == original_price2
        assert self.price2.comment == original_comment2
