"""Scrape IMF DataMapper fiscal indicators and SDMX international-liquidity series."""

import logging
import re
from datetime import date, datetime
from typing import NamedTuple, TypedDict

import requests
from cachetools.func import ttl_cache
from pydantic import TypeAdapter, ValidationError

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from core.services.calendar import get_local_today
from economic_overview.models.common import EconomicDataLocationChoices
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.international_orgs import (
    IMF_AREA_CODE_BY_LOCATION,
    IMF_DATAMAPPER_INDICATOR_URL_TEMPLATE,
    IMF_FX_RESERVES_TICKER,
    IMF_PRIMARY_BALANCE_TICKER,
    IMF_SDMX_IL_DATA_URL_TEMPLATE,
    IMF_SDMX_IL_START_PERIOD,
)
from economic_overview.services.scrapers.common import (
    ScrapingResult,
    filter_scraping_results_by_target_period,
)
from economic_overview.services.scrapers.fred import get_publication_dates_from_fred

logger: logging.Logger = logging.getLogger(name=__name__)

# __________________________________________________________
# Values (DataMapper and international liquidity)
# __________________________________________________________


class _ImfDatamapperPayload(TypedDict, total=False):
    """IMF DataMapper indicator JSON root (fields we read)."""

    # Usage of dict: outer keys are indicator codes; inner keys are area codes;
    # innermost keys are year strings; values are floats.
    values: dict[str, dict[str, dict[str, float | int]]]


class _ImfSdmxDimensionValue(TypedDict, total=False):
    """One coded or labeled value inside an IMF SDMX dimension."""

    id: str
    value: str
    name: str


class _ImfSdmxDimension(TypedDict, total=False):
    """One IMF SDMX series or observation dimension."""

    id: str
    values: list[_ImfSdmxDimensionValue]


class _ImfSdmxAttribute(TypedDict, total=False):
    """One IMF SDMX series attribute (e.g. SCALE)."""

    id: str
    values: list[_ImfSdmxDimensionValue]


class _ImfSdmxAttributes(TypedDict, total=False):
    """IMF SDMX structure.attributes block."""

    series: list[_ImfSdmxAttribute]


class _ImfSdmxStructureDimensions(TypedDict, total=False):
    """IMF SDMX structure.dimensions block."""

    series: list[_ImfSdmxDimension]
    observation: list[_ImfSdmxDimension]


class _ImfSdmxStructure(TypedDict, total=False):
    """One IMF SDMX-JSON structure entry."""

    dimensions: _ImfSdmxStructureDimensions
    attributes: _ImfSdmxAttributes


class _ImfSdmxSeries(TypedDict, total=False):
    """One IMF SDMX series payload (attributes + time-indexed observations)."""

    attributes: list[int | str | None]
    # Usage of dict: keys are observation indexes into TIME_PERIOD values;
    # values are observation arrays whose first element is the measure.
    observations: dict[str, list[float | int | str | None]]


class _ImfSdmxDataSet(TypedDict, total=False):
    """One IMF SDMX-JSON dataSet entry."""

    # Usage of dict: keys are colon-joined series coordinates; values are series.
    series: dict[str, _ImfSdmxSeries]


class _ImfSdmxDataBlock(TypedDict, total=False):
    """IMF SDMX-JSON data block."""

    dataSets: list[_ImfSdmxDataSet]
    structures: list[_ImfSdmxStructure]


class _ImfSdmxPayload(TypedDict, total=False):
    """IMF SDMX-JSON data message root (fields we read)."""

    data: _ImfSdmxDataBlock


_IMF_DATAMAPPER_ADAPTER: TypeAdapter[_ImfDatamapperPayload] = TypeAdapter[
    _ImfDatamapperPayload
](type=_ImfDatamapperPayload)
_IMF_SDMX_ADAPTER: TypeAdapter[_ImfSdmxPayload] = TypeAdapter[_ImfSdmxPayload](
    type=_ImfSdmxPayload
)

