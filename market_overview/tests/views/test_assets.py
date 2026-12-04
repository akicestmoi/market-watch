"""Tests for asset API views."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from core.services.calendar import get_local_today
from market_overview.models.common import LocationChoices
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
)
from market_overview.services.market_data import AssetNames


class TestAssetsViews(APITestCase):
    """Test cases for Assets Views."""

    GENERATE_BASE_ASSETS_URL: str = "/generate-base-assets-data"
    GET_ASSET_NAMES_URL: str = "/get-asset-names"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/markets/asset"
        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )

    @patch(target="json.load")
    @patch(target="builtins.open")
    def test_generate_base_assets_data_success(
        self, mock_open: MagicMock, mock_json_load: MagicMock
    ) -> None:
        """
        GIVEN a valid JSON file
        WHEN the generate base assets data view is called
        THEN new data should be added without deleting the existing data
        """
        mock_open.return_value.__enter__.return_value = MagicMock()
        mock_json_load.return_value = [
            {
                "id": 2,
                "short_name": "NEW_TEST",
                "full_name": "Test Asset",
                "asset_class": "EQUITY_INDEX",
                "location": None,
                "maturity": None,
                "asset_type": "EQUITY_INDEX",
                "ticker": "^TEST",
                "source": "YAHOO",
            }
        ]

        response: Response = self.client.post(
            path=f"{self.base_url}{self.GENERATE_BASE_ASSETS_URL}",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"message": "Asset data successfully generated."}
        assert AssetModel.objects.filter(short_name="NEW_TEST").exists()
        assert AssetModel.objects.filter(short_name="TEST").exists()

    @patch(target="builtins.open")
    @patch(target="json.load")
    def test_generate_base_assets_data_update_existing_asset(
        self, mock_json_load: MagicMock, mock_open: MagicMock
    ) -> None:
        """
        GIVEN an existing in database
        WHEN asset generation is called for an asset with the same short_name
        THEN the existing asset should be updated regardless of other fields
        """
        mock_json_load.return_value = [
            {
                "id": 2,
                "short_name": "TEST",
                "full_name": "Updated Asset",
                "asset_class": "EQUITY_INDEX",
                "location": None,
                "maturity": None,
                "asset_type": "EQUITY_INDEX",
                "ticker": "^TEST",
                "source": "YAHOO",
            }
        ]
        mock_file: MagicMock = MagicMock()
        mock_open.return_value.__enter__.return_value = mock_file

        response: Response = self.client.post(
            path=f"{self.base_url}{self.GENERATE_BASE_ASSETS_URL}",
        )

        assert response.status_code == status.HTTP_200_OK
        assert AssetModel.objects.count() == 1
        asset: AssetModel = AssetModel.objects.get(short_name="TEST")
        assert asset.asset_id == 2
        assert asset.full_name == "Updated Asset"

    @patch(target="builtins.open")
    @patch(target="json.load")
    def test_generate_base_assets_data_empty_array(
        self, mock_json_load: MagicMock, mock_open: MagicMock
    ) -> None:
        """
        GIVEN an empty JSON array
        WHEN the generate base assets data view is called
        THEN the base assets data should be empty
        """
        self.asset.delete()
        mock_json_load.return_value = []
        mock_file: MagicMock = MagicMock()
        mock_open.return_value.__enter__.return_value = mock_file

        response: Response = self.client.post(
            path=f"{self.base_url}{self.GENERATE_BASE_ASSETS_URL}",
        )

        assert response.status_code == status.HTTP_200_OK
        assert AssetModel.objects.count() == 0

    @patch(target="builtins.open")
    @patch(target="json.load")
    def test_generate_base_assets_data_cannot_duplicate_asset_short_name(
        self, mock_json_load: MagicMock, mock_open: MagicMock
    ) -> None:
        """
        GIVEN an existing asset in database
        WHEN asset generation is called for an asset with the same short_name
        THEN an error should be raised
        """
        mock_json_load.return_value = [
            {
                "id": 1,
                "short_name": "TEST",
                "full_name": "Updated Asset",
                "asset_class": "EQUITY_INDEX",
                "location": None,
                "maturity": None,
                "asset_type": "EQUITY_INDEX",
                "ticker": "^TEST",
                "source": "YAHOO",
            },
            {
                "id": 2,
                "short_name": "TEST",
                "full_name": "Duplicated Asset",
                "asset_class": "EQUITY_INDEX",
                "location": None,
                "maturity": None,
                "asset_type": "EQUITY_INDEX",
                "ticker": "^TEST2",
                "source": "YAHOO",
            },
        ]
        mock_file: MagicMock = MagicMock()
        mock_open.return_value.__enter__.return_value = mock_file

        response: Response = self.client.post(
            path=f"{self.base_url}{self.GENERATE_BASE_ASSETS_URL}",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error": "Validation",
            "message": "Duplicate asset short_name found: ['TEST']",
            "status_code": 400,
        }

    @patch(target="builtins.open")
    @patch(target="json.load")
    def test_generate_base_assets_data_missing_required_fields(
        self, mock_json_load: MagicMock, mock_open: MagicMock
    ) -> None:
        """
        GIVEN a JSON file with missing required fields (short_name)
        WHEN the generate base assets data view is called
        THEN an error should be raised
        """
        mock_json_load.return_value = [
            {
                "id": 1,
            }
        ]
        mock_file: MagicMock = MagicMock()
        mock_open.return_value.__enter__.return_value = mock_file

        response: Response = self.client.post(
            path=f"{self.base_url}{self.GENERATE_BASE_ASSETS_URL}",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        _pydantic_missing_detail: str = (
            "    For further information visit "
            "https://errors.pydantic.dev/2.14/v/missing\n"
        )
        assert response.json() == {
            "error": "Validation",
            "status_code": 400,
            "message": (
                "Invalid market_data.json: 8 validation errors for "
                "list[_AssetJsonRecord]\n"
                "0.short_name\n"
                "  Field required [type=missing, input_value={'id': 1}, "
                "input_type=dict]\n"
                f"{_pydantic_missing_detail}"
                "0.asset_class\n"
                "  Field required [type=missing, input_value={'id': 1}, "
                "input_type=dict]\n"
                f"{_pydantic_missing_detail}"
                "0.location\n"
                "  Field required [type=missing, input_value={'id': 1}, "
                "input_type=dict]\n"
                f"{_pydantic_missing_detail}"
                "0.full_name\n"
                "  Field required [type=missing, input_value={'id': 1}, "
                "input_type=dict]\n"
                f"{_pydantic_missing_detail}"
                "0.maturity\n"
                "  Field required [type=missing, input_value={'id': 1}, "
                "input_type=dict]\n"
                f"{_pydantic_missing_detail}"
                "0.asset_type\n"
                "  Field required [type=missing, input_value={'id': 1}, "
                "input_type=dict]\n"
                f"{_pydantic_missing_detail}"
                "0.ticker\n"
                "  Field required [type=missing, input_value={'id': 1}, "
                "input_type=dict]\n"
                f"{_pydantic_missing_detail}"
                "0.source\n"
                "  Field required [type=missing, input_value={'id': 1}, "
                "input_type=dict]\n"
                f"{_pydantic_missing_detail.rstrip(chr(10))}"
            ),
        }

    def test_get_asset_names_success(self) -> None:
        """
        GIVEN existing assets in database
        WHEN the get asset names view is called
        THEN the asset names should be returned
        """
        response: Response = self.client.get(
            f"{self.base_url}{self.GET_ASSET_NAMES_URL}"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            AssetNames(
                short_name="TEST",
                full_name="Test Asset",
            )
        ]

    def test_get_asset_names_with_filters(self) -> None:
        """
        GIVEN existing assets in database
        WHEN the get asset names view is called with filters
        THEN only filtered asset names should be returned
        """
        AssetModel.objects.create(
            short_name="TEST2",
            full_name="Test Asset 2",
            asset_id=2,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            location=LocationChoices.US,
        )
        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_ASSET_NAMES_URL}",
            data={
                "asset_class": AssetClassChoices.RATES,
                "asset_type": AssetTypeChoices.GOVERNMENT_BOND_RATE,
            },
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            AssetNames(
                short_name="TEST2",
                full_name="Test Asset 2",
            )
        ]

    def test_get_asset_names_with_non_existent_filter(self) -> None:
        """
        GIVEN non-existent filter values
        WHEN the get asset names view is called
        THEN an empty result should be returned
        """
        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_ASSET_NAMES_URL}",
            data={"asset_class": AssetClassChoices.CRYPTO},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []

    def test_get_asset_names_ordering(self) -> None:
        """
        GIVEN existing assets in database
        WHEN the get asset names view is called
        THEN the asset names should be ordered by asset_id
        """
        AssetModel.objects.create(
            short_name="TEST3",
            full_name="Test Asset 3",
            asset_id=3,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        AssetModel.objects.create(
            short_name="TEST2",
            full_name="Test Asset 2",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )

        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_ASSET_NAMES_URL}"
        )
        response_data: list[AssetNames] = response.json()

        assert response.status_code == status.HTTP_200_OK
        assert len(response_data) == 3
        assert [asset["short_name"] for asset in response_data] == [
            "TEST",
            "TEST2",
            "TEST3",
        ]

    def test_get_asset_details_success(self) -> None:
        """
        GIVEN an existing asset in database
        WHEN the get asset details view is called
        THEN the asset details should be returned
        """
        params: dict[str, str] = {
            "short_name": "TEST",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "asset_class": "EQUITY_INDEX",
            "asset_id": 1,
            "asset_type": "EQUITY_INDEX",
            "full_name": "Test Asset",
            "location": None,
            "maturity": None,
            "short_name": "TEST",
            "source": "",
            "ticker": "",
        }

    def test_get_asset_details_not_found(self) -> None:
        """
        GIVEN a non-existent asset
        WHEN the get asset details view is called
        THEN a 404 Not Found error should be returned
        """
        params: dict[str, str] = {
            "short_name": "NONEXISTENT",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == {
            "error": "NotFound",
            "message": "No AssetModel found matching {'short_name': 'NONEXISTENT'}",
            "status_code": 404,
        }

    def test_delete_asset_success(self) -> None:
        """
        GIVEN an existing asset in database
        WHEN the delete asset view is called
        THEN the asset should be deleted
        """
        query_params: str = "short_name=TEST"
        response: Response = self.client.delete(path=f"{self.base_url}?{query_params}")

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"message": "Asset deleted successfully."}
        assert not AssetModel.objects.filter(short_name="TEST").exists()

    def test_delete_asset_not_found(self) -> None:
        """
        GIVEN a non-existent asset
        WHEN the delete asset view is called
        THEN a 404 Not Found error should be returned
        """
        query_params: str = "short_name=NONEXISTENT"
        response: Response = self.client.delete(path=f"{self.base_url}?{query_params}")

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == {
            "error": "NotFound",
            "message": "No AssetModel found matching {'short_name': 'NONEXISTENT'}",
            "status_code": 404,
        }

    def test_get_asset_details_missing_short_name(self) -> None:
        """
        GIVEN a missing short_name parameter
        WHEN the get asset details view is called
        THEN a 400 Bad Request error should be returned
        """
        response: Response = self.client.get(path=f"{self.base_url}")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"short_name": ["This field is required."]}
        }

    def test_delete_asset_with_related_market_price(self) -> None:
        """
        GIVEN an asset with related MarketPriceModel
        WHEN the delete asset view is called
        THEN all related MarketPriceModel should be deleted along with the asset
        """
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=get_local_today(),
            price=100.0,
        )
        MarketPriceModel.objects.create(
            asset=self.asset,
            date=get_local_today() - timedelta(days=1),
            price=110.0,
        )

        response: Response = self.client.delete(path=f"{self.base_url}?short_name=TEST")

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"message": "Asset deleted successfully."}
        assert not AssetModel.objects.filter(short_name="TEST").exists()
        assert MarketPriceModel.objects.filter(asset__short_name="TEST").count() == 0
