"""Scrape Japanese government-debt holder stocks from the BoJ Flow of Funds."""

import logging
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import TypedDict

import requests
from pydantic import TypeAdapter, ValidationError

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderTypeChoices,
)
from bond_market_overview.services.config import (
    BOJ_BOND_HOLDER_CODE_BATCH_SIZE,
    BOJ_BOND_HOLDER_DATA_URL,
    BOJ_BOND_HOLDER_DATABASE,
    BOJ_BOND_HOLDER_START_CODE,
    BOJ_BOND_HOLDER_UNIT_TO_YEN,
    BOJ_CODES_BY_HOLDER_TYPE,
    BOND_HOLDER_HTTP_TIMEOUT_SECONDS,
    BOND_HOLDER_HTTP_USER_AGENT,
    BojBondHolderCodes,
)
from bond_market_overview.services.scrapers.bond_holders.common import (
    ScrapedBondHolder,
    does_reference_date_fall_in_window,
    get_quarter_end_date,
)
from market_overview.models.common import LocationChoices

logger: logging.Logger = logging.getLogger(name=__name__)

_AMOUNT_QUANTUM: Decimal = Decimal(value="0.01")
_BOJ_QUARTER_LABEL: re.Pattern[str] = re.compile(pattern=r"(\d{4})0?([1-4])")


class _BojSeriesValues(TypedDict, total=False):
    """BoJ getDataCode VALUES block (survey dates and observations)."""

    SURVEY_DATES: list[int]
    VALUES: list[float | int | None]


class _BojSeriesResult(TypedDict, total=False):
    """One series object inside a BoJ getDataCode RESULTSET."""

    SERIES_CODE: str
    VALUES: _BojSeriesValues


class _BojDataPayload(TypedDict, total=False):
    """BoJ getDataCode JSON envelope fields we read."""

    STATUS: int
    MESSAGE: str
    RESULTSET: list[_BojSeriesResult]


_BOJ_DATA_ADAPTER: TypeAdapter[_BojDataPayload] = TypeAdapter[_BojDataPayload](
    type=_BojDataPayload
)


class _BojSeriesRequest(TypedDict):
    """One BoJ code tied to a holder leaf and a bill or bond instrument."""

    code: str
    holder_type: BondHolderTypeChoices
    instrument_type: BondHolderInstrumentTypeChoices


def _parse_boj_quarter_end(*, period_label: int | str) -> date | None:
    """Parse a BoJ quarterly label such as 202602 into a quarter-end date."""
    match: re.Match[str] | None = _BOJ_QUARTER_LABEL.fullmatch(
        str(period_label).strip()
    )
    if match is None:
        return None
    year: int = int(match.group(1))
    quarter: int = int(match.group(2))
    quarter_start: date = date(year=year, month=(quarter - 1) * 3 + 1, day=1)
    return get_quarter_end_date(period_date=quarter_start)


def _scale_boj_amount(*, raw_value: float | int) -> Decimal:
    """Convert a BoJ stock in 100 million yen into absolute yen."""
    return (Decimal(value=str(raw_value)) * BOJ_BOND_HOLDER_UNIT_TO_YEN).quantize(
        exp=_AMOUNT_QUANTUM
    )


def _list_boj_series_requests() -> list[_BojSeriesRequest]:
    """List every bond and bill code we store for Japanese holder leaves."""
    series_requests: list[_BojSeriesRequest] = []
    holder_type: BondHolderTypeChoices
    holder_codes: BojBondHolderCodes
    for holder_type, holder_codes in BOJ_CODES_BY_HOLDER_TYPE.items():
        series_requests.append(
            _BojSeriesRequest(
                code=holder_codes.bond_code,
                holder_type=holder_type,
                instrument_type=BondHolderInstrumentTypeChoices.BOND,
            )
        )
        if holder_codes.bill_code is None:
            continue
        series_requests.append(
            _BojSeriesRequest(
                code=holder_codes.bill_code,
                holder_type=holder_type,
                instrument_type=BondHolderInstrumentTypeChoices.BILL,
            )
        )
    return series_requests


def _list_code_batches(*, codes: list[str]) -> list[list[str]]:
    """Split BoJ codes into small requests the API will accept."""
    batches: list[list[str]] = []
    batch_start: int = 0
    while batch_start < len(codes):
        batch_end: int = batch_start + BOJ_BOND_HOLDER_CODE_BATCH_SIZE
        # BoJ rejects one oversized code list, so each request stays small.
        batches.append(codes[batch_start:batch_end])
        batch_start = batch_end
    return batches


