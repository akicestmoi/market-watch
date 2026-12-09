"""Tests for market chart visualization services."""

from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from django.test import TestCase

from core.models import LocationChoices
from data_visualization.services.market_charts.charts_data import (
    ChartDuration,
    MarketChartsData,
    MarketChartsDropdownValues,
    MarketChartsFrontData,
    MarketChartsLabels,
    get_market_charts_data,
    get_market_charts_dropdown_values,
    get_market_charts_labels,
)
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
)
from market_overview.services.market_data import (
    AssetNames,
    HistoricalPrice,
    YieldCurvePoint,
)


class TestMarketChartServices(TestCase):
    """Test cases for market_charts functions."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.reference_date: date = date(year=2024, month=1, day=15)
        self.previous_curve_date: date = date(year=2024, month=1, day=10)

        self.asset_equity_index: AssetModel = AssetModel.objects.create(
            short_name="DJIA",
            full_name="Dow Jones Industrial Average",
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
        self.asset_rate: AssetModel = AssetModel.objects.create(
            short_name="UST10Y",
            full_name="US Treasury 10 Year",
            asset_id=3,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            location=LocationChoices.US,
        )

    def test_get_market_charts_dropdown_values_success(self) -> None:
        """
        GIVEN existing assets
        WHEN getting market charts dropdown values
        THEN the correct dropdown values are returned
        """
        result: MarketChartsDropdownValues = get_market_charts_dropdown_values()
        assert result == MarketChartsDropdownValues(
            equity_index=[
                AssetNames(
                    short_name="DJIA",
                    full_name="Dow Jones Industrial Average",
                ),
            ],
            fx=[
                AssetNames(
                    short_name="EURUSD",
                    full_name="Euro US Dollar",
                ),
            ],
            crypto=[],
            commodity=[],
            rates=[
                AssetNames(
                    short_name="UST10Y",
                    full_name="US Treasury 10 Year",
                ),
            ],
            locations=[
                "United States",
                "Europe",
                "France",
                "Japan",
                "Germany",
                "Spain",
                "Italy",
            ],
        )

    def test_get_market_charts_labels_success(self) -> None:
        """
        GIVEN dropdown values and front data
        WHEN getting market charts labels
        THEN the correct labels are returned
        """
        dropdown_values: MarketChartsDropdownValues = (
            get_market_charts_dropdown_values()
        )
        front_data: MarketChartsFrontData = MarketChartsFrontData(
            reference_date=self.reference_date,
            previous_curve_date=self.previous_curve_date,
            yield_curve_location=str(LocationChoices.US.label),
            equity_index_name="DJIA",
            fx_name="EURUSD",
            crypto_name="BTC",
            commodity_name="Gold",
            main_rate="UST10Y",
            spread_rate=None,
            equity_index_chart_duration=ChartDuration.ONE_MONTH,
            fx_chart_duration=ChartDuration.ONE_MONTH,
            crypto_chart_duration=ChartDuration.ONE_MONTH,
            commodity_chart_duration=ChartDuration.ONE_MONTH,
            spread_rates_chart_duration=ChartDuration.ONE_MONTH,
            equity_index_name_compare="",
            fx_name_compare="",
            crypto_name_compare="",
            commodity_name_compare="",
        )

        result: MarketChartsLabels = get_market_charts_labels(
            dropdown_values=dropdown_values, front_data=front_data
        )
        assert result == MarketChartsLabels(
            equity_index="Dow Jones Industrial Average",
            fx="Euro US Dollar",
            crypto=None,
            commodity=None,
            yield_curve_location=str(LocationChoices.US.label),
            main_rate="UST10Y",
            main_rate_full_name="US Treasury 10 Year",
            spread_rate=None,
            equity_index_name_compare=None,
            fx_name_compare=None,
            crypto_name_compare=None,
            commodity_name_compare=None,
        )

    def test_get_market_charts_labels_with_compare_assets(self) -> None:
        """
        GIVEN dropdown values and front data with compare assets
        WHEN getting market charts labels
        THEN the correct labels including compare assets are returned
        """
        dropdown_values: MarketChartsDropdownValues = (
            get_market_charts_dropdown_values()
        )
        front_data: MarketChartsFrontData = MarketChartsFrontData(
            reference_date=self.reference_date,
            previous_curve_date=self.previous_curve_date,
            yield_curve_location=str(LocationChoices.US.label),
            equity_index_name="DJIA",
            fx_name="EURUSD",
            crypto_name="BTC",
            commodity_name="Gold",
            main_rate="UST10Y",
            spread_rate=None,
            equity_index_chart_duration=ChartDuration.ONE_MONTH,
            fx_chart_duration=ChartDuration.ONE_MONTH,
            crypto_chart_duration=ChartDuration.ONE_MONTH,
            commodity_chart_duration=ChartDuration.ONE_MONTH,
            spread_rates_chart_duration=ChartDuration.ONE_MONTH,
            equity_index_name_compare="DJIA",
            fx_name_compare="EURUSD",
            crypto_name_compare="",
            commodity_name_compare="",
        )

        result: MarketChartsLabels = get_market_charts_labels(
            dropdown_values=dropdown_values, front_data=front_data
        )
        assert result == MarketChartsLabels(
            equity_index="Dow Jones Industrial Average",
            fx="Euro US Dollar",
            crypto=None,
            commodity=None,
            yield_curve_location=str(LocationChoices.US.label),
            main_rate="UST10Y",
            main_rate_full_name="US Treasury 10 Year",
            spread_rate=None,
            equity_index_name_compare="Dow Jones Industrial Average",
            fx_name_compare="Euro US Dollar",
            crypto_name_compare=None,
            commodity_name_compare=None,
        )

    def test_get_market_charts_labels_wrong_asset_name(self) -> None:
        """
        GIVEN dropdown values and front data with wrong asset name
        WHEN getting market charts labels
        THEN None labels are returned for wrong asset name
        """
        dropdown_values: MarketChartsDropdownValues = (
            get_market_charts_dropdown_values()
        )
        front_data: MarketChartsFrontData = MarketChartsFrontData(
            reference_date=self.reference_date,
            previous_curve_date=self.previous_curve_date,
            yield_curve_location=str(LocationChoices.US.label),
            equity_index_name="WRONG",
            fx_name="WRONG",
            crypto_name="",
            commodity_name="",
            main_rate="UST10Y",
            spread_rate=None,
            equity_index_chart_duration=ChartDuration.ONE_MONTH,
            fx_chart_duration=ChartDuration.ONE_MONTH,
            crypto_chart_duration=ChartDuration.ONE_MONTH,
            commodity_chart_duration=ChartDuration.ONE_MONTH,
            spread_rates_chart_duration=ChartDuration.ONE_MONTH,
            equity_index_name_compare="",
            fx_name_compare="",
            crypto_name_compare="",
            commodity_name_compare="",
        )

        result: MarketChartsLabels = get_market_charts_labels(
            dropdown_values=dropdown_values, front_data=front_data
        )
        assert result == MarketChartsLabels(
            equity_index=None,
            fx=None,
            crypto=None,
            commodity=None,
            yield_curve_location=str(LocationChoices.US.label),
            main_rate="UST10Y",
            main_rate_full_name="US Treasury 10 Year",
            spread_rate=None,
            equity_index_name_compare=None,
            fx_name_compare=None,
            crypto_name_compare=None,
            commodity_name_compare=None,
        )

    @patch(
        target="data_visualization.services.market_charts.charts_data.get_historical_prices"
    )
    @patch(
        target="data_visualization.services.market_charts.charts_data.get_yield_curve"
    )
    def test_get_market_charts_data_success(
        self, mock_get_yield_curve: MagicMock, mock_get_historical_prices: MagicMock
    ) -> None:
        """
        GIVEN front data and mocked market data services
        WHEN getting market charts market data
        THEN the correct market data is returned
        """
        mock_get_historical_prices.return_value = [
            {"price_date": self.reference_date - timedelta(days=1), "price": 100.0},
            {"price_date": self.reference_date, "price": 105.0},
        ]
        mock_get_yield_curve.return_value = [
            YieldCurvePoint(maturity=1.0, price=2.0, short_name="UST1Y"),
            YieldCurvePoint(maturity=10.0, price=3.0, short_name="UST10Y"),
        ]

        front_data: MarketChartsFrontData = MarketChartsFrontData(
            reference_date=self.reference_date,
            previous_curve_date=self.previous_curve_date,
            yield_curve_location=str(LocationChoices.US.label),
            equity_index_name="DJIA",
            fx_name="EURUSD",
            crypto_name="BTC",
            commodity_name="Gold",
            main_rate="UST10Y",
            spread_rate=None,
            equity_index_chart_duration=ChartDuration.ONE_MONTH,
            fx_chart_duration=ChartDuration.ONE_MONTH,
            crypto_chart_duration=ChartDuration.ONE_MONTH,
            commodity_chart_duration=ChartDuration.ONE_MONTH,
            spread_rates_chart_duration=ChartDuration.ONE_MONTH,
            equity_index_name_compare="",
            fx_name_compare="",
            crypto_name_compare="",
            commodity_name_compare="",
        )

        result: MarketChartsData = get_market_charts_data(
            reference_date=self.reference_date,
            previous_curve_date=self.previous_curve_date,
            front_data=front_data,
        )
        assert result == MarketChartsData(
            equity_index_prices=[
                HistoricalPrice(
                    price_date=self.reference_date - timedelta(days=1),
                    price=100.0,
                ),
                HistoricalPrice(
                    price_date=self.reference_date,
                    price=105.0,
                ),
            ],
            equity_index_prices_compare=[],
            fx_prices=[
                HistoricalPrice(
                    price_date=self.reference_date - timedelta(days=1),
                    price=100.0,
                ),
                HistoricalPrice(
                    price_date=self.reference_date,
                    price=105.0,
                ),
            ],
            fx_prices_compare=[],
            crypto_prices=[
                HistoricalPrice(
                    price_date=self.reference_date - timedelta(days=1),
                    price=100.0,
                ),
                HistoricalPrice(
                    price_date=self.reference_date,
                    price=105.0,
                ),
            ],
            crypto_prices_compare=[],
            commodity_prices=[
                HistoricalPrice(
                    price_date=self.reference_date - timedelta(days=1),
                    price=100.0,
                ),
                HistoricalPrice(
                    price_date=self.reference_date,
                    price=105.0,
                ),
            ],
            commodity_prices_compare=[],
            reference_yield_curve=[
                YieldCurvePoint(maturity=1.0, price=2.0, short_name="UST1Y"),
                YieldCurvePoint(maturity=10.0, price=3.0, short_name="UST10Y"),
            ],
            previous_yield_curve=[
                YieldCurvePoint(maturity=1.0, price=2.0, short_name="UST1Y"),
                YieldCurvePoint(maturity=10.0, price=3.0, short_name="UST10Y"),
            ],
            spread_rates=[
                HistoricalPrice(
                    price_date=self.reference_date - timedelta(days=1),
                    price=10000.0,
                ),
                HistoricalPrice(
                    price_date=self.reference_date,
                    price=10500.0,
                ),
            ],
        )

    @patch(
        target="data_visualization.services.market_charts.charts_data.get_historical_prices"
    )
    @patch(
        target="data_visualization.services.market_charts.charts_data.get_yield_curve"
    )
    def test_get_market_charts_data_with_spread_rate(
        self, mock_get_yield_curve: MagicMock, mock_get_historical_prices: MagicMock
    ) -> None:
        """
        GIVEN front data with spread rate
        WHEN getting market charts market data
        THEN the spread rates are calculated correctly
        """

        def historical_prices_side_effect(
            short_name: str,
            start_date: date | None = None,
            end_date: date | None = None,
        ) -> list[HistoricalPrice]:
            """Return mock historical prices for UST10Y and UST2Y."""
            del start_date, end_date
            if short_name == "UST10Y":
                return [
                    HistoricalPrice(
                        price_date=self.reference_date - timedelta(days=1),
                        price=0.02,
                    ),
                    HistoricalPrice(price_date=self.reference_date, price=0.025),
                ]
            if short_name == "UST2Y":
                return [
                    HistoricalPrice(
                        price_date=self.reference_date - timedelta(days=1),
                        price=0.01,
                    ),
                    HistoricalPrice(price_date=self.reference_date, price=0.015),
                ]
            return []

        mock_get_historical_prices.side_effect = historical_prices_side_effect
        mock_get_yield_curve.return_value = []

        front_data: MarketChartsFrontData = MarketChartsFrontData(
            reference_date=self.reference_date,
            previous_curve_date=self.previous_curve_date,
            yield_curve_location=str(LocationChoices.US.label),
            equity_index_name="DJIA",
            fx_name="EURUSD",
            crypto_name="BTC",
            commodity_name="Gold",
            main_rate="UST10Y",
            spread_rate="UST2Y",
            equity_index_chart_duration=ChartDuration.ONE_MONTH,
            fx_chart_duration=ChartDuration.ONE_MONTH,
            crypto_chart_duration=ChartDuration.ONE_MONTH,
            commodity_chart_duration=ChartDuration.ONE_MONTH,
            spread_rates_chart_duration=ChartDuration.ONE_MONTH,
            equity_index_name_compare="",
            fx_name_compare="",
            crypto_name_compare="",
            commodity_name_compare="",
        )

        result: MarketChartsData = get_market_charts_data(
            reference_date=self.reference_date,
            previous_curve_date=self.previous_curve_date,
            front_data=front_data,
        )
        assert result == MarketChartsData(
            equity_index_prices=[],
            equity_index_prices_compare=[],
            fx_prices=[],
            fx_prices_compare=[],
            crypto_prices=[],
            crypto_prices_compare=[],
            commodity_prices=[],
            commodity_prices_compare=[],
            reference_yield_curve=[],
            previous_yield_curve=[],
            spread_rates=[
                HistoricalPrice(
                    price_date=self.reference_date - timedelta(days=1),
                    price=(0.02 - 0.01) * 100,
                ),
                HistoricalPrice(
                    price_date=self.reference_date,
                    price=(0.025 - 0.015) * 100,
                ),
            ],
        )