# Usage of dict: IMF DataMapper JSON objects before the strict indicator schema.
type _ImfJsonValue = (
    str | int | float | bool | None | list["_ImfJsonValue"] | dict[str, "_ImfJsonValue"]
)
# Usage of dict: one DataMapper JSON object after TypeAdapter validation.
type _ImfJsonObject = dict[str, _ImfJsonValue]

_IMF_JSON_OBJECT_ADAPTER: TypeAdapter[_ImfJsonObject] = TypeAdapter[_ImfJsonObject](
    type=_ImfJsonObject
)

_IMF_DATAMAPPER_TICKERS: frozenset[str] = frozenset({IMF_PRIMARY_BALANCE_TICKER})
_IMF_SDMX_IL_TICKERS: frozenset[str] = frozenset({IMF_FX_RESERVES_TICKER})


def _parse_imf_area_series(
    # Usage of dict: year labels → IMF DataMapper observation values.
    area_series: dict[str, float | int],
) -> list[ScrapingResult]:
    """Parse one IMF area's year→value map into annual scraping results.

    Drops outer WEO projection years after the current calendar year.
    """
    current_year: int = get_local_today().year
    economic_data: list[ScrapingResult] = []
    for year_label, raw_value in area_series.items():
        try:
            year: int = int(year_label)
            data_value: float = float(raw_value)
        except (
            TypeError,
            ValueError,
        ):
            continue
        if year > current_year:
            continue
        economic_data.append(
            ScrapingResult(
                period=date(year=year, month=1, day=1),
                data_value=data_value,
                comment="",
            )
        )
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


def _parse_imf_sdmx_month_label(period_label: str) -> date | None:
    """Parse IMF SDMX monthly TIME_PERIOD labels ('YYYY-Mmm')."""
    monthly_match: re.Match[str] | None = re.fullmatch(
        pattern=r"(\d{4})-M(\d{2})",
        string=period_label.strip(),
    )
    if monthly_match is None:
        return None
    return date(
        year=int(monthly_match.group(1)), month=int(monthly_match.group(2)), day=1
    )


def _drop_blank_imf_indicator_keys(raw_payload: _ImfJsonObject) -> _ImfJsonObject:
    """Remove blank indicator keys so the strict DataMapper schema can validate."""
    raw_values: _ImfJsonValue | None = raw_payload.get("values")
    if not isinstance(raw_values, dict):
        return raw_payload
    # Usage of dict: indicator code → area map, blank key removed.
    cleaned_values: dict[str, _ImfJsonValue] = {
        indicator_code: area_map
        for indicator_code, area_map in raw_values.items()
        if indicator_code and isinstance(area_map, dict)
    }
    raw_payload["values"] = cleaned_values
    return raw_payload


class _ImfDatamapperFetchResult(NamedTuple):
    """Validated IMF DataMapper payload or an error message when the fetch failed."""

    payload: _ImfDatamapperPayload | None
    error_message: str | None


def _fetch_imf_datamapper_validated_payload(
    ticker: str,
) -> _ImfDatamapperFetchResult:
    """HTTP GET one IMF DataMapper indicator and return a validated payload."""
    response: requests.Response = requests.get(
        url=IMF_DATAMAPPER_INDICATOR_URL_TEMPLATE.format(indicator=ticker),
        timeout=60,
    )
    if response.status_code >= 400:
        logger.warning(msg=f"Error scraping IMF DataMapper: {response.text}")
        return _ImfDatamapperFetchResult(payload=None, error_message=response.text)
    try:
        raw_payload: _ImfJsonObject = _IMF_JSON_OBJECT_ADAPTER.validate_python(
            response.json(),
        )
    except (ValueError, ValidationError) as exc:
        return _ImfDatamapperFetchResult(
            payload=None, error_message=f"Invalid IMF DataMapper JSON: {exc}"
        )
    # Drop junk '' indicator keys before the strict TypeAdapter validation.
    raw_payload = _drop_blank_imf_indicator_keys(raw_payload=raw_payload)
    try:
        return _ImfDatamapperFetchResult(
            payload=_IMF_DATAMAPPER_ADAPTER.validate_python(raw_payload),
            error_message=None,
        )
    except ValidationError as exc:
        return _ImfDatamapperFetchResult(
            payload=None, error_message=f"Invalid IMF DataMapper JSON: {exc}"
        )


