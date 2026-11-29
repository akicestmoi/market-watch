"""Ingest, query, and bulk-update STIR futures prices used for rate-path inference."""

import logging
from collections.abc import Hashable
from datetime import date, datetime
from io import BytesIO
from logging import Logger
from typing import Literal, NamedTuple, Protocol, TypedDict

import pandas as pd
from django.db.models.query import QuerySet
from django.utils import timezone

import core.services.orm as core_services
from central_banks_overview.models import (
    CentralBankChoices,
    StirFuturesModel,
    StirFuturesNameChoices,
    StirFuturesPriceUpdateLogModel,
)
from central_banks_overview.services.cache import bump_probability_matrix_cache
from central_banks_overview.services.scrapers.common import StirFutures
from central_banks_overview.services.scrapers.fedfunds_futures import (
    get_fedfunds_futures_prices,
)
from central_banks_overview.services.scrapers.tfx_mutan_futures import (
    get_mutan_futures_prices,
)

logger: Logger = logging.getLogger(name=__name__)

# Usage of tuple: fixed CSV header column order for bulk STIR price uploads.
EXPECTED_CSV_COLUMNS: tuple[
    Literal["date"],
    Literal["short_name"],
    Literal["maturity"],
    Literal["price"],
    Literal["logs"],
] = ("date", "short_name", "maturity", "price", "logs")
# Usage of dict: Pandas DtypeArg needs dict[Hashable, ...]; invariance blocks
# TypedDict/Literal keys. Values are column dtypes for read_csv.
STIR_FUTURES_CSV_DTYPES: dict[Hashable, type[str]] = {
    column: str for column in EXPECTED_CSV_COLUMNS
}


class _StirFuturesPricesExtractor(Protocol):
    """Callable that scrapes STIR futures prices for one central bank."""

    def __call__(self, target_date: date) -> list[StirFutures]:
        """Return scraped STIR futures for 'target_date'."""
        ...


STIR_FUTURES_PRICES_MAP: dict[CentralBankChoices, _StirFuturesPricesExtractor] = {
    CentralBankChoices.FRB: (
        lambda target_date: get_fedfunds_futures_prices(target_date=target_date)
    ),
    CentralBankChoices.BOJ: (
        lambda target_date: get_mutan_futures_prices(target_date=target_date)
    ),
}


def get_lock_key_for_stir_price_ingestion(price_date: date) -> str:
    """Return Redis lock key for STIR price ingestion."""
    return f"lock:stir_price_ingestion:{price_date.isoformat()}"


def extract_all_stir_futures_prices(price_date: date) -> list[StirFutures]:
    """Get all Stir Futures Prices."""
    stir_futures_prices: list[StirFutures] = []
    for central_bank in CentralBankChoices:
        if central_bank not in STIR_FUTURES_PRICES_MAP:
            continue
        logger.info(f"Extracting Stir Futures Prices for {central_bank}")
        stir_futures_prices.extend(
            STIR_FUTURES_PRICES_MAP[central_bank](target_date=price_date)
        )
    return stir_futures_prices


class _StirFuturesIdentity(NamedTuple):
    """Natural key used to match scraped STIR contracts to stored prices."""

    central_bank: str
    full_name: str
    price_date: date
    short_name: str
    maturity: str | None
    first_accrual_date: date | None
    last_accrual_date: date | None
    source: str


def _get_stir_futures_identity(stir_future_price: StirFutures) -> _StirFuturesIdentity:
    """Build the natural key for one scraped STIR futures price."""
    return _StirFuturesIdentity(
        central_bank=stir_future_price["central_bank"],
        full_name=stir_future_price["full_name"],
        price_date=stir_future_price["date"],
        short_name=stir_future_price["short_name"],
        maturity=stir_future_price["maturity"],
        first_accrual_date=stir_future_price["first_accrual_date"],
        last_accrual_date=stir_future_price["last_accrual_date"],
        source=stir_future_price["source"],
    )


def _get_stir_futures_identity_from_model(
    stir_futures: StirFuturesModel,
) -> _StirFuturesIdentity:
    """Build the natural key for one stored STIR futures price."""
    return _StirFuturesIdentity(
        central_bank=stir_futures.central_bank,
        full_name=stir_futures.full_name,
        price_date=stir_futures.date,
        short_name=stir_futures.short_name,
        maturity=stir_futures.maturity,
        first_accrual_date=stir_futures.first_accrual_date,
        last_accrual_date=stir_futures.last_accrual_date,
        source=stir_futures.source,
    )


def _list_existing_stir_futures_by_identity(
    stir_futures_prices: list[StirFutures],
    # Usage of dict: keys are STIR futures identity tuples; values are StirFuturesModel rows.
) -> dict[_StirFuturesIdentity, StirFuturesModel]:
    """Load stored STIR prices that may match 'stir_futures_prices' identities."""
    if not stir_futures_prices:
        return {}
    price_dates: set[date] = {
        stir_future_price["date"] for stir_future_price in stir_futures_prices
    }
    short_names: set[StirFuturesNameChoices] = {
        stir_future_price["short_name"] for stir_future_price in stir_futures_prices
    }
    return {
        _get_stir_futures_identity_from_model(stir_futures=stir_futures): stir_futures
        for stir_futures in StirFuturesModel.objects.filter(
            date__in=price_dates,
            short_name__in=short_names,
        )
    }


