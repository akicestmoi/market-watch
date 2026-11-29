"""Three-month STIR futures probability-matrix services (ESTR, Mutan, generic)."""

import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import NamedTuple, TypedDict

import numpy as np
import numpy.typing as npt
import pandas as pd

from central_banks_overview.models import StirFuturesModel
from central_banks_overview.services.config import (
    MAX_MEETINGS,
    STANDARD_STEP_SCENARIOS,
    STEP_SIZE,
)
from central_banks_overview.services.probability_inference.base_abstract_matrix import (
    ProbabilityMatrixBaseService,
)
from central_banks_overview.services.probability_inference.common import (
    MeetingsByFutures,
)

logger: logging.Logger = logging.getLogger(name=__name__)
type _ProbabilitiesByRateStep = dict[int, list[float]]
type _ScenarioDataframeColumns = dict[str, list[int]]


@dataclass(frozen=True)
class _FuturesCalculationConfig:
    """Configuration for futures calculation parameters."""

    days_per_year: int
    futures_days_compounding_convention: int | None = None


class _AccrualDaysInformation(TypedDict):
    """Accrual days information for a date range."""

    nb_weekdays: int
    accrual_days_over_weekend: list[int]


class _MeetingTotalProbabilityByStep(TypedDict):
    """Total probabilities for each step for a given meeting."""

    step: int
    meeting_i: int
    probability: float


class _UpdatedRateAfterFuturesPeriod(NamedTuple):
    """Base rate and initial-period flag after one futures accrual period."""

    base_rate: float
    is_initial: bool


