"""Tests for market recap visualization services."""

from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import cast

from django.test import TestCase
from freezegun import freeze_time

from bond_market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionModel,
    BondAuctionStatusChoices,
    BondAuctionTenorBucketChoices,
)
from central_banks_overview.models import (
    CentralBankChoices,
    CentralBankDataModel,
    CentralBankMeetingModel,
)
from data_visualization.services.config import FX_MATRIX_ORDER
from data_visualization.services.market_recap.common import (
    DayEvent,
    DayEventChangeClass,
    DayEventsLocationGroup,
)
from data_visualization.services.market_recap.day_events_recap import (
    get_day_events_grouped_by_location,
)
from data_visualization.services.market_recap.earnings import get_day_earnings_events
from data_visualization.services.market_recap.fx_metrics import (
    FxCurrencyMetrics,
    list_fx_currency_metrics,
)
from data_visualization.services.market_recap.prices import (
    DisplayData,
    FxMatrixEntry,
    _DisplayAsset,
    _DisplayAssetbyLocation,
    format_market_prices_for_recap_display,
    get_fx_prices_matrix,
)
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
    IndicatorBaseCurrencyChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
    IndicatorMeasureTypeChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from market_overview.models.common import EquityIndexChoices, LocationChoices
from market_overview.models.earnings import EarningsWatchlistModel
from market_overview.models.holidays import HolidayModel
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
)