def ingest_stir_futures_prices(
    stir_futures_prices: list[StirFutures],
) -> list[StirFutures]:
    """Ingest STIR futures prices with one prefetch plus bulk create/update.

    Automated scrapes skip per-row change logs; manual CSV bulk updates still
    use 'update_with_logs'.
    """
    # Usage of dict: keys are STIR futures identity tuples; values are StirFuturesModel rows.
    existing_by_identity: dict[_StirFuturesIdentity, StirFuturesModel] = (
        _list_existing_stir_futures_by_identity(stir_futures_prices=stir_futures_prices)
    )
    now: datetime = timezone.now()
    stir_futures_to_create: list[StirFuturesModel] = []
    stir_futures_to_update: list[StirFuturesModel] = []
    stir_futures_updated: list[StirFutures] = []
    for stir_future_price in stir_futures_prices:
        identity: _StirFuturesIdentity = _get_stir_futures_identity(
            stir_future_price=stir_future_price
        )
        price: float | None = stir_future_price["price"]
        comment: str | None = stir_future_price["comment"]
        existing_stir_futures: StirFuturesModel | None = existing_by_identity.get(
            identity
        )
        if existing_stir_futures is None:
            stir_futures_to_create.append(
                StirFuturesModel(
                    central_bank=identity.central_bank,
                    full_name=identity.full_name,
                    date=identity.price_date,
                    short_name=identity.short_name,
                    maturity=identity.maturity,
                    first_accrual_date=identity.first_accrual_date,
                    last_accrual_date=identity.last_accrual_date,
                    source=identity.source,
                    price=price,
                    comment=comment,
                )
            )
        elif price is None and existing_stir_futures.price is not None:
            # Same guard as none_skip_fields=["price"] on the old logged upsert.
            continue
        elif existing_stir_futures.price != price or (
            existing_stir_futures.comment or None
        ) != (comment or None):
            existing_stir_futures.price = price
            existing_stir_futures.comment = comment
            existing_stir_futures.last_modified = now
            stir_futures_to_update.append(existing_stir_futures)
        if price:
            stir_futures_updated.append(stir_future_price)
    if stir_futures_to_create:
        StirFuturesModel.objects.bulk_create(objs=stir_futures_to_create)
    if stir_futures_to_update:
        StirFuturesModel.objects.bulk_update(
            objs=stir_futures_to_update, fields=["price", "comment", "last_modified"]
        )
    bump_probability_matrix_cache()
    return stir_futures_updated


def get_futures_prices(
    price_date: date, central_banks: list[CentralBankChoices] | None = None
) -> list[StirFuturesModel]:
    """Get futures prices for a given date and central banks."""
    query: QuerySet[StirFuturesModel] = StirFuturesModel.objects.filter(date=price_date)
    if central_banks:
        query = query.filter(central_bank__in=central_banks)
    return list(query.order_by("central_bank", "maturity"))


def delete_stir_futures_prices(ids: list[int]) -> int:
    """Delete STIR futures prices."""
    futures_queryset: QuerySet[StirFuturesModel] = StirFuturesModel.objects.filter(
        pk__in=ids
    )
    deleted_count: int = futures_queryset.count()
    futures_queryset.delete()
    bump_probability_matrix_cache()
    return deleted_count


class BulkUpdateFuturesPricesItem(TypedDict):
    """One STIR futures price update for a bulk update request."""

    date: date
    short_name: str
    maturity: str
    price: float
    logs: str | None


def bulk_update_futures_prices(
    updates: list[BulkUpdateFuturesPricesItem],
) -> list[StirFuturesModel]:
    """Bulk update futures prices."""
    updated_futures: list[StirFuturesModel] = []
    for update in updates:
        future: StirFuturesModel = StirFuturesModel.objects.get(
            date=update["date"],
            short_name=update["short_name"],
            maturity=update["maturity"],
        )
        # Usage of dict: field keys vary by model for update_with_logs.
        updates_payload: dict[str, object] = {
            "logs": update["logs"],
            "price": update["price"],
            "comment": update["logs"],
        }
        updated_futures.append(
            core_services.update_with_logs(
                model_to_update=future,
                log_model=StirFuturesPriceUpdateLogModel,
                updates=updates_payload,
                logging_on_fields=["price"],
                none_skip_fields=["price"],
            )
        )
    bump_probability_matrix_cache()
    return updated_futures


def bulk_update_futures_prices_from_csv(
    csv_file: bytes,
) -> list[StirFuturesModel]:
    """Bulk update futures prices from a CSV file."""
    df: pd.DataFrame = pd.read_csv(
        filepath_or_buffer=BytesIO(initial_bytes=csv_file),
        dtype=STIR_FUTURES_CSV_DTYPES,
    )
    df.fillna(value="", inplace=True)

    missing_columns: list[str] = [
        column for column in EXPECTED_CSV_COLUMNS if column not in df.columns
    ]
    if missing_columns:
        raise ValueError(
            f"CSV file must have the following columns: "
            f"{', '.join(sorted(missing_columns))}."
        )

    updates: list[BulkUpdateFuturesPricesItem] = [
        BulkUpdateFuturesPricesItem(
            date=datetime.strptime(csv_record["date"], "%Y-%m-%d").date(),
            short_name=csv_record["short_name"],
            maturity=csv_record["maturity"],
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
    return bulk_update_futures_prices(updates=updates)


def delete_stir_futures_price_update_logs_before_date(logs_date: date) -> None:
    """Delete stir futures price update logs before a given date."""
    StirFuturesPriceUpdateLogModel.objects.filter(date_added__lt=logs_date).delete()


def delete_stir_futures_prices_before_date(
    central_bank: CentralBankChoices, price_date: date
) -> None:
    """Delete stir futures prices before a given date and for a given central bank."""
    StirFuturesModel.objects.filter(
        central_bank=central_bank, date__lt=price_date
    ).delete()
    bump_probability_matrix_cache()
