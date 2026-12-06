"""Format market price tables and the FX % change matrix for the market-recap page."""

from datetime import date
from typing import Literal, NamedTuple, TypedDict

import pandas as pd

from core.models import LocationChoices
from data_visualization.services.config import (
    FX_MATRIX_ORDER,
    FX_PAIRS_FILTER,
    MARKET_RECAP_LOCATIONS_BY_GROUP,
    MarketRecapGroupedLocationEnum,
)
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetTypeChoices,
    MarketPriceModel,
)
from market_overview.services.market_data import PriceChange, calculate_price_change


class _DisplayAsset(TypedDict):
    """Asset display fields for one market-recap table cell."""

    country: LocationChoices | Literal["-"]
    asset: str
    name: str
    maturity: float | None
    price: float | None
    previous_price: float | None
    price_change: float | None
    price_change_pct: float | None


class _DisplayAssetbyLocation(TypedDict):
    """Market-recap assets grouped under one display location."""

    location: str  # MarketRecapGroupedLocationEnum value (e.g. "North America")
    assets: list[_DisplayAsset]


class DisplayData(TypedDict):
    """Market-recap section for one asset class across locations."""

    asset_class: str  # human-readable AssetClassChoices label
    locations: list[_DisplayAssetbyLocation]


def _list_display_assets_from_group(group: pd.DataFrame) -> list[_DisplayAsset]:
    """Helper to create _DisplayAsset list from a DataFrame group."""
    return [
        _DisplayAsset(
            country=(
                asset_series["location"] if pd.notna(asset_series["location"]) else "-"
            ),
            asset=asset_series["short_name"],
            name=asset_series["full_name"],
            maturity=asset_series["maturity"],
            price=asset_series["price"],
            previous_price=asset_series["price_previous"],
            price_change=asset_series["price_change"],
            price_change_pct=asset_series["price_change_pct"],
        )
        for _, asset_series in group.iterrows()
        if asset_series["short_name"] not in FX_PAIRS_FILTER
    ]


def _sort_by_location_and_maturity(
    group: pd.DataFrame, location_group: str
) -> pd.DataFrame:
    """Helper to sort a location group by location order and maturity."""
    location_order: dict[str, int] = {
        loc.value: i
        for i, loc in enumerate(
            MARKET_RECAP_LOCATIONS_BY_GROUP.get(
                MarketRecapGroupedLocationEnum(value=location_group), []
            )
        )
    }

    def _location_sort_key(location: object) -> int:
        if not isinstance(location, str):
            return 999
        return location_order.get(location, 999)

    return group.assign(
        location_order=group["location"].map(_location_sort_key)
    ).sort_values(by=["location_order", "maturity"], na_position="last")


def _build_recap_display_data_from_price_frame(
    df: pd.DataFrame,
) -> list[DisplayData]:
    """Group a price-change frame into nested recap display payloads."""
    data_to_display: list[DisplayData] = []
    for asset_class, asset_group in df.groupby("asset_class", sort=False):
        locations: list[_DisplayAssetbyLocation] = []
        for location_group, loc_group in asset_group.groupby(
            "location_group", sort=False
        ):
            sorted_group: pd.DataFrame = _sort_by_location_and_maturity(
                group=loc_group, location_group=str(location_group)
            )
            assets: list[_DisplayAsset] = _list_display_assets_from_group(
                group=sorted_group
            )
            if assets:
                locations.append(
                    _DisplayAssetbyLocation(
                        location=MarketRecapGroupedLocationEnum(
                            value=str(location_group)
                        ).value,
                        assets=assets,
                    )
                )
        if locations:
            data_to_display.append(
                DisplayData(
                    asset_class=str(AssetClassChoices(value=str(asset_class)).label),
                    locations=locations,
                )
            )
    return data_to_display


def format_market_prices_for_recap_display(
    reference_market_prices: list[MarketPriceModel],
    previous_market_prices: list[MarketPriceModel],
) -> list[DisplayData]:
    """Format market price data for structured display."""
    price_diff: list[PriceChange] = calculate_price_change(
        reference_market_prices=reference_market_prices,
        comparison_market_prices=previous_market_prices,
    )
    if not price_diff:
        # If there is a price, there should always be a price diff (None)
        # If no price diff, then there is no data to display
        return []

    df: pd.DataFrame = pd.DataFrame(data=price_diff).replace({float("nan"): None})

    # Map countries to location groups
    country_to_location: dict[str, str] = {
        country.value: location_group.value
        for location_group, locations in MARKET_RECAP_LOCATIONS_BY_GROUP.items()
        for country in locations
    }

    def _location_group_for_country(location: object) -> str:
        if not isinstance(location, str):
            return MarketRecapGroupedLocationEnum.NO_LOCATION.value
        return country_to_location.get(
            location, MarketRecapGroupedLocationEnum.NO_LOCATION.value
        )

    df["location_group"] = df["location"].map(_location_group_for_country)
    df = df.sort_values(by="asset_id")

    return _build_recap_display_data_from_price_frame(df=df)


