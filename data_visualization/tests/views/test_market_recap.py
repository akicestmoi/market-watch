"""Tests for market recap views."""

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
from data_visualization.services.config import FX_MATRIX_ORDER
from data_visualization.services.market_recap.fx_metrics import FxCurrencyMetrics
from data_visualization.services.market_recap.prices import (
    DisplayData,
    FxMatrixEntry,
    _DisplayAsset,
    _DisplayAssetbyLocation,
)
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
)


def _require_context_str(context_value: object | None) -> str:
    """Return a template context value that must be a JSON string."""
    assert isinstance(context_value, str)
    return context_value


def _expected_empty_fx_matrix() -> list[FxMatrixEntry]:
    """FX heatmap rows with zero pairwise moves (no FX spots in the fixture)."""
    return [
        FxMatrixEntry(
            currency=currency,
            EUR=0.0,
            USD=0.0,
            GBP=0.0,
            JPY=0.0,
            CHF=0.0,
            AUD=0.0,
            CNY=0.0,
        )
        for currency in FX_MATRIX_ORDER
    ]


def _expected_incomplete_fx_currency_metrics() -> list[FxCurrencyMetrics]:
    """FX metrics rows when the bilateral basket is incomplete."""
    return [
        FxCurrencyMetrics(
            currency=currency,
            peer_count=len(FX_MATRIX_ORDER) - 1,
            signed_strength=None,
            rms_log=None,
            dispersion=None,
            directional_coherence=None,
            matrix_complete=False,
        )
        for currency in FX_MATRIX_ORDER
    ]


