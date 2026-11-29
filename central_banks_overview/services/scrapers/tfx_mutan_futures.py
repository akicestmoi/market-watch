"""Scrape Mutan (TONA 3M) STIR futures prices and accrual dates from TFX."""

import re
from datetime import date, datetime, timedelta
from io import StringIO
from typing import NamedTuple, TypedDict

import pandas as pd
import requests
from bs4 import BeautifulSoup, NavigableString, Tag
from cachetools.func import ttl_cache

from central_banks_overview.models import (
    CentralBankChoices,
    StirFuturesNameChoices,
    StirFuturesSourceChoices,
)
from central_banks_overview.services.config import (
    TFX_HISTORICAL_FUTURES_DATA_URL,
    TFX_HISTORICAL_FUTURES_TRADING_CALENDAR_URL,
    TFX_HISTORICAL_LOOKBACK_DAYS,
)
from central_banks_overview.services.scrapers.common import StirFutures
from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS


# Usage of dict: built for requests.get(params=...); keys are TFX historical query parameter names.
def _get_tfx_historical_prices_params(target_date: date) -> dict[str, str]:
    """Build the TFX historical CSV query params for Mutan futures on 'target_date'."""
    period_start: date = target_date - timedelta(days=TFX_HISTORICAL_LOOKBACK_DAYS)
    # Usage of dict: built for requests.get(params=...); keys are API query names.
    return {
        "HistoricalFuturesData[submit_type]": "csv",
        "HistoricalFuturesData[period_start_type]": "date",
        "HistoricalFuturesData[period_end_type]": "date",
        "HistoricalFuturesData[product_type1]": "",
        "HistoricalFuturesData[product_type1][]": (
            "無担保コールオーバーナイト３ヵ月金利先物"
        ),
        "HistoricalFuturesData[product_type3]": "",
        "HistoricalFuturesData[product_type2]": "1",
        "HistoricalFuturesData[get_preference_all]": "",
        "HistoricalFuturesData[get_preference]": "",
        "HistoricalFuturesData[get_preference][]": "official_closing_price",
        "HistoricalFuturesData[period_start][year]": str(period_start.year),
        "HistoricalFuturesData[period_start][month]": str(period_start.month),
        "HistoricalFuturesData[period_start][day]": str(period_start.day),
        "HistoricalFuturesData[period_end][year]": str(target_date.year),
        "HistoricalFuturesData[period_end][month]": str(target_date.month),
        "HistoricalFuturesData[period_end][day]": str(target_date.day),
    }


