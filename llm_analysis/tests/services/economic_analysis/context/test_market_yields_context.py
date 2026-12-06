"""Tests for economic-recap government-yield history."""

from datetime import date

from django.test import TestCase

from llm_analysis.services.economic_analysis.context.market_yields_context import (
    list_government_yield_month_start_levels,
)
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceSourceChoices,
)


class MarketYieldsContextTests(TestCase):
    """Monthly government-yield averages feed the yield-curve series."""

    def test_list_government_yield_month_start_levels(self) -> None:
        """
        GIVEN two UST prints in January and one in February
        WHEN monthly averages are listed through February
        THEN each month-start carries the average of that month's prints
        """
        two_year: AssetModel = AssetModel.objects.create(
            asset_id=93001,
            short_name="UST2Y_TEST",
            full_name="UST 2Y test",
            location="US",
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            source=PriceSourceChoices.GOV_TREASURY_DEPT,
            ticker="UST2Y_TEST",
            maturity=2.0,
        )
        ten_year: AssetModel = AssetModel.objects.create(
            asset_id=93002,
            short_name="UST10Y_TEST",
            full_name="UST 10Y test",
            location="US",
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            source=PriceSourceChoices.GOV_TREASURY_DEPT,
            ticker="UST10Y_TEST",
            maturity=10.0,
        )
        MarketPriceModel.objects.create(
            asset=two_year,
            date=date(year=2026, month=1, day=10),
            price=4.0,
        )
        MarketPriceModel.objects.create(
            asset=ten_year,
            date=date(year=2026, month=1, day=20),
            price=5.0,
        )
        MarketPriceModel.objects.create(
            asset=two_year,
            date=date(year=2026, month=2, day=10),
            price=4.5,
        )
        assert list_government_yield_month_start_levels(
            location="US",
            period_end=date(year=2026, month=2, day=28),
        ) == [
            (date(year=2026, month=1, day=1), 4.5),
            (date(year=2026, month=2, day=1), 4.5),
        ]
