"""Query helpers for assets and prices (including missing-price reports)."""

from collections.abc import Hashable, Iterable
from datetime import date, datetime
from io import BytesIO
from typing import Literal, TypedDict

import pandas as pd
from django.db.models import QuerySet

import core.services.orm as core_services
from market_overview.models.common import LocationChoices
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceSourceChoices,
    PriceUpdateLogModel,
    SpecialComment,
)

# Usage of tuple: fixed CSV header column order for bulk asset-price uploads.
EXPECTED_CSV_COLUMNS: tuple[
    Literal["date"],
    Literal["short_name"],
    Literal["price"],
    Literal["logs"],
] = ("date", "short_name", "price", "logs")
# Usage of dict: Pandas DtypeArg needs dict[Hashable, ...]; invariance blocks
# TypedDict/Literal keys. Values are column dtypes for read_csv.
ASSETS_PRICES_CSV_DTYPES: dict[Hashable, type[str]] = {
    column: str for column in EXPECTED_CSV_COLUMNS
}


def get_all_asset_prices_for_date(price_date: date) -> list[MarketPriceModel]:
    """Get market prices for a specific date."""
    return list(
        MarketPriceModel.objects.filter(date=price_date)
        .select_related("asset")
        .order_by("asset__short_name", "id")
    )


def delete_market_prices(ids: list[int]) -> int:
    """Delete market prices by IDs."""
    market_prices_queryset: QuerySet[MarketPriceModel] = (
        MarketPriceModel.objects.filter(pk__in=ids)
    )
    deleted_count: int = market_prices_queryset.count()
    market_prices_queryset.delete()
    return deleted_count


def delete_price_update_logs_before_date(logs_date: date) -> None:
    """Delete price update logs before a given date."""
    PriceUpdateLogModel.objects.filter(date_added__lt=logs_date).delete()


def get_price_update_logs(
    price_date: date | None = None, short_name: str | None = None
) -> list[PriceUpdateLogModel]:
    """Get price update logs with optional filtering."""
    logs_queryset: QuerySet[PriceUpdateLogModel] = (
        PriceUpdateLogModel.objects.select_related("market_price__asset").all()
    )
    if price_date:
        logs_queryset = logs_queryset.filter(market_price__date=price_date)
    if short_name:
        logs_queryset = logs_queryset.filter(market_price__asset__short_name=short_name)

    # Tie-break on pk so same-second inserts stay newest-first under freezegun.
    return list(logs_queryset.order_by("-date_added", "-pk"))


class AssetNames(TypedDict):
    """Short and full name pair for one asset."""

    short_name: str
    full_name: str


class _GetAssetNamesFilters(TypedDict, total=False):
    """Optional filters for 'get_asset_names'."""

    asset_class: AssetClassChoices | None
    asset_type: AssetTypeChoices | None
    location: LocationChoices | None
    source: PriceSourceChoices | None


def get_asset_names(filters: _GetAssetNamesFilters) -> list[AssetNames]:
    """Get all assets based on unique short_name and full_name pair."""
    asset_names: list[AssetNames] = []
    # Usage of dict: keys are Django ORM lookup field names; values are filter values.
    query_filters: dict[str, object] = {
        key: value for key, value in filters.items() if value
    }
    for asset in AssetModel.objects.filter(**query_filters).order_by("asset_id"):
        asset_names.append(
            AssetNames(short_name=asset.short_name, full_name=asset.full_name)
        )
    return asset_names


class HistoricalPrice(TypedDict):
    """Information of a specific historical price."""

    price_date: date
    price: float | None


def get_historical_prices(
    short_name: str, start_date: date | None = None, end_date: date | None = None
) -> list[HistoricalPrice]:
    """Get historical prices of an asset."""
    market_data_queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
        asset__short_name=short_name
    )
    if start_date:
        market_data_queryset = market_data_queryset.filter(date__gte=start_date)
    if end_date:
        market_data_queryset = market_data_queryset.filter(date__lte=end_date)

    historical_prices: list[HistoricalPrice] = [
        HistoricalPrice(
            price_date=data.date,
            price=data.price,
        )
        for data in market_data_queryset
    ]

    return sorted(historical_prices, key=lambda x: x["price_date"])


class YieldCurvePoint(TypedDict):
    """Information on Yield Curve specific tenor."""

    maturity: float | None
    price: float | None
    short_name: str


def _get_maturity_for_yield_curve_sort(point: YieldCurvePoint) -> float:
    """Return maturity for yield-curve ordering; raises when it is missing."""
    maturity = point["maturity"]
    if maturity is None:
        raise ValueError(
            f"Yield curve point {point['short_name']!r} is missing maturity."
        )
    return maturity


