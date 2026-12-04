"""Tests for price-update log API views."""

from datetime import date, timedelta

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from core.services.calendar import get_local_today
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceUpdateLogModel,
)


class TestPriceUpdateLogsViews(APITestCase):
    """Test cases for Price Update Logs Views."""

    GET_PRICE_UPDATE_LOGS_URL: str = "/get-price-update-logs"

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
        self.price_date: date = date(year=2024, month=1, day=15)
        self.previous_date: date = date(year=2024, month=1, day=14)
        self.market_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset,
            date=self.price_date,
            price=100.0,
        )
        self.log: PriceUpdateLogModel = PriceUpdateLogModel.objects.create(
            market_price=self.market_price,
            logs="First log on first market price",
        )
        PriceUpdateLogModel.objects.create(
            market_price=self.market_price,
            logs="Second log on first market price",
        )
        previous_date: date = self.price_date - timedelta(days=1)
        self.previous_market_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset,
            date=previous_date,
            price=100.0,
        )
        PriceUpdateLogModel.objects.create(
            market_price=self.previous_market_price,
            logs="Third log on previous market price",
        )
        self.other_asset: AssetModel = AssetModel.objects.create(
            short_name="OTHER_TEST",
            full_name="Test OtherAsset",
            asset_id=2,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
        )
        self.other_market_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.other_asset,
            date=self.price_date,
            price=10.0,
        )
        PriceUpdateLogModel.objects.create(
            market_price=self.other_market_price,
            logs="Fourth log on other asset's market price",
        )

    def test_get_price_update_logs_success(self) -> None:
        """
        GIVEN existing price update logs
        WHEN the GET price update logs endpoint is called
        THEN the list of all price update logs should be returned
        """
        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_PRICE_UPDATE_LOGS_URL}"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "logs": "Fourth log on other asset's market price",
                "market_price_id": self.other_market_price.pk,
            },
            {
                "logs": "Third log on previous market price",
                "market_price_id": self.previous_market_price.pk,
            },
            {
                "logs": "Second log on first market price",
                "market_price_id": self.market_price.pk,
            },
            {
                "logs": "First log on first market price",
                "market_price_id": self.market_price.pk,
            },
        ]

    def test_get_price_update_logs_with_filters(self) -> None:
        """
        GIVEN existing price update logs
        WHEN the GET price update logs endpoint is called with filters
        THEN the list of price update logs should be returned
        """
        params: dict[str, str] = {
            "price_date": self.price_date.isoformat(),
            "short_name": "TEST",
        }
        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_PRICE_UPDATE_LOGS_URL}", data=params
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "logs": "Second log on first market price",
                "market_price_id": self.market_price.pk,
            },
            {
                "logs": "First log on first market price",
                "market_price_id": self.market_price.pk,
            },
        ]

    def test_get_price_update_logs_with_price_date_only(self) -> None:
        """
        GIVEN existing price update logs
        WHEN the GET price update logs endpoint is called with price_date filter only
        THEN the list of price update logs should be returned
        """
        params: dict[str, str] = {
            "price_date": self.price_date.isoformat(),
        }
        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_PRICE_UPDATE_LOGS_URL}", data=params
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "logs": "Fourth log on other asset's market price",
                "market_price_id": self.other_market_price.pk,
            },
            {
                "logs": "Second log on first market price",
                "market_price_id": self.market_price.pk,
            },
            {
                "logs": "First log on first market price",
                "market_price_id": self.market_price.pk,
            },
        ]

    def test_get_price_update_logs_with_short_name_only(self) -> None:
        """
        GIVEN existing price update logs
        WHEN the GET price update logs endpoint is called with short_name filter only
        THEN the list of price update logs should be returned
        """
        params: dict[str, str] = {
            "short_name": self.asset.short_name,
        }
        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_PRICE_UPDATE_LOGS_URL}", data=params
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "logs": "Third log on previous market price",
                "market_price_id": self.previous_market_price.pk,
            },
            {
                "logs": "Second log on first market price",
                "market_price_id": self.market_price.pk,
            },
            {
                "logs": "First log on first market price",
                "market_price_id": self.market_price.pk,
            },
        ]

    def test_get_price_update_logs_with_nonexistent_asset(self) -> None:
        """
        GIVEN existing price update logs
        WHEN the GET price update logs endpoint is called with a nonexistent asset
        THEN the response should be a 404 error
        """
        params: dict[str, str] = {
            "short_name": "NONEXISTENT",
        }
        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_PRICE_UPDATE_LOGS_URL}", data=params
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert (
            response.json()["message"]
            == "No AssetModel found matching {'short_name': 'NONEXISTENT'}"
        )

    def test_get_price_update_logs_filters_on_nonexistent_date(self) -> None:
        """
        GIVEN existing price update logs
        WHEN the GET price update logs endpoint is called with a nonexistent date
        THEN the response should be a 200 OK and an empty list
        """
        params: dict[str, str] = {
            "price_date": (get_local_today() + timedelta(days=100)).isoformat(),
            "short_name": self.asset.short_name,
        }
        response: Response = self.client.get(
            path=f"{self.base_url}{self.GET_PRICE_UPDATE_LOGS_URL}", data=params
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []
