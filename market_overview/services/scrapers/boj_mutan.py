"""Scrape the Mutan rate from the Bank of Japan website."""

import logging
import math
from datetime import date
from io import BytesIO
from typing import cast

import pandas as pd
import requests
from cachetools.func import ttl_cache

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from market_overview.services.config import BOJ_MUTAN_RATE_URL
from market_overview.services.scrapers.common import ScrapingResult

logger: logging.Logger = logging.getLogger(name=__name__)


def _cell_contains_average(cell: object) -> bool:
    """Return True when a workbook cell text contains 'Average'."""
    return "Average" in str(cell)


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_mutan_rate_from_boj(target_date: date) -> ScrapingResult:
    """Scrap BoJ website to get Mutan Rate.

    Source: https://www.boj.or.jp/statistics/market/short/mutan/index.htm
    """
    DATA_TYPE: dict[str, str] = {"prevision": "mp", "certified": "md"}
    file_name: str = (
        f"{DATA_TYPE['certified']}{target_date.strftime(format='%Y%m%d')}.xlsx"
    )
    response: requests.Response = requests.get(
        url=f"{BOJ_MUTAN_RATE_URL}/{DATA_TYPE['certified']}/{target_date.year}/{file_name}"
    )
    if response.status_code != 200:
        file_name = (
            f"{DATA_TYPE['prevision']}{target_date.strftime(format='%Y%m%d')}.xlsx"
        )
        response = requests.get(
            url=f"{BOJ_MUTAN_RATE_URL}/{DATA_TYPE['prevision']}/{file_name}"
        )
        if response.status_code >= 400:
            logger.warning(msg=f"Error scraping BoJ rates: {response.text}")
            return ScrapingResult(price=None, comment=response.text)

    # pandas-stubs: read_excel io overloads leave the member partially unknown.
    df: pd.DataFrame = pd.read_excel(  # pyright: ignore[reportUnknownMemberType]
        BytesIO(initial_bytes=response.content)
    )
    matches: pd.DataFrame = df.map(_cell_contains_average)
    match_locations: list[tuple[int, int]] = [
        (int(row_index), int(column_index))
        for row_index, column_index in zip(
            *cast(typ=tuple[list[int], list[int]], val=matches.to_numpy().nonzero()),
            strict=True,
        )
    ]
    if len(match_locations) > 1:
        return ScrapingResult(
            price=None, comment="BoJ file has likely changed. Review of code is needed."
        )
    if not match_locations:
        return ScrapingResult(price=None, comment="Mutan rate not found.")

    # After the uniqueness check, index 0 is the only Mutan label cell match.
    mutan_location_row: int = match_locations[0][0]
    # Column index is one to the right of the matched label cell (the rate value).
    mutan_location_column: int = match_locations[0][1] + 1
    mutan_rate: object = df.iat[mutan_location_row, mutan_location_column]
    if mutan_rate is None or (isinstance(mutan_rate, float) and math.isnan(mutan_rate)):
        return ScrapingResult(price=None, comment="Mutan rate not found.")
    return ScrapingResult(price=float(str(mutan_rate)), comment="")
