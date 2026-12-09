"""Tests for market chart views."""

import json
from datetime import date

from django.test import Client, TestCase
from freezegun import freeze_time

from core.models import LocationChoices
from core.testing import DjangoTemplateTestResponse
from data_visualization.services.cache import (
    VisualizationPageCacheName,
    bump_visualization_page_cache,
)
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
)


@freeze_time(time_to_freeze="2025-12-16")
class TestMarketChartsView(TestCase):
    """Test cases for market_charts_view."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        bump_visualization_page_cache(
            cache_name=VisualizationPageCacheName.MARKET_PRICE_DISPLAY
        )
        self.client: Client = Client()
        self.base_url: str = "/market-charts/"
        self.reference_date: date = date(year=2025, month=12, day=15)
        self.previous_curve_date: date = date(year=2025, month=12, day=12)
        self.asset_equity_index: AssetModel = AssetModel.objects.create(
            short_name="SP500",
            full_name="S&P 500",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
        )
        self.asset_fx: AssetModel = AssetModel.objects.create(
            short_name="EURUSD",
            full_name="Euro US Dollar",
            asset_id=2,
            asset_class=AssetClassChoices.FX,
            asset_type=AssetTypeChoices.FX_SPOT_RATE,
            location=LocationChoices.EU,
        )
        self.asset_crypto: AssetModel = AssetModel.objects.create(
            short_name="BTC",
            full_name="Bitcoin",
            asset_id=3,
            asset_class=AssetClassChoices.CRYPTO,
            asset_type=AssetTypeChoices.CRYPTO_SPOT_RATE,
            location=LocationChoices.US,
        )
        self.asset_commodity: AssetModel = AssetModel.objects.create(
            short_name="Gold",
            full_name="Gold",
            asset_id=4,
            asset_class=AssetClassChoices.COMMODITIES,
            asset_type=AssetTypeChoices.COMMODITIY_FUTURE_SPOT_PRICE,
            location=LocationChoices.US,
        )
        self.asset_rate: AssetModel = AssetModel.objects.create(
            short_name="UST10Y",
            full_name="US Treasury 10 Year",
            asset_id=5,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            location=LocationChoices.US,
            maturity=10.0,
        )

    def test_market_charts_view_success(self) -> None:
        """
        GIVEN valid parameters
        WHEN accessing market charts view
        THEN the view renders successfully with chart data
        """
        params: dict[str, str] = {
            "reference_date": self.reference_date.isoformat(),
            "previous_curve_date": self.previous_curve_date.isoformat(),
        }
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data=params
        )

        assert response.status_code == 200
        default_reference_date: date = date(year=2025, month=12, day=15)
        default_previous_curve_date: date = date(year=2025, month=12, day=12)
        assert {
            "reference_date": response.context.get("reference_date"),
            "previous_curve_date": response.context.get("previous_curve_date"),
            "default_reference_date": response.context.get("default_reference_date"),
            "default_previous_curve_date": response.context.get(
                "default_previous_curve_date"
            ),
        } == {
            "reference_date": self.reference_date.isoformat(),
            "previous_curve_date": self.previous_curve_date.isoformat(),
            "default_reference_date": default_reference_date.isoformat(),
            "default_previous_curve_date": default_previous_curve_date.isoformat(),
        }
        dropdown_values_str = response.context.get("dropdown_values")
        assert dropdown_values_str is not None
        dropdown_values = json.loads(s=dropdown_values_str)
        assert dropdown_values == {
            "equity_index": [{"short_name": "SP500", "full_name": "S&P 500"}],
            "fx": [{"short_name": "EURUSD", "full_name": "Euro US Dollar"}],
            "crypto": [{"short_name": "BTC", "full_name": "Bitcoin"}],
            "commodity": [{"short_name": "Gold", "full_name": "Gold"}],
            "rates": [{"short_name": "UST10Y", "full_name": "US Treasury 10 Year"}],
            "locations": [
                "United States",
                "Europe",
                "France",
                "Japan",
                "Germany",
                "Spain",
                "Italy",
            ],
        }
        selected_values_str = response.context.get("selected_values")
        assert selected_values_str is not None
        selected_values = json.loads(s=selected_values_str)
        assert selected_values == {
            "reference_date": self.reference_date.isoformat(),
            "previous_curve_date": self.previous_curve_date.isoformat(),
            "yield_curve_location": "United States",
            "equity_index_name": "SP500",
            "fx_name": "EURUSD",
            "crypto_name": "BTC",
            "commodity_name": "Gold",
            "main_rate": "UST10Y",
            "spread_rate": None,
            "equity_index_chart_duration": "1M",
            "fx_chart_duration": "1M",
            "crypto_chart_duration": "1M",
            "commodity_chart_duration": "1M",
            "spread_rates_chart_duration": "1M",
            "equity_index_name_compare": None,
            "fx_name_compare": None,
            "crypto_name_compare": None,
            "commodity_name_compare": None,
        }
        labels_str = response.context.get("labels")
        assert labels_str is not None
        labels = json.loads(s=labels_str)
        assert labels == {
            "equity_index": "S&P 500",
            "fx": "Euro US Dollar",
            "crypto": "Bitcoin",
            "commodity": "Gold",
            "yield_curve_location": "United States",
            "main_rate": "UST10Y",
            "main_rate_full_name": "US Treasury 10 Year",
            "spread_rate": None,
            "equity_index_name_compare": None,
            "fx_name_compare": None,
            "crypto_name_compare": None,
            "commodity_name_compare": None,
        }
        market_data_str = response.context.get("market_data")
        assert market_data_str is not None
        market_data = json.loads(s=market_data_str)
        assert market_data == {
            "equity_index_prices": [],
            "equity_index_prices_compare": [],
            "fx_prices": [],
            "fx_prices_compare": [],
            "crypto_prices": [],
            "crypto_prices_compare": [],
            "commodity_prices": [],
            "commodity_prices_compare": [],
            "reference_yield_curve": [],
            "previous_yield_curve": [],
            "spread_rates": [],
        }

    def test_market_charts_view_default_values(self) -> None:
        """
        GIVEN no parameters
        WHEN accessing market charts view
        THEN default values are used
        """
        response: DjangoTemplateTestResponse = self.client.get(path=self.base_url)

        assert response.status_code == 200
        default_reference_date: date = date(year=2025, month=12, day=15)
        default_previous_curve_date: date = date(year=2025, month=12, day=12)
        assert (
            response.context.get("reference_date") == default_reference_date.isoformat()
        )
        assert (
            response.context.get("previous_curve_date")
            == default_previous_curve_date.isoformat()
        )
        assert (
            response.context.get("default_reference_date")
            == default_reference_date.isoformat()
        )
        assert (
            response.context.get("default_previous_curve_date")
            == default_previous_curve_date.isoformat()
        )

    def test_market_charts_view_future_reference_date(self) -> None:
        """
        GIVEN a reference date in the future
        WHEN accessing market charts view
        THEN an error message is displayed
        """
        future_date: date = date(year=2025, month=12, day=17)
        params: dict[str, str] = {
            "reference_date": future_date.isoformat(),
            "previous_curve_date": self.previous_curve_date.isoformat(),
        }
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data=params
        )

        assert response.status_code == 200
        default_reference_date: date = date(year=2025, month=12, day=15)
        default_previous_curve_date: date = date(year=2025, month=12, day=12)
        assert response.context.get("reference_date") == future_date.isoformat()
        assert (
            response.context.get("previous_curve_date")
            == self.previous_curve_date.isoformat()
        )
        assert (
            response.context.get("default_reference_date")
            == default_reference_date.isoformat()
        )
        assert (
            response.context.get("default_previous_curve_date")
            == default_previous_curve_date.isoformat()
        )
        error_messages = response.context.get("error_messages")
        assert error_messages is not None
        assert json.loads(s=error_messages) == {
            "reference_date": "Reference date 2025-12-17 must be before today 2025-12-16."
        }

    def test_market_charts_view_reference_date_before_previous_curve_date(self) -> None:
        """
        GIVEN a reference date before the previous curve date
        WHEN accessing market charts view
        THEN an error message is displayed
        """
        params: dict[str, str] = {
            "reference_date": self.previous_curve_date.isoformat(),
            "previous_curve_date": self.reference_date.isoformat(),
        }
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data=params
        )

        assert response.status_code == 200
        default_reference_date: date = date(year=2025, month=12, day=15)
        default_previous_curve_date: date = date(year=2025, month=12, day=12)
        assert (
            response.context.get("reference_date")
            == self.previous_curve_date.isoformat()
        )
        assert (
            response.context.get("previous_curve_date")
            == self.reference_date.isoformat()
        )
        assert (
            response.context.get("default_reference_date")
            == default_reference_date.isoformat()
        )
        assert (
            response.context.get("default_previous_curve_date")
            == default_previous_curve_date.isoformat()
        )
        error_messages = response.context.get("error_messages")
        assert error_messages is not None
        assert json.loads(s=error_messages) == {
            "previous_curve_date": f"Reference date {self.previous_curve_date} must be greater than the previous curve date {self.reference_date}."
        }