def get_yield_curve(
    target_date: date,
    location: LocationChoices,
    include_interbank_rates: bool = True,
) -> list[YieldCurvePoint]:
    """Get yield curve for a specific date and location.

    Includes both GOVERNMENT_BOND_RATE and INTERBANK_RATE assets.

    Special rules:
    - Excludes EFFR, only includes SOFR among interbank rates
    - For FR location: also includes EU location data
    - Interbank assets with no maturity use 0.0; government bonds without
      maturity are omitted
    """
    locations_to_query: list[LocationChoices] = [location]
    asset_types_to_query: list[AssetTypeChoices] = [
        AssetTypeChoices.GOVERNMENT_BOND_RATE
    ]
    if location == LocationChoices.FR:
        locations_to_query.append(LocationChoices.EU)
    if include_interbank_rates:
        asset_types_to_query.append(AssetTypeChoices.INTERBANK_RATE)
    market_data_queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
        date=target_date,
        asset__location__in=locations_to_query,
        asset__asset_type__in=asset_types_to_query,
    )
    yield_curve: list[YieldCurvePoint] = []
    for data in market_data_queryset:
        if data.asset.asset_class != AssetClassChoices.RATES.value:
            continue
        if data.asset.short_name == "EFFR":
            continue
        resolved_maturity: float
        if data.asset.maturity is not None:
            resolved_maturity = data.asset.maturity
        elif (
            data.asset.asset_type is not None
            and data.asset.asset_type == AssetTypeChoices.INTERBANK_RATE.value
        ):
            resolved_maturity = 0.0
        else:
            continue
        yield_curve.append(
            YieldCurvePoint(
                short_name=data.asset.short_name,
                maturity=resolved_maturity,
                price=data.price,
            )
        )

    return sorted(yield_curve, key=_get_maturity_for_yield_curve_sort)


class AssetWithoutPrice(TypedDict):
    """Asset that is missing a market price on a given date."""

    id: int
    date: date
    short_name: str
    full_name: str
    maturity: float | None
    comment: str | None


def get_assets_without_prices(
    start_date: date | None = None,
    end_date: date | None = None,
    include_holidays: bool = False,
) -> list[AssetWithoutPrice]:
    """Get assets without prices."""
    assets_queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
        price__isnull=True
    ).select_related("asset")
    if not include_holidays:
        assets_queryset = assets_queryset.exclude(comment=SpecialComment.BANK_HOLIDAY)
    if start_date:
        assets_queryset = assets_queryset.filter(date__gte=start_date)
    if end_date:
        assets_queryset = assets_queryset.filter(date__lte=end_date)
    # Usage of dict: keys match the values() projection below.
    assets_data: Iterable[dict[str, object]] = assets_queryset.values(
        "id",
        "comment",
        "date",
        "asset__short_name",
        "asset__full_name",
        "asset__maturity",
    )
    return sorted(
        [
            AssetWithoutPrice(
                id=asset["id"],
                date=asset["date"],
                short_name=asset["asset__short_name"],
                full_name=asset["asset__full_name"],
                maturity=asset["asset__maturity"],
                comment=asset["comment"],
            )
            for asset in assets_data
        ],
        key=lambda x: x["id"],
        reverse=True,
    )


def _get_last_market_price_without_holidays_before_date(
    asset: AssetModel, date: date
) -> MarketPriceModel | None:
    """Get last market price without holidays on or before a given date."""
    return (
        MarketPriceModel.objects.filter(asset=asset, date__lte=date)
        .exclude(comment=SpecialComment.BANK_HOLIDAY)
        .order_by("-date")
        .first()
    )


def get_all_asset_prices_for_date_without_holidays(
    price_date: date,
) -> list[MarketPriceModel]:
    """Return asset prices for a date, substituting prior non-holiday prices.

    Bank-holiday market prices with no prior non-holiday price (e.g. newly added
    assets) are omitted so callers like market-recap can still render.
    """
    queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
        date=price_date
    ).select_related("asset")
    market_prices_without_holidays: list[MarketPriceModel] = []
    for market_price in queryset:
        if market_price.comment == SpecialComment.BANK_HOLIDAY:
            prior_price: MarketPriceModel | None = (
                _get_last_market_price_without_holidays_before_date(
                    asset=market_price.asset, date=price_date
                )
            )
            if prior_price is None:
                continue
            market_prices_without_holidays.append(prior_price)
        else:
            market_prices_without_holidays.append(market_price)
    return market_prices_without_holidays


class BulkUpdateAssetsPricesItem(TypedDict):
    """One asset price update for a bulk update request."""

    date: date
    short_name: str
    price: float
    logs: str | None


