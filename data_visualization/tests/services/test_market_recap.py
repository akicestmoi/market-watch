"""Tests for market recap visualization services."""

from datetime import date, datetime, timezone

from django.test import TestCase
from freezegun import freeze_time

from central_banks_overview.models import (
    CentralBankChoices,
    CentralBankDataModel,
    CentralBankMeetingModel,
)
from data_visualization.services.config import FX_MATRIX_ORDER
from data_visualization.services.market_recap.common import (
    DayEvent,
    DayEventChangeClass,
)
from data_visualization.services.market_recap.day_events_recap import (
    get_day_events_grouped_by_location,
)
from data_visualization.services.market_recap.earnings import get_day_earnings_events
from data_visualization.services.market_recap.prices import (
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
from market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionModel,
    BondAuctionStatusChoices,
    BondAuctionTenorBucketChoices,
)
from market_overview.models.common import EquityIndexChoices, LocationChoices
from market_overview.models.earnings import EarningsWatchlistModel
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    HolidayModel,
    MarketPriceModel,
)


class TestMarketRecapServices(TestCase):
    """Test cases for market_recap functions."""

    def setUp(self):
        """Set up test fixtures."""
        self.reference_date = date(2024, 1, 15)
        self.previous_date = date(2024, 1, 10)

        self.asset_stocks = AssetModel.objects.create(
            short_name="STOCK1",
            full_name="Stock 1",
            asset_id=1,
            asset_class=AssetClassChoices.STOCKS,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.US,
        )
        self.asset_rates = AssetModel.objects.create(
            short_name="RATE1",
            full_name="Rate 1",
            asset_id=2,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            location=LocationChoices.US,
            maturity=10.0,
        )

        self.reference_price_stocks = MarketPriceModel.objects.create(
            asset=self.asset_stocks,
            date=self.reference_date,
            price=100.0,
        )
        self.previous_price_stocks = MarketPriceModel.objects.create(
            asset=self.asset_stocks,
            date=self.previous_date,
            price=90.0,
        )

        self.reference_price_rates = MarketPriceModel.objects.create(
            asset=self.asset_rates,
            date=self.reference_date,
            price=2.5,
        )
        self.previous_price_rates = MarketPriceModel.objects.create(
            asset=self.asset_rates,
            date=self.previous_date,
            price=2.42,
        )

        self.asset_eurusd = AssetModel.objects.create(
            short_name="EURUSD",
            full_name="EUR-USD Exchange Rate",
            asset_id=1,
            asset_class=AssetClassChoices.FX,
            asset_type=AssetTypeChoices.FX_SPOT_RATE,
            location=None,
        )
        self.asset_gbpusd = AssetModel.objects.create(
            short_name="GBPUSD",
            full_name="GBP-USD Exchange Rate",
            asset_id=2,
            asset_class=AssetClassChoices.FX,
            asset_type=AssetTypeChoices.FX_SPOT_RATE,
            location=None,
        )
        self.asset_usdjpy = AssetModel.objects.create(
            short_name="USDJPY",
            full_name="USD-JPY Exchange Rate",
            asset_id=3,
            asset_class=AssetClassChoices.FX,
            asset_type=AssetTypeChoices.FX_SPOT_RATE,
            location=None,
        )
        self.asset_eurjpy = AssetModel.objects.create(
            short_name="EURJPY",
            full_name="EUR-JPY Exchange Rate",
            asset_id=4,
            asset_class=AssetClassChoices.FX,
            asset_type=AssetTypeChoices.FX_SPOT_RATE,
            location=None,
        )

    def test_format_market_prices_for_recap_display_success(self):
        """
        GIVEN reference and previous market prices
        WHEN formatting data for market recap display
        THEN the data is correctly formatted with locations and asset classes
        """

        reference_prices = [self.reference_price_stocks, self.reference_price_rates]
        previous_prices = [self.previous_price_stocks, self.previous_price_rates]

        result = format_market_prices_for_recap_display(
            reference_prices, previous_prices
        )
        assert result == [
            {
                "asset_class": AssetClassChoices.STOCKS.label,
                "locations": [
                    {
                        "location": "North America",
                        "assets": [
                            {
                                "country": LocationChoices.US,
                                "asset": "STOCK1",
                                "name": "Stock 1",
                                "maturity": None,
                                "price": 100.0,
                                "previous_price": 90.0,
                                "price_change": 10.0,
                                "price_change_pct": (100.0 / 90.0 - 1) * 100,
                            }
                        ],
                    }
                ],
            },
            {
                "asset_class": AssetClassChoices.RATES.label,
                "locations": [
                    {
                        "location": "North America",
                        "assets": [
                            {
                                "country": LocationChoices.US,
                                "asset": "RATE1",
                                "name": "Rate 1",
                                "maturity": 10.0,
                                "price": 2.5,
                                "previous_price": 2.42,
                                "price_change": (2.5 - 2.42) * 100,
                                "price_change_pct": None,
                            }
                        ],
                    }
                ],
            },
        ]

    def test_format_market_prices_for_recap_display_multiple_locations(self):
        """
        GIVEN reference and previous market prices with multiple locations
        WHEN formatting data for market recap display
        THEN the data is correctly grouped by location
        """
        asset_eu = AssetModel.objects.create(
            short_name="STOCK2",
            full_name="Stock 2",
            asset_id=3,
            asset_class=AssetClassChoices.STOCKS,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            location=LocationChoices.EU,
        )
        reference_price_eu = MarketPriceModel.objects.create(
            asset=asset_eu,
            date=self.reference_date,
            price=200.0,
        )
        previous_price_eu = MarketPriceModel.objects.create(
            asset=asset_eu,
            date=self.previous_date,
            price=180.0,
        )

        reference_prices = [
            self.reference_price_stocks,
            self.reference_price_rates,
            reference_price_eu,
        ]
        previous_prices = [
            self.previous_price_stocks,
            self.previous_price_rates,
            previous_price_eu,
        ]

        result = format_market_prices_for_recap_display(
            reference_prices, previous_prices
        )
        assert result == [
            {
                "asset_class": AssetClassChoices.STOCKS.label,
                "locations": [
                    {
                        "location": "North America",
                        "assets": [
                            {
                                "country": LocationChoices.US,
                                "asset": "STOCK1",
                                "name": "Stock 1",
                                "maturity": None,
                                "price": 100.0,
                                "previous_price": 90.0,
                                "price_change": 10.0,
                                "price_change_pct": (100.0 / 90.0 - 1) * 100,
                            }
                        ],
                    },
                    {
                        "location": "Europe",
                        "assets": [
                            {
                                "country": LocationChoices.EU,
                                "asset": "STOCK2",
                                "name": "Stock 2",
                                "maturity": None,
                                "price": 200.0,
                                "previous_price": 180.0,
                                "price_change": 20.0,
                                "price_change_pct": (200.0 / 180.0 - 1) * 100,
                            }
                        ],
                    },
                ],
            },
            {
                "asset_class": AssetClassChoices.RATES.label,
                "locations": [
                    {
                        "assets": [
                            {
                                "asset": "RATE1",
                                "country": LocationChoices.US,
                                "maturity": 10.0,
                                "name": "Rate 1",
                                "previous_price": 2.42,
                                "price": 2.5,
                                "price_change": (2.5 - 2.42) * 100,
                                "price_change_pct": None,
                            },
                        ],
                        "location": "North America",
                    },
                ],
            },
        ]

    def test_format_market_prices_for_recap_display_no_previous_price(self):
        """
        GIVEN reference prices without corresponding previous prices
        WHEN formatting data for market recap display
        THEN the data is formatted with None for previous price fields
        """
        reference_prices = [self.reference_price_stocks]
        previous_prices = []

        result = format_market_prices_for_recap_display(
            reference_prices, previous_prices
        )

        assert result == [
            {
                "asset_class": AssetClassChoices.STOCKS.label,
                "locations": [
                    {
                        "location": "North America",
                        "assets": [
                            {
                                "country": LocationChoices.US,
                                "asset": "STOCK1",
                                "name": "Stock 1",
                                "maturity": None,
                                "price": 100.0,
                                "previous_price": None,
                                "price_change": None,
                                "price_change_pct": None,
                            }
                        ],
                    }
                ],
            }
        ]

    def test_format_market_prices_for_recap_display_sorted_by_maturity(self):
        """
        GIVEN reference and previous market prices with multiple rates
        WHEN formatting data for market recap display
        THEN the rates are sorted by maturity
        """
        asset_rates_5y = AssetModel.objects.create(
            short_name="RATE5Y",
            full_name="Rate 5Y",
            asset_id=4,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            location=LocationChoices.US,
            maturity=5.0,
        )
        reference_price_5y = MarketPriceModel.objects.create(
            asset=asset_rates_5y,
            date=self.reference_date,
            price=1.50,
        )
        previous_price_5y = MarketPriceModel.objects.create(
            asset=asset_rates_5y,
            date=self.previous_date,
            price=1.45,
        )

        reference_prices = [self.reference_price_rates, reference_price_5y]
        previous_prices = [self.previous_price_rates, previous_price_5y]

        result = format_market_prices_for_recap_display(
            reference_prices, previous_prices
        )

        rates_data = next(
            item
            for item in result
            if item["asset_class"] == AssetClassChoices.RATES.label
        )
        assert rates_data == {
            "asset_class": AssetClassChoices.RATES.label,
            "locations": [
                {
                    "location": "North America",
                    "assets": [
                        {
                            "country": LocationChoices.US,
                            "asset": "RATE5Y",
                            "name": "Rate 5Y",
                            "maturity": 5.0,
                            "price": 1.50,
                            "previous_price": 1.45,
                            "price_change": (1.50 - 1.45) * 100,
                            "price_change_pct": None,
                        },
                        {
                            "country": LocationChoices.US,
                            "asset": "RATE1",
                            "name": "Rate 1",
                            "maturity": 10.0,
                            "price": 2.5,
                            "previous_price": 2.42,
                            "price_change": (2.5 - 2.42) * 100,
                            "price_change_pct": None,
                        },
                    ],
                }
            ],
        }

    def test_get_fx_prices_matrix(self):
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
        expected_usdeur_change = ((1 / 1.10) - (1 / 1.08)) / (1 / 1.08) * 100
        # Check USDGBP percentage change: (1/1.25 - 1/1.20) / 1/1.20 * 100
        expected_usdgbp_change = ((1 / 1.25) - (1 / 1.20)) / (1 / 1.20) * 100
        # Check USDJPY percentage change: (150.0 - 145.0) / 145.0 * 100
        expected_usdjpy_change = (150.0 - 145.0) / 145.0 * 100
        expected_usd_result = {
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
        expected_eurusd_change = (1.10 - 1.08) / 1.08 * 100
        # Check EURJPY percentage change: (165.0 - 160.0) / 160.0 * 100
        expected_eurjpy_change = (165.0 - 160.0) / 160.0 * 100
        expected_eur_result = {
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
        expected_gbpusd_change = (1.25 - 1.20) / 1.20 * 100
        expected_gbp_result = {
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
        expected_jpyusd_change = ((1 / 150.0) - (1 / 145.0)) / (1 / 145.0) * 100
        # Check JPYEUR percentage change: (1/165.0 - 1/160.0) / 1/160.0 * 100
        expected_jpyeur_change = ((1 / 165.0) - (1 / 160.0)) / (1 / 160.0) * 100
        expected_jpy_result = {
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
        missing_currencies = ["CHF", "AUD", "CNY"]
        missing_pairs_result = [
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

        result = get_fx_prices_matrix(self.reference_date, self.previous_date)
        assert result == [
            expected_eur_result,
            expected_usd_result,
            expected_gbp_result,
            expected_jpy_result,
            *missing_pairs_result,
        ]
        # Verify the order of the result is the same as FX_MATRIX_ORDER
        assert [item["currency"] for item in result] == FX_MATRIX_ORDER

    def test_get_fx_prices_matrix_no_previous_prices(self):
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

        result = get_fx_prices_matrix(self.reference_date, self.previous_date)

        # Should return list of dicts with all zeros (no previous data to compare)
        assert isinstance(result, list)
        assert len(result) == len(FX_MATRIX_ORDER)

        # Create a lookup map for easier access
        result_map = {fx_entry["currency"]: fx_entry for fx_entry in result}

        # All values should be 0 (no previous data to compare)
        for currency1 in FX_MATRIX_ORDER:
            for currency2 in FX_MATRIX_ORDER:
                value = result_map[currency1][currency2]
                assert float(value) == 0.0

    def test_get_fx_prices_matrix_none_prices_handling(self):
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

        result = get_fx_prices_matrix(self.reference_date, self.previous_date)

        # Should return list of dicts with all zeros (no previous data to compare)
        assert isinstance(result, list)
        assert len(result) == len(FX_MATRIX_ORDER)

        # Create a lookup map for easier access
        result_map = {fx_entry["currency"]: fx_entry for fx_entry in result}

        # All values should be 0 (no previous data to compare)
        for currency1 in FX_MATRIX_ORDER:
            for currency2 in FX_MATRIX_ORDER:
                value = result_map[currency1][currency2]
                assert float(value) == 0.0


@freeze_time("2025-12-16")
class TestDayEvents(TestCase):
    """Tests for same-day events shown on the market recap card."""

    def setUp(self):
        """Set up test fixtures."""
        self.event_date = date(2025, 12, 15)
        self.indicator = EconomicIndicatorInformationModel.objects.create(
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

    def test_get_day_events_empty(self):
        """
        GIVEN no holidays, releases, or CB meetings on the target date
        WHEN getting day events grouped by location
        THEN an empty list is returned
        """
        assert get_day_events_grouped_by_location(self.event_date) == []

    def test_get_day_events_holidays_first_grouped_by_location(self):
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
                2025, 12, 15, 13, 30, 0, tzinfo=timezone.utc
            ),
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(2025, 11, 1),
            data_value=3.2,
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(2025, 10, 1),
            data_value=3.0,
        )

        result = get_day_events_grouped_by_location(self.event_date)
        assert result == [
            {
                "location": "United States",
                "events": [
                    {
                        "name": "Bank Holiday",
                        "location": "United States",
                        "mode": "",
                        "value": "",
                        "previous": "",
                        "change": "",
                        "change_class": DayEventChangeClass.NONE,
                        "is_holiday": True,
                    },
                    {
                        "name": "CPI",
                        "location": "United States",
                        "mode": "Raw",
                        "value": "3.20",
                        "previous": "3.00",
                        "change": "+0.20",
                        "change_class": DayEventChangeClass.POSITIVE,
                        "is_holiday": False,
                    },
                ],
            }
        ]

    def test_get_day_events_includes_central_bank_meeting(self):
        """
        GIVEN a central bank meeting and key rates on the target date
        WHEN getting day events grouped by location
        THEN each key rate shows current, previous, and change
        """
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            date=datetime(2025, 12, 15, 12, 15, 0, tzinfo=timezone.utc),
        )
        CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=date(2025, 10, 30),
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
            date=date(2025, 10, 30),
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
            date=date(2025, 10, 30),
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

        result = get_day_events_grouped_by_location(self.event_date)
        assert result == [
            {
                "location": "Europe",
                "events": [
                    {
                        "name": "ECB Deposit Facility Rate",
                        "location": "Europe",
                        "mode": "",
                        "value": "2.00 %",
                        "previous": "2.00 %",
                        "change": "(unch)",
                        "change_class": DayEventChangeClass.UNCHANGED,
                        "is_holiday": False,
                    },
                    {
                        "name": "ECB Main Refinancing Operation Rate",
                        "location": "Europe",
                        "mode": "",
                        "value": "2.15 %",
                        "previous": "2.15 %",
                        "change": "(unch)",
                        "change_class": DayEventChangeClass.UNCHANGED,
                        "is_holiday": False,
                    },
                    {
                        "name": "ECB Marginal Lending Facility Rate",
                        "location": "Europe",
                        "mode": "",
                        "value": "2.15 %",
                        "previous": "2.40 %",
                        "change": "-0.25 %",
                        "change_class": DayEventChangeClass.NEGATIVE,
                        "is_holiday": False,
                    },
                ],
            }
        ]

    def test_get_day_events_matches_previous_publication_date(self):
        """
        GIVEN a release whose schedule rolled onto previous_publication_date
        WHEN getting day events for that calendar date
        THEN the release still appears with current/previous/change values
        """
        PublicationScheduleModel.objects.create(
            indicator=self.indicator,
            previous_publication_date=datetime(
                2025, 12, 15, 13, 30, 0, tzinfo=timezone.utc
            ),
            current_publication_date=datetime(
                2026, 1, 15, 13, 30, 0, tzinfo=timezone.utc
            ),
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(2025, 11, 1),
            data_value=3.2,
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=date(2025, 10, 1),
            data_value=3.0,
        )

        result = get_day_events_grouped_by_location(self.event_date)
        assert result == [
            {
                "location": "United States",
                "events": [
                    {
                        "name": "CPI",
                        "location": "United States",
                        "mode": "Raw",
                        "value": "3.20",
                        "previous": "3.00",
                        "change": "+0.20",
                        "change_class": DayEventChangeClass.POSITIVE,
                        "is_holiday": False,
                    },
                ],
            }
        ]

    def test_get_day_events_ytd_yoy_shows_growth_not_raw_level(self):
        """
        GIVEN a Retail Sales release whose default mode is YTDYoY
        WHEN getting day events for that publication date
        THEN the card shows YTD YoY percents and the YTDYoY mode label
        """
        retail_sales = EconomicIndicatorInformationModel.objects.create(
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
        PublicationScheduleModel.objects.create(
            indicator=retail_sales,
            current_publication_date=datetime(
                2025, 12, 15, 13, 30, 0, tzinfo=timezone.utc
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
                    period=date(year, month_index, 1),
                    data_value=level,
                )

        result = get_day_events_grouped_by_location(self.event_date)
        assert result == [
            {
                "location": "United States",
                "events": [
                    {
                        "name": "Retail Sales",
                        "location": "United States",
                        "mode": "YTDYoY",
                        "value": "10.00 %",
                        "previous": "10.00 %",
                        "change": "(unch)",
                        "change_class": DayEventChangeClass.UNCHANGED,
                        "is_holiday": False,
                    },
                ],
            }
        ]

    def test_get_day_events_ytd_vs_gdp_shows_share_of_gdp(self):
        """
        GIVEN an Annual Government Expenditures release whose default mode is YTDvsGDP
        WHEN getting day events for that publication date
        THEN the card shows % of GDP shares, not raw billion levels as percents
        """
        expenditures = EconomicIndicatorInformationModel.objects.create(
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
        nominal_gdp = EconomicIndicatorInformationModel.objects.create(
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
        PublicationScheduleModel.objects.create(
            indicator=expenditures,
            current_publication_date=datetime(
                2025, 12, 15, 13, 30, 0, tzinfo=timezone.utc
            ),
        )
        EconomicDataModel.objects.create(
            indicator=expenditures,
            period=date(2023, 1, 1),
            data_value=100.0,
        )
        EconomicDataModel.objects.create(
            indicator=expenditures,
            period=date(2024, 1, 1),
            data_value=110.0,
        )
        for year in (2023, 2024):
            for month in (1, 4, 7, 10):
                EconomicDataModel.objects.create(
                    indicator=nominal_gdp,
                    period=date(year, month, 1),
                    data_value=1000.0,
                )

        result = get_day_events_grouped_by_location(self.event_date)
        assert result == [
            {
                "location": "United States",
                "events": [
                    {
                        "name": "Annual Government Expenditures",
                        "location": "United States",
                        "mode": "YTDvsGDP",
                        "value": "11.00 %",
                        "previous": "10.00 %",
                        "change": "+1.00 %",
                        "change_class": DayEventChangeClass.POSITIVE,
                        "is_holiday": False,
                    },
                ],
            }
        ]

    def test_get_day_events_rel_yoy_shows_share_of_parent(self):
        """
        GIVEN a Business Investment release whose default mode is Rel YoY
        WHEN getting day events for that publication date
        THEN the card shows % of Real GDP shares, not raw billion levels as percents
        """
        real_gdp = EconomicIndicatorInformationModel.objects.create(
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
        business_investment = EconomicIndicatorInformationModel.objects.create(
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
        PublicationScheduleModel.objects.create(
            indicator=business_investment,
            current_publication_date=datetime(
                2025, 12, 15, 13, 30, 0, tzinfo=timezone.utc
            ),
        )
        for period, gdp_level, investment_level in (
            (date(2025, 4, 1), 1000.0, 180.0),
            (date(2025, 7, 1), 1000.0, 200.0),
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

        result = get_day_events_grouped_by_location(self.event_date)
        assert result == [
            {
                "location": "United States",
                "events": [
                    {
                        "name": "Business Investment",
                        "location": "United States",
                        "mode": "Rel YoY",
                        "value": "20.00 %",
                        "previous": "18.00 %",
                        "change": "+2.00 %",
                        "change_class": DayEventChangeClass.POSITIVE,
                        "is_holiday": False,
                    },
                ],
            }
        ]

    def test_get_day_events_skips_derived_estimated_annual_gdp_growth(self):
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
                2025, 12, 15, 13, 30, 0, tzinfo=timezone.utc
            ),
        )

        assert get_day_events_grouped_by_location(self.event_date) == []

    def test_get_day_events_includes_bond_auction_bid_to_cover(self):
        """
        GIVEN a completed bond auction and its prior same-tenor result on the recap date
        WHEN getting day events for that auction date
        THEN the card shows tenor-bucket BTC with the prior-tenor change
        """
        BondAuctionModel.objects.create(
            location=LocationChoices.US,
            auction_date=date(2025, 11, 15),
            maturity_date=date(2035, 11, 15),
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
            maturity_date=date(2035, 12, 15),
            security_identifier="912810CURR",
            announced_tenor_label="9-Year 10-Month",
            tenor_bucket=BondAuctionTenorBucketChoices.TEN_YEAR,
            bond_type=BondAuctionBondTypeChoices.BOND,
            status=BondAuctionStatusChoices.COMPLETED,
            bid_to_cover=2.40,
        )

        result = get_day_events_grouped_by_location(self.event_date)
        assert result == [
            {
                "location": "United States",
                "events": [
                    {
                        "name": "10Y auction",
                        "location": "United States",
                        "mode": "BTC",
                        "value": "2.40",
                        "previous": "2.10",
                        "change": "+0.30",
                        "change_class": DayEventChangeClass.POSITIVE,
                        "is_holiday": False,
                    },
                ],
            }
        ]


class TestEarningsOnMarketRecap(TestCase):
    """Test cases for earnings announcements on the Market Recap day-events strip."""

    @freeze_time("2026-11-19 12:00:00")
    def test_get_day_earnings_events(self):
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
                2026, 11, 19, 21, 0, tzinfo=timezone.utc
            ),
            upcoming_eps_expected=1.00,
        )

        result = get_day_earnings_events(date(2026, 11, 19))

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
