"""Shared TypedDict shapes used across probability-matrix methodologies."""

from datetime import date
from typing import TypedDict

from central_banks_overview.models import CentralBankChoices


class ProbabilitiesByStep(TypedDict):
    """Probabilities for one expected rate step across meetings."""

    expected_rate_step: int
    probabilities: list[float]


class CentralBankProbabilityMatrix(TypedDict):
    """Central bank probability matrix payload."""

    central_bank: CentralBankChoices
    meeting_dates: list[date]
    probability_matrix: list[ProbabilitiesByStep]


class MeetingsByFutures(TypedDict):
    """Meetings information for a futures contract."""

    accrual_start_date: date
    accrual_end_date: date
    accrual_days: int
    futures_price: float
    futures_implied_rate: float
    nb_meetings: int
    meeting_dates: list[date]