class FxMatrixEntry(TypedDict):
    """One base-currency line of the FX % change matrix for the UI."""

    currency: str
    EUR: float
    USD: float
    GBP: float
    JPY: float
    CHF: float
    AUD: float
    CNY: float


class _FxPairPrice(NamedTuple):
    """One FX spot pair price."""

    pair: str
    price: float


def _lookup_fx_pair_price(fx_prices: list[_FxPairPrice], pair: str) -> float | None:
    """Return the price for an FX pair short name, if present."""
    for item in fx_prices:
        if item.pair == pair:
            return item.price
    return None


def _load_fx_pair_prices(price_date: date) -> list[_FxPairPrice]:
    """Load FX spot prices for a date as pair/price pairs."""
    fx_pair_prices: list[_FxPairPrice] = []
    for short_name, price in (
        MarketPriceModel.objects.filter(
            asset__asset_type=AssetTypeChoices.FX_SPOT_RATE,
            date=price_date,
        )
        .select_related("asset")
        .values_list("asset__short_name", "price")
    ):
        if price is None:
            continue
        fx_pair_prices.append(_FxPairPrice(pair=str(short_name), price=float(price)))
    return fx_pair_prices


def _get_fx_quote_levels_by_currency(
    fx_prices: list[_FxPairPrice],
    currencies: list[str],
    # Usage of dict: keys are runtime-derived strings; values match the annotated value type.
) -> dict[str, list[float]]:
    """Build base→quote FX levels keyed by currency for 'pd.DataFrame'.

    Returns a 'dict' (not a TypedDict): keys are the caller’s currency codes
    (typically 'FX_MATRIX_ORDER') and are not a closed set at this boundary;
    values are quote-level prices in that same order. Pandas takes this mapping
    as column data before transpose in 'get_fx_prices_matrix'.
    """
    # Usage of dict: keys are FX matrix currency codes; values are quote-level
    # prices in the same order as 'currencies'.
    fx_dict: dict[str, list[float]] = {}
    for base_currency in currencies:
        prices: list[float] = []
        for quote_currency in currencies:
            if base_currency == quote_currency:
                prices.append(0.0)
                continue

            direct_pair: str = f"{base_currency}{quote_currency}"
            direct_price: float | None = _lookup_fx_pair_price(
                fx_prices=fx_prices, pair=direct_pair
            )
            if direct_price is not None:
                prices.append(direct_price)
                continue

            inverted_pair: str = f"{quote_currency}{base_currency}"
            inverted_price: float | None = _lookup_fx_pair_price(
                fx_prices=fx_prices, pair=inverted_pair
            )
            if inverted_price is not None:
                prices.append(1.0 / inverted_price)
                continue

            prices.append(0.0)
        fx_dict[base_currency] = prices
    return fx_dict


def get_fx_prices_matrix(
    price_date: date,
    previous_price_date: date,
) -> list[FxMatrixEntry]:
    """Get FX prices matrix showing percentage change between two dates."""
    # Usage of dict: keys are FX quote currency codes; values are quote level lists.
    fx_quote_levels_current: dict[str, list[float]] = _get_fx_quote_levels_by_currency(
        fx_prices=_load_fx_pair_prices(price_date=price_date),
        currencies=FX_MATRIX_ORDER,
    )
    # Usage of dict: keys are FX quote currency codes; values are quote level lists.
    fx_quote_levels_previous: dict[str, list[float]] = _get_fx_quote_levels_by_currency(
        fx_prices=_load_fx_pair_prices(price_date=previous_price_date),
        currencies=FX_MATRIX_ORDER,
    )

    # Transpose so each base currency is a row (not a column).
    fx_df_current: pd.DataFrame = pd.DataFrame(
        data=fx_quote_levels_current,
        index=FX_MATRIX_ORDER,
    ).transpose()
    fx_df_previous: pd.DataFrame = pd.DataFrame(
        data=fx_quote_levels_previous,
        index=FX_MATRIX_ORDER,
    ).transpose()

    fx_matrix: pd.DataFrame = (
        (fx_df_current - fx_df_previous)
        .divide(fx_df_previous)
        .where((fx_df_current != 0) & (fx_df_previous != 0), 0)
        .multiply(100)
    )
    fx_matrix = fx_matrix.fillna(0.0)
    fx_matrix["currency"] = FX_MATRIX_ORDER

    fx_matrix_entries: list[FxMatrixEntry] = []
    for _, currency_series in fx_matrix.iterrows():
        fx_matrix_entries.append(
            FxMatrixEntry(
                currency=str(currency_series["currency"]),
                EUR=float(currency_series["EUR"]),
                USD=float(currency_series["USD"]),
                GBP=float(currency_series["GBP"]),
                JPY=float(currency_series["JPY"]),
                CHF=float(currency_series["CHF"]),
                AUD=float(currency_series["AUD"]),
                CNY=float(currency_series["CNY"]),
            )
        )
    return fx_matrix_entries
