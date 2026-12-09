"""Build market chart series, labels, and dropdown values."""

from datetime import date, timedelta
from enum import StrEnum
from typing import NamedTuple, TypedDict

import pandas as pd
from dateutil.relativedelta import relativedelta

from core.models import LocationChoices
from market_overview.models.market_prices import AssetClassChoices
from market_overview.services.market_data import (
    AssetNames,
    GetAssetNamesFilters,
    HistoricalPrice,
    YieldCurvePoint,
    get_asset_names,
    get_historical_prices,
    get_yield_curve,
)


class ChartDuration(StrEnum):
    """Closed set of market-charts lookback windows."""

    ONE_WEEK = "1W"
    ONE_MONTH = "1M"
    YEAR_TO_DATE = "YTD"
    ONE_YEAR = "1Y"


class MarketChartsDropdownValues(TypedDict):
    """Asset and location options for market-charts dropdowns."""

    equity_index: list[AssetNames]
    fx: list[AssetNames]
    crypto: list[AssetNames]
    commodity: list[AssetNames]
    rates: list[AssetNames]
    locations: list[str]


def get_market_charts_dropdown_values() -> MarketChartsDropdownValues:
    """Return asset and location options for market-charts dropdowns."""
    locations: list[str] = LocationChoices.get_labels()
    return MarketChartsDropdownValues(
        equity_index=get_asset_names(
            filters=GetAssetNamesFilters(asset_class=AssetClassChoices.EQUITY_INDEX)
        ),
        fx=get_asset_names(
            filters=GetAssetNamesFilters(asset_class=AssetClassChoices.FX)
        ),
        crypto=get_asset_names(
            filters=GetAssetNamesFilters(asset_class=AssetClassChoices.CRYPTO)
        ),
        commodity=get_asset_names(
            filters=GetAssetNamesFilters(asset_class=AssetClassChoices.COMMODITIES)
        ),
        rates=get_asset_names(
            filters=GetAssetNamesFilters(asset_class=AssetClassChoices.RATES)
        ),
        locations=locations,
    )


class MarketChartsFrontData(TypedDict):
    """Typed filter state for one market-charts page request."""

    reference_date: date
    previous_curve_date: date
    yield_curve_location: str  # Display label (LocationChoices.label) from the UI
    equity_index_name: str
    fx_name: str
    crypto_name: str
    commodity_name: str
    main_rate: str
    equity_index_chart_duration: ChartDuration
    fx_chart_duration: ChartDuration
    crypto_chart_duration: ChartDuration
    commodity_chart_duration: ChartDuration
    spread_rates_chart_duration: ChartDuration
    equity_index_name_compare: str | None
    fx_name_compare: str | None
    crypto_name_compare: str | None
    commodity_name_compare: str | None
    spread_rate: str | None


class MarketChartsLabels(TypedDict):
    """Display labels for the selected market-charts assets and curve."""

    equity_index: str | None
    fx: str | None
    crypto: str | None
    commodity: str | None
    yield_curve_location: str | None
    main_rate: str | None
    main_rate_full_name: str | None
    spread_rate: str | None
    equity_index_name_compare: str | None
    fx_name_compare: str | None
    crypto_name_compare: str | None
    commodity_name_compare: str | None


def _get_asset_full_name(
    asset_names: list[AssetNames], asset_short_name: str
) -> str | None:
    """Return the full name for one short name in an asset dropdown list."""
    return next(
        (
            asset["full_name"]
            for asset in asset_names
            if asset["short_name"] == asset_short_name
        ),
        None,
    )


