"""Build Bond Auction page payloads for one region and reference date."""

from datetime import date
from typing import TypedDict

from pydantic import TypeAdapter

from bond_market_overview.models.bond_auctions import BondAuctionTenorBucketChoices
from bond_market_overview.services.bond_auctions import (
    BondAuctionRecord,
    BondAuctionResult,
    BondAuctionResultMetricChoices,
    get_previous_completed_bond_auction_for_tenor,
    list_bond_auction_results,
    list_bond_auctions_on_date,
    list_latest_completed_bond_auctions_by_tenor,
)
from data_visualization.services.cache import (
    BondMarketPageCacheType,
    get_cached_bond_market_page,
    set_cached_bond_market_page,
)
from data_visualization.services.config import (
    BOND_AUCTION_CHART_RESULT_METRICS_BY_LOCATION,
    BOND_AUCTION_PAGE_TENOR_BUCKETS_BY_LOCATION,
    BOND_AUCTION_RESULT_SERIES_HISTORY_START,
)
from market_overview.models.common import LocationChoices


class _BondAuctionResultValues(TypedDict):
    """Auction result fields shared by the daily table and same-tenor prior line."""

    auction_date: str
    security_identifier: str
    announced_tenor_label: str | None
    tenor_bucket: str
    bond_type: str
    status: str
    announced_amount: float | None
    amount_bid: float | None
    amount_allotted: float | None
    bid_to_cover: float | None
    stop_price: float | None
    average_price: float | None
    low_price: float | None
    stop_out_rate_pct: float | None
    realized_rate_pct: float | None
    low_rate_pct: float | None
    yield_tail_bps: float | None
    maturity_date: str


class _BondAuctionDayResult(_BondAuctionResultValues):
    """One auction on the target date, with optional prior for the same tenor."""

    prior: _BondAuctionResultValues | None


class _BondAuctionLatestByTenor(TypedDict):
    """Latest completed auction for one tenor bucket, shown as a summary card."""

    auction_date: str
    security_identifier: str
    announced_tenor_label: str | None
    tenor_bucket: str
    bond_type: str
    announced_amount: float | None
    amount_bid: float | None
    amount_allotted: float | None
    bid_to_cover: float | None
    stop_price: float | None
    average_price: float | None
    stop_out_rate_pct: float | None
    realized_rate_pct: float | None
    low_rate_pct: float | None
    yield_tail_bps: float | None
    maturity_date: str


class _BondAuctionResultSeriesPoint(TypedDict):
    """One point on the bond-auction results metric chart."""

    auction_date: str
    security_identifier: str
    value: float


class _BondAuctionResultSeries(TypedDict):
    """Result-series points for one metric and tenor."""

    metric: str
    tenor_bucket: str
    points: list[_BondAuctionResultSeriesPoint]


class BondAuctionPageData(TypedDict):
    """Front-end payload for the Bond Auction page."""

    location: str
    reference_date: str
    day_results: list[_BondAuctionDayResult]
    latest_by_tenor: list[_BondAuctionLatestByTenor]
    result_series: list[_BondAuctionResultSeries]
    tenor_buckets: list[str]


_AUCTION_PAGE_ADAPTER: TypeAdapter[BondAuctionPageData] = TypeAdapter[
    BondAuctionPageData
](type=BondAuctionPageData)


def _get_result_values(
    auction: BondAuctionRecord,
) -> _BondAuctionResultValues:
    """Map one domain auction into the shared daily / prior result shape."""
    return _BondAuctionResultValues(
        auction_date=auction["auction_date"],
        security_identifier=auction["security_identifier"],
        announced_tenor_label=auction["announced_tenor_label"],
        tenor_bucket=auction["tenor_bucket"],
        bond_type=auction["bond_type"],
        status=auction["status"],
        announced_amount=auction["announced_amount"],
        amount_bid=auction["amount_bid"],
        amount_allotted=auction["amount_allotted"],
        bid_to_cover=auction["bid_to_cover"],
        stop_price=auction["stop_price"],
        average_price=auction["average_price"],
        low_price=auction["low_price"],
        stop_out_rate_pct=auction["stop_out_rate_pct"],
        realized_rate_pct=auction["realized_rate_pct"],
        low_rate_pct=auction["low_rate_pct"],
        yield_tail_bps=auction["yield_tail_bps"],
        maturity_date=auction["maturity_date"],
    )


def _get_day_result(
    auction: BondAuctionRecord,
    *,
    prior: _BondAuctionResultValues | None,
) -> _BondAuctionDayResult:
    """
    Map one domain auction into a daily-results row with optional same-tenor
    prior.
    """
    result_values: _BondAuctionResultValues = _get_result_values(auction=auction)
    return _BondAuctionDayResult(
        auction_date=result_values["auction_date"],
        security_identifier=result_values["security_identifier"],
        announced_tenor_label=result_values["announced_tenor_label"],
        tenor_bucket=result_values["tenor_bucket"],
        bond_type=result_values["bond_type"],
        status=result_values["status"],
        announced_amount=result_values["announced_amount"],
        amount_bid=result_values["amount_bid"],
        amount_allotted=result_values["amount_allotted"],
        bid_to_cover=result_values["bid_to_cover"],
        stop_price=result_values["stop_price"],
        average_price=result_values["average_price"],
        low_price=result_values["low_price"],
        stop_out_rate_pct=result_values["stop_out_rate_pct"],
        realized_rate_pct=result_values["realized_rate_pct"],
        low_rate_pct=result_values["low_rate_pct"],
        yield_tail_bps=result_values["yield_tail_bps"],
        maturity_date=result_values["maturity_date"],
        prior=prior,
    )