class TestMarketRecapServices(TestCase):
    """Test cases for market_recap functions."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.reference_date: date = date(year=2024, month=1, day=15)
        self.previous_date: date = date(year=2024, month=1, day=10)

        self.asset_stocks: AssetModel = AssetModel.objects.create(
            short_name="STOCK1",
            full_name="Stock 1",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
        )
        self.asset_rates: AssetModel = AssetModel.objects.create(
            short_name="RATE1",
            full_name="Rate 1",
            asset_id=2,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            location=LocationChoices.US,
            maturity=10.0,
        )

        self.reference_price_stocks: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset_stocks,
            date=self.reference_date,
            price=100.0,
        )
        self.previous_price_stocks: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset_stocks,
            date=self.previous_date,
            price=90.0,
        )

        self.reference_price_rates: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset_rates,
            date=self.reference_date,
            price=2.5,
        )
        self.previous_price_rates: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset_rates,
            date=self.previous_date,
            price=2.42,
        )

        self.asset_eurusd: AssetModel = AssetModel.objects.create(
            short_name="EURUSD",
            full_name="EUR-USD Exchange Rate",
            asset_id=1,
            asset_class=AssetClassChoices.FX,
            asset_type=AssetTypeChoices.FX_SPOT_RATE,
            location=None,
        )
        self.asset_gbpusd: AssetModel = AssetModel.objects.create(
            short_name="GBPUSD",
            full_name="GBP-USD Exchange Rate",
            asset_id=2,
            asset_class=AssetClassChoices.FX,
            asset_type=AssetTypeChoices.FX_SPOT_RATE,
            location=None,
        )
        self.asset_usdjpy: AssetModel = AssetModel.objects.create(
            short_name="USDJPY",
            full_name="USD-JPY Exchange Rate",
            asset_id=3,
            asset_class=AssetClassChoices.FX,
            asset_type=AssetTypeChoices.FX_SPOT_RATE,
            location=None,
        )
        self.asset_eurjpy: AssetModel = AssetModel.objects.create(
            short_name="EURJPY",
            full_name="EUR-JPY Exchange Rate",
            asset_id=4,
            asset_class=AssetClassChoices.FX,
            asset_type=AssetTypeChoices.FX_SPOT_RATE,
            location=None,
        )

    def test_format_market_prices_for_recap_display_success(self) -> None:
        """
        GIVEN reference and previous market prices
        WHEN formatting data for market recap display
        THEN the data is correctly formatted with locations and asset classes
        """

        reference_prices: list[MarketPriceModel] = [
            self.reference_price_stocks,
            self.reference_price_rates,
        ]
        previous_prices: list[MarketPriceModel] = [
            self.previous_price_stocks,
            self.previous_price_rates,
        ]

        result: list[DisplayData] = format_market_prices_for_recap_display(
            reference_market_prices=reference_prices,
            previous_market_prices=previous_prices,
        )
        assert result == [
            DisplayData(
                asset_class=str(AssetClassChoices.EQUITY_INDEX.label),
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="STOCK1",
                                name="Stock 1",
                                maturity=None,
                                price=100.0,
                                previous_price=90.0,
                                price_change=10.0,
                                price_change_pct=(100.0 / 90.0 - 1) * 100,
                            )
                        ],
                    )
                ],
            ),
            DisplayData(
                asset_class=str(AssetClassChoices.RATES.label),
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="RATE1",
                                name="Rate 1",
                                maturity=10.0,
                                price=2.5,
                                previous_price=2.42,
                                price_change=(2.5 - 2.42) * 100,
                                price_change_pct=None,
                            )
                        ],
                    )
                ],
            ),
        ]

    def test_format_market_prices_for_recap_display_multiple_locations(self) -> None:
        """
        GIVEN reference and previous market prices with multiple locations
        WHEN formatting data for market recap display
        THEN the data is correctly grouped by location
        """
        asset_eu: AssetModel = AssetModel.objects.create(
            short_name="STOCK2",
            full_name="Stock 2",
            asset_id=3,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.EU,
        )
        reference_price_eu: MarketPriceModel = MarketPriceModel.objects.create(
            asset=asset_eu,
            date=self.reference_date,
            price=200.0,
        )
        previous_price_eu: MarketPriceModel = MarketPriceModel.objects.create(
            asset=asset_eu,
            date=self.previous_date,
            price=180.0,
        )

        reference_prices: list[MarketPriceModel] = [
            self.reference_price_stocks,
            self.reference_price_rates,
            reference_price_eu,
        ]
        previous_prices: list[MarketPriceModel] = [
            self.previous_price_stocks,
            self.previous_price_rates,
            previous_price_eu,
        ]

        result: list[DisplayData] = format_market_prices_for_recap_display(
            reference_market_prices=reference_prices,
            previous_market_prices=previous_prices,
        )
        assert result == [
            DisplayData(
                asset_class=str(AssetClassChoices.EQUITY_INDEX.label),
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="STOCK1",
                                name="Stock 1",
                                maturity=None,
                                price=100.0,
                                previous_price=90.0,
                                price_change=10.0,
                                price_change_pct=(100.0 / 90.0 - 1) * 100,
                            )
                        ],
                    ),
                    _DisplayAssetbyLocation(
                        location="Europe",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.EU,
                                asset="STOCK2",
                                name="Stock 2",
                                maturity=None,
                                price=200.0,
                                previous_price=180.0,
                                price_change=20.0,
                                price_change_pct=(200.0 / 180.0 - 1) * 100,
                            )
                        ],
                    ),
                ],
            ),
            DisplayData(
                asset_class=str(AssetClassChoices.RATES.label),
                locations=[
                    _DisplayAssetbyLocation(
                        assets=[
                            _DisplayAsset(
                                asset="RATE1",
                                country=LocationChoices.US,
                                maturity=10.0,
                                name="Rate 1",
                                previous_price=2.42,
                                price=2.5,
                                price_change=(2.5 - 2.42) * 100,
                                price_change_pct=None,
                            ),
                        ],
                        location="North America",
                    ),
                ],
            ),
        ]

    def test_format_market_prices_for_recap_display_no_previous_price(self) -> None:
        """
        GIVEN reference prices without corresponding previous prices
        WHEN formatting data for market recap display
        THEN the data is formatted with None for previous price fields
        """
        reference_prices: list[MarketPriceModel] = [self.reference_price_stocks]
        previous_prices: list[MarketPriceModel] = []

        result: list[DisplayData] = format_market_prices_for_recap_display(
            reference_market_prices=reference_prices,
            previous_market_prices=previous_prices,
        )

        assert result == [
            DisplayData(
                asset_class=str(AssetClassChoices.EQUITY_INDEX.label),
                locations=[
                    _DisplayAssetbyLocation(
                        location="North America",
                        assets=[
                            _DisplayAsset(
                                country=LocationChoices.US,
                                asset="STOCK1",
                                name="Stock 1",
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

    def test_format_market_prices_for_recap_display_sorted_by_maturity(self) -> None:
        """
        GIVEN reference and previous market prices with multiple rates
        WHEN formatting data for market recap display
        THEN the rates are sorted by maturity
        """
        asset_rates_5y: AssetModel = AssetModel.objects.create(
            short_name="RATE5Y",
            full_name="Rate 5Y",
            asset_id=4,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            location=LocationChoices.US,
            maturity=5.0,
        )
        reference_price_5y: MarketPriceModel = MarketPriceModel.objects.create(
            asset=asset_rates_5y,
            date=self.reference_date,
            price=1.50,
        )
        previous_price_5y: MarketPriceModel = MarketPriceModel.objects.create(
            asset=asset_rates_5y,
            date=self.previous_date,
            price=1.45,
        )

        reference_prices: list[MarketPriceModel] = [
            self.reference_price_rates,
            reference_price_5y,
        ]
        previous_prices: list[MarketPriceModel] = [
            self.previous_price_rates,
            previous_price_5y,
        ]

        result: list[DisplayData] = format_market_prices_for_recap_display(
            reference_market_prices=reference_prices,
            previous_market_prices=previous_prices,
        )

        rates_data: DisplayData = next(
            item
            for item in result
            if item["asset_class"] == str(AssetClassChoices.RATES.label)
        )
        assert rates_data == DisplayData(
            asset_class=str(AssetClassChoices.RATES.label),
            locations=[
                _DisplayAssetbyLocation(
                    location="North America",
                    assets=[
                        _DisplayAsset(
                            country=LocationChoices.US,
                            asset="RATE5Y",
                            name="Rate 5Y",
                            maturity=5.0,
                            price=1.50,
                            previous_price=1.45,
                            price_change=(1.50 - 1.45) * 100,
                            price_change_pct=None,
                        ),
                        _DisplayAsset(
                            country=LocationChoices.US,
                            asset="RATE1",
                            name="Rate 1",
                            maturity=10.0,
                            price=2.5,
                            previous_price=2.42,
                            price_change=(2.5 - 2.42) * 100,
                            price_change_pct=None,
                        ),
                    ],
                )
            ],
        )

    def test_get_fx_prices_matrix(self) -> None:
        """
        GIVEN FX prices
        WHEN getting FX prices matrix
        THEN the matrix correctly shows percentage changes
        """
        MarketPriceModel.objects.create(
            asset=self.asset_eurusd,
            date=self.reference_date,
            price=1.10,
        )
        MarketPriceModel.objects.create(
            asset=self.asset_eurusd,
            date=self.previous_date,
            price=1.08,
        )

        MarketPriceModel.objects.create(
            asset=self.asset_gbpusd,
            date=self.reference_date,
            price=1.25,
        )
        MarketPriceModel.objects.create(
            asset=self.asset_gbpusd,
            date=self.previous_date,
            price=1.20,
        )

        MarketPriceModel.objects.create(
            asset=self.asset_usdjpy,
            date=self.reference_date,
            price=150.0,
        )
        MarketPriceModel.objects.create(
            asset=self.asset_usdjpy,
            date=self.previous_date,
            price=145.0,
        )

        MarketPriceModel.objects.create(
            asset=self.asset_eurjpy,
            date=self.reference_date,
            price=165.0,
        )
        MarketPriceModel.objects.create(
            asset=self.asset_eurjpy,
            date=self.previous_date,
            price=160.0,
        )

        # Check USDEUR percentage change: (1/1.10 - 1/1.08) / 1/1.08 * 100
        expected_usdeur_change: float = ((1 / 1.10) - (1 / 1.08)) / (1 / 1.08) * 100
        # Check USDGBP percentage change: (1/1.25 - 1/1.20) / 1/1.20 * 100
        expected_usdgbp_change: float = ((1 / 1.25) - (1 / 1.20)) / (1 / 1.20) * 100
        # Check USDJPY percentage change: (150.0 - 145.0) / 145.0 * 100
        expected_usdjpy_change: float = (150.0 - 145.0) / 145.0 * 100
        expected_usd_result: dict[str, float | int | str] = {
            "AUD": 0.0,
            "CHF": 0.0,
            "CNY": 0.0,
            "EUR": expected_usdeur_change,
            "GBP": expected_usdgbp_change,
            "JPY": expected_usdjpy_change,
            "USD": 0.0,
            "currency": "USD",
        }
        # Check EURUSD percentage change: (1.10 - 1.08) / 1.08 * 100
        expected_eurusd_change: float = (1.10 - 1.08) / 1.08 * 100
        # Check EURJPY percentage change: (165.0 - 160.0) / 160.0 * 100
        expected_eurjpy_change: float = (165.0 - 160.0) / 160.0 * 100
        expected_eur_result: dict[str, float | int | str] = {
            "AUD": 0.0,
            "CHF": 0.0,
            "CNY": 0.0,
            "EUR": 0.0,
            "GBP": 0.0,
            "JPY": expected_eurjpy_change,
            "USD": expected_eurusd_change,
            "currency": "EUR",
        }
        # Check GBPUSD percentage change: (1.25 - 1.20) / 1.20 * 100
        expected_gbpusd_change: float = (1.25 - 1.20) / 1.20 * 100
        expected_gbp_result: dict[str, float | int | str] = {
            "AUD": 0.0,
            "CHF": 0.0,
            "CNY": 0.0,
            "EUR": 0.0,
            "GBP": 0.0,
            "JPY": 0.0,
            "USD": expected_gbpusd_change,
            "currency": "GBP",
        }
        # Check JPYUSD percentage change: (1/150.0 - 1/145.0) / 1/145.0 * 100
        expected_jpyusd_change: float = ((1 / 150.0) - (1 / 145.0)) / (1 / 145.0) * 100
        # Check JPYEUR percentage change: (1/165.0 - 1/160.0) / 1/160.0 * 100
        expected_jpyeur_change: float = ((1 / 165.0) - (1 / 160.0)) / (1 / 160.0) * 100
        expected_jpy_result: dict[str, float | str] = {
            "AUD": 0.0,
            "CHF": 0.0,
            "CNY": 0.0,
            "EUR": expected_jpyeur_change,
            "GBP": 0.0,
            "JPY": 0.0,
            "USD": expected_jpyusd_change,
            "currency": "JPY",
        }
        # And all other missing pairs should be set to 0
        missing_currencies: list[str] = ["CHF", "AUD", "CNY"]
        missing_pairs_result: list[dict[str, float | str]] = [
            {
                "AUD": 0.0,
                "CHF": 0.0,
                "CNY": 0.0,
                "EUR": 0.0,
                "GBP": 0.0,
                "JPY": 0.0,
                "USD": 0.0,
                "currency": currency,
            }
            for currency in missing_currencies
        ]

        result: list[FxMatrixEntry] = get_fx_prices_matrix(
            price_date=self.reference_date, previous_price_date=self.previous_date
        )
        assert result == [
            expected_eur_result,
            expected_usd_result,
            expected_gbp_result,
            expected_jpy_result,
            *missing_pairs_result,
        ]
        # Verify the order of the result is the same as FX_MATRIX_ORDER
        assert [item["currency"] for item in result] == FX_MATRIX_ORDER

    def test_get_fx_prices_matrix_no_previous_prices(self) -> None:
        """
        GIVEN FX prices only for current date
        WHEN getting FX prices matrix
        THEN the matrix handles division by zero gracefully
        """
        MarketPriceModel.objects.create(
            asset=self.asset_eurusd,
            date=self.reference_date,
            price=1.10,
        )
        # No previous prices

        result: list[FxMatrixEntry] = get_fx_prices_matrix(
            price_date=self.reference_date, previous_price_date=self.previous_date
        )

        # Should return list of dicts with all zeros (no previous data to compare)
        assert isinstance(result, list)
        assert len(result) == len(FX_MATRIX_ORDER)

        # Create a lookup map for easier access
        result_map: dict[str, FxMatrixEntry] = {
            fx_entry["currency"]: fx_entry for fx_entry in result
        }

        # All values should be 0 (no previous data to compare)
        for currency1 in FX_MATRIX_ORDER:
            for currency2 in FX_MATRIX_ORDER:
                entry: Mapping[str, object] = cast(
                    typ=Mapping[str, object],
                    val=result_map[currency1],
                )
                value: object = entry[currency2]
                assert float(cast(typ=float | int, val=value)) == 0.0

    def test_list_fx_currency_metrics_incomplete_basket(self) -> None:
        """
        GIVEN an incomplete FX spot basket
        WHEN listing FX currency metrics for a session
        THEN every currency row is marked incomplete with null metrics
        """
        result: list[FxCurrencyMetrics] = list_fx_currency_metrics(
            as_of=self.reference_date,
            previous_date=self.previous_date,
        )
        assert result == [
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

    def test_get_fx_prices_matrix_none_prices_handling(self) -> None:
        """
        GIVEN no FX prices for current date
        WHEN getting FX prices matrix
        THEN the matrix handles None values gracefully
        """
        # Pair with None price on current date
        MarketPriceModel.objects.create(
            asset=self.asset_eurusd,
            date=self.reference_date,
            price=None,
        )
        MarketPriceModel.objects.create(
            asset=self.asset_eurusd,
            date=self.previous_date,
            price=1.10,
        )

        # Pair with None price on previous date
        MarketPriceModel.objects.create(
            asset=self.asset_eurjpy,
            date=self.reference_date,
            price=1.08,
        )
        MarketPriceModel.objects.create(
            asset=self.asset_eurjpy,
            date=self.previous_date,
            price=None,
        )

        result: list[FxMatrixEntry] = get_fx_prices_matrix(
            price_date=self.reference_date, previous_price_date=self.previous_date
        )

        # Should return list of dicts with all zeros (no previous data to compare)
        assert isinstance(result, list)
        assert len(result) == len(FX_MATRIX_ORDER)

        # Create a lookup map for easier access
        result_map: dict[str, FxMatrixEntry] = {
            fx_entry["currency"]: fx_entry for fx_entry in result
        }

        # All values should be 0 (no previous data to compare)
        for currency1 in FX_MATRIX_ORDER:
            for currency2 in FX_MATRIX_ORDER:
                entry: Mapping[str, object] = cast(
                    typ=Mapping[str, object],
                    val=result_map[currency1],
                )
                value: object = entry[currency2]
                assert float(cast(typ=float | int, val=value)) == 0.0


@freeze_time(time_to_freeze="2025-12-16")
class TestDayEvents(TestCase):
    """Tests for same-day events shown on the market recap card."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.event_date: date = date(year=2025, month=12, day=15)
        self.indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=1,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.PRICES,
                series_label="CPI",
                full_name="Consumer Price Index",
                technical_name="cpi",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="CPI",
            )
        )

    def test_get_day_events_empty(self) -> None:
        """
        GIVEN no holidays, releases, or CB meetings on the target date
        WHEN getting day events grouped by location
        THEN an empty list is returned
        """
        assert get_day_events_grouped_by_location(event_date=self.event_date) == []

    def test_get_day_events_holidays_first_grouped_by_location(self) -> None:
        """
        GIVEN a holiday and an economic release on the same date and location
        WHEN getting day events grouped by location
        THEN holidays are listed before releases with current/previous/change values
        """
        HolidayModel.objects.create(
            id=1,
            name="Bank Holiday",
            date=self.event_date,
            location=LocationChoices.US,
        )
        PublicationScheduleModel.objects.create(
            indicator=self.indicator,
            current_publication_date=datetime(
                year=2025, month=12, day=15, hour=13, minute=30, second=0, tzinfo=UTC
            ),
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(year=2025, month=11, day=1),
            data_value=3.2,
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(year=2025, month=10, day=1),
            data_value=3.0,
        )

        result: list[DayEventsLocationGroup] = get_day_events_grouped_by_location(
            event_date=self.event_date
        )
        assert result == [
            DayEventsLocationGroup(
                location="United States",
                events=[
                    DayEvent(
                        name="Bank Holiday",
                        location="United States",
                        mode="",
                        value="",
                        previous="",
                        change="",
                        change_class=DayEventChangeClass.NONE,
                        is_holiday=True,
                    ),
                    DayEvent(
                        name="CPI",
                        location="United States",
                        mode="Raw",
                        value="3.20",
                        previous="3.00",
                        change="+0.20",
                        change_class=DayEventChangeClass.POSITIVE,
                        is_holiday=False,
                    ),
                ],
            )
        ]

    def test_get_day_events_includes_central_bank_meeting(self) -> None:
        """
        GIVEN a central bank meeting and key rates on the target date
        WHEN getting day events grouped by location
        THEN each key rate shows current, previous, and change
        """
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            date=datetime(
                year=2025, month=12, day=15, hour=12, minute=15, second=0, tzinfo=UTC
            ),
        )
        CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=date(year=2025, month=10, day=30),
            value=2.0,
        )
        CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=self.event_date,
            value=2.0,
        )
        CentralBankDataModel.objects.create(
            cb_data_id=3,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Refinancing",
            full_name="ECB Main Refinancing Operation Rate",
            date=date(year=2025, month=10, day=30),
            value=2.15,
        )
        CentralBankDataModel.objects.create(
            cb_data_id=3,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Refinancing",
            full_name="ECB Main Refinancing Operation Rate",
            date=self.event_date,
            value=2.15,
        )
        CentralBankDataModel.objects.create(
            cb_data_id=4,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Marginal_Lending",
            full_name="ECB Marginal Lending Facility Rate",
            date=date(year=2025, month=10, day=30),
            value=2.4,
        )
        CentralBankDataModel.objects.create(
            cb_data_id=4,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Marginal_Lending",
            full_name="ECB Marginal Lending Facility Rate",
            date=self.event_date,
            value=2.15,
        )

        result: list[DayEventsLocationGroup] = get_day_events_grouped_by_location(
            event_date=self.event_date
        )
        assert result == [
            DayEventsLocationGroup(
                location="Europe",
                events=[
                    DayEvent(
                        name="ECB Deposit Facility Rate",
                        location="Europe",
                        mode="",
                        value="2.00 %",
                        previous="2.00 %",
                        change="(unch)",
                        change_class=DayEventChangeClass.UNCHANGED,
                        is_holiday=False,
                    ),
                    DayEvent(
                        name="ECB Main Refinancing Operation Rate",
                        location="Europe",
                        mode="",
                        value="2.15 %",
                        previous="2.15 %",
                        change="(unch)",
                        change_class=DayEventChangeClass.UNCHANGED,
                        is_holiday=False,
                    ),
                    DayEvent(
                        name="ECB Marginal Lending Facility Rate",
                        location="Europe",
                        mode="",
                        value="2.15 %",
                        previous="2.40 %",
                        change="-0.25 %",
                        change_class=DayEventChangeClass.NEGATIVE,
                        is_holiday=False,
                    ),
                ],
            )
        ]

    def test_get_day_events_matches_previous_publication_date(self) -> None:
        """
        GIVEN a release whose schedule rolled onto previous_publication_date
        WHEN getting day events for that calendar date
        THEN the release still appears with current/previous/change values
        """
        PublicationScheduleModel.objects.create(
            indicator=self.indicator,
            previous_publication_date=datetime(
                year=2025, month=12, day=15, hour=13, minute=30, second=0, tzinfo=UTC
            ),
            current_publication_date=datetime(
                year=2026, month=1, day=15, hour=13, minute=30, second=0, tzinfo=UTC
            ),
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(year=2025, month=11, day=1),
            data_value=3.2,
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(year=2025, month=10, day=1),
            data_value=3.0,
        )

        result: list[DayEventsLocationGroup] = get_day_events_grouped_by_location(
            event_date=self.event_date
        )
        assert result == [
            DayEventsLocationGroup(
                location="United States",
                events=[
                    DayEvent(
                        name="CPI",
                        location="United States",
                        mode="Raw",
                        value="3.20",
                        previous="3.00",
                        change="+0.20",
                        change_class=DayEventChangeClass.POSITIVE,
                        is_holiday=False,
                    ),
                ],
            )
        ]

    def test_get_day_events_ytd_yoy_shows_growth_not_raw_level(self) -> None:
        """
        GIVEN a Retail Sales release whose default mode is YTDYoY
        WHEN getting day events for that publication date
        THEN the card shows YTD YoY percents and the YTDYoY mode label
        """
        retail_sales: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=2,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.SALES,
                series_label="Retail Sales",
                full_name="United States Retail Sales",
                technical_name="us_retail_sales",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="RSAFS",
                base_unit=IndicatorBaseUnitChoices.M,
                base_currency=IndicatorBaseCurrencyChoices.USD,
                default_mode=IndicatorDisplayModeChoices.YTD_YOY,
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=retail_sales,
            current_publication_date=datetime(
                year=2025, month=12, day=15, hour=13, minute=30, second=0, tzinfo=UTC
            ),
        )
        # Two full calendar years so YTD through Nov can compare YoY.
        for year, monthly_levels in {
            2024: [
                100.0,
                100.0,
                100.0,
                100.0,
                100.0,
                100.0,
                100.0,
                100.0,
                100.0,
                100.0,
                100.0,
                100.0,
            ],
            2025: [
                110.0,
                110.0,
                110.0,
                110.0,
                110.0,
                110.0,
                110.0,
                110.0,
                110.0,
                110.0,
                110.0,
            ],
        }.items():
            for month_index, level in enumerate(monthly_levels, start=1):
                EconomicDataModel.objects.create(
                    indicator=retail_sales,
                    period=date(year=year, month=month_index, day=1),
                    data_value=level,
                )

        result: list[DayEventsLocationGroup] = get_day_events_grouped_by_location(
            event_date=self.event_date
        )
        assert result == [
            DayEventsLocationGroup(
                location="United States",
                events=[
                    DayEvent(
                        name="Retail Sales",
                        location="United States",
                        mode="YTDYoY",
                        value="10.00 %",
                        previous="10.00 %",
                        change="(unch)",
                        change_class=DayEventChangeClass.UNCHANGED,
                        is_holiday=False,
                    ),
                ],
            )
        ]

    def test_get_day_events_ytd_vs_gdp_shows_share_of_gdp(self) -> None:
        """
        GIVEN an Annual Government Expenditures release whose default mode is YTDvsGDP
        WHEN getting day events for that publication date
        THEN the card shows % of GDP shares, not raw billion levels as percents
        """
        expenditures: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=3,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.GOVERNMENT,
                subcategory=EconomicDataSubcategoryChoices.BUDGET,
                series_label="Annual Government Expenditures",
                full_name="United States Annual Government Current Expenditures",
                technical_name="gov_exp",
                frequency=EconomicPublicationFrequencyChoices.ANNUAL,
                source=EconomicDataSourceChoices.BEA,
                ticker="bea_t31600_total",
                base_unit=IndicatorBaseUnitChoices.B,
                base_currency=IndicatorBaseCurrencyChoices.USD,
                default_mode=IndicatorDisplayModeChoices.YTD_VS_GDP,
                measure_type=IndicatorMeasureTypeChoices.FLOW,
            )
        )
        nominal_gdp: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=4,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Nominal GDP",
                full_name="United States Nominal GDP",
                technical_name="gdp",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="GDP",
                base_unit=IndicatorBaseUnitChoices.B,
                base_currency=IndicatorBaseCurrencyChoices.USD,
                default_mode=IndicatorDisplayModeChoices.ANNUAL,
                measure_type=IndicatorMeasureTypeChoices.FLOW,
                is_hidden=True,
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=expenditures,
            current_publication_date=datetime(
                year=2025, month=12, day=15, hour=13, minute=30, second=0, tzinfo=UTC
            ),
        )
        EconomicDataModel.objects.create(
            indicator=expenditures,
            period=date(year=2023, month=1, day=1),
            data_value=100.0,
        )
        EconomicDataModel.objects.create(
            indicator=expenditures,
            period=date(year=2024, month=1, day=1),
            data_value=110.0,
        )
        for year in (2023, 2024):
            for month in (1, 4, 7, 10):
                EconomicDataModel.objects.create(
                    indicator=nominal_gdp,
                    period=date(year=year, month=month, day=1),
                    data_value=1000.0,
                )

        result: list[DayEventsLocationGroup] = get_day_events_grouped_by_location(
            event_date=self.event_date
        )
        assert result == [
            DayEventsLocationGroup(
                location="United States",
                events=[
                    DayEvent(
                        name="Annual Government Expenditures",
                        location="United States",
                        mode="YTDvsGDP",
                        value="11.00 %",
                        previous="10.00 %",
                        change="+1.00 %",
                        change_class=DayEventChangeClass.POSITIVE,
                        is_holiday=False,
                    ),
                ],
            )
        ]

    def test_get_day_events_rel_yoy_shows_share_of_parent(self) -> None:
        """
        GIVEN a Business Investment release whose default mode is Rel YoY
        WHEN getting day events for that publication date
        THEN the card shows % of Real GDP shares, not raw billion levels as percents
        """
        real_gdp: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=5,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Real GDP",
                full_name="United States Real GDP",
                technical_name="gdp",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="GDPC1",
                base_unit=IndicatorBaseUnitChoices.B,
                base_currency=IndicatorBaseCurrencyChoices.USD,
                default_mode=IndicatorDisplayModeChoices.ANNUAL,
                measure_type=IndicatorMeasureTypeChoices.FLOW,
            )
        )
        business_investment: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=6,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Business Investment",
                full_name="United States Business Investment",
                technical_name="gdi",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="GPDIC1",
                base_unit=IndicatorBaseUnitChoices.B,
                base_currency=IndicatorBaseCurrencyChoices.USD,
                default_mode=IndicatorDisplayModeChoices.REL_YOY,
                measure_type=IndicatorMeasureTypeChoices.FLOW,
                parent_series_label="Real GDP",
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=business_investment,
            current_publication_date=datetime(
                year=2025, month=12, day=15, hour=13, minute=30, second=0, tzinfo=UTC
            ),
        )
        for period, gdp_level, investment_level in (
            (date(year=2025, month=4, day=1), 1000.0, 180.0),
            (date(year=2025, month=7, day=1), 1000.0, 200.0),
        ):
            EconomicDataModel.objects.create(
                indicator=real_gdp,
                period=period,
                data_value=gdp_level,
            )
            EconomicDataModel.objects.create(
                indicator=business_investment,
                period=period,
                data_value=investment_level,
            )

        result: list[DayEventsLocationGroup] = get_day_events_grouped_by_location(
            event_date=self.event_date
        )
        assert result == [
            DayEventsLocationGroup(
                location="United States",
                events=[
                    DayEvent(
                        name="Business Investment",
                        location="United States",
                        mode="Rel YoY",
                        value="20.00 %",
                        previous="18.00 %",
                        change="+2.00 %",
                        change_class=DayEventChangeClass.POSITIVE,
                        is_holiday=False,
                    ),
                ],
            )
        ]

    def test_get_day_events_includes_euro_area_hicp(self) -> None:
        """
        GIVEN a euro-area HICP release scheduled on the recap date
        WHEN getting day events for that date
        THEN the Europe location card shows Consumer Price Index
        """
        euro_hicp: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=8,
                location=EconomicDataLocationChoices.EU,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.PRICES,
                series_label="Consumer Price Index",
                full_name="Euro Area HICP",
                technical_name="Inflation (HICP)",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.EUROSTAT,
                ticker="prc_hicp_minr",
                base_year=2025,
                base_unit=IndicatorBaseUnitChoices.INDEX,
                default_mode=IndicatorDisplayModeChoices.ANNUAL,
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=euro_hicp,
            previous_publication_date=datetime(
                year=2025, month=12, day=15, hour=10, minute=0, second=0, tzinfo=UTC
            ),
        )
        EconomicDataModel.objects.create(
            indicator=euro_hicp,
            period=date(year=2025, month=11, day=1),
            data_value=102.0,
        )
        EconomicDataModel.objects.create(
            indicator=euro_hicp,
            period=date(year=2024, month=11, day=1),
            data_value=100.0,
        )

        result: list[DayEventsLocationGroup] = get_day_events_grouped_by_location(
            event_date=self.event_date
        )
        assert result == [
            DayEventsLocationGroup(
                location="Europe",
                events=[
                    DayEvent(
                        name="Consumer Price Index",
                        location="Europe",
                        mode="YoY",
                        value="2.00 %",
                        previous="",
                        change="",
                        change_class=DayEventChangeClass.NONE,
                        is_holiday=False,
                    ),
                ],
            )
        ]

    def test_get_day_events_skips_derived_estimated_annual_gdp_growth(self) -> None:
        """
        GIVEN Estimated Annual GDP Growth scheduled on the recap date
        WHEN getting day events for that date
        THEN the derived series is omitted from the day-event strip
        """
        EconomicIndicatorInformationModel.objects.create(
            id=7,
            location=EconomicDataLocationChoices.US,
            category=EconomicDataCategoryChoices.MACROECONOMICS,
            subcategory=EconomicDataSubcategoryChoices.GROWTH,
            series_label="Estimated Annual GDP Growth",
            full_name="United States Estimated Annual GDP Growth",
            technical_name="derived",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            source=EconomicDataSourceChoices.FRED,
            ticker="derived_annual_gdp_growth",
            base_unit=IndicatorBaseUnitChoices.PERCENT,
            default_mode=IndicatorDisplayModeChoices.RAW,
            measure_type=IndicatorMeasureTypeChoices.DERIVED,
        )
        PublicationScheduleModel.objects.create(
            indicator_id=7,
            previous_publication_date=datetime(
                year=2025, month=12, day=15, hour=13, minute=30, second=0, tzinfo=UTC
            ),
        )

        assert get_day_events_grouped_by_location(event_date=self.event_date) == []

    def test_get_day_events_includes_bond_auction_bid_to_cover(self) -> None:
        """
        GIVEN a completed bond auction and its prior same-tenor result on the recap date
        WHEN getting day events for that auction date
        THEN the card shows tenor-bucket BTC with the prior-tenor change
        """
        BondAuctionModel.objects.create(
            location=LocationChoices.US,
            auction_date=date(year=2025, month=11, day=15),
            maturity_date=date(year=2035, month=11, day=15),
            security_identifier="912810PRIOR",
            announced_tenor_label="10-Year",
            tenor_bucket=BondAuctionTenorBucketChoices.TEN_YEAR,
            bond_type=BondAuctionBondTypeChoices.BOND,
            status=BondAuctionStatusChoices.COMPLETED,
            bid_to_cover=2.10,
        )
        BondAuctionModel.objects.create(
            location=LocationChoices.US,
            auction_date=self.event_date,
            maturity_date=date(year=2035, month=12, day=15),
            security_identifier="912810CURR",
            announced_tenor_label="9-Year 10-Month",
            tenor_bucket=BondAuctionTenorBucketChoices.TEN_YEAR,
            bond_type=BondAuctionBondTypeChoices.BOND,
            status=BondAuctionStatusChoices.COMPLETED,
            bid_to_cover=2.40,
        )

        result: list[DayEventsLocationGroup] = get_day_events_grouped_by_location(
            event_date=self.event_date
        )
        assert result == [
            DayEventsLocationGroup(
                location="United States",
                events=[
                    DayEvent(
                        name="10Y auction",
                        location="United States",
                        mode="BTC",
                        value="2.40",
                        previous="2.10",
                        change="+0.30",
                        change_class=DayEventChangeClass.POSITIVE,
                        is_holiday=False,
                    ),
                ],
            )
        ]


class TestEarningsOnMarketRecap(TestCase):
    """Test cases for earnings announcements on the Market Recap day-events strip."""

    @freeze_time(time_to_freeze="2026-11-19 12:00:00")
    def test_get_day_earnings_events(self) -> None:
        """
        GIVEN an upcoming watchlist earnings call on the recap date
        WHEN get_day_earnings_events is called
        THEN one EPS day event with expected only is returned
        """
        EarningsWatchlistModel.objects.create(
            company="Nvidia",
            ticker="NVDA",
            equity_index=EquityIndexChoices.SPX.value,
            upcoming_announcement_datetime=datetime(
                year=2026, month=11, day=19, hour=21, minute=0, tzinfo=UTC
            ),
            upcoming_eps_expected=1.00,
        )

        result: list[DayEvent] = get_day_earnings_events(
            event_date=date(year=2026, month=11, day=19)
        )

        assert result == [
            DayEvent(
                name="Nvidia earnings",
                location="United States",
                mode="EPS",
                value="",
                previous="1.00",
                change="",
                change_class=DayEventChangeClass.NONE,
                is_holiday=False,
            )
        ]