@freeze_time(time_to_freeze="2025-12-16")
class TestMarketRecapView(TestCase):
    """Test cases for market_recap_view."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        bump_visualization_page_cache(
            cache_name=VisualizationPageCacheName.MARKET_PRICE_DISPLAY
        )
        self.client: Client = Client()
        self.base_url: str = "/market-recap/"
        self.reference_date: date = date(year=2025, month=12, day=15)
        self.previous_date: date = date(year=2025, month=12, day=12)

        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
        )
        self.reference_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset,
            date=self.reference_date,
            price=100.0,
        )
        self.previous_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset,
            date=self.previous_date,
            price=90.0,
        )

    def test_market_recap_view_success(self) -> None:
        """
        GIVEN valid reference and previous dates with market prices
        WHEN accessing market recap view
        THEN the view renders successfully with market data
        """
        params: dict[str, str] = {
            "reference_date": self.reference_date.isoformat(),
            "previous_date": self.previous_date.isoformat(),
        }
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data=params
        )
        assert response.status_code == 200
        assert "upcoming_weeks" not in response.context
        assert {
            key: response.context.get(key)
            for key in (
                "day_events_by_location",
                "data_to_display",
                "left_asset_classes",
                "right_asset_classes",
                "reference_date",
                "previous_date",
                "default_reference_date",
                "default_previous_date",
                "fx_matrix",
                "fx_currency_metrics",
            )
        } == {
            "day_events_by_location": [],
            "data_to_display": [
                DisplayData(
                    asset_class="Equity Index",
                    locations=[
                        _DisplayAssetbyLocation(
                            location="North America",
                            assets=[
                                _DisplayAsset(
                                    country=LocationChoices.US,
                                    asset="TEST",
                                    name="Test Asset",
                                    maturity=None,
                                    price=100.0,
                                    previous_price=90.0,
                                    price_change=10.0,
                                    price_change_pct=11.111111111111116,
                                )
                            ],
                        )
                    ],
                )
            ],
            "left_asset_classes": [
                "Equity Index",
                "Commodities",
                "Exchange Rates",
                "Crypto Exchange Rates",
                "Others",
            ],
            "right_asset_classes": ["Interest Rates"],
            "reference_date": self.reference_date.isoformat(),
            "previous_date": self.previous_date.isoformat(),
            "default_reference_date": self.reference_date.isoformat(),
            "default_previous_date": self.previous_date.isoformat(),
            "fx_matrix": _expected_empty_fx_matrix(),
            "fx_currency_metrics": _expected_incomplete_fx_currency_metrics(),
        }

    def test_market_recap_view_default_dates(self) -> None:
        """
        GIVEN no date parameters
        WHEN accessing market recap view
        THEN default dates are used
        """
        response: DjangoTemplateTestResponse = self.client.get(path=self.base_url)

        assert response.status_code == 200
        default_reference_date: date = date(year=2025, month=12, day=15)
        default_previous_date: date = date(year=2025, month=12, day=12)
        assert response.context.get("data_to_display") == [
            DisplayData(
                asset_class="Equity Index",
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="TEST",
                                name="Test Asset",
                                maturity=None,
                                price=100.0,
                                previous_price=90.0,
                                price_change=10.0,
                                price_change_pct=11.111111111111116,
                            )
                        ],
                    )
                ],
            )
        ]
        assert response.context.get("left_asset_classes") == [
            "Equity Index",
            "Commodities",
            "Exchange Rates",
            "Crypto Exchange Rates",
            "Others",
        ]
        assert response.context.get("right_asset_classes") == ["Interest Rates"]
        assert (
            response.context.get("reference_date") == default_reference_date.isoformat()
        )
        assert (
            response.context.get("previous_date") == default_previous_date.isoformat()
        )
        assert (
            response.context.get("default_reference_date")
            == default_reference_date.isoformat()
        )
        assert (
            response.context.get("default_previous_date")
            == default_previous_date.isoformat()
        )
        assert response.context.get("fx_matrix") == _expected_empty_fx_matrix()
        assert (
            response.context.get("fx_currency_metrics")
            == _expected_incomplete_fx_currency_metrics()
        )

    def test_market_recap_view_future_reference_date(self) -> None:
        """
        GIVEN a reference date in the future
        WHEN accessing market recap view
        THEN an error message is displayed
        """
        future_date: date = date(year=2025, month=12, day=17)
        params: dict[str, str] = {
            "reference_date": future_date.isoformat(),
            "previous_date": self.previous_date.isoformat(),
        }
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data=params
        )

        assert response.status_code == 200
        default_reference_date: date = date(year=2025, month=12, day=15)
        default_previous_date: date = date(year=2025, month=12, day=12)
        assert response.context.get("data_to_display") == [
            DisplayData(
                asset_class="Equity Index",
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="TEST",
                                name="Test Asset",
                                maturity=None,
                                price=None,
                                previous_price=90.0,
                                price_change=None,
                                price_change_pct=None,
                            ),
                        ],
                    ),
                ],
            ),
        ]
        assert response.context.get("left_asset_classes") == [
            "Equity Index",
            "Commodities",
            "Exchange Rates",
            "Crypto Exchange Rates",
            "Others",
        ]
        assert response.context.get("right_asset_classes") == ["Interest Rates"]
        assert response.context.get("reference_date") == future_date.isoformat()
        assert response.context.get("previous_date") == self.previous_date.isoformat()
        assert (
            response.context.get("default_reference_date")
            == default_reference_date.isoformat()
        )
        assert (
            response.context.get("default_previous_date")
            == default_previous_date.isoformat()
        )
        assert response.context.get("fx_matrix") == _expected_empty_fx_matrix()
        assert (
            response.context.get("fx_currency_metrics")
            == _expected_incomplete_fx_currency_metrics()
        )

    def test_market_recap_view_reference_date_before_previous(self) -> None:
        """
        GIVEN a reference date before the previous date
        WHEN accessing market recap view
        THEN an error message is displayed
        """
        params: dict[str, str] = {
            "reference_date": self.previous_date.isoformat(),
            "previous_date": self.reference_date.isoformat(),
        }
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data=params
        )

        assert response.status_code == 200
        default_reference_date: date = date(year=2025, month=12, day=15)
        default_previous_date: date = date(year=2025, month=12, day=12)
        assert response.context.get("data_to_display") == [
            DisplayData(
                asset_class="Equity Index",
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="TEST",
                                name="Test Asset",
                                maturity=None,
                                price=90.0,
                                previous_price=100.0,
                                price_change=-10.0,
                                price_change_pct=-9.999999999999998,
                            ),
                        ],
                    ),
                ],
            ),
        ]
        assert response.context.get("left_asset_classes") == [
            "Equity Index",
            "Commodities",
            "Exchange Rates",
            "Crypto Exchange Rates",
            "Others",
        ]
        assert response.context.get("right_asset_classes") == ["Interest Rates"]
        assert response.context.get("reference_date") == self.previous_date.isoformat()
        assert response.context.get("previous_date") == self.reference_date.isoformat()
        assert (
            response.context.get("default_reference_date")
            == default_reference_date.isoformat()
        )
        assert (
            response.context.get("default_previous_date")
            == default_previous_date.isoformat()
        )
        assert response.context.get("fx_matrix") == _expected_empty_fx_matrix()
        assert (
            response.context.get("fx_currency_metrics")
            == _expected_incomplete_fx_currency_metrics()
        )
        assert json.loads(
            s=_require_context_str(context_value=response.context.get("error_messages"))
        ) == {
            "previous_date": f"Reference date {
                self.previous_date
            } must be greater than the previous date {self.reference_date}."
        }

    def test_market_recap_view_no_reference_data(self) -> None:
        """
        GIVEN a reference date with no market prices
        WHEN accessing market recap view
        THEN an error message is displayed
        """
        self.reference_price.delete()
        params: dict[str, str] = {
            "reference_date": self.reference_date.isoformat(),
            "previous_date": self.previous_date.isoformat(),
        }
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data=params
        )

        assert response.status_code == 200
        assert response.context.get("data_to_display") == [
            DisplayData(
                asset_class="Equity Index",
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="TEST",
                                name="Test Asset",
                                maturity=None,
                                price=None,
                                previous_price=90.0,
                                price_change=None,
                                price_change_pct=None,
                            ),
                        ],
                    ),
                ],
            ),
        ]
        assert response.context.get("left_asset_classes") == [
            "Equity Index",
            "Commodities",
            "Exchange Rates",
            "Crypto Exchange Rates",
            "Others",
        ]
        assert response.context.get("right_asset_classes") == ["Interest Rates"]
        assert response.context.get("reference_date") == self.reference_date.isoformat()
        assert response.context.get("previous_date") == self.previous_date.isoformat()
        assert (
            response.context.get("default_reference_date")
            == self.reference_date.isoformat()
        )
        assert (
            response.context.get("default_previous_date")
            == self.previous_date.isoformat()
        )
        assert response.context.get("fx_matrix") == _expected_empty_fx_matrix()
        assert (
            response.context.get("fx_currency_metrics")
            == _expected_incomplete_fx_currency_metrics()
        )
        assert json.loads(
            s=_require_context_str(context_value=response.context.get("error_messages"))
        ) == {
            "reference_market_prices": f"No data found for reference date {
                self.reference_date
            }."
        }

    def test_market_recap_view_no_previous_data(self) -> None:
        """
        GIVEN a previous date with no market prices
        WHEN accessing market recap view
        THEN reference data is displayed with None for previous fields
        """
        self.previous_price.delete()
        params: dict[str, str] = {
            "reference_date": self.reference_date.isoformat(),
            "previous_date": self.previous_date.isoformat(),
        }
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data=params
        )

        assert response.status_code == 200
        assert response.context.get("data_to_display") == [
            DisplayData(
                asset_class="Equity Index",
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="TEST",
                                name="Test Asset",
                                maturity=None,
                                price=100.0,
                                previous_price=None,
                                price_change=None,
                                price_change_pct=None,
                            )
                        ],
                    )
                ],
            )
        ]
        assert response.context.get("left_asset_classes") == [
            "Equity Index",
            "Commodities",
            "Exchange Rates",
            "Crypto Exchange Rates",
            "Others",
        ]
        assert response.context.get("right_asset_classes") == ["Interest Rates"]
        assert response.context.get("reference_date") == self.reference_date.isoformat()
        assert response.context.get("previous_date") == self.previous_date.isoformat()
        assert (
            response.context.get("default_reference_date")
            == self.reference_date.isoformat()
        )
        assert (
            response.context.get("default_previous_date")
            == self.previous_date.isoformat()
        )
        assert response.context.get("fx_matrix") == _expected_empty_fx_matrix()
        assert (
            response.context.get("fx_currency_metrics")
            == _expected_incomplete_fx_currency_metrics()
        )
        assert json.loads(
            s=_require_context_str(context_value=response.context.get("error_messages"))
        ) == {
            "previous_market_prices": f"No data found for reference date {
                self.previous_date
            }."
        }

    def test_market_recap_view_some_assets_no_reference_data(self) -> None:
        """
        GIVEN some assets have reference data and some don't
        WHEN accessing market recap view
        THEN all assets are correctly displayed
        """
        asset2: AssetModel = AssetModel.objects.create(
            short_name="TEST2",
            full_name="Test Asset 2",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
        )
        MarketPriceModel.objects.create(
            asset=asset2,
            date=self.previous_date,
            price=85.0,
        )

        params: dict[str, str] = {
            "reference_date": self.reference_date.isoformat(),
            "previous_date": self.previous_date.isoformat(),
        }
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data=params
        )

        assert response.status_code == 200
        assert response.context.get("data_to_display") == [
            DisplayData(
                asset_class="Equity Index",
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="TEST",
                                name="Test Asset",
                                maturity=None,
                                price=100.0,
                                previous_price=90.0,
                                price_change=10.0,
                                price_change_pct=11.111111111111116,
                            ),
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="TEST2",
                                name="Test Asset 2",
                                maturity=None,
                                price=None,
                                previous_price=85.0,
                                price_change=None,
                                price_change_pct=None,
                            ),
                        ],
                    )
                ],
            )
        ]
        assert response.context.get("left_asset_classes") == [
            "Equity Index",
            "Commodities",
            "Exchange Rates",
            "Crypto Exchange Rates",
            "Others",
        ]
        assert response.context.get("right_asset_classes") == ["Interest Rates"]
        assert response.context.get("reference_date") == self.reference_date.isoformat()
        assert response.context.get("previous_date") == self.previous_date.isoformat()
        assert (
            response.context.get("default_reference_date")
            == self.reference_date.isoformat()
        )
        assert (
            response.context.get("default_previous_date")
            == self.previous_date.isoformat()
        )
        assert response.context.get("fx_matrix") == _expected_empty_fx_matrix()
        assert (
            response.context.get("fx_currency_metrics")
            == _expected_incomplete_fx_currency_metrics()
        )

    def test_market_recap_view_some_assets_no_previous_data(self) -> None:
        """
        GIVEN some assets have previous data and some don't
        WHEN accessing market recap view
        THEN assets without previous data show with None for previous fields
        """
        asset2: AssetModel = AssetModel.objects.create(
            short_name="TEST2",
            full_name="Test Asset 2",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
        )
        MarketPriceModel.objects.create(
            asset=asset2,
            date=self.reference_date,
            price=95.0,
        )

        params: dict[str, str] = {
            "reference_date": self.reference_date.isoformat(),
            "previous_date": self.previous_date.isoformat(),
        }
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data=params
        )

        assert response.status_code == 200
        assert response.context.get("data_to_display") == [
            DisplayData(
                asset_class="Equity Index",
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="TEST",
                                name="Test Asset",
                                maturity=None,
                                price=100.0,
                                previous_price=90.0,
                                price_change=10.0,
                                price_change_pct=11.111111111111116,
                            ),
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="TEST2",
                                name="Test Asset 2",
                                maturity=None,
                                price=95.0,
                                previous_price=None,
                                price_change=None,
                                price_change_pct=None,
                            ),
                        ],
                    )
                ],
            )
        ]
        assert response.context.get("left_asset_classes") == [
            "Equity Index",
            "Commodities",
            "Exchange Rates",
            "Crypto Exchange Rates",
            "Others",
        ]
        assert response.context.get("right_asset_classes") == ["Interest Rates"]
        assert response.context.get("reference_date") == self.reference_date.isoformat()
        assert response.context.get("previous_date") == self.previous_date.isoformat()
        assert (
            response.context.get("default_reference_date")
            == self.reference_date.isoformat()
        )
        assert (
            response.context.get("default_previous_date")
            == self.previous_date.isoformat()
        )
        assert response.context.get("fx_matrix") == _expected_empty_fx_matrix()
        assert (
            response.context.get("fx_currency_metrics")
            == _expected_incomplete_fx_currency_metrics()
        )