def _download_boj_batch(*, codes: list[str]) -> _BojDataPayload:
    """Download one batch of BoJ Flow of Funds quarterly series."""
    response: requests.Response = requests.get(
        url=BOJ_BOND_HOLDER_DATA_URL,
        params={
            "db": BOJ_BOND_HOLDER_DATABASE,
            "code": ",".join(codes),
            "lang": "en",
            "format": "json",
            "frequency": "Q",
            "startDate": BOJ_BOND_HOLDER_START_CODE,
        },
        headers={"User-Agent": BOND_HOLDER_HTTP_USER_AGENT},
        timeout=BOND_HOLDER_HTTP_TIMEOUT_SECONDS,
    )
    if response.status_code >= 400:
        raise ValueError(
            f"BoJ Flow of Funds request failed with status {response.status_code}."
        )
    try:
        payload: _BojDataPayload = _BOJ_DATA_ADAPTER.validate_python(response.json())
    except (ValidationError, ValueError) as exc:
        raise ValueError(f"Invalid BoJ Flow of Funds JSON: {exc}") from exc
    status_code: int | None = payload.get("STATUS")
    if status_code != 200:
        message: str = payload.get("MESSAGE") or f"STATUS={status_code}"
        raise ValueError(f"BoJ Flow of Funds request failed: {message}")
    return payload


def _parse_boj_series_amounts(
    *,
    series_result: _BojSeriesResult,
) -> dict[date, Decimal]:
    """Parse one BoJ series into quarter-end amounts in absolute yen."""
    values_block: _BojSeriesValues = series_result.get("VALUES") or {}
    survey_dates: list[int] = values_block.get("SURVEY_DATES") or []
    observation_values: list[float | int | None] = values_block.get("VALUES") or []
    if len(survey_dates) != len(observation_values):
        series_code: str = series_result.get("SERIES_CODE") or ""
        raise ValueError(f"BoJ series {series_code} dates and values differ in length.")
    amounts_by_reference_date: dict[date, Decimal] = {}
    survey_date: int
    raw_value: float | int | None
    for survey_date, raw_value in zip(survey_dates, observation_values, strict=True):
        if raw_value is None:
            continue
        reference_date: date | None = _parse_boj_quarter_end(period_label=survey_date)
        if reference_date is None:
            continue
        try:
            amounts_by_reference_date[reference_date] = _scale_boj_amount(
                raw_value=raw_value
            )
        except InvalidOperation:
            continue
    return amounts_by_reference_date


def _subtract_nested_boj_amounts(
    *,
    parent_amounts: dict[date, Decimal],
    child_amounts: dict[date, Decimal],
) -> dict[date, Decimal]:
    """Return parent stocks minus nested child stocks (never below zero)."""
    adjusted_amounts: dict[date, Decimal] = {}
    reference_date: date
    parent_amount: Decimal
    for reference_date, parent_amount in parent_amounts.items():
        child_amount: Decimal = child_amounts.get(reference_date, Decimal(value=0))
        adjusted_amount: Decimal = parent_amount - child_amount
        if adjusted_amount < Decimal(value=0):
            adjusted_amount = Decimal(value=0)
        adjusted_amounts[reference_date] = adjusted_amount.quantize(exp=_AMOUNT_QUANTUM)
    return adjusted_amounts


def _exclude_social_security_from_general_government(
    *,
    amounts_by_code: dict[str, dict[date, Decimal]],
) -> None:
    """Make general-government leaves exclude social-security funds.

    BoJ 'General government' stocks already include social security funds. We
    also store social security as its own leaf, so the parent must be reduced
    or the pie denominator double-counts those holdings.
    """
    general_government_codes: BojBondHolderCodes = BOJ_CODES_BY_HOLDER_TYPE[
        BondHolderTypeChoices.JP_GENERAL_GOVERNMENT
    ]
    social_security_codes: BojBondHolderCodes = BOJ_CODES_BY_HOLDER_TYPE[
        BondHolderTypeChoices.JP_SOCIAL_SECURITY_FUNDS
    ]
    amounts_by_code[general_government_codes.bond_code] = _subtract_nested_boj_amounts(
        parent_amounts=amounts_by_code.get(general_government_codes.bond_code, {}),
        child_amounts=amounts_by_code.get(social_security_codes.bond_code, {}),
    )
    if (
        general_government_codes.bill_code is None
        or social_security_codes.bill_code is None
    ):
        return
    amounts_by_code[general_government_codes.bill_code] = _subtract_nested_boj_amounts(
        parent_amounts=amounts_by_code.get(general_government_codes.bill_code, {}),
        child_amounts=amounts_by_code.get(social_security_codes.bill_code, {}),
    )