def _get_empty_mutan_prices_dataframe() -> pd.DataFrame:
    """Return an empty Mutan prices frame with the stable TFX column schema."""
    # Keep a stable empty schema (pandas string dtype varies by version).
    return pd.DataFrame(
        data={
            "商品名": pd.Series(dtype=object),
            "Product": pd.Series(dtype=object),
            "限月": pd.Series(dtype=object),
            "取引日": pd.Series(dtype=object),
            "公式終値": pd.Series(dtype="float64"),
        }
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _get_mutan_futures_prices_from_tfx(target_date: date) -> pd.DataFrame:
    """Get prices of Mutan STIR Futures from TFX.

    Source: https://www.tfx.co.jp/
    """
    # Usage of dict: built for requests.get(params=...); keys are API query parameter names.
    params: dict[str, str] = _get_tfx_historical_prices_params(target_date=target_date)

    try:
        response: requests.Response = requests.get(
            url=TFX_HISTORICAL_FUTURES_DATA_URL, params=params, timeout=30
        )
        response.raise_for_status()
    except Exception as fetch_error:
        raise ValueError(
            f"Failed to fetch data from TFX: {fetch_error}"
        ) from fetch_error

    lines: list[str] = response.text.splitlines()
    start_index: int | None = next(
        (i for i, line in enumerate(lines) if line.startswith("商品名")),
        None,
    )
    if start_index is None:
        raise ValueError("Could not find data header in TFX response")

    # Header row '商品名' starts the CSV body; discard the Japanese preamble above it.
    csv_data: str = "\n".join(lines[start_index:])
    future_prices: pd.DataFrame = pd.read_csv(
        filepath_or_buffer=StringIO(initial_value=csv_data)
    )
    future_prices["限月"] = future_prices["限月"].astype(dtype=str)
    filtered_future_prices: pd.DataFrame = future_prices[
        future_prices["取引日"] == target_date.strftime(format="%Y-%m-%d")
    ]
    future_prices = filtered_future_prices.reset_index(drop=True)
    if future_prices.empty:
        return _get_empty_mutan_prices_dataframe()
    return future_prices


def _parse_jp_date(date_str: str) -> date | None:
    """Convert a Japanese date string like '2025年3月21日（木）' to datetime.date.

    Returns None if the date is missing or invalid ('-').
    """
    if not date_str or date_str.strip() in ("-", ""):
        return None
    match: re.Match[str] | None = re.search(
        pattern=r"(\d{4})年(\d{1,2})月(\d{1,2})日", string=date_str
    )
    if match:
        year: int
        month: int
        day: int
        year, month, day = map(int, match.groups())
        return datetime(year=year, month=month, day=day).date()
    return None


class _MutanAccrualDateRow(TypedDict):
    """One TFX trading-calendar accrual window keyed by contract maturity."""

    限月: str
    first_accrual_date: date | None
    last_accrual_date: date | None


class _MutanAccrualTableRowParse(NamedTuple):
    """Updated calendar year and optional accrual row from one HTML table row."""

    current_year: str | None
    accrual_row: _MutanAccrualDateRow | None


def _get_mutan_accrual_row_from_table_row(
    tr: Tag, current_year: str | None
) -> _MutanAccrualTableRowParse:
    """Parse one trading-calendar row into an updated year and optional accrual row."""
    tds: list[Tag] = [td for td in tr.find_all(name="td") if isinstance(td, Tag)]
    ths: list[Tag] = [th for th in tr.find_all(name="th") if isinstance(th, Tag)]

    if not tds:
        return _MutanAccrualTableRowParse(current_year=current_year, accrual_row=None)

    # Year header cells use rowspan and sit in the first 'th' of the year block.
    if ths and "rowspan" in ths[0].attrs:
        current_year = ths[0].get_text(strip=True).replace("年", "")

    if len(tds) < 5:
        return _MutanAccrualTableRowParse(current_year=current_year, accrual_row=None)

    if current_year is None:
        raise ValueError(
            "TFX trading calendar row is missing its year before a contract month."
        )

    # Contract month label is the first data cell (e.g. '3月限').
    month_text: str = tds[0].get_text(strip=True)
    # Accrual window text is the fourth data cell (e.g. '…～…').
    ref_period: str = tds[3].get_text(strip=True)

    ref_period_split: list[str] = ref_period.split(sep="～")
    if len(ref_period_split) < 2:
        return _MutanAccrualTableRowParse(current_year=current_year, accrual_row=None)

    # Left of '～' is first accrual; right is last accrual.
    first_accrual_date: date | None = _parse_jp_date(date_str=ref_period_split[0])
    last_accrual_date: date | None = _parse_jp_date(date_str=ref_period_split[1])

    # Combine year + month into YY.MM; month_text like "3月限" -> "03".
    month_number: str = month_text.replace("月限", "").zfill(2)
    # Calendar year is four digits; maturity codes keep only the last two.
    contract_yy_mm: str = f"{current_year[-2:]}.{month_number}"

    return _MutanAccrualTableRowParse(
        current_year=current_year,
        accrual_row=_MutanAccrualDateRow(
            限月=str(contract_yy_mm),
            first_accrual_date=first_accrual_date,
            last_accrual_date=last_accrual_date,
        ),
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def _get_mutan_futures_accrual_dates() -> pd.DataFrame:
    """Get accrual dates of Mutan STIR Futures from TFX.

    Source: https://www.tfx.co.jp/
    """
    try:
        response: requests.Response = requests.get(
            url=TFX_HISTORICAL_FUTURES_TRADING_CALENDAR_URL, timeout=30
        )
        response.raise_for_status()
    except Exception as fetch_error:
        raise ValueError(
            f"Failed to fetch trading calendar from TFX: {fetch_error}"
        ) from fetch_error

    html: str = response.content.decode(encoding="utf-8")
    soup: BeautifulSoup = BeautifulSoup(markup=html, features="html.parser")
    table_element: Tag | NavigableString | None = soup.find(
        name="table", class_="snd_table01b"
    )

    if not isinstance(table_element, Tag):
        raise ValueError("Could not find trading calendar table in TFX response")
    table: Tag = table_element

    rows: list[_MutanAccrualDateRow] = []
    current_year: str | None = None

    for tr in table.find_all(name="tr"):
        if not isinstance(tr, Tag):
            continue
        row_parse: _MutanAccrualTableRowParse = _get_mutan_accrual_row_from_table_row(
            tr=tr, current_year=current_year
        )
        current_year = row_parse.current_year
        if row_parse.accrual_row is not None:
            rows.append(row_parse.accrual_row)

    return pd.DataFrame(data=rows)


def get_mutan_futures_prices(target_date: date) -> list[StirFutures]:
    """Get the prices of Mutan Futures contracts for a given date.

    Note: Price extraction from the TFX dataframe may need to be implemented
    based on the actual column names in the CSV response.
    """
    future_prices: pd.DataFrame = _get_mutan_futures_prices_from_tfx(
        target_date=target_date
    )
    accrual_dates: pd.DataFrame = _get_mutan_futures_accrual_dates()

    combined_prices: pd.DataFrame = pd.merge(
        left=future_prices, right=accrual_dates, on="限月", how="left"
    ).replace(to_replace={float("nan"): None})

    stir_futures_prices: list[StirFutures] = []
    for _, price_series in combined_prices.iterrows():
        maturity: str | None = price_series.get("限月")
        if maturity is None:
            raise ValueError(
                f"TFX Mutan futures price is missing maturity on {target_date}."
            )
        stir_futures_prices.append(
            StirFutures(
                central_bank=CentralBankChoices.BOJ,
                short_name=StirFuturesNameChoices.MUTAN3M,
                full_name=str(StirFuturesNameChoices.MUTAN3M.label),
                maturity=str(maturity),
                first_accrual_date=price_series.get("first_accrual_date"),
                last_accrual_date=price_series.get("last_accrual_date"),
                date=target_date,
                price=price_series.get("公式終値"),
                source=StirFuturesSourceChoices.TFX,
                comment="",
            )
        )
    return stir_futures_prices