def _get_dropdown_assets_for_class(
    dropdown_values: MarketChartsDropdownValues,
    asset_class: AssetClassChoices,
) -> list[AssetNames]:
    """Return the dropdown asset list for one catalog asset class."""
    match asset_class:
        case AssetClassChoices.EQUITY_INDEX:
            return dropdown_values["equity_index"]
        case AssetClassChoices.FX:
            return dropdown_values["fx"]
        case AssetClassChoices.CRYPTO:
            return dropdown_values["crypto"]
        case AssetClassChoices.COMMODITIES:
            return dropdown_values["commodity"]
        case AssetClassChoices.RATES:
            return dropdown_values["rates"]
        case AssetClassChoices.OTHERS:
            raise ValueError(
                f"Asset class {asset_class!r} is not shown on market charts dropdowns."
            )


def get_market_charts_labels(
    dropdown_values: MarketChartsDropdownValues, front_data: MarketChartsFrontData
) -> MarketChartsLabels:
    """Return display labels for the selected market-charts assets and curve."""

    def _get_generic_asset_label(
        asset_class: AssetClassChoices,
        asset_name: str | None,
    ) -> str | None:
        """Get full name for an asset short name in a dropdown class."""
        return (
            _get_asset_full_name(
                asset_names=_get_dropdown_assets_for_class(
                    dropdown_values=dropdown_values, asset_class=asset_class
                ),
                asset_short_name=asset_name,
            )
            if asset_name
            else None
        )

    return MarketChartsLabels(
        equity_index=_get_generic_asset_label(
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_name=front_data["equity_index_name"],
        ),
        fx=_get_generic_asset_label(
            asset_class=AssetClassChoices.FX, asset_name=front_data["fx_name"]
        ),
        crypto=_get_generic_asset_label(
            asset_class=AssetClassChoices.CRYPTO, asset_name=front_data["crypto_name"]
        ),
        commodity=_get_generic_asset_label(
            asset_class=AssetClassChoices.COMMODITIES,
            asset_name=front_data["commodity_name"],
        ),
        yield_curve_location=front_data["yield_curve_location"],
        main_rate=front_data["main_rate"],
        main_rate_full_name=_get_generic_asset_label(
            asset_class=AssetClassChoices.RATES, asset_name=front_data["main_rate"]
        ),
        equity_index_name_compare=_get_generic_asset_label(
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_name=front_data["equity_index_name_compare"],
        ),
        fx_name_compare=_get_generic_asset_label(
            asset_class=AssetClassChoices.FX,
            asset_name=front_data["fx_name_compare"],
        ),
        crypto_name_compare=_get_generic_asset_label(
            asset_class=AssetClassChoices.CRYPTO,
            asset_name=front_data["crypto_name_compare"],
        ),
        commodity_name_compare=_get_generic_asset_label(
            asset_class=AssetClassChoices.COMMODITIES,
            asset_name=front_data["commodity_name_compare"],
        ),
        spread_rate=front_data["spread_rate"],
    )


class MarketChartsData(TypedDict):
    """Price series and curves for the market charts page."""

    equity_index_prices: list[HistoricalPrice]
    equity_index_prices_compare: list[HistoricalPrice]
    fx_prices: list[HistoricalPrice]
    fx_prices_compare: list[HistoricalPrice]
    crypto_prices: list[HistoricalPrice]
    crypto_prices_compare: list[HistoricalPrice]
    commodity_prices: list[HistoricalPrice]
    commodity_prices_compare: list[HistoricalPrice]
    reference_yield_curve: list[YieldCurvePoint]
    previous_yield_curve: list[YieldCurvePoint]
    spread_rates: list[HistoricalPrice]


def _get_start_date(*, reference_date: date, chart_duration: ChartDuration) -> date:
    """Return the series start date for one chart lookback window."""
    if chart_duration == ChartDuration.ONE_WEEK:
        return reference_date - timedelta(weeks=1)
    if chart_duration == ChartDuration.ONE_MONTH:
        return reference_date - relativedelta(months=1)
    if chart_duration == ChartDuration.YEAR_TO_DATE:
        return reference_date - relativedelta(days=365)
    if chart_duration == ChartDuration.ONE_YEAR:
        return reference_date - relativedelta(years=1)
    return reference_date


