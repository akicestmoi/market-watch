"""LLM market recap — bond auction result strength context."""

from datetime import date
from enum import StrEnum
from statistics import fmean
from typing import TypedDict

from bond_market_overview.models.bond_auctions import (
    BondAuctionModel,
    BondAuctionStatusChoices,
)
from bond_market_overview.services.bond_auctions import BondAuctionResultMetricChoices
from bond_market_overview.services.config import BOND_AUCTION_LOCATIONS
from market_analysis.services.config import (
    AUCTION_STRENGTH_DEVIATION_RATIO,
    AUCTION_STRENGTH_LOOKBACK_COUNT,
)
from market_overview.models.common import LocationChoices


class AuctionDemandAssessment(StrEnum):
    """Demand reading vs the prior completed auctions for the same tenor."""

    STRONG = "strong"
    WEAK = "weak"
    INLINE = "inline"
    UNKNOWN = "unknown"


class AuctionContextEntry(TypedDict):
    """One completed auction on the reporting date for LLM prompts."""

    location: str
    auction_date: str
    tenor_bucket: str
    announced_tenor_label: str | None
    security_identifier: str
    bid_to_cover: float | None
    bid_to_cover_avg_prior: float | None
    bid_to_cover_vs_avg_pct: float | None
    bid_to_cover_assessment: str
    spread_metric: str
    spread_bps: float | None
    spread_avg_prior_bps: float | None
    spread_vs_avg_pct: float | None
    spread_assessment: str
    demand_assessment: str


def _get_spread_metric_for_location(location: LocationChoices) -> str:
    """Return the auction-spread metric used for demand for one location."""
    if location == LocationChoices.US:
        return BondAuctionResultMetricChoices.BID_WIDTH_BPS.value
    return BondAuctionResultMetricChoices.YIELD_TAIL_BPS.value


def _get_auction_metric_value(auction: BondAuctionModel, metric: str) -> float | None:
    """Return one completed-auction metric, mirroring bond-auction chart helpers."""
    if metric == BondAuctionResultMetricChoices.BID_WIDTH_BPS.value:
        if auction.stop_out_rate_pct is None or auction.low_rate_pct is None:
            return None
        return (auction.stop_out_rate_pct - auction.low_rate_pct) * 100.0
    if metric == BondAuctionResultMetricChoices.BID_TO_COVER.value:
        return auction.bid_to_cover
    if metric == BondAuctionResultMetricChoices.YIELD_TAIL_BPS.value:
        return auction.yield_tail_bps
    raise ValueError(f"Unsupported auction context metric {metric!r}.")


def _assess_higher_is_stronger(
    current: float | None,
    average: float | None,
    *,
    deviation_ratio: float,
) -> AuctionDemandAssessment:
    """Assess demand when a higher reading is stronger (bid-to-cover)."""
    if current is None or average is None or average == 0.0:
        return AuctionDemandAssessment.UNKNOWN
    upper: float = average * (1.0 + deviation_ratio)
    lower: float = average * (1.0 - deviation_ratio)
    if current >= upper:
        return AuctionDemandAssessment.STRONG
    if current <= lower:
        return AuctionDemandAssessment.WEAK
    return AuctionDemandAssessment.INLINE


def _assess_higher_is_weaker(
    current: float | None,
    average: float | None,
    *,
    deviation_ratio: float,
) -> AuctionDemandAssessment:
    """Assess demand when a higher reading is weaker (tail / bid width)."""
    if current is None or average is None or average == 0.0:
        return AuctionDemandAssessment.UNKNOWN
    upper: float = average * (1.0 + deviation_ratio)
    lower: float = average * (1.0 - deviation_ratio)
    if current >= upper:
        return AuctionDemandAssessment.WEAK
    if current <= lower:
        return AuctionDemandAssessment.STRONG
    return AuctionDemandAssessment.INLINE


def _combine_demand_assessments(
    bid_to_cover_assessment: AuctionDemandAssessment,
    spread_assessment: AuctionDemandAssessment,
) -> AuctionDemandAssessment:
    """Combine cover and spread readings into one demand assessment."""
    if (
        bid_to_cover_assessment == AuctionDemandAssessment.WEAK
        or spread_assessment == AuctionDemandAssessment.WEAK
    ):
        return AuctionDemandAssessment.WEAK
    if (
        bid_to_cover_assessment == AuctionDemandAssessment.STRONG
        or spread_assessment == AuctionDemandAssessment.STRONG
    ):
        if bid_to_cover_assessment in {
            AuctionDemandAssessment.STRONG,
            AuctionDemandAssessment.INLINE,
            AuctionDemandAssessment.UNKNOWN,
        } and spread_assessment in {
            AuctionDemandAssessment.STRONG,
            AuctionDemandAssessment.INLINE,
            AuctionDemandAssessment.UNKNOWN,
        }:
            if (
                bid_to_cover_assessment == AuctionDemandAssessment.STRONG
                or spread_assessment == AuctionDemandAssessment.STRONG
            ):
                return AuctionDemandAssessment.STRONG
    if (
        bid_to_cover_assessment == AuctionDemandAssessment.INLINE
        or spread_assessment == AuctionDemandAssessment.INLINE
    ):
        return AuctionDemandAssessment.INLINE
    return AuctionDemandAssessment.UNKNOWN


