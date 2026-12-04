"""Scrape US Treasury holder stocks from FRED Z.1 table L.210."""

import logging
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import TypedDict

import requests
from django.conf import settings
from pydantic import TypeAdapter, ValidationError

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderTypeChoices,
)
from bond_market_overview.services.config import (
    BOND_HOLDER_HTTP_TIMEOUT_SECONDS,
    BOND_HOLDER_HTTP_USER_AGENT,
    FRED_BOND_HOLDER_MILLIONS_TO_USD,
    FRED_BOND_HOLDER_OBSERVATIONS_URL,
    FRED_SERIES_ID_BY_HOLDER_TYPE,
)
from bond_market_overview.services.scrapers.bond_holders.common import (
    ScrapedBondHolder,
    does_reference_date_fall_in_window,
    get_quarter_end_date,
)
from market_overview.models.common import LocationChoices

logger: logging.Logger = logging.getLogger(name=__name__)

_AMOUNT_QUANTUM: Decimal = Decimal(value="0.01")


class _FredObservation(TypedDict, total=False):
    """One FRED observation (fields we read)."""

    date: str
    value: str


class _FredObservationsPayload(TypedDict, total=False):
    """FRED series/observations JSON root (fields we read)."""

    observations: list[_FredObservation]


_FRED_OBSERVATIONS_ADAPTER: TypeAdapter[_FredObservationsPayload] = TypeAdapter[
    _FredObservationsPayload
](type=_FredObservationsPayload)


def _parse_fred_quarter_end(*, period_label: str) -> date | None:
    """Parse a FRED observation date into a quarter-end date."""
    try:
        period_date: date = datetime.strptime(period_label, "%Y-%m-%d").date()
    except ValueError:
        return None
    try:
        return get_quarter_end_date(period_date=period_date)
    except ValueError:
        return None


def _parse_fred_amount(*, raw_value: str) -> Decimal | None:
    """Convert a FRED millions-of-dollars value into absolute US dollars."""
    if raw_value.strip() in {"", "."}:
        return None
    try:
        millions: Decimal = Decimal(value=raw_value)
    except InvalidOperation:
        return None
    return (millions * FRED_BOND_HOLDER_MILLIONS_TO_USD).quantize(exp=_AMOUNT_QUANTUM)


def _parse_fred_observations(
    payload: _FredObservationsPayload,
) -> dict[date, Decimal]:
    """Parse FRED observations into quarter-end amounts in absolute US dollars."""
    amounts_by_reference_date: dict[date, Decimal] = {}
    observation: _FredObservation
    for observation in payload.get("observations") or []:
        period_label: str | None = observation.get("date")
        raw_value: str | None = observation.get("value")
        if not period_label or raw_value is None:
            continue
        reference_date: date | None = _parse_fred_quarter_end(period_label=period_label)
        amount: Decimal | None = _parse_fred_amount(raw_value=raw_value)
        if reference_date is None or amount is None:
            continue
        amounts_by_reference_date[reference_date] = amount
    return amounts_by_reference_date


def _download_fred_observations(
    *,
    series_id: str,
    start_date: date,
) -> _FredObservationsPayload:
    """Download one FRED quarterly series from the observations API."""
    api_key: str = (getattr(settings, "FRED_API_KEY", None) or "").strip()
    if not api_key:
        raise ValueError("FRED_API_KEY is not configured.")
    response: requests.Response = requests.get(
        url=FRED_BOND_HOLDER_OBSERVATIONS_URL,
        params={
            "series_id": series_id,
            "api_key": api_key,
            "file_type": "json",
            "observation_start": start_date.isoformat(),
        },
        headers={"User-Agent": BOND_HOLDER_HTTP_USER_AGENT},
        timeout=BOND_HOLDER_HTTP_TIMEOUT_SECONDS,
    )
    if response.status_code >= 400:
        raise ValueError(
            f"FRED series {series_id} failed with status {response.status_code}."
        )
    try:
        return _FRED_OBSERVATIONS_ADAPTER.validate_python(response.json())
    except (ValidationError, ValueError) as exc:
        raise ValueError(f"Invalid FRED JSON for {series_id}: {exc}") from exc


def list_fred_z1_bond_holders(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondHolder]:
    """Return US holder amounts for L.210 leaves, always as all securities.

    FRED levels are millions of dollars and are stored as absolute dollars.
    The statistical discrepancy series is not requested.
    """
    scraped_bond_holders: list[ScrapedBondHolder] = []
    holder_type: BondHolderTypeChoices
    series_id: str
    payload: _FredObservationsPayload
    amounts_by_reference_date: dict[date, Decimal]
    reference_date: date
    amount: Decimal
    for holder_type, series_id in FRED_SERIES_ID_BY_HOLDER_TYPE.items():
        payload = _download_fred_observations(
            series_id=series_id,
            start_date=start_date,
        )
        amounts_by_reference_date = _parse_fred_observations(payload=payload)
        for reference_date, amount in amounts_by_reference_date.items():
            if not does_reference_date_fall_in_window(
                reference_date=reference_date,
                start_date=start_date,
                end_date=end_date,
            ):
                continue
            scraped_bond_holders.append(
                ScrapedBondHolder(
                    location=LocationChoices.US,
                    reference_date=reference_date,
                    holder_type=holder_type,
                    instrument_type=BondHolderInstrumentTypeChoices.ALL,
                    amount=amount,
                )
            )
    scraped_bond_holders.sort(
        key=lambda scraped_bond_holder: (
            scraped_bond_holder["holder_type"].value,
            scraped_bond_holder["reference_date"],
        )
    )
    logger.info("Scraped %s US bond holder amounts.", len(scraped_bond_holders))
    return scraped_bond_holders