def bulk_update_assets_prices(
    updates: list[BulkUpdateAssetsPricesItem],
) -> list[MarketPriceModel]:
    """Bulk update assets prices."""
    updated_assets: list[MarketPriceModel] = []
    for update in updates:
        market_price: MarketPriceModel = MarketPriceModel.objects.get(
            date=update["date"],
            asset__short_name=update["short_name"],
        )
        logs_value: str = update.get("logs") or "Bulk update of assets prices."
        updated_assets.append(
            core_services.update_with_logs(
                model_to_update=market_price,
                log_model=PriceUpdateLogModel,
                updates={
                    "logs": logs_value,
                    "price": update["price"],
                    "comment": logs_value,
                },
                logging_on_fields=["price"],
                none_skip_fields=["price"],
            )
        )
    return updated_assets


def bulk_update_assets_prices_from_csv(
    csv_file: bytes,
) -> list[MarketPriceModel]:
    """Bulk update assets prices from a CSV file."""
    df: pd.DataFrame = pd.read_csv(
        filepath_or_buffer=BytesIO(initial_bytes=csv_file),
        dtype=ASSETS_PRICES_CSV_DTYPES,
    )
    df.fillna("", inplace=True)

    missing_columns: list[str] = [
        column for column in EXPECTED_CSV_COLUMNS if column not in df.columns
    ]
    if missing_columns:
        raise ValueError(
            f"CSV file must have the following columns: "
            f"{', '.join(sorted(missing_columns))}."
        )

    updates: list[BulkUpdateAssetsPricesItem] = [
        BulkUpdateAssetsPricesItem(
            date=datetime.strptime(csv_record["date"], "%Y-%m-%d").date(),
            short_name=csv_record["short_name"],
            price=float(csv_record["price"]),
            logs=(
                csv_record["logs"]
                if csv_record["logs"]
                else (
                    f"Bulk update from CSV file of {csv_record['short_name']} "
                    f"to price: {csv_record['price']}."
                )
            ),
        )
        for csv_record in df.to_dict(orient="records")
    ]
    return bulk_update_assets_prices(updates=updates)


class MarkAsHolidayItem(TypedDict):
    """Asset and date to mark as a bank holiday."""

    short_name: str
    date: date


class MarkAsHolidayResult(TypedDict):
    """Counts and missing assets after marking prices as holiday."""

    updated_count: int
    not_found: list[str]


def mark_prices_as_holiday(items: list[MarkAsHolidayItem]) -> MarkAsHolidayResult:
    """Mark market prices as holiday for the given assets and dates."""
    updated_count: int = 0
    not_found: list[str] = []

    for item in items:
        market_price: MarketPriceModel | None = MarketPriceModel.objects.filter(
            asset__short_name=item["short_name"],
            date=item["date"],
        ).first()

        if market_price:
            market_price.comment = SpecialComment.BANK_HOLIDAY
            market_price.price = None
            market_price.save()
            updated_count += 1
        else:
            not_found.append(f"{item['short_name']} on {item['date']}")

    return MarkAsHolidayResult(updated_count=updated_count, not_found=not_found)


class _MarketPriceEntry(TypedDict):
    """Merged asset and market-price entry used by price-change calculations."""

    asset_id: int
    asset_class: AssetClassChoices
    location: LocationChoices | None
    short_name: str
    full_name: str
    maturity: float | None
    asset_type: AssetTypeChoices | None
    ticker: str
    source: PriceSourceChoices | Literal[""]
    date: date
    price: float | None
    comment: str | None


class PriceChange(TypedDict):
    """Current and previous price with absolute and percent change for one asset."""

    asset_id: int
    asset_class: AssetClassChoices
    short_name: str
    full_name: str
    maturity: float | None
    asset_type: AssetTypeChoices
    source: PriceSourceChoices | Literal[""]
    location: LocationChoices | None
    price: float | None
    comment: str | None
    price_previous: float | None
    comment_previous: str | None
    price_change: float | None
    price_change_pct: float | None


def _convert_market_prices_to_data(
    market_prices: list[MarketPriceModel],
) -> list[_MarketPriceEntry]:
    """Convert market prices to dictionary format."""
    data_list: list[_MarketPriceEntry] = []
    for market_price in market_prices:
        asset: AssetModel = market_price.asset
        data_list.append(
            _MarketPriceEntry(
                asset_id=asset.asset_id,
                asset_class=AssetClassChoices(value=asset.asset_class),
                location=(
                    LocationChoices(value=asset.location) if asset.location else None
                ),
                short_name=asset.short_name,
                full_name=asset.full_name,
                maturity=asset.maturity,
                asset_type=(
                    AssetTypeChoices(value=asset.asset_type)
                    if asset.asset_type
                    else None
                ),
                ticker=asset.ticker,
                source=(PriceSourceChoices(value=asset.source) if asset.source else ""),
                date=market_price.date,
                price=market_price.price,
                comment=market_price.comment,
            )
        )
    return data_list