def _convert_dataframe_to_historical_prices(
    frame: pd.DataFrame,
) -> list[HistoricalPrice]:
    """Convert a DataFrame with price_date/price into 'HistoricalPrice' values."""
    prices: list[HistoricalPrice] = []
    for price_record in frame[["price_date", "price"]].to_dict(orient="records"):
        prices.append(
            HistoricalPrice(
                price_date=price_record["price_date"],
                price=price_record["price"],
            )
        )
    return prices


def _get_historical_prices_for_asset_chart(
    asset_short_name: str,
    reference_date: date,
    chart_duration: ChartDuration,
) -> list[HistoricalPrice]:
    """Load one asset's price series for a chart window ending on 'reference_date'."""
    return get_historical_prices(
        short_name=asset_short_name,
        start_date=_get_start_date(
            reference_date=reference_date, chart_duration=chart_duration
        ),
        end_date=reference_date,
    )


def _get_optional_compare_historical_prices(
    compare_short_name: str | None,
    reference_date: date,
    chart_duration: ChartDuration,
) -> list[HistoricalPrice]:
    """Load a comparison asset's prices when 'compare_short_name' is set."""
    if not compare_short_name:
        return []
    return _get_historical_prices_for_asset_chart(
        asset_short_name=compare_short_name,
        reference_date=reference_date,
        chart_duration=chart_duration,
    )


def _get_spread_rates_historical_prices(
    reference_date: date,
    front_data: MarketChartsFrontData,
) -> list[HistoricalPrice]:
    """Return spread or scaled main-rate yields for the spread-rates chart."""
    chart_duration: ChartDuration = front_data["spread_rates_chart_duration"]
    main_rate_historical_yield: list[HistoricalPrice] = (
        _get_historical_prices_for_asset_chart(
            asset_short_name=front_data["main_rate"],
            reference_date=reference_date,
            chart_duration=chart_duration,
        )
    )
    spread_rate: str | None = front_data.get("spread_rate")
    if spread_rate:
        spread_rate_historical_yield: list[HistoricalPrice] = (
            _get_historical_prices_for_asset_chart(
                asset_short_name=str(spread_rate),
                reference_date=reference_date,
                chart_duration=chart_duration,
            )
        )
        if main_rate_historical_yield and spread_rate_historical_yield:
            main_df: pd.DataFrame = pd.DataFrame(data=main_rate_historical_yield)
            spread_df: pd.DataFrame = pd.DataFrame(data=spread_rate_historical_yield)
            spread_rate_df: pd.DataFrame = pd.merge(
                left=main_df,
                right=spread_df,
                on="price_date",
                how="left",
                suffixes=("_current", "_prev"),
            )
            spread_rate_df["price"] = (
                spread_rate_df["price_current"] - spread_rate_df["price_prev"]
            ) * 100
            return _convert_dataframe_to_historical_prices(frame=spread_rate_df)
        if main_rate_historical_yield:
            spread_rate_df = pd.DataFrame(data=main_rate_historical_yield)
            spread_rate_df["price"] = spread_rate_df["price"] * 100
            return _convert_dataframe_to_historical_prices(frame=spread_rate_df)
        return []
    if main_rate_historical_yield:
        spread_rate_df = pd.DataFrame(data=main_rate_historical_yield)
        spread_rate_df["price"] = spread_rate_df["price"] * 100
        return _convert_dataframe_to_historical_prices(frame=spread_rate_df)
    return []


class _MarketChartsPrimaryAndComparePrices(NamedTuple):
    """Primary asset series and optional comparison series for one chart slot."""

    primary_prices: list[HistoricalPrice]
    compare_prices: list[HistoricalPrice]


