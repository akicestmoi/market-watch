"""Base probability-matrix service shared by STIR futures methodologies."""

import logging
import math
from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import TypedDict

from central_banks_overview.models import StirFuturesModel
from central_banks_overview.services.config import (
    MAX_MEETINGS,
    PROBABILITY_EXTENSION_STEPS,
    PROBABILITY_THRESHOLD,
    STANDARD_STEP_SCENARIOS,
    STEP_SIZE,
)
from central_banks_overview.services.probability_inference.common import (
    MeetingsByFutures,
    ProbabilitiesByStep,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class _RateChangePerStep(TypedDict):
    """Rate change per step."""

    nb_steps: int
    proportion: float
    sign: float


class ProbabilityMatrixBaseService(ABC):
    """Base service for probability matrix calculation."""

    def __init__(
        self,
        initial_base_rate: float,
        future_prices: list[StirFuturesModel],
        meeting_dates: list[datetime],
        remove_na: bool = True,
    ) -> None:
        """Initialize the probability matrix base service."""
        self.initial_base_rate: float = initial_base_rate
        self.future_prices: list[StirFuturesModel] = future_prices
        self.meeting_dates: list[datetime] = meeting_dates
        self.meetings_by_futures: list[MeetingsByFutures] = (
            self._merge_future_prices_information_with_meeting_dates(
                remove_na=remove_na
            )
        )
        self.meetings_in_period: list[date] = self._get_meetings_in_period()
        self.probability_matrix: list[ProbabilitiesByStep] = [
            ProbabilitiesByStep(expected_rate_step=step_key, probabilities=[])
            for step_key in STANDARD_STEP_SCENARIOS
        ]

    def _validate_future_prices(self) -> bool:
        """Validate future prices for probability matrix calculation."""
        if not self.future_prices:
            logger.warning("No future prices provided for validation.")
            return False
        invalid_prices: list[StirFuturesModel] = [
            future_price
            for future_price in self.future_prices
            if future_price.price is None or future_price.price <= 0
        ]
        if invalid_prices:
            invalid_short_names: list[str] = [
                future_price.short_name for future_price in invalid_prices
            ]
            logger.warning(
                f"Found {len(invalid_prices)} invalid future price(s) out of "
                f"{len(self.future_prices)} total. "
                f"Invalid prices: {invalid_short_names}"
            )
            return False
        return True

    def _merge_future_prices_information_with_meeting_dates(
        self, remove_na: bool
    ) -> list[MeetingsByFutures]:
        """Merge future prices dataframe with meeting dates information."""
        meetings_by_futures: list[MeetingsByFutures] = []
        for future_price in self.future_prices:
            period_start: date | None = future_price.first_accrual_date
            period_end: date | None = future_price.last_accrual_date
            if period_start is None or period_end is None:
                continue
            meetings_in_period: list[date] = [
                meeting_date.date()
                for meeting_date in self.meeting_dates
                if period_start <= meeting_date.date() < period_end
            ]
            if len(meetings_in_period) > MAX_MEETINGS:
                logger.error(
                    f"Meetings in period {period_start} to {period_end}: "
                    f"{meetings_in_period}"
                )
                raise ValueError(
                    f"Too many meetings ({len(meetings_in_period)}) within period "
                    f"{period_start} to {period_end}"
                )
            if (remove_na and len(meetings_in_period) != 0) or not remove_na:
                futures_price_value: float | None = future_price.price
                futures_market_price: float = (
                    futures_price_value if futures_price_value is not None else 0.0
                )
                futures_implied_rate: float = (
                    round(number=100 - futures_market_price, ndigits=8)
                    if futures_price_value is not None
                    else 0.0
                )
                meetings_by_futures.append(
                    MeetingsByFutures(
                        accrual_start_date=period_start,
                        accrual_end_date=period_end,
                        accrual_days=(period_end - period_start).days + 1,
                        futures_price=futures_market_price,
                        futures_implied_rate=futures_implied_rate,
                        nb_meetings=len(meetings_in_period),
                        meeting_dates=sorted(meetings_in_period),
                    )
                )
        return meetings_by_futures

    def _get_meetings_in_period(self) -> list[date]:
        """Get meetings in period."""
        all_meeting_dates: set[date] = set()
        for meeting_by_future in self.meetings_by_futures:
            meeting_dates: list[date] = meeting_by_future["meeting_dates"]
            all_meeting_dates.update(meeting_dates)
        return sorted(all_meeting_dates)

    def _extend_probability_support(self) -> None:
        """Extend meeting probabilities with additional steps if needed."""
        if not self.probability_matrix:
            return
        # Every rate-step row shares the same meeting-column length, so index 0 is a representative.
        current_length: int = len(self.probability_matrix[0]["probabilities"])
        existing_steps: set[int] = {
            meeting_probability["expected_rate_step"]
            for meeting_probability in self.probability_matrix
        }
        previous_min: int = min(existing_steps)
        previous_max: int = max(existing_steps)
        extended_keys: list[int] = [
            *[
                previous_min - i * STEP_SIZE
                for i in range(1, PROBABILITY_EXTENSION_STEPS + 1)
            ],
            *[
                previous_max + i * STEP_SIZE
                for i in range(1, PROBABILITY_EXTENSION_STEPS + 1)
            ],
        ]
        for key in extended_keys:
            if key not in existing_steps:
                self.probability_matrix.append(
                    ProbabilitiesByStep(
                        expected_rate_step=key, probabilities=[0.0] * current_length
                    )
                )

    def _format_probabilities(self) -> None:
        """Convert probabilities to percentages, round, and remove low entries."""
        for meeting_probability in self.probability_matrix:
            meeting_probability["probabilities"] = [
                round(number=prob * 100, ndigits=2)
                for prob in meeting_probability["probabilities"]
            ]
        self.probability_matrix = [
            meeting_probability
            for meeting_probability in self.probability_matrix
            if sum(meeting_probability["probabilities"]) >= PROBABILITY_THRESHOLD
        ]

    def _calculate_rate_change_per_step(
        self, rate_change_bps: float
    ) -> _RateChangePerStep:
        """Calculate number of steps and proportion of rate change."""
        meeting_steps: float = rate_change_bps / STEP_SIZE
        fractional: float
        integer: float
        fractional, integer = math.modf(meeting_steps)
        return _RateChangePerStep(
            nb_steps=int(integer),
            proportion=abs(fractional),
            sign=math.copysign(1, meeting_steps),
        )

    def _get_last_probability_index(self) -> int:
        """Get the index of the last probability entry."""
        if not self.probability_matrix:
            return -1
        # Every rate-step row shares the same meeting-column length, so index 0 is a representative.
        return len(self.probability_matrix[0]["probabilities"]) - 1

    def _get_probability_value(
        self, step_key: int, prob_idx: int, default: float = 0.0
    ) -> float:
        """Safely get probability value for a given step key."""
        meeting_probability: ProbabilitiesByStep | None = next(
            (
                probabilities_by_step
                for probabilities_by_step in self.probability_matrix
                if probabilities_by_step["expected_rate_step"] == step_key
            ),
            None,
        )
        if meeting_probability and prob_idx < len(meeting_probability["probabilities"]):
            return meeting_probability["probabilities"][prob_idx]
        return default

    def _append_initial_linear_interpolation_probabilities(
        self, nb_steps: int, proportion: float, sign: float
    ) -> None:
        """Append first-meeting linear interpolation probabilities to each step."""
        step_up: int = int((nb_steps + sign) * STEP_SIZE)
        step_current: int = int(nb_steps * STEP_SIZE)
        for meeting_probability in self.probability_matrix:
            step_key: int = meeting_probability["expected_rate_step"]
            if step_key == step_up:
                meeting_probability["probabilities"].append(proportion)
            elif step_key == step_current:
                meeting_probability["probabilities"].append(1 - proportion)
            else:
                meeting_probability["probabilities"].append(0.0)

    def _append_convolved_linear_interpolation_probabilities(
        self, nb_steps: int, proportion: float, sign: float
    ) -> None:
        """Append convolved linear interpolation probabilities for a later meeting."""
        self._extend_probability_support()
        last_prob_idx: int = self._get_last_probability_index()
        for meeting_probability in self.probability_matrix:
            step_key: int = meeting_probability["expected_rate_step"]
            prev_step_key: int = step_key - nb_steps * STEP_SIZE
            next_step_key: int = step_key - int((nb_steps + sign) * STEP_SIZE)
            prev_prob: float = self._get_probability_value(
                step_key=prev_step_key, prob_idx=last_prob_idx
            )
            next_prob: float = self._get_probability_value(
                step_key=next_step_key, prob_idx=last_prob_idx
            )
            p_x: float = (1 - proportion) * prev_prob + proportion * next_prob
            meeting_probability["probabilities"].append(p_x)

    def _append_direct_subsequent_linear_interpolation_probabilities(
        self, nb_steps: int, proportion: float, sign: float
    ) -> None:
        """Append linear interpolation probs without convolution (debug path)."""
        step_current: int = int(nb_steps * STEP_SIZE)
        step_up: int = int((nb_steps + sign) * STEP_SIZE)
        for meeting_probability in self.probability_matrix:
            step_key: int = meeting_probability["expected_rate_step"]
            if step_key == step_up:
                meeting_probability["probabilities"].append(proportion)
            elif step_key == step_current:
                meeting_probability["probabilities"].append(1 - proportion)
            else:
                meeting_probability["probabilities"].append(0.0)

    def _apply_linear_interpolation(
        self,
        rate_change_bps: float,
        is_initial: bool = False,
        apply_convolution: bool = True,
    ) -> None:
        """Apply linear interpolation for probability calculation.

        Args:
            rate_change_bps: Rate change in basis points
            is_initial: Whether this is the first meeting
            apply_convolution: Whether to apply convolution with previous probabilities.
                If False and is_initial=False, probabilities are added directly
                without convolution (useful for debugging).
        """
        rate_change_per_step: _RateChangePerStep = self._calculate_rate_change_per_step(
            rate_change_bps=rate_change_bps
        )
        nb_steps: int = rate_change_per_step["nb_steps"]
        proportion: float = rate_change_per_step["proportion"]
        sign: float = rate_change_per_step["sign"]
        if is_initial:
            self._append_initial_linear_interpolation_probabilities(
                nb_steps=nb_steps, proportion=proportion, sign=sign
            )
        elif apply_convolution:
            self._append_convolved_linear_interpolation_probabilities(
                nb_steps=nb_steps, proportion=proportion, sign=sign
            )
        else:
            self._append_direct_subsequent_linear_interpolation_probabilities(
                nb_steps=nb_steps, proportion=proportion, sign=sign
            )

    @abstractmethod
    def generate_probability_matrix(self, apply_convolution: bool = True) -> None:
        """Generate probability matrix for the futures contracts.

        Args:
            apply_convolution: If True, applies convolution with previous probabilities
                              for subsequent meetings. If False, probabilities are added
                              directly without convolution (useful for debugging).
        """
        pass