def _percent_vs_average(current: float | None, average: float | None) -> float | None:
    """Return percent difference of 'current' vs 'average', or None when undefined."""
    if current is None or average is None or average == 0.0:
        return None
    return round(((current - average) / abs(average)) * 100.0, 2)


def _list_prior_metric_averages(
    *,
    location: LocationChoices,
    tenor_bucket: str,
    before: date,
    metric: str,
    lookback_count: int,
) -> float | None:
    """Average of up to 'lookback_count' prior completed values for one metric."""
    prior_values: list[float] = []
    for auction in BondAuctionModel.objects.filter(
        location=location,
        tenor_bucket=tenor_bucket,
        status=BondAuctionStatusChoices.COMPLETED,
        auction_date__lt=before,
    ).order_by("-auction_date", "security_identifier"):
        metric_value: float | None = _get_auction_metric_value(
            auction=auction, metric=metric
        )
        if metric_value is None:
            continue
        prior_values.append(metric_value)
        if len(prior_values) >= lookback_count:
            break
    if not prior_values:
        return None
    return float(fmean(prior_values))


def _build_auction_context_entry(
    auction: BondAuctionModel,
) -> AuctionContextEntry:
    """Build one auction-context entry with prior-average demand assessments."""
    location: LocationChoices = LocationChoices(value=auction.location)
    spread_metric: str = _get_spread_metric_for_location(location=location)
    bid_to_cover: float | None = _get_auction_metric_value(
        auction=auction,
        metric=BondAuctionResultMetricChoices.BID_TO_COVER.value,
    )
    spread_bps: float | None = _get_auction_metric_value(
        auction=auction, metric=spread_metric
    )
    bid_to_cover_avg: float | None = _list_prior_metric_averages(
        location=location,
        tenor_bucket=auction.tenor_bucket,
        before=auction.auction_date,
        metric=BondAuctionResultMetricChoices.BID_TO_COVER.value,
        lookback_count=AUCTION_STRENGTH_LOOKBACK_COUNT,
    )
    spread_avg: float | None = _list_prior_metric_averages(
        location=location,
        tenor_bucket=auction.tenor_bucket,
        before=auction.auction_date,
        metric=spread_metric,
        lookback_count=AUCTION_STRENGTH_LOOKBACK_COUNT,
    )
    bid_to_cover_assessment: AuctionDemandAssessment = _assess_higher_is_stronger(
        current=bid_to_cover,
        average=bid_to_cover_avg,
        deviation_ratio=AUCTION_STRENGTH_DEVIATION_RATIO,
    )
    spread_assessment: AuctionDemandAssessment = _assess_higher_is_weaker(
        current=spread_bps,
        average=spread_avg,
        deviation_ratio=AUCTION_STRENGTH_DEVIATION_RATIO,
    )
    return AuctionContextEntry(
        location=location.value,
        auction_date=auction.auction_date.isoformat(),
        tenor_bucket=auction.tenor_bucket,
        announced_tenor_label=auction.announced_tenor_label,
        security_identifier=auction.security_identifier,
        bid_to_cover=bid_to_cover,
        bid_to_cover_avg_prior=bid_to_cover_avg,
        bid_to_cover_vs_avg_pct=_percent_vs_average(
            current=bid_to_cover, average=bid_to_cover_avg
        ),
        bid_to_cover_assessment=bid_to_cover_assessment.value,
        spread_metric=spread_metric,
        spread_bps=spread_bps,
        spread_avg_prior_bps=spread_avg,
        spread_vs_avg_pct=_percent_vs_average(current=spread_bps, average=spread_avg),
        spread_assessment=spread_assessment.value,
        demand_assessment=_combine_demand_assessments(
            bid_to_cover_assessment=bid_to_cover_assessment,
            spread_assessment=spread_assessment,
        ).value,
    )


def build_auction_context(as_of: date) -> list[AuctionContextEntry]:
    """Completed bond auctions on 'as_of' with demand vs prior-tenor averages."""
    auction_context_entries: list[AuctionContextEntry] = []
    for auction in BondAuctionModel.objects.filter(
        auction_date=as_of,
        status=BondAuctionStatusChoices.COMPLETED,
        location__in=[location.value for location in BOND_AUCTION_LOCATIONS],
    ).order_by("location", "tenor_bucket", "security_identifier"):
        auction_context_entries.append(_build_auction_context_entry(auction=auction))
    return auction_context_entries
