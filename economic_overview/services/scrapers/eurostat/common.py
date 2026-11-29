"""Eurostat JSON-stat payload types and parsing."""

import re
from datetime import date
from typing import TypedDict

from pydantic import TypeAdapter

from economic_overview.services.scrapers.common import ScrapingResult

# __________________________________________________________
# Values (Eurostat series)
# __________________________________________________________


class EurostatJsonStatCategory(TypedDict, total=False):
    """JSON-stat category block (period labels → flat positions)."""

    # Usage of dict: keys are dynamic JSON-stat category labels (e.g. time periods).
    index: dict[str, int]
    # Usage of dict: keys are category codes; values are display labels.
    label: dict[str, str]


class EurostatJsonStatDimension(TypedDict, total=False):
    """JSON-stat dimension block."""

    category: EurostatJsonStatCategory


class EurostatJsonStatPayload(TypedDict):
    """Eurostat Statistics API JSON-stat subset used for scraping."""

    id: list[str]
    size: list[int]
    # Usage of dict: keys are JSON-stat flat indexes; values are numbers.
    value: dict[str, float | int | None]
    # Usage of dict: keys are dynamic dimension ids (freq, unit, time, …).
    dimension: dict[str, EurostatJsonStatDimension]


EUROSTAT_JSONSTAT_ADAPTER: TypeAdapter[EurostatJsonStatPayload] = TypeAdapter[
    EurostatJsonStatPayload
](type=EurostatJsonStatPayload)


def decode_eurostat_flat_index(flat_index: int, sizes: list[int]) -> list[int]:
    """Decode a JSON-stat flat index into per-dimension coordinates."""
    coordinates: list[int] = []
    remaining: int = flat_index
    for size in reversed(sizes):
        coordinates.append(remaining % size)
        remaining //= size
    return list(reversed(coordinates))


def _parse_eurostat_period_label(period_label: str) -> date | None:
    """Parse Eurostat time labels ('YYYY-MM', 'YYYY-Qn', or annual 'YYYY')."""
    monthly_match: re.Match[str] | None = re.fullmatch(
        pattern=r"(\d{4})-(\d{2})", string=period_label
    )
    if monthly_match:
        year: int = int(monthly_match.group(1))
        month: int = int(monthly_match.group(2))
        if 1 <= month <= 12:
            return date(year=year, month=month, day=1)
        return None
    quarterly_match: re.Match[str] | None = re.fullmatch(
        pattern=r"(\d{4})-Q([1-4])",
        string=period_label,
    )
    if quarterly_match:
        year = int(quarterly_match.group(1))
        quarter: int = int(quarterly_match.group(2))
        return date(year=year, month=(quarter - 1) * 3 + 1, day=1)
    annual_match: re.Match[str] | None = re.fullmatch(
        pattern=r"(\d{4})", string=period_label
    )
    if annual_match:
        return date(year=int(annual_match.group(1)), month=1, day=1)
    return None


def _parse_one_eurostat_jsonstat_value(
    *,
    flat_index_str: str,
    raw_value: float | int | None,
    sizes: list[int],
    position_to_period: dict[int, str],
    time_dimension_offset: int,
) -> ScrapingResult | None:
    """Parse one JSON-stat flat index into a scraping result."""
    try:
        flat_index: int = int(flat_index_str)
        coordinates: list[int] = decode_eurostat_flat_index(
            flat_index=flat_index, sizes=sizes
        )
        time_position: int = coordinates[time_dimension_offset]
        period_label: str = position_to_period[time_position]
        period: date | None = _parse_eurostat_period_label(period_label=period_label)
        if period is None:
            return None
        data_value: float | None = float(raw_value) if raw_value is not None else None
        if data_value is None:
            return None
    except (
        KeyError,
        TypeError,
        ValueError,
    ):
        return None
    return ScrapingResult(period=period, data_value=data_value, comment="")


def parse_eurostat_jsonstat_values(
    payload: EurostatJsonStatPayload,
) -> list[ScrapingResult]:
    """Parse Eurostat Statistics API JSON-stat 'value' / 'dimension' payload."""
    dimension_ids: list[str] = payload["id"]
    sizes: list[int] = payload["size"]
    values: dict[str, float | int | None] = payload["value"]
    dimensions: dict[str, EurostatJsonStatDimension] = payload["dimension"]
    if "time" not in dimension_ids:
        return [
            ScrapingResult(
                period=None, data_value=None, comment="Eurostat payload missing time."
            )
        ]

    time_dimension: EurostatJsonStatDimension = dimensions.get(
        "time", EurostatJsonStatDimension()
    )
    time_category: EurostatJsonStatCategory = time_dimension.get(
        "category", EurostatJsonStatCategory()
    )
    time_index: dict[str, int] | None = time_category.get("index")
    if time_index is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="Eurostat time index is not a mapping.",
            )
        ]
    # Usage of dict: keys are JSON-stat time positions; values are period labels.
    position_to_period: dict[int, str] = {
        position: period_label for period_label, position in time_index.items()
    }
    time_dimension_offset: int = dimension_ids.index("time")

    economic_data: list[ScrapingResult] = []
    for flat_index_str, raw_value in values.items():
        scraping_result: ScrapingResult | None = _parse_one_eurostat_jsonstat_value(
            flat_index_str=flat_index_str,
            raw_value=raw_value,
            sizes=sizes,
            position_to_period=position_to_period,
            time_dimension_offset=time_dimension_offset,
        )
        if scraping_result is not None:
            economic_data.append(scraping_result)

    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data