def _get_imf_sdmx_scale_divisor(
    structure: _ImfSdmxStructure, series_attributes: list[int | str | None]
) -> float:
    """Return 10^SCALE so observation values convert into millions of USD.

    IMF IL stores reserves in USD with series attribute SCALE='6'; dividing by
    10^6 yields millions of dollars (same Abs unit as the former FRED series).
    """
    series_attribute_defs: list[_ImfSdmxAttribute] = (
        structure.get("attributes") or {}
    ).get("series") or []
    for attribute_index, attribute_def in enumerate(series_attribute_defs):
        if attribute_def.get("id") != "SCALE":
            continue
        if attribute_index >= len(series_attributes):
            break
        scale_value_index: int | str | None = series_attributes[attribute_index]
        if not isinstance(scale_value_index, int):
            break
        scale_values: list[_ImfSdmxDimensionValue] = attribute_def.get("values") or []
        if scale_value_index < 0 or scale_value_index >= len(scale_values):
            break
        scale_code: str = scale_values[scale_value_index].get("id") or ""
        try:
            return 10.0 ** int(scale_code)
        except ValueError:
            break
    return 1_000_000.0


class _ImfSdmxIlSeriesContext(NamedTuple):
    """TIME_PERIOD values plus one IL series observation map and scale."""

    time_values: list[_ImfSdmxDimensionValue]
    # Usage of dict: keys are OECD SDMX observation dimension keys; values are numeric series points.
    observations: dict[str, list[float | int | str | None]]
    scale_divisor: float


def _get_imf_sdmx_il_series_context(
    payload: _ImfSdmxPayload,
) -> _ImfSdmxIlSeriesContext | None:
    """Read the single IL series block and TIME_PERIOD axis from an SDMX payload."""
    data_block: _ImfSdmxDataBlock = payload.get("data") or _ImfSdmxDataBlock()
    data_sets: list[_ImfSdmxDataSet] = data_block.get("dataSets") or []
    structures: list[_ImfSdmxStructure] = data_block.get("structures") or []
    if not data_sets or not structures:
        return None
    # One series key is requested, so structures / dataSets each have one entry.
    structure: _ImfSdmxStructure = structures[0]
    # Usage of dict: keys are IMF dimension codes from SDMX/JSON responses.
    series_map: dict[str, _ImfSdmxSeries] = data_sets[0].get("series") or {}
    if not series_map:
        return None
    # Single COUNTRY.INDICATOR.UNIT.FREQUENCY key → one series payload.
    series_payload: _ImfSdmxSeries = next(iter(series_map.values()))
    # Usage of dict: keys are OECD SDMX observation dimension keys; values are numeric series points.
    observations: dict[str, list[float | int | str | None]] = (
        series_payload.get("observations") or {}
    )
    observation_dimensions: list[_ImfSdmxDimension] = (
        structure.get("dimensions") or {}
    ).get("observation") or []
    time_dimension: _ImfSdmxDimension | None = next(
        (
            dimension
            for dimension in observation_dimensions
            if dimension.get("id") == "TIME_PERIOD"
        ),
        None,
    )
    if time_dimension is None:
        return None
    time_values: list[_ImfSdmxDimensionValue] = time_dimension.get("values") or []
    scale_divisor: float = _get_imf_sdmx_scale_divisor(
        structure=structure, series_attributes=series_payload.get("attributes") or []
    )
    return _ImfSdmxIlSeriesContext(
        time_values=time_values,
        observations=observations,
        scale_divisor=scale_divisor,
    )