def _get_market_charts_primary_and_compare_prices(
    *,
    asset_short_name: str,
    compare_short_name: str | None,
    reference_date: date,
    chart_duration: ChartDuration,
) -> _MarketChartsPrimaryAndComparePrices:
    """Load primary and optional comparison price series for one chart slot."""
    primary_prices: list[HistoricalPrice] = _get_historical_prices_for_asset_chart(
        asset_short_name=asset_short_name,
        reference_date=reference_date,
        chart_duration=chart_duration,
    )
    compare_prices: list[HistoricalPrice] = _get_optional_compare_historical_prices(
        compare_short_name=compare_short_name,
        reference_date=reference_date,
        chart_duration=chart_duration,
    )
    return _MarketChartsPrimaryAndComparePrices(
        primary_prices=primary_prices,
        compare_prices=compare_prices,
    )


class _MarketChartsAssetSlotPrices(NamedTuple):
    """Primary/compare price pairs for the four market-charts asset slots."""

    equity_index: _MarketChartsPrimaryAndComparePrices
    fx: _MarketChartsPrimaryAndComparePrices
    crypto: _MarketChartsPrimaryAndComparePrices
    commodity: _MarketChartsPrimaryAndComparePrices


def _get_market_charts_asset_slot_prices(
    *,
    reference_date: date,
    front_data: MarketChartsFrontData,
) -> _MarketChartsAssetSlotPrices:
    """Load primary and compare prices for each market-charts asset slot."""
    return _MarketChartsAssetSlotPrices(
        equity_index=_get_market_charts_primary_and_compare_prices(
            asset_short_name=front_data["equity_index_name"],
            compare_short_name=front_data["equity_index_name_compare"],
            reference_date=reference_date,
            chart_duration=front_data["equity_index_chart_duration"],
        ),
        fx=_get_market_charts_primary_and_compare_prices(
            asset_short_name=front_data["fx_name"],
            compare_short_name=front_data["fx_name_compare"],
            reference_date=reference_date,
            chart_duration=front_data["fx_chart_duration"],
        ),
        crypto=_get_market_charts_primary_and_compare_prices(
            asset_short_name=front_data["crypto_name"],
            compare_short_name=front_data["crypto_name_compare"],
            reference_date=reference_date,
            chart_duration=front_data["crypto_chart_duration"],
        ),
        commodity=_get_market_charts_primary_and_compare_prices(
            asset_short_name=front_data["commodity_name"],
            compare_short_name=front_data["commodity_name_compare"],
            reference_date=reference_date,
            chart_duration=front_data["commodity_chart_duration"],
        ),
    )


def get_market_charts_data(
    reference_date: date, previous_curve_date: date, front_data: MarketChartsFrontData
) -> MarketChartsData:
    """Load price series and yield curves for the market charts page."""
    spread_rates: list[HistoricalPrice] = _get_spread_rates_historical_prices(
        reference_date=reference_date, front_data=front_data
    )
    yield_curve_location: LocationChoices = LocationChoices.from_label(
        label=front_data["yield_curve_location"]
    )
    asset_slot_prices: _MarketChartsAssetSlotPrices = (
        _get_market_charts_asset_slot_prices(
            reference_date=reference_date,
            front_data=front_data,
        )
    )
    return MarketChartsData(
        equity_index_prices=asset_slot_prices.equity_index.primary_prices,
        equity_index_prices_compare=asset_slot_prices.equity_index.compare_prices,
        fx_prices=asset_slot_prices.fx.primary_prices,
        fx_prices_compare=asset_slot_prices.fx.compare_prices,
        crypto_prices=asset_slot_prices.crypto.primary_prices,
        crypto_prices_compare=asset_slot_prices.crypto.compare_prices,
        commodity_prices=asset_slot_prices.commodity.primary_prices,
        commodity_prices_compare=asset_slot_prices.commodity.compare_prices,
        reference_yield_curve=get_yield_curve(
            target_date=reference_date,
            location=yield_curve_location,
        ),
        previous_yield_curve=get_yield_curve(
            target_date=previous_curve_date,
            location=yield_curve_location,
        ),
        spread_rates=spread_rates,
    )
