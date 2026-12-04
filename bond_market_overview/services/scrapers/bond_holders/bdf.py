"""Scrape French government-debt holder stocks from Banque de France DET2."""

import csv
import logging
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import StringIO

import requests

from bond_market_overview.models.bond_holders import (
    BondHolderInstrumentTypeChoices,
    BondHolderTypeChoices,
)
from bond_market_overview.services.config import (
    BOND_HOLDER_HTTP_TIMEOUT_SECONDS,
    BOND_HOLDER_HTTP_USER_AGENT,
    DET2_CSV_URL_PREFIX,
    DET2_HOLDER_SERIES_BY_HOLDER_TYPE,
    DET2_MATURITY_CODE_BY_INSTRUMENT_TYPE,
    DET2_SERIES_KEY_TEMPLATE,
    Det2HolderSeries,
)
from bond_market_overview.services.scrapers.bond_holders.common import (
    ScrapedBondHolder,
    does_reference_date_fall_in_window,
    get_quarter_end_date,
)
from market_overview.models.common import LocationChoices

logger: logging.Logger = logging.getLogger(name=__name__)

_AMOUNT_QUANTUM: Decimal = Decimal(value="0.01")
_DET2_QUARTER_LABEL: re.Pattern[str] = re.compile(
    pattern=r"(\d{4})-Q([1-4])",
    flags=re.IGNORECASE,
)


def _format_det2_series_key(*, area: str, sector: str, maturity: str) -> str:
    """Build one DET2 outstanding-amount series key."""
    return DET2_SERIES_KEY_TEMPLATE.format(area=area, sector=sector, maturity=maturity)


def _download_det2_csv(*, series_key: str) -> str | None:
    """Download one DET2 CSV, or return None when that series is not published."""
    response: requests.Response = requests.get(
        url=f"{DET2_CSV_URL_PREFIX}{series_key}",
        headers={"User-Agent": BOND_HOLDER_HTTP_USER_AGENT},
        timeout=BOND_HOLDER_HTTP_TIMEOUT_SECONDS,
    )
    if response.status_code == 404:
        logger.info("DET2 series %s was not found.", series_key)
        return None
    if response.status_code >= 400:
        raise ValueError(
            f"DET2 series {series_key} failed with status {response.status_code}."
        )
    csv_text: str = response.text.lstrip("\ufeff")
    if csv_text.lstrip().startswith("No series"):
        logger.info("DET2 series %s is not published.", series_key)
        return None
    return csv_text


def _parse_det2_quarter_end(*, csv_row: dict[str, str]) -> date | None:
    """Read a DET2 quarter-end from time_period_end, or from a YYYY-Qn label."""
    period_end_label: str = (csv_row.get("time_period_end") or "").strip()
    if period_end_label:
        try:
            return datetime.strptime(period_end_label, "%Y-%m-%d").date()
        except ValueError:
            return None
    period_label: str = (csv_row.get("time_period") or "").strip()
    quarterly_match: re.Match[str] | None = _DET2_QUARTER_LABEL.fullmatch(period_label)
    if quarterly_match is None:
        return None
    year: int = int(quarterly_match.group(1))
    quarter: int = int(quarterly_match.group(2))
    quarter_start: date = date(year=year, month=(quarter - 1) * 3 + 1, day=1)
    return get_quarter_end_date(period_date=quarter_start)


def _parse_det2_amount(*, csv_row: dict[str, str]) -> Decimal | None:
    """Scale a DET2 observation by its UNIT_MULT into absolute euros."""
    raw_value: str = (csv_row.get("obs_value") or "").strip()
    unit_mult_label: str = (csv_row.get("UNIT_MULT") or "").strip()
    if not raw_value or not unit_mult_label:
        return None
    try:
        observed_amount: Decimal = Decimal(value=raw_value)
        unit_mult: int = int(unit_mult_label)
    except InvalidOperation, ValueError:
        return None
    scaled_amount: Decimal = observed_amount * (Decimal(value=10) ** unit_mult)
    return scaled_amount.quantize(exp=_AMOUNT_QUANTUM)


def _parse_det2_csv(*, csv_text: str, series_key: str) -> dict[date, Decimal]:
    """Parse a DET2 CSV into quarter-end amounts in absolute euros."""
    csv_reader: csv.DictReader[str] = csv.DictReader(StringIO(csv_text))
    field_names: list[str] = list(csv_reader.fieldnames or [])
    if "obs_value" not in field_names or "time_period" not in field_names:
        raise ValueError(f"DET2 series {series_key} CSV is missing required columns.")
    amounts_by_reference_date: dict[date, Decimal] = {}
    # Usage of dict: csv.DictReader rows; keys are the DET2 export column names.
    csv_row: dict[str, str]
    for csv_row in csv_reader:
        reference_date: date | None = _parse_det2_quarter_end(csv_row=csv_row)
        amount: Decimal | None = _parse_det2_amount(csv_row=csv_row)
        if reference_date is None or amount is None:
            continue
        amounts_by_reference_date[reference_date] = amount
    return amounts_by_reference_date


