"""Fed Funds futures probability-matrix service."""

import logging
from datetime import date, datetime
from enum import StrEnum
from typing import TypedDict

from central_banks_overview.models import StirFuturesModel
from central_banks_overview.services.config import MAX_MEETINGS_TO_COVER
from central_banks_overview.services.probability_inference.base_abstract_matrix import (
    ProbabilityMatrixBaseService,
)
from central_banks_overview.services.probability_inference.common import (
    MeetingsByFutures,
)

logger: logging.Logger = logging.getLogger(name=__name__)

# Usage of dict: keys are runtime futures-contract indexes with a meeting.
type _MeetingIndexByContractIndex = dict[int, int]
# Usage of dict: keys are runtime meeting dates from meetings_by_futures.
type _MeetingsByFuturesByDate = dict[date, MeetingsByFutures]


class _FedFuturesRateType(StrEnum):
    """Type of rate to calculate for Fed Funds Futures."""

    START = "START"
    END = "END"


class _FedMeetingRateInfo(TypedDict):
    """Meeting rate information for Fed Funds Futures."""

    meeting_date: date
    start_rate: float | None
    end_rate: float | None
    rate_diff: float | None


class FedFundsFuturesProbabilityMatrixService(ProbabilityMatrixBaseService):
    """Service for probability matrix calculation for Fed Funds Futures."""

    def __init__(
        self,
        initial_base_rate: float,
        future_prices: list[StirFuturesModel],
        meeting_dates: list[datetime],
    ) -> None:
        super().__init__(
            initial_base_rate=initial_base_rate,
            future_prices=future_prices,
            meeting_dates=meeting_dates[:MAX_MEETINGS_TO_COVER],
            remove_na=False,
        )
        self.meeting_rate_info: list[_FedMeetingRateInfo] = []
        self._validate_meetings_covered_by_futures()

    def _validate_meetings_covered_by_futures(self) -> None:
        """Validate that the all meeting dates are covered by futures contracts.

        Requirements:
        1. The all meetings date must fall within one future's accrual period
        2. The last meeting must have a future after it (on the next month)
        """
        if not self.meeting_dates:
            logger.warning("No meetings to validate.")
            return
        meeting_dates_as_dates: list[date] = [md.date() for md in self.meeting_dates]
        sorted_meeting_dates: list[date] = sorted(meeting_dates_as_dates)
        for meeting_date in sorted_meeting_dates:
            covered: bool = False
            for future_price in self.future_prices:
                first_accrual_date: date | None = future_price.first_accrual_date
                last_accrual_date: date | None = future_price.last_accrual_date
                if first_accrual_date is None or last_accrual_date is None:
                    continue
                if first_accrual_date <= meeting_date < last_accrual_date:
                    covered = True
                    break
            if not covered:
                raise ValueError(
                    f"Meeting date {meeting_date} is not covered by any "
                    f"future contract."
                )
        # Chronologically last meeting needs a future after it to pin the end rate.
        last_meeting: date = sorted_meeting_dates[-1]
        has_future_after: bool = False
        for future_price in self.future_prices:
            first_accrual_date = future_price.first_accrual_date
            if first_accrual_date is not None and first_accrual_date > last_meeting:
                has_future_after = True
                break
        if not has_future_after:
            raise ValueError(
                f"Last meeting date {last_meeting} requires a future contract "
                f"after it to determine end_rate."
            )

    def _calculate_fedfunds_futures_rate(
        self,
        accrual_end_date: date,
        accrual_days: int,
        meeting_date: date,
        future_average_rate: float,
        period_rate: float,
        rate_type: _FedFuturesRateType,
    ) -> float:
        """Calculate the rate for a given Fed Funds Futures contract.

        Calculates either the start rate (before meeting) or end rate (after meeting)
        given the future average rate and the period rate.
        Note: FF implied rates are average of daily FF rates during the period.
        """
        days_after_meeting: int = (accrual_end_date - meeting_date).days
        days_before_meeting: int = accrual_days - days_after_meeting
        if days_after_meeting <= 0 or days_before_meeting <= 0:
            raise ValueError(
                "Meeting date must be within contract period. "
                f"Accrual days: {accrual_days}, "
                f"Days after meeting: {days_after_meeting}"
            )
        prior_ratio: float = days_before_meeting / accrual_days
        after_ratio: float = days_after_meeting / accrual_days
        if rate_type == _FedFuturesRateType.START:
            return (future_average_rate - period_rate * after_ratio) / prior_ratio
        elif rate_type == _FedFuturesRateType.END:
            return (future_average_rate - period_rate * prior_ratio) / after_ratio
        raise ValueError(f"Unknown Fed futures rate type: {rate_type!r}")

    def _infer_period_rates_from_period_without_meetings(self) -> None:
        """Infer period rates from period without meetings."""
        logger.info("Inferring period rates from period without meetings.")
        previous_rate: float | None = None
        for idx, meeting_by_future in enumerate(self.meetings_by_futures):
            implied_rate: float = meeting_by_future["futures_implied_rate"]
            meeting_dates: list[date] = meeting_by_future["meeting_dates"]
            assert len(meeting_dates) <= 1, "Only one meeting date is supported"
            # Fed Funds Futures allows at most one meeting per contract, so index 0 is that meeting.
            meeting_date: date | None = meeting_dates[0] if meeting_dates else None
            has_meeting: bool = meeting_date is not None
            if not has_meeting:
                previous_rate = implied_rate
                # A no-meeting contract pins the end_rate of the preceding meeting entry.
                if (
                    self.meeting_rate_info
                    and self.meeting_rate_info[-1]["end_rate"] is None
                ):
                    # The latest appended meeting row is still open, so -1 is that row.
                    self.meeting_rate_info[-1]["end_rate"] = implied_rate
            else:
                start_rate: float | None = (
                    previous_rate
                    if previous_rate is not None
                    else self.initial_base_rate
                    if idx == 0
                    else None
                )
                self.meeting_rate_info.append(
                    _FedMeetingRateInfo(
                        meeting_date=meeting_date,
                        start_rate=start_rate,
                        end_rate=None,
                        rate_diff=None,
                    )
                )
                previous_rate = None

    def _calculate_missing_rate(
        self, rate_info: _FedMeetingRateInfo, meeting_by_future: MeetingsByFutures
    ) -> None:
        """Calculate missing start_rate or end_rate using formulas."""
        accrual_end_date: date = meeting_by_future["accrual_end_date"]
        accrual_days: int = meeting_by_future["accrual_days"]
        future_implied_rate: float = meeting_by_future["futures_implied_rate"]
        meeting_date: date = rate_info["meeting_date"]
        if rate_info["start_rate"] is None and rate_info["end_rate"] is not None:
            rate_info["start_rate"] = self._calculate_fedfunds_futures_rate(
                accrual_end_date=accrual_end_date,
                accrual_days=accrual_days,
                meeting_date=meeting_date,
                future_average_rate=future_implied_rate,
                period_rate=rate_info["end_rate"],
                rate_type=_FedFuturesRateType.START,
            )
        elif rate_info["end_rate"] is None and rate_info["start_rate"] is not None:
            rate_info["end_rate"] = self._calculate_fedfunds_futures_rate(
                accrual_end_date=accrual_end_date,
                accrual_days=accrual_days,
                meeting_date=meeting_date,
                future_average_rate=future_implied_rate,
                period_rate=rate_info["start_rate"],
                rate_type=_FedFuturesRateType.END,
            )
        elif rate_info["end_rate"] and rate_info["start_rate"]:
            rate_info["start_rate"] = self._calculate_fedfunds_futures_rate(
                accrual_end_date=accrual_end_date,
                accrual_days=accrual_days,
                meeting_date=meeting_date,
                future_average_rate=future_implied_rate,
                period_rate=rate_info["end_rate"],
                rate_type=_FedFuturesRateType.START,
            )

    def _build_contract_to_meeting_mapping(self) -> _MeetingIndexByContractIndex:
        """Build mapping from contract index to meeting index."""
        contract_to_meeting_idx: _MeetingIndexByContractIndex = {}
        meeting_idx: int = 0
        for idx, meeting_by_future in enumerate(self.meetings_by_futures):
            meeting_dates: list[date] = meeting_by_future["meeting_dates"]
            # Fed Funds Futures allows at most one meeting per contract, so index 0 is that meeting.
            meeting_date: date | None = meeting_dates[0] if meeting_dates else None
            if meeting_date is not None:
                contract_to_meeting_idx[idx] = meeting_idx
                meeting_idx += 1
        return contract_to_meeting_idx

    def _has_non_fomc_anchor_between(
        self,
        contract_idx1: int,
        contract_idx2: int,
        contract_to_meeting_idx: _MeetingIndexByContractIndex,
    ) -> bool:
        """Check if there's a non-FOMC anchor month between two contract indices."""
        for check_idx in range(contract_idx1 + 1, contract_idx2):
            if check_idx not in contract_to_meeting_idx:
                return True
        return False

    def _propagate_rate_backward(
        self,
        contract_to_meeting_idx: _MeetingIndexByContractIndex,
        meeting_lookup: _MeetingsByFuturesByDate,
    ) -> None:
        """Propagate start_rate backward as end_rate until a non-FOMC anchor."""
        for meeting_idx in range(len(self.meeting_rate_info) - 1, 0, -1):
            current_start_rate: float | None = self.meeting_rate_info[meeting_idx][
                "start_rate"
            ]
            if current_start_rate is None:
                continue
            current_contract_idx: int | None = None
            for contract_idx, mapped_meeting_idx in contract_to_meeting_idx.items():
                if mapped_meeting_idx == meeting_idx:
                    current_contract_idx = contract_idx
                    break
            if current_contract_idx is None:
                continue
            for prev_contract_idx in range(current_contract_idx - 1, -1, -1):
                if prev_contract_idx not in contract_to_meeting_idx:
                    break
                prev_meeting_idx: int = contract_to_meeting_idx[prev_contract_idx]
                if self._has_non_fomc_anchor_between(
                    contract_idx1=prev_contract_idx,
                    contract_idx2=current_contract_idx,
                    contract_to_meeting_idx=contract_to_meeting_idx,
                ):
                    break
                if self.meeting_rate_info[prev_meeting_idx]["end_rate"] is None:
                    self.meeting_rate_info[prev_meeting_idx]["end_rate"] = (
                        current_start_rate
                    )
                    prev_meeting_date: date = self.meeting_rate_info[prev_meeting_idx][
                        "meeting_date"
                    ]
                    prev_meeting_by_future: MeetingsByFutures | None = (
                        meeting_lookup.get(prev_meeting_date)
                    )
                    if prev_meeting_by_future:
                        self._calculate_missing_rate(
                            rate_info=self.meeting_rate_info[prev_meeting_idx],
                            meeting_by_future=prev_meeting_by_future,
                        )
                current_contract_idx = prev_contract_idx

    def _calculate_meeting_rate_changes(self) -> None:
        """Calculate rate changes for each meeting from futures data."""
        logger.info("Calculating rate changes for each meeting from futures data.")
        self._infer_period_rates_from_period_without_meetings()
        meeting_lookup: _MeetingsByFuturesByDate = {}
        for mbf in self.meetings_by_futures:
            for meeting_date in mbf.get("meeting_dates", []):
                meeting_lookup[meeting_date] = mbf
        for rate_info in self.meeting_rate_info:
            meeting_by_future: MeetingsByFutures | None = meeting_lookup.get(
                rate_info["meeting_date"]
            )
            if meeting_by_future:
                logger.info(
                    f"Calculating missing rates for: {rate_info['meeting_date']}."
                )
                self._calculate_missing_rate(
                    rate_info=rate_info, meeting_by_future=meeting_by_future
                )
        contract_to_meeting_idx: _MeetingIndexByContractIndex = (
            self._build_contract_to_meeting_mapping()
        )
        self._propagate_rate_backward(
            contract_to_meeting_idx=contract_to_meeting_idx,
            meeting_lookup=meeting_lookup,
        )
        for rate_info in self.meeting_rate_info:
            if rate_info["start_rate"] is None or rate_info["end_rate"] is None:
                raise ValueError(
                    f"Start rate or end rate is missing for {rate_info['meeting_date']}"
                )
            rate_info["rate_diff"] = rate_info["end_rate"] - rate_info["start_rate"]

    def generate_probability_matrix(
        self, apply_convolution: bool = True, format_probabilities: bool = True
    ) -> None:
        """Generate Fed rate-change probability matrix from futures prices.

        This function processes futures contracts with rate changes to calculate
        probabilities of interest rate changes at each central bank meeting.

        Args:
            apply_convolution: If True, applies convolution with previous probabilities
                              for subsequent meetings. If False, probabilities are added
                              directly without convolution (useful for debugging).
            format_probabilities: If True, formats probabilities to 2 decimal places and
                              filters out entries below PROBABILITY_THRESHOLD.
                              This is useful for debugging.
        """
        if not self._validate_future_prices():
            logger.warning(
                "Invalid future prices. Skipping probability matrix generation."
            )
            return
        logger.info(
            "Generating probability matrix for Fed interest rate changes "
            "from futures prices."
        )
        self._calculate_meeting_rate_changes()
        is_initial: bool = True
        logger.info("Applying linear interpolation for probability calculation.")
        for rate_info in self.meeting_rate_info:
            if rate_info["rate_diff"] is None:
                raise ValueError(
                    f"Rate difference is missing for {rate_info['meeting_date']}"
                )
            rate_diff_bps: float = rate_info["rate_diff"] * 100
            self._apply_linear_interpolation(
                rate_change_bps=rate_diff_bps,
                is_initial=is_initial,
                apply_convolution=apply_convolution,
            )
            is_initial = False
        if format_probabilities:
            self._format_probabilities()