def _list_boj_amounts_by_code() -> dict[str, dict[date, Decimal]]:
    """Download every configured BoJ code and index amounts by series code."""
    series_requests: list[_BojSeriesRequest] = _list_boj_series_requests()
    codes: list[str] = [series_request["code"] for series_request in series_requests]
    amounts_by_code: dict[str, dict[date, Decimal]] = {}
    code_batch: list[str]
    for code_batch in _list_code_batches(codes=codes):
        payload: _BojDataPayload = _download_boj_batch(codes=code_batch)
        series_result: _BojSeriesResult
        for series_result in payload.get("RESULTSET") or []:
            series_code: str | None = series_result.get("SERIES_CODE")
            if series_code is None:
                continue
            amounts_by_code[series_code] = _parse_boj_series_amounts(
                series_result=series_result
            )
    _exclude_social_security_from_general_government(amounts_by_code=amounts_by_code)
    return amounts_by_code


def _append_japan_amount(
    *,
    scraped_bond_holders: list[ScrapedBondHolder],
    holder_type: BondHolderTypeChoices,
    reference_date: date,
    instrument_type: BondHolderInstrumentTypeChoices,
    amount: Decimal,
) -> None:
    """Append one Japanese holder amount."""
    scraped_bond_holders.append(
        ScrapedBondHolder(
            location=LocationChoices.JP,
            reference_date=reference_date,
            holder_type=holder_type,
            instrument_type=instrument_type,
            amount=amount,
        )
    )


def _append_boj_holder_rows(
    *,
    scraped_bond_holders: list[ScrapedBondHolder],
    holder_type: BondHolderTypeChoices,
    holder_codes: BojBondHolderCodes,
    amounts_by_code: dict[str, dict[date, Decimal]],
    start_date: date,
    end_date: date,
) -> None:
    """Append bill, bond, and all-securities rows for one Japanese holder."""
    bond_amounts: dict[date, Decimal] = amounts_by_code.get(holder_codes.bond_code, {})
    bill_amounts: dict[date, Decimal] = {}
    if holder_codes.bill_code is not None:
        bill_amounts = amounts_by_code.get(holder_codes.bill_code, {})
    reference_date: date
    bond_amount: Decimal | None
    bill_amount: Decimal | None
    all_securities_amount: Decimal
    for reference_date in sorted(set(bond_amounts) | set(bill_amounts)):
        if not does_reference_date_fall_in_window(
            reference_date=reference_date,
            start_date=start_date,
            end_date=end_date,
        ):
            continue
        bond_amount = bond_amounts.get(reference_date)
        bill_amount = bill_amounts.get(reference_date)
        if bond_amount is not None:
            _append_japan_amount(
                scraped_bond_holders=scraped_bond_holders,
                holder_type=holder_type,
                reference_date=reference_date,
                instrument_type=BondHolderInstrumentTypeChoices.BOND,
                amount=bond_amount,
            )
        if bill_amount is not None:
            _append_japan_amount(
                scraped_bond_holders=scraped_bond_holders,
                holder_type=holder_type,
                reference_date=reference_date,
                instrument_type=BondHolderInstrumentTypeChoices.BILL,
                amount=bill_amount,
            )
        all_securities_amount = Decimal(value=0)
        if bond_amount is not None:
            all_securities_amount += bond_amount
        if bill_amount is not None:
            all_securities_amount += bill_amount
        _append_japan_amount(
            scraped_bond_holders=scraped_bond_holders,
            holder_type=holder_type,
            reference_date=reference_date,
            instrument_type=BondHolderInstrumentTypeChoices.ALL,
            amount=all_securities_amount,
        )


def list_boj_ff_bond_holders(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondHolder]:
    """Return Japanese holder amounts for mutually exclusive Flow of Funds leaves.

    A311 is central government securities and FILP bonds. A310 is Treasury
    discount bills. All-securities amounts are the sum of those two stocks.
    Holdings published in 100 million yen are stored in yen. General-government
    amounts exclude social-security funds so those two leaves do not overlap.
    """
    amounts_by_code: dict[str, dict[date, Decimal]] = _list_boj_amounts_by_code()
    scraped_bond_holders: list[ScrapedBondHolder] = []
    holder_type: BondHolderTypeChoices
    holder_codes: BojBondHolderCodes
    for holder_type, holder_codes in BOJ_CODES_BY_HOLDER_TYPE.items():
        _append_boj_holder_rows(
            scraped_bond_holders=scraped_bond_holders,
            holder_type=holder_type,
            holder_codes=holder_codes,
            amounts_by_code=amounts_by_code,
            start_date=start_date,
            end_date=end_date,
        )
    scraped_bond_holders.sort(
        key=lambda scraped_bond_holder: (
            scraped_bond_holder["holder_type"].value,
            scraped_bond_holder["instrument_type"].value,
            scraped_bond_holder["reference_date"],
        )
    )
    logger.info("Scraped %s Japanese bond holder amounts.", len(scraped_bond_holders))
    return scraped_bond_holders