def _list_bdf_det2_amounts_by_instrument(
    *,
    holder_series: Det2HolderSeries,
) -> dict[BondHolderInstrumentTypeChoices, dict[date, Decimal]]:
    """Download bill, bond, and all-securities series for one French holder."""
    amounts_by_instrument: dict[
        BondHolderInstrumentTypeChoices, dict[date, Decimal]
    ] = {}
    instrument_type: BondHolderInstrumentTypeChoices
    maturity_code: str
    for instrument_type, maturity_code in DET2_MATURITY_CODE_BY_INSTRUMENT_TYPE.items():
        series_key: str = _format_det2_series_key(
            area=holder_series.area,
            sector=holder_series.sector,
            maturity=maturity_code,
        )
        csv_text: str | None = _download_det2_csv(series_key=series_key)
        if csv_text is None:
            amounts_by_instrument[instrument_type] = {}
            continue
        amounts_by_instrument[instrument_type] = _parse_det2_csv(
            csv_text=csv_text,
            series_key=series_key,
        )
    return amounts_by_instrument


def _get_all_securities_amount(
    *,
    amounts_by_instrument: dict[BondHolderInstrumentTypeChoices, dict[date, Decimal]],
    reference_date: date,
) -> Decimal | None:
    """Use the published all-securities amount, or the sum of bills and bonds."""
    published_total: Decimal | None = amounts_by_instrument[
        BondHolderInstrumentTypeChoices.ALL
    ].get(reference_date)
    if published_total is not None:
        return published_total
    bill_amount: Decimal | None = amounts_by_instrument[
        BondHolderInstrumentTypeChoices.BILL
    ].get(reference_date)
    bond_amount: Decimal | None = amounts_by_instrument[
        BondHolderInstrumentTypeChoices.BOND
    ].get(reference_date)
    combined_amount: Decimal = Decimal(value=0)
    found_component: bool = False
    if bill_amount is not None:
        combined_amount += bill_amount
        found_component = True
    if bond_amount is not None:
        combined_amount += bond_amount
        found_component = True
    if not found_component:
        return None
    return combined_amount


def _list_reference_dates_for_holder(
    amounts_by_instrument: dict[BondHolderInstrumentTypeChoices, dict[date, Decimal]],
) -> list[date]:
    """Return every quarter-end published for bills, bonds, or all securities."""
    reference_dates: set[date] = set()
    amounts_by_reference_date: dict[date, Decimal]
    for amounts_by_reference_date in amounts_by_instrument.values():
        reference_dates.update(amounts_by_reference_date)
    return sorted(reference_dates)


def _append_bdf_det2_holder_rows(
    *,
    scraped_bond_holders: list[ScrapedBondHolder],
    holder_type: BondHolderTypeChoices,
    amounts_by_instrument: dict[BondHolderInstrumentTypeChoices, dict[date, Decimal]],
    start_date: date,
    end_date: date,
) -> None:
    """Append bill, bond, and all-securities rows that fall inside the window."""
    reference_date: date
    instrument_type: BondHolderInstrumentTypeChoices
    amount: Decimal | None
    all_securities_amount: Decimal | None
    for reference_date in _list_reference_dates_for_holder(amounts_by_instrument):
        if not does_reference_date_fall_in_window(
            reference_date=reference_date,
            start_date=start_date,
            end_date=end_date,
        ):
            continue
        for instrument_type in (
            BondHolderInstrumentTypeChoices.BILL,
            BondHolderInstrumentTypeChoices.BOND,
        ):
            amount = amounts_by_instrument[instrument_type].get(reference_date)
            if amount is None:
                continue
            scraped_bond_holders.append(
                ScrapedBondHolder(
                    location=LocationChoices.FR,
                    reference_date=reference_date,
                    holder_type=holder_type,
                    instrument_type=instrument_type,
                    amount=amount,
                )
            )
        all_securities_amount = _get_all_securities_amount(
            amounts_by_instrument=amounts_by_instrument,
            reference_date=reference_date,
        )
        if all_securities_amount is None:
            continue
        scraped_bond_holders.append(
            ScrapedBondHolder(
                location=LocationChoices.FR,
                reference_date=reference_date,
                holder_type=holder_type,
                instrument_type=BondHolderInstrumentTypeChoices.ALL,
                amount=all_securities_amount,
            )
        )


def list_bdf_det2_bond_holders(
    *,
    start_date: date,
    end_date: date,
) -> list[ScrapedBondHolder]:
    """Return French holder amounts for mutually exclusive DET2 leaves.

    Bills and bonds come from original-maturity series. All-securities amounts
    use the published total when DET2 has one, otherwise bills plus bonds.
    UNIT_MULT 3 means thousands of euros and is stored as euros.
    """
    scraped_bond_holders: list[ScrapedBondHolder] = []
    holder_type: BondHolderTypeChoices
    holder_series: Det2HolderSeries
    amounts_by_instrument: dict[BondHolderInstrumentTypeChoices, dict[date, Decimal]]
    for holder_type, holder_series in DET2_HOLDER_SERIES_BY_HOLDER_TYPE.items():
        amounts_by_instrument = _list_bdf_det2_amounts_by_instrument(
            holder_series=holder_series
        )
        _append_bdf_det2_holder_rows(
            scraped_bond_holders=scraped_bond_holders,
            holder_type=holder_type,
            amounts_by_instrument=amounts_by_instrument,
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
    logger.info("Scraped %s French bond holder amounts.", len(scraped_bond_holders))
    return scraped_bond_holders
