"""Tests for economic-recap equity-index price loading."""

from datetime import date

from django.test import TestCase

from llm_analysis.services.economic_analysis.context.equity_index_context import (
    EquityIndexHistory,
    list_equity_index_histories,
)
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceSourceChoices,
)


class EquityIndexContextTests(TestCase):
    """Configured market-price tickers feed the economic-recap equity series."""

    def test_list_equity_index_histories_for_us(self) -> None:
        """
        GIVEN SP500, DJIA, and NASDAQ100 prices through June 2026
        WHEN list_equity_index_histories runs for the US
        THEN each index returns month-start closes under its display name
        """
        for asset_id, short_name, price in (
            (92001, "SP500", 5000.0),
            (92002, "DJIA", 38000.0),
            (92003, "NASDAQ100", 18000.0),
        ):
            asset: AssetModel = AssetModel.objects.create(
                asset_id=asset_id,
                short_name=short_name,
                full_name=short_name,
                location="US",
                asset_class=AssetClassChoices.EQUITY_INDEX,
                asset_type=AssetTypeChoices.EQUITY_INDEX,
                source=PriceSourceChoices.YAHOO,
                ticker=short_name,
            )
            MarketPriceModel.objects.create(
                asset=asset,
                date=date(year=2026, month=6, day=15),
                price=price,
            )
        histories: list[EquityIndexHistory] = list_equity_index_histories(
            location="US",
            period_end=date(year=2026, month=6, day=30),
        )
        assert histories == [
            EquityIndexHistory(
                points=[(date(year=2026, month=6, day=1), 5000.0)],
                name="S&P 500",
                short_name="SP500",
            ),
            EquityIndexHistory(
                points=[(date(year=2026, month=6, day=1), 38000.0)],
                name="Dow Jones",
                short_name="DJIA",
            ),
            EquityIndexHistory(
                points=[(date(year=2026, month=6, day=1), 18000.0)],
                name="Nasdaq 100",
                short_name="NASDAQ100",
            ),
        ]