def _get_latest_by_tenor_card(
    auction: BondAuctionRecord,
) -> _BondAuctionLatestByTenor:
    """Map one domain auction into a latest-by-tenor summary card."""
    return _BondAuctionLatestByTenor(
        auction_date=auction["auction_date"],
        security_identifier=auction["security_identifier"],
        announced_tenor_label=auction["announced_tenor_label"],
        tenor_bucket=auction["tenor_bucket"],
        bond_type=auction["bond_type"],
        announced_amount=auction["announced_amount"],
        amount_bid=auction["amount_bid"],
        amount_allotted=auction["amount_allotted"],
        bid_to_cover=auction["bid_to_cover"],
        stop_price=auction["stop_price"],
        average_price=auction["average_price"],
        stop_out_rate_pct=auction["stop_out_rate_pct"],
        realized_rate_pct=auction["realized_rate_pct"],
        low_rate_pct=auction["low_rate_pct"],
        yield_tail_bps=auction["yield_tail_bps"],
        maturity_date=auction["maturity_date"],
    )


def _get_day_result_with_prior(
    location: LocationChoices,
    auction: BondAuctionRecord,
) -> _BondAuctionDayResult:
    """Build one daily row and attach the previous completed auction for its tenor."""
    prior_record: BondAuctionRecord | None = (
        get_previous_completed_bond_auction_for_tenor(
            location=location,
            tenor_bucket=auction["tenor_bucket"],
            before=date.fromisoformat(auction["auction_date"]),
        )
    )
    prior: _BondAuctionResultValues | None = (
        None if prior_record is None else _get_result_values(auction=prior_record)
    )
    return _get_day_result(auction=auction, prior=prior)


def _list_bond_auction_result_series_for_page(
    *,
    location: LocationChoices,
    reference_date: date,
    page_tenor_buckets: list[str],
    chart_metrics: list[BondAuctionResultMetricChoices],
) -> list[_BondAuctionResultSeries]:
    """Load history chart series for each page tenor bucket and result metric."""
    result_series: list[_BondAuctionResultSeries] = []
    for bucket_value in page_tenor_buckets:
        tenor_bucket: BondAuctionTenorBucketChoices = BondAuctionTenorBucketChoices(
            value=bucket_value,
        )
        for metric in chart_metrics:
            points: list[BondAuctionResult] = list_bond_auction_results(
                location=location,
                tenor_bucket=tenor_bucket,
                metric=metric.value,
                start_date=BOND_AUCTION_RESULT_SERIES_HISTORY_START,
                end_date=reference_date,
            )
            result_series.append(
                _BondAuctionResultSeries(
                    metric=metric.value,
                    tenor_bucket=tenor_bucket.value,
                    points=[
                        _BondAuctionResultSeriesPoint(
                            auction_date=point["auction_date"],
                            security_identifier=point["security_identifier"],
                            value=point["value"],
                        )
                        for point in points
                    ],
                )
            )
    return result_series


def _format_bond_auction_page_fingerprint(
    *,
    location: LocationChoices,
    reference_date: date,
) -> str:
    """Build the Redis fingerprint for one auction page payload."""
    return f"{location.value}|{reference_date.isoformat()}"


def _build_bond_auction_page_data(
    location: LocationChoices,
    reference_date: date,
) -> BondAuctionPageData:
    """Assemble day results with same-tenor priors, tenor cards, and history series."""
    day_results: list[_BondAuctionDayResult] = [
        _get_day_result_with_prior(location=location, auction=auction)
        for auction in list_bond_auctions_on_date(
            location=location,
            auction_date=reference_date,
        )
    ]
    page_tenor_buckets: list[str] = BOND_AUCTION_PAGE_TENOR_BUCKETS_BY_LOCATION[
        location
    ]
    page_tenor_bucket_set: set[str] = set(page_tenor_buckets)
    latest_by_tenor: list[_BondAuctionLatestByTenor] = [
        _get_latest_by_tenor_card(auction=auction)
        for auction in list_latest_completed_bond_auctions_by_tenor(
            location=location,
            as_of=reference_date,
        )
        if auction["tenor_bucket"] in page_tenor_bucket_set
    ]
    chart_metrics: list[BondAuctionResultMetricChoices] = (
        BOND_AUCTION_CHART_RESULT_METRICS_BY_LOCATION[location]
    )
    result_series: list[_BondAuctionResultSeries] = (
        _list_bond_auction_result_series_for_page(
            location=location,
            reference_date=reference_date,
            page_tenor_buckets=page_tenor_buckets,
            chart_metrics=chart_metrics,
        )
    )
    return BondAuctionPageData(
        location=location.value,
        reference_date=reference_date.isoformat(),
        day_results=day_results,
        latest_by_tenor=latest_by_tenor,
        result_series=result_series,
        tenor_buckets=page_tenor_buckets,
    )


def get_bond_auction_page_data(
    location: LocationChoices,
    reference_date: date,
) -> BondAuctionPageData:
    """Return auction page data for one region and date, Redis-cached when possible."""
    fingerprint: str = _format_bond_auction_page_fingerprint(
        location=location,
        reference_date=reference_date,
    )
    cached_page: BondAuctionPageData | None = get_cached_bond_market_page(
        cache_type=BondMarketPageCacheType.AUCTION,
        fingerprint=fingerprint,
        adapter=_AUCTION_PAGE_ADAPTER,
    )
    if cached_page is not None:
        return cached_page
    page_data: BondAuctionPageData = _build_bond_auction_page_data(
        location=location,
        reference_date=reference_date,
    )
    set_cached_bond_market_page(
        cache_type=BondMarketPageCacheType.AUCTION,
        fingerprint=fingerprint,
        payload=page_data,
    )
    return page_data