def _parse_imf_sdmx_il_observation_entry(
    observation_index_label: str,
    observation_values: list[float | int | str | None],
    *,
    time_values: list[_ImfSdmxDimensionValue],
    scale_divisor: float,
) -> ScrapingResult | None:
    """Parse one IL SDMX observation index into a monthly scraping result."""
    if not observation_values:
        return None
    # SDMX stores one scalar per observation coordinate.
    raw_value: float | int | str | None = observation_values[0]
    if raw_value is None:
        return None
    try:
        time_entry: _ImfSdmxDimensionValue = time_values[int(observation_index_label)]
        period_label: str = (
            time_entry.get("value")
            or time_entry.get("id")
            or time_entry.get("name")
            or ""
        )
        period: date | None = _parse_imf_sdmx_month_label(period_label=period_label)
        if period is None:
            return None
        data_value: float = float(raw_value) / scale_divisor
    except (
        IndexError,
        TypeError,
        ValueError,
    ):
        return None
    return ScrapingResult(period=period, data_value=data_value, comment="")


def _parse_imf_sdmx_il_observations(
    payload: _ImfSdmxPayload,
) -> list[ScrapingResult]:
    """Parse IMF IL SDMX series observations into monthly scraping results."""
    series_context: _ImfSdmxIlSeriesContext | None = _get_imf_sdmx_il_series_context(
        payload=payload
    )
    if series_context is None:
        return []

    economic_data: list[ScrapingResult] = []
    for (
        observation_index_label,
        observation_values,
    ) in series_context.observations.items():
        parsed: ScrapingResult | None = _parse_imf_sdmx_il_observation_entry(
            observation_index_label=observation_index_label,
            observation_values=observation_values,
            time_values=series_context.time_values,
            scale_divisor=series_context.scale_divisor,
        )
        if parsed is not None:
            economic_data.append(parsed)
    economic_data.sort(
        key=lambda scraping_result: scraping_result["period"] or date.min,
        reverse=True,
    )
    return economic_data


class _ImfSdmxFetchResult(NamedTuple):
    """Validated IMF SDMX payload or an error message when the fetch failed."""

    payload: _ImfSdmxPayload | None
    error_message: str | None


def _fetch_imf_sdmx_il_validated_payload(
    ref_area: str,
    ticker: str,
) -> _ImfSdmxFetchResult:
    """HTTP GET one IMF International Liquidity SDMX series and validate JSON."""
    response: requests.Response = requests.get(
        url=IMF_SDMX_IL_DATA_URL_TEMPLATE.format(ref_area=ref_area, indicator=ticker),
        params={"startPeriod": IMF_SDMX_IL_START_PERIOD},
        headers={"Accept": "application/vnd.sdmx.data+json"},
        timeout=60,
    )
    if response.status_code >= 400:
        logger.warning(msg=f"Error scraping IMF IL SDMX: {response.text[:500]}")
        return _ImfSdmxFetchResult(payload=None, error_message=response.text[:500])
    try:
        return _ImfSdmxFetchResult(
            payload=_IMF_SDMX_ADAPTER.validate_python(response.json()),
            error_message=None,
        )
    except (ValueError, ValidationError) as exc:
        return _ImfSdmxFetchResult(
            payload=None, error_message=f"Invalid IMF IL SDMX JSON: {exc}"
        )