class ThreeMonthFuturesProbabilityMatrixService(ProbabilityMatrixBaseService):
    """Service for probability matrix calculation for Three Month Futures."""

    def __init__(
        self,
        initial_base_rate: float,
        future_prices: list[StirFuturesModel],
        meeting_dates: list[datetime],
        config: _FuturesCalculationConfig,
    ) -> None:
        """Initialize the three month futures probability matrix service."""
        super().__init__(
            initial_base_rate=initial_base_rate,
            future_prices=future_prices,
            meeting_dates=meeting_dates,
        )
        self.config: _FuturesCalculationConfig = config

    def _get_accrual_days_information(
        self, start_date: date, end_date: date
    ) -> _AccrualDaysInformation:
        """Get the accrual days information for a date range.

        Counting the number of weekdays that are NOT Friday (Monday-Thursday),
        and the number of weekend sequences (Friday-Sunday) sequences.
        This returns a list instead of an integer, as the first (or the last) day
        of the period may be a day within the weekend sequence, changing the
        accrual days count.
        """
        num_days: int = (end_date - start_date).days + 1
        dates: npt.NDArray[np.datetime64] = np.arange(
            np.datetime64(start_date),
            stop=np.datetime64(end_date) + np.timedelta64(1, "D"),
            dtype="datetime64[D]",
        )
        weekdays_vector: npt.NDArray[np.int_] = (
            dates.astype("datetime64[D]").astype("datetime64[W]")
            - dates.astype("datetime64[D]")
        ).astype(int)
        weekday_mask: npt.NDArray[np.bool_] = weekdays_vector < 4
        nb_weekdays: int = int(np.sum(weekday_mask))
        weekend_mask: npt.NDArray[np.bool_] = np.logical_not(weekday_mask)
        diff_mask: np.ndarray = np.diff(weekend_mask.astype(int))
        weekend_starts: np.ndarray = np.where(diff_mask == 1)[0] + 1
        weekend_ends: np.ndarray = np.where(diff_mask == -1)[0] + 1
        # A weekend that opens on day 0 has no rising edge in the diff, so start at index 0.
        if weekend_mask[0]:
            weekend_starts = np.insert(arr=weekend_starts, obj=0, values=0)
        # A weekend that runs through the last day has no falling edge in the diff, so end at num_days.
        if weekend_mask[-1]:
            weekend_ends = np.append(arr=weekend_ends, values=num_days)
        if len(weekend_starts) == len(weekend_ends):
            accrual_days_over_weekend: list[int] = (
                weekend_ends - weekend_starts
            ).tolist()
        else:
            accrual_days_over_weekend = []
        assert nb_weekdays + sum(accrual_days_over_weekend) == num_days, (
            f"Accrual mismatch for {start_date} to {end_date}: "
            f"weekdays={nb_weekdays}, "
            f"weekend={sum(accrual_days_over_weekend)}, "
            f"total={num_days}"
        )
        return _AccrualDaysInformation(
            nb_weekdays=nb_weekdays, accrual_days_over_weekend=accrual_days_over_weekend
        )

    def _calculate_three_month_futures_average_rate_for_single_meeting(
        self,
        future_settlement_date: date,
        contract_days: int,
        meeting_date: date,
        future_rate: float,
        base_rate: float,
    ) -> float:
        """Calculate the average rate for a given Three Month Futures.

        This calculation assumes that the base rate stays constant until meeting date,
        and the meeting rate stays constant until future end date.
        """
        days_after_meeting: int = (future_settlement_date - meeting_date).days
        days_before_meeting: int = contract_days - days_after_meeting
        if days_after_meeting <= 0:
            raise ValueError("Meeting date must be before settlement date")
        daily_rate_factor: float = 1 + base_rate / 100 / self.config.days_per_year
        discounted_base_rate: float = daily_rate_factor ** (-days_before_meeting)
        future_rate_factor: float = 1 + contract_days / self.config.days_per_year * (
            future_rate / 100
        )
        compound_factor: float = (future_rate_factor * discounted_base_rate) ** (
            1 / days_after_meeting
        )
        return round(
            number=(compound_factor - 1) * self.config.days_per_year * 100, ndigits=8
        )

    def _calculate_three_month_futures_price(
        self,
        base_rate: float,
        rates: list[float],
        meeting_dates: list[date],
        accrual_start_date: date,
        accrual_end_date: date,
        accrual_days: int,
    ) -> float:
        """Calculate the price for a given Three Month Futures."""
        if len(rates) < 1 or len(meeting_dates) < 1:
            raise ValueError(
                "At least one rate is required and one meeting date is required"
            )
        if len(rates) != len(meeting_dates):
            raise ValueError("Rates and meeting dates must have the same length")
        start_periods: list[date] = [accrual_start_date] + meeting_dates
        end_periods: list[date] = meeting_dates + [accrual_end_date]
        period_rates: list[float] = [base_rate] + rates
        daily_rate_factor: float = 1 / (100 * self.config.days_per_year)
        compounded_rate: float = 1.0
        for rate, start_period, end_period in zip(
            period_rates, start_periods, end_periods, strict=True
        ):
            accrual_days_information: _AccrualDaysInformation = (
                self._get_accrual_days_information(
                    start_date=start_period, end_date=end_period
                )
            )
            nb_weekdays: int = accrual_days_information["nb_weekdays"]
            accrual_days_over_weekend: list[int] = accrual_days_information[
                "accrual_days_over_weekend"
            ]
            compounded_rate *= (1 + rate * 1 * daily_rate_factor) ** nb_weekdays
            for accrual_days in accrual_days_over_weekend:
                compounded_rate *= 1 + rate * accrual_days * daily_rate_factor
        par_rate: float = compounded_rate - 1
        average_days: int = (
            self.config.futures_days_compounding_convention
            if self.config.futures_days_compounding_convention is not None
            else accrual_days
        )
        annualized_par_rate: float = (
            par_rate * 100 * self.config.days_per_year / average_days
        )
        return round(number=100 - annualized_par_rate, ndigits=8)

    def _append_unique_rate_step_combination(
        self, rate_step_combinations: list[list[int]], rate_step_combination: list[int]
    ) -> None:
        """Append a rate-step combination when it is not already present."""
        if rate_step_combination not in rate_step_combinations:
            rate_step_combinations.append(rate_step_combination)

    def _append_adjacent_pair_rate_step_combinations(
        self, n_meetings: int, rate_step_combinations: list[list[int]]
    ) -> None:
        """Append adjacent-pair rate-step combinations used when n >= 3."""
        for step in [-STEP_SIZE, STEP_SIZE]:
            self._append_unique_rate_step_combination(
                rate_step_combinations=rate_step_combinations,
                rate_step_combination=[step, step] + [0] * (n_meetings - 2),
            )
            self._append_unique_rate_step_combination(
                rate_step_combinations=rate_step_combinations,
                rate_step_combination=[0] * (n_meetings - 2) + [step, step],
            )
            for meeting_index in range(1, n_meetings - 1):
                self._append_unique_rate_step_combination(
                    rate_step_combinations=rate_step_combinations,
                    rate_step_combination=[0] * meeting_index
                    + [step, step]
                    + [0] * (n_meetings - meeting_index - 2),
                )

    def _generate_rate_combinations(self, n_meetings: int) -> list[list[int]]:
        """Generate rate step combinations for n meetings.

        Covers all-same-direction, single non-zero, all-zero, and (for n >= 3)
        adjacent-pair patterns in a fixed order.
        """
        if n_meetings < 1:
            return []
        rate_step_combinations: list[list[int]] = []
        rate_step_combinations.append([-STEP_SIZE] * n_meetings)
        for meeting_index in range(n_meetings):
            rate_step_combination: list[int] = [0] * n_meetings
            rate_step_combination[meeting_index] = -STEP_SIZE
            rate_step_combinations.append(rate_step_combination)
        rate_step_combinations.append([0] * n_meetings)
        for meeting_index in range(n_meetings):
            rate_step_combination = [0] * n_meetings
            rate_step_combination[meeting_index] = STEP_SIZE
            rate_step_combinations.append(rate_step_combination)
        rate_step_combinations.append([STEP_SIZE] * n_meetings)
        if n_meetings >= 3:
            self._append_adjacent_pair_rate_step_combinations(
                n_meetings=n_meetings, rate_step_combinations=rate_step_combinations
            )
        return rate_step_combinations

    def _build_rate_scenario_dataframe_for_meetings(
        self,
        base_rate: float,
        accrual_start_date: date,
        accrual_end_date: date,
        accrual_days: int,
        meeting_dates: list[date],
    ) -> pd.DataFrame:
        """Build scenario dataframe with rate steps, implied rates, prices."""
        n_meetings: int = len(meeting_dates)
        rate_combinations: list[list[int]] = self._generate_rate_combinations(
            n_meetings=n_meetings
        )
        scenario_dataframe_columns: _ScenarioDataframeColumns = {
            f"{meeting_index + 1}_rate_step": [
                rate_step_combination[meeting_index]
                for rate_step_combination in rate_combinations
            ]
            for meeting_index in range(n_meetings)
        }
        df_prob: pd.DataFrame = pd.DataFrame(data=scenario_dataframe_columns)
        rate_step_columns: list[str] = [f"{i + 1}_rate_step" for i in range(n_meetings)]
        df_prob["total_step"] = df_prob[rate_step_columns].sum(axis=1)
        for i in range(n_meetings):
            df_prob[f"{i + 1}_rate"] = base_rate + df_prob[f"{i + 1}_rate_step"] / 100

        def _calculate_price_for_scenario_row(row: pd.Series) -> float:
            """Compute the three-month futures price for one scenario row."""
            scenario_rates: list[float] = [
                float(row[f"{meeting_index + 1}_rate"])
                for meeting_index in range(n_meetings)
            ]
            return self._calculate_three_month_futures_price(
                base_rate=base_rate,
                rates=scenario_rates,
                meeting_dates=meeting_dates,
                accrual_start_date=accrual_start_date,
                accrual_end_date=accrual_end_date,
                accrual_days=accrual_days,
            )

        df_prob["price"] = df_prob.apply(func=_calculate_price_for_scenario_row, axis=1)
        return df_prob

    def _add_inverse_distance_probabilities_to_dataframe(
        self, df_prob: pd.DataFrame, future_price: float
    ) -> pd.DataFrame:
        """Add distance, inverse-distance weight, and normalized probability columns."""
        df_with_probabilities: pd.DataFrame = df_prob.copy()
        df_with_probabilities["distance"] = abs(
            future_price - df_with_probabilities["price"]
        )
        df_with_probabilities["reverse_distance"] = 1 / (
            df_with_probabilities["distance"] + 1e-10
        )
        df_with_probabilities["probability"] = (
            df_with_probabilities["reverse_distance"]
            / df_with_probabilities["reverse_distance"].sum()
        )
        return df_with_probabilities

    def _calculate_reverse_distance_probabilities(
        self,
        base_rate: float,
        future_price: float,
        accrual_start_date: date,
        accrual_end_date: date,
        accrual_days: int,
        meeting_dates: list[date],
    ) -> pd.DataFrame:
        """Calculate reverse distance probabilities for Futures with n meetings.

        Creates a dataframe with different rate scenarios and their probabilities
        based on inverse distance weighting from the actual future price.

        Final dataframe columns:
        - {i}_rate_step: Rate step change for meeting i (for i=1..n)
        - total_step: Cumulative rate step change (sum of all rate_step columns)
        - {i}_rate: Rate after meeting i (for i=1..n)
        - price: Futures price based on rates of scenario
        - distance: Absolute distance between market future price and price of scenario.
            The closer the distance, the more likely the scenario is reflecting
            the market price.
        - reverse_distance: Reverse distance to allocate heavier weight to scenarios
            closer to the market price
        - probability: Probability for each scenario from inverse distance
          weighting.
        """
        df_prob: pd.DataFrame = self._build_rate_scenario_dataframe_for_meetings(
            base_rate=base_rate,
            accrual_start_date=accrual_start_date,
            accrual_end_date=accrual_end_date,
            accrual_days=accrual_days,
            meeting_dates=meeting_dates,
        )
        return self._add_inverse_distance_probabilities_to_dataframe(
            df_prob=df_prob, future_price=future_price
        )

    def _get_total_probabilities_from_dataframe(
        self, prob_df: pd.DataFrame, step_keys: list[int], n_meetings: int
    ) -> list[_MeetingTotalProbabilityByStep]:
        """Calculate total probabilities for each step from probability dataframe
        for each meeting date.

        For each step value X in step_keys, we calculate:
        - Meeting i probability: Sum of all probabilities where {i}_rate_step == X
          (for individual meeting probabilities)
        """
        total_probabilities: list[_MeetingTotalProbabilityByStep] = []
        for step_key in step_keys:
            for i in range(1, n_meetings + 1):
                rate_step_col: str = f"{i}_rate_step"
                if rate_step_col in prob_df.columns:
                    meeting_mask: pd.Series = prob_df[rate_step_col] == step_key
                    probability: float = (
                        float(prob_df.loc[meeting_mask, "probability"].sum())
                        if bool(meeting_mask.any())
                        else 0.0
                    )
                    total_probabilities.append(
                        _MeetingTotalProbabilityByStep(
                            step=step_key, meeting_i=i, probability=probability
                        )
                    )
        return total_probabilities

    def _build_prob_lookup_from_total_probabilities(
        self,
        total_probabilities_by_step: list[_MeetingTotalProbabilityByStep],
        n_meetings: int,
    ) -> _ProbabilitiesByRateStep:
        """Build step-key lookup of per-meeting probabilities from aggregated totals."""
        prob_lookup: _ProbabilitiesByRateStep = {}
        default_probabilities: list[float] = [0.0] * n_meetings
        for prob_by_step in total_probabilities_by_step:
            step_key: int = prob_by_step["step"]
            if step_key not in prob_lookup:
                prob_lookup[step_key] = default_probabilities.copy()
            prob_lookup[step_key][prob_by_step["meeting_i"] - 1] = prob_by_step[
                "probability"
            ]
        return prob_lookup

    def _compute_convolved_meeting_probability_for_index(
        self,
        step_key: int,
        meeting_index: int,
        last_prob_idx: int,
        max_transition_steps: int,
        new_prob_lookup: _ProbabilitiesByRateStep,
    ) -> float:
        """Return convolved probability for one meeting at an expected rate step."""
        max_steps_for_meeting: int = min(meeting_index + 1, max_transition_steps)
        meeting_transition_steps: list[int] = [
            step * STEP_SIZE
            for step in range(-max_steps_for_meeting, max_steps_for_meeting + 1)
        ]
        p_i: float = 0.0
        for transition_step in meeting_transition_steps:
            prev_step: int = step_key - transition_step
            prev_prob: float = self._get_probability_value(
                step_key=prev_step, prob_idx=last_prob_idx
            )
            if transition_step in new_prob_lookup:
                new_prob_list: list[float] = new_prob_lookup[transition_step]
                new_prob: float = (
                    new_prob_list[meeting_index]
                    if meeting_index < len(new_prob_list)
                    else 0.0
                )
            else:
                new_prob = 0.0
            p_i += prev_prob * new_prob
        return p_i

    def _extend_convolved_n_meeting_probabilities(
        self, meeting_dates: list[date], new_prob_lookup: _ProbabilitiesByRateStep
    ) -> None:
        """Extend the matrix with convolved probabilities for n meetings."""
        self._extend_probability_support()
        last_prob_idx: int = self._get_last_probability_index()
        n_meetings: int = len(meeting_dates)
        max_transition_steps: int = min(n_meetings, MAX_MEETINGS)
        for meeting_probability in self.probability_matrix:
            step_key: int = meeting_probability["expected_rate_step"]
            meeting_probabilities: list[float] = [
                self._compute_convolved_meeting_probability_for_index(
                    step_key=step_key,
                    meeting_index=meeting_index,
                    last_prob_idx=last_prob_idx,
                    max_transition_steps=max_transition_steps,
                    new_prob_lookup=new_prob_lookup,
                )
                for meeting_index in range(n_meetings)
            ]
            meeting_probability["probabilities"].extend(meeting_probabilities)

    def _extend_direct_n_meeting_probabilities(
        self, meeting_dates: list[date], new_prob_lookup: _ProbabilitiesByRateStep
    ) -> None:
        """Extend the matrix with raw n-meeting probs (debug / no convolution)."""
        n_meetings: int = len(meeting_dates)
        for meeting_probability in self.probability_matrix:
            step_key: int = meeting_probability["expected_rate_step"]
            probabilities: list[float] = new_prob_lookup.get(
                step_key, [0.0] * n_meetings
            )
            meeting_probability["probabilities"].extend(probabilities)

    def _calculate_initial_single_meeting_probabilities(
        self,
        base_rate: float,
        accrual_end_date: date,
        accrual_days: int,
        meeting_date: date,
        future_implied_rate: float,
    ) -> None:
        """Calculate initial probabilities for single meeting case."""
        logger.info("Calculating initial probabilities for single meeting case.")
        meeting_implied_rate: float = (
            self._calculate_three_month_futures_average_rate_for_single_meeting(
                future_settlement_date=accrual_end_date,
                contract_days=accrual_days,
                meeting_date=meeting_date,
                future_rate=future_implied_rate,
                base_rate=base_rate,
            )
        )
        rate_change_bps: float = (meeting_implied_rate - base_rate) * 100
        self._apply_linear_interpolation(
            rate_change_bps=rate_change_bps, is_initial=True
        )

    def _calculate_initial_n_meetings_probabilities(
        self,
        base_rate: float,
        future_price: float,
        accrual_start_date: date,
        accrual_end_date: date,
        accrual_days: int,
        meeting_dates: list[date],
    ) -> None:
        """Calculate initial probabilities for n meetings case."""
        logger.info("Calculating initial probabilities for n meetings case.")
        prob_df: pd.DataFrame = self._calculate_reverse_distance_probabilities(
            base_rate=base_rate,
            future_price=future_price,
            accrual_start_date=accrual_start_date,
            accrual_end_date=accrual_end_date,
            accrual_days=accrual_days,
            meeting_dates=meeting_dates,
        )
        step_keys: list[int] = [
            meeting_probability["expected_rate_step"]
            for meeting_probability in self.probability_matrix
        ]
        total_probabilities_by_step: list[_MeetingTotalProbabilityByStep] = (
            self._get_total_probabilities_from_dataframe(
                prob_df=prob_df, step_keys=step_keys, n_meetings=len(meeting_dates)
            )
        )
        prob_lookup: _ProbabilitiesByRateStep = (
            self._build_prob_lookup_from_total_probabilities(
                total_probabilities_by_step=total_probabilities_by_step,
                n_meetings=len(meeting_dates),
            )
        )
        default_probabilities: list[float] = [0.0] * len(meeting_dates)
        for meeting_probability in self.probability_matrix:
            step_key: int = meeting_probability["expected_rate_step"]
            probabilities: list[float] = prob_lookup.get(
                step_key, default_probabilities.copy()
            )
            meeting_probability["probabilities"].extend(probabilities)

    def _calculate_single_meeting_probabilities(
        self,
        base_rate: float,
        accrual_end_date: date,
        accrual_days: int,
        first_meeting_date: date,
        future_implied_rate: float,
        apply_convolution: bool = True,
    ) -> None:
        """Calculate probabilities for subsequent single meeting."""
        logger.info("Calculating probabilities for subsequent single meeting.")
        meeting_implied_rate: float = (
            self._calculate_three_month_futures_average_rate_for_single_meeting(
                future_settlement_date=accrual_end_date,
                contract_days=accrual_days,
                meeting_date=first_meeting_date,
                future_rate=future_implied_rate,
                base_rate=base_rate,
            )
        )
        rate_change_bps: float = (meeting_implied_rate - base_rate) * 100
        self._apply_linear_interpolation(
            rate_change_bps=rate_change_bps,
            is_initial=False,
            apply_convolution=apply_convolution,
        )

    def _calculate_n_meetings_probabilities(
        self,
        base_rate: float,
        future_price: float,
        accrual_start_date: date,
        accrual_end_date: date,
        accrual_days: int,
        meeting_dates: list[date],
        apply_convolution: bool = True,
    ) -> None:
        """Calculate probabilities for subsequent n meetings case."""
        logger.info("Calculating probabilities for subsequent n meetings case.")
        if not self.probability_matrix:
            return
        prob_df: pd.DataFrame = self._calculate_reverse_distance_probabilities(
            base_rate=base_rate,
            future_price=future_price,
            accrual_start_date=accrual_start_date,
            accrual_end_date=accrual_end_date,
            accrual_days=accrual_days,
            meeting_dates=meeting_dates,
        )
        new_total_probabilities: list[_MeetingTotalProbabilityByStep] = (
            self._get_total_probabilities_from_dataframe(
                prob_df=prob_df,
                step_keys=STANDARD_STEP_SCENARIOS,
                n_meetings=len(meeting_dates),
            )
        )
        new_prob_lookup: _ProbabilitiesByRateStep = (
            self._build_prob_lookup_from_total_probabilities(
                total_probabilities_by_step=new_total_probabilities,
                n_meetings=len(meeting_dates),
            )
        )
        if apply_convolution:
            self._extend_convolved_n_meeting_probabilities(
                meeting_dates=meeting_dates, new_prob_lookup=new_prob_lookup
            )
        else:
            self._extend_direct_n_meeting_probabilities(
                meeting_dates=meeting_dates, new_prob_lookup=new_prob_lookup
            )

    def _process_initial_meeting(
        self,
        base_rate: float,
        future_price: float,
        future_implied_rate: float,
        accrual_start_date: date,
        accrual_end_date: date,
        accrual_days: int,
        meeting_dates: list[date],
    ) -> None:
        """Process initial meeting probabilities.

        Convolution does not apply here: there is no prior meeting column yet.
        """
        if len(meeting_dates) == 1:
            # Single-meeting branch: the only date in the list is the meeting to price.
            self._calculate_initial_single_meeting_probabilities(
                base_rate=base_rate,
                accrual_end_date=accrual_end_date,
                accrual_days=accrual_days,
                meeting_date=meeting_dates[0],
                future_implied_rate=future_implied_rate,
            )
        elif len(meeting_dates) >= 2:
            self._calculate_initial_n_meetings_probabilities(
                base_rate=base_rate,
                future_price=future_price,
                accrual_start_date=accrual_start_date,
                accrual_end_date=accrual_end_date,
                accrual_days=accrual_days,
                meeting_dates=meeting_dates,
            )

    def _process_subsequent_meeting(
        self,
        base_rate: float,
        future_price: float,
        future_implied_rate: float,
        accrual_start_date: date,
        accrual_end_date: date,
        accrual_days: int,
        meeting_dates: list[date],
        apply_convolution: bool = True,
    ) -> None:
        """Process subsequent meeting probabilities."""
        if len(meeting_dates) == 1:
            # Single-meeting branch: the only date in the list is the meeting to price.
            self._calculate_single_meeting_probabilities(
                base_rate=base_rate,
                accrual_end_date=accrual_end_date,
                accrual_days=accrual_days,
                first_meeting_date=meeting_dates[0],
                future_implied_rate=future_implied_rate,
                apply_convolution=apply_convolution,
            )
        elif len(meeting_dates) >= 2:
            self._calculate_n_meetings_probabilities(
                base_rate=base_rate,
                future_price=future_price,
                accrual_start_date=accrual_start_date,
                accrual_end_date=accrual_end_date,
                accrual_days=accrual_days,
                meeting_dates=meeting_dates,
                apply_convolution=apply_convolution,
            )

    def _process_meeting_by_future_for_three_month_matrix(
        self,
        meeting_by_future: MeetingsByFutures,
        base_rate: float,
        is_initial: bool,
        apply_convolution: bool,
    ) -> _UpdatedRateAfterFuturesPeriod:
        """Process one futures accrual period; return updated rate and initial flag."""
        meeting_dates: list[date] | None = meeting_by_future.get("meeting_dates")
        nb_meetings: int | None = meeting_by_future.get("nb_meetings")
        future_price: float | None = meeting_by_future.get("futures_price")
        future_implied_rate: float | None = meeting_by_future.get(
            "futures_implied_rate"
        )
        accrual_start_date: date | None = meeting_by_future.get("accrual_start_date")
        accrual_end_date: date | None = meeting_by_future.get("accrual_end_date")
        accrual_days: int | None = meeting_by_future.get("accrual_days")
        logger.info(f"Processing futures contract for meeting dates: {meeting_dates}.")
        if nb_meetings == 0:
            return _UpdatedRateAfterFuturesPeriod(
                base_rate=base_rate, is_initial=is_initial
            )
        if is_initial:
            self._process_initial_meeting(
                base_rate=base_rate,
                future_price=future_price,
                future_implied_rate=future_implied_rate,
                accrual_start_date=accrual_start_date,
                accrual_end_date=accrual_end_date,
                accrual_days=accrual_days,
                meeting_dates=meeting_dates,
            )
            is_initial = False
        else:
            self._process_subsequent_meeting(
                base_rate=base_rate,
                future_price=future_price,
                future_implied_rate=future_implied_rate,
                accrual_start_date=accrual_start_date,
                accrual_end_date=accrual_end_date,
                accrual_days=accrual_days,
                meeting_dates=meeting_dates,
                apply_convolution=apply_convolution,
            )
        return _UpdatedRateAfterFuturesPeriod(
            base_rate=future_implied_rate, is_initial=is_initial
        )

    def generate_probability_matrix(
        self, apply_convolution: bool = True, format_probabilities: bool = True
    ) -> None:
        """Generate probability matrix for Three Month Futures interest rate changes.

        This function processes futures contracts and meeting dates to calculate
        probabilities of interest rate changes at each central bank meeting.

        Args:
            apply_convolution: If True, applies convolution with previous probabilities
                              for subsequent meetings. If False, probabilities are added
                              directly without convolution (useful for debugging).
        """
        if not self._validate_future_prices():
            logger.warning(
                "Invalid future prices. Skipping probability matrix generation."
            )
            return
        logger.info("Generating probability matrix for Three Month Futures.")
        is_initial: bool = True
        base_rate: float = self.initial_base_rate
        for meeting_by_future in self.meetings_by_futures:
            base_rate, is_initial = (
                self._process_meeting_by_future_for_three_month_matrix(
                    meeting_by_future=meeting_by_future,
                    base_rate=base_rate,
                    is_initial=is_initial,
                    apply_convolution=apply_convolution,
                )
            )
        if format_probabilities:
            self._format_probabilities()