def _merge_reference_and_comparison_price_dataframes(
    reference_df: pd.DataFrame,
    comparison_df: pd.DataFrame,
) -> pd.DataFrame:
    """Outer-merge reference and comparison price rows on short name."""
    if not reference_df.empty and not comparison_df.empty:
        return pd.merge(
            reference_df,
            comparison_df,
            on="short_name",
            how="outer",
            suffixes=("", "_previous"),
        )
    if not reference_df.empty:
        price_diff: pd.DataFrame = reference_df.copy()
        price_diff["price_previous"] = None
        price_diff["comment_previous"] = None
        return price_diff

    price_diff = comparison_df.rename(
        columns={"price": "price_previous", "comment": "comment_previous"}
    )
    price_diff["price"] = None
    price_diff["comment"] = None
    return price_diff


def _fill_missing_asset_fields(price_diff: pd.DataFrame) -> None:
    """Copy asset fields from comparison-only rows into empty base columns.

    Leaves price/comment unset when there is no reference print.
    """
    previous_cols: list[str] = [
        col for col in price_diff.columns if col.endswith("_previous")
    ]
    price_cols: set[str] = {"price", "comment"}

    for prev_col in previous_cols:
        base_col: str = prev_col.replace("_previous", "")
        if base_col in price_cols or base_col not in price_diff.columns:
            continue

        # Vectorized copy: only where base is NaN and _previous has value
        mask: pd.Series = price_diff[base_col].isna() & price_diff[prev_col].notna()
        if mask.any():
            price_diff.loc[mask, base_col] = price_diff.loc[mask, prev_col]

    # Ensure price/comment are None for assets without reference data
    mask_no_ref: pd.Series = (
        price_diff["price"].isna() & price_diff["price_previous"].notna()
    )
    if mask_no_ref.any():
        price_diff.loc[mask_no_ref, ["price", "comment"]] = None


def _apply_interest_rates_price_change_adjustments(price_diff: pd.DataFrame) -> None:
    """Express rate moves in basis points and drop percent change for rates."""
    if "asset_class" not in price_diff.columns:
        return

    rates_mask: pd.Series = price_diff["asset_class"].isin([AssetClassChoices.RATES])
    if rates_mask.any():
        price_diff.loc[rates_mask, "price_change"] *= 100
        price_diff.loc[rates_mask, "price_change_pct"] = None


def _convert_price_diff_dataframe_to_price_changes(
    price_diff: pd.DataFrame,
) -> list[PriceChange]:
    """Map a merged price-diff frame to typed price-change records."""
    price_change_cols: list[str] = list(PriceChange.__annotations__.keys())
    available_cols: list[str] = [
        col for col in price_change_cols if col in price_diff.columns
    ]
    price_changes: list[PriceChange] = []
    for record in (
        price_diff[available_cols]
        .replace({float("nan"): None})
        .to_dict(orient="records")
    ):
        price_changes.append(
            PriceChange(
                asset_id=record["asset_id"],
                asset_class=record["asset_class"],
                short_name=record["short_name"],
                full_name=record["full_name"],
                maturity=record.get("maturity"),
                asset_type=record["asset_type"],
                source=record["source"],
                location=record.get("location"),
                price=record.get("price"),
                comment=record.get("comment"),
                price_previous=record.get("price_previous"),
                comment_previous=record.get("comment_previous"),
                price_change=record.get("price_change"),
                price_change_pct=record.get("price_change_pct"),
            )
        )
    return price_changes


def calculate_price_change(
    reference_market_prices: list[MarketPriceModel],
    comparison_market_prices: list[MarketPriceModel],
) -> list[PriceChange]:
    """Calculate price change between two dates."""
    reference_data: list[_MarketPriceEntry] = _convert_market_prices_to_data(
        market_prices=reference_market_prices
    )
    comparison_data: list[_MarketPriceEntry] = _convert_market_prices_to_data(
        market_prices=comparison_market_prices
    )

    if not reference_data and not comparison_data:
        return []

    reference_df: pd.DataFrame = (
        pd.DataFrame(data=reference_data) if reference_data else pd.DataFrame()
    )
    comparison_df: pd.DataFrame = (
        pd.DataFrame(data=comparison_data) if comparison_data else pd.DataFrame()
    )
    price_diff: pd.DataFrame = _merge_reference_and_comparison_price_dataframes(
        reference_df=reference_df, comparison_df=comparison_df
    )

    # For assets that only exist in comparison_data, copy _previous metadata fields
    # to base fields (except price/comment which should remain None)
    if not reference_df.empty and not comparison_df.empty:
        _fill_missing_asset_fields(price_diff=price_diff)

    price_diff["price_change"] = price_diff["price"] - price_diff["price_previous"]
    price_diff["price_change_pct"] = (
        price_diff["price"] / price_diff["price_previous"] - 1
    ) * 100

    _apply_interest_rates_price_change_adjustments(price_diff=price_diff)
    return _convert_price_diff_dataframe_to_price_changes(price_diff=price_diff)