def _get_imf_datamapper_data(
    ticker: str,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Fetch one IMF DataMapper annual indicator for a location."""
    if frequency != EconomicPublicationFrequencyChoices.ANNUAL:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Unsupported frequency for IMF DataMapper scrape: {frequency}",
            )
        ]
    area_code: str | None = IMF_AREA_CODE_BY_LOCATION.get(location)
    if area_code is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Unsupported IMF location: {location}",
            )
        ]

    datamapper_fetch: _ImfDatamapperFetchResult = (
        _fetch_imf_datamapper_validated_payload(ticker=ticker)
    )
    if datamapper_fetch.error_message is not None or datamapper_fetch.payload is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=datamapper_fetch.error_message or "",
            )
        ]
    payload: _ImfDatamapperPayload = datamapper_fetch.payload

    # Usage of dict: keys are IMF dimension codes from SDMX/JSON responses.
    indicator_values: dict[str, dict[str, float | int]] = (
        payload.get("values") or {}
    ).get(ticker) or {}
    # Usage of dict: keys are IMF dimension codes from SDMX/JSON responses.
    area_series: dict[str, float | int] | None = indicator_values.get(area_code)
    if area_series is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(f"No IMF values for indicator {ticker} and area {area_code}."),
            )
        ]

    economic_data: list[ScrapingResult] = _parse_imf_area_series(
        area_series=area_series
    )
    if not economic_data:
        return [
            ScrapingResult(
                period=None, data_value=None, comment="No IMF series values found."
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=economic_data, target_period=target_period, frequency=frequency
    )


def _get_imf_sdmx_il_data(
    ticker: str,
    target_period: str | None,
    frequency: EconomicPublicationFrequencyChoices,
    location: str,
) -> list[ScrapingResult]:
    """Fetch one IMF International Liquidity SDMX monthly series for a location."""
    if frequency != EconomicPublicationFrequencyChoices.MONTHLY:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Unsupported frequency for IMF IL scrape: {frequency}",
            )
        ]
    ref_area: str | None = IMF_AREA_CODE_BY_LOCATION.get(location)
    if ref_area is None or location == EconomicDataLocationChoices.EU.value:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=f"Unsupported IMF location: {location}",
            )
        ]

    sdmx_fetch: _ImfSdmxFetchResult = _fetch_imf_sdmx_il_validated_payload(
        ref_area=ref_area, ticker=ticker
    )
    if sdmx_fetch.error_message is not None or sdmx_fetch.payload is None:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=sdmx_fetch.error_message or "",
            )
        ]

    economic_data: list[ScrapingResult] = _parse_imf_sdmx_il_observations(
        payload=sdmx_fetch.payload
    )
    if not economic_data:
        return [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No IMF IL series values found.",
            )
        ]
    return filter_scraping_results_by_target_period(
        economic_data=economic_data, target_period=target_period, frequency=frequency
    )


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_data_from_imf(
    ticker: str,
    target_period: str | None = None,
    frequency: EconomicPublicationFrequencyChoices = (
        EconomicPublicationFrequencyChoices.ANNUAL
    ),
    location: str = EconomicDataLocationChoices.US,
) -> list[ScrapingResult]:
    """Get IMF values for one indicator and location (DataMapper or IL SDMX).

    DataMapper: https://www.imf.org/external/datamapper/api/v1/
    IL SDMX: https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/IL/
    """
    if ticker in _IMF_DATAMAPPER_TICKERS:
        return _get_imf_datamapper_data(
            ticker=ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
    if ticker in _IMF_SDMX_IL_TICKERS:
        return _get_imf_sdmx_il_data(
            ticker=ticker,
            target_period=target_period,
            frequency=frequency,
            location=location,
        )
    return [
        ScrapingResult(
            period=None,
            data_value=None,
            comment=f"Unsupported IMF ticker: {ticker}",
        )
    ]


# __________________________________________________________
# Publication dates (IMF calendars)
# __________________________________________________________


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_publication_dates_from_imf(name: str) -> list[datetime]:
    """Get upcoming IMF dates for wired technical names.

    International Liquidity follows the FRED International Reserves release
    calendar (shared monthly reserves release). Fiscal Monitor has no dated next
    slot after the October 2026 edition (April 2027 day not announced yet).
    """
    if name == "International Liquidity":
        return get_publication_dates_from_fred(name="International Reserves")
    logger.warning(
        msg=f"IMF publication schedule has no dated next slot for technical_name={name}.",
    )
    return []