class EstrFuturesProbabilityMatrixService(ThreeMonthFuturesProbabilityMatrixService):
    """Service for probability matrix calculation for ESTR Futures.

    Based on Future price calculation on:
    https://www.ice.com/products/82908552/Three-Month-ESTR-Indexed-Future
    """

    def __init__(
        self,
        initial_base_rate: float,
        future_prices: list[StirFuturesModel],
        meeting_dates: list[datetime],
    ) -> None:
        config: _FuturesCalculationConfig = _FuturesCalculationConfig(days_per_year=360)
        super().__init__(
            initial_base_rate=initial_base_rate,
            future_prices=future_prices,
            meeting_dates=meeting_dates,
            config=config,
        )


class MutanFuturesProbabilityMatrixService(ThreeMonthFuturesProbabilityMatrixService):
    """Service for probability matrix calculation for Mutan Futures.

    Based on Future price calculation on:
    https://www.tfx.co.jp/en/wholesale/products/tona.html
    """

    def __init__(
        self,
        initial_base_rate: float,
        future_prices: list[StirFuturesModel],
        meeting_dates: list[datetime],
    ) -> None:
        config: _FuturesCalculationConfig = _FuturesCalculationConfig(
            days_per_year=365, futures_days_compounding_convention=90
        )
        super().__init__(
            initial_base_rate=initial_base_rate,
            future_prices=future_prices,
            meeting_dates=meeting_dates,
            config=config,
        )
