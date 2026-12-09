"""LLM market recap — central bank context (key rates and probability paths)."""

import logging
from datetime import date, datetime
from typing import TypedDict

from central_banks_overview.models import CentralBankChoices
from central_banks_overview.services.central_banks_data import (
    get_decision_day_key_rates,
    list_central_banks_with_meetings_at_date,
)
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
)
from core.services.calendar import get_previous_business_day
from data_visualization.services.central_banks_recap.page import (
    get_formatted_probability_matrix_changes,
    get_formatted_probability_matrix_for_central_bank,
    list_central_bank_recap_figures,
)
from data_visualization.services.economic_recap.table_content.display_values import (
    format_indicator_value,
)
from economic_overview.models.common import IndicatorBaseUnitChoices
from llm_analysis.services.config import CENTRAL_BANKS_FOR_CONTEXT

logger: logging.Logger = logging.getLogger(name=__name__)


class _CentralBankFigure(TypedDict):
    """One central-bank key figure as shown on the Central Banks page."""

    label: str  # Display label from the Central Banks UI
    value: str  # Display value from the Central Banks UI


class _CentralBankDecisionRate(TypedDict):
    """Key policy rate on a monetary-policy decision day."""

    name: str
    current_value: float | None
    previous_value: float | None
    change_value: float | None
    display_current_value: str
    display_previous_value: str
    display_change_value: str


class CentralBankContextEntry(TypedDict):
    """Central-bank key figures block for LLM prompts (one bank)."""

    central_bank: CentralBankChoices
    reference_date: str  # ISO date string for the LLM/JSON boundary
    is_decision_day: bool
    decision_rates: list[_CentralBankDecisionRate]
    figures: list[_CentralBankFigure]


def _format_decision_rate_change(change_value: float | None) -> str:
    """Format a signed policy-rate change with a percent unit label."""
    if change_value is None:
        return ""
    formatted_magnitude: str = format_indicator_value(
        value=abs(change_value),
        base_unit=IndicatorBaseUnitChoices.PERCENT,
        include_unit_label=True,
        digits=2,
    )
    if change_value > 0:
        return f"+{formatted_magnitude}"
    if change_value < 0:
        return f"-{formatted_magnitude}"
    return formatted_magnitude


def build_central_bank_context(as_of: date) -> list[CentralBankContextEntry]:
    """Key CB figures plus decision-day key rates when a meeting falls on 'as_of'."""
    central_banks_with_meeting: set[CentralBankChoices] = set(
        list_central_banks_with_meetings_at_date(event_date=as_of)
    )
    # Usage of dict: keys are central banks; values are that bank's decision-day rates.
    decision_rates_by_central_bank: dict[
        CentralBankChoices, list[_CentralBankDecisionRate]
    ] = {}
    for decision_day_key_rate in get_decision_day_key_rates(event_date=as_of):
        central_bank: CentralBankChoices = decision_day_key_rate["central_bank"]
        decision_rates_by_central_bank.setdefault(central_bank, []).append(
            _CentralBankDecisionRate(
                name=decision_day_key_rate["full_name"],
                current_value=decision_day_key_rate["current_value"],
                previous_value=decision_day_key_rate["previous_value"],
                change_value=decision_day_key_rate["change_value"],
                display_current_value=format_indicator_value(
                    value=decision_day_key_rate["current_value"],
                    base_unit=IndicatorBaseUnitChoices.PERCENT,
                    include_unit_label=True,
                    digits=2,
                ),
                display_previous_value=format_indicator_value(
                    value=decision_day_key_rate["previous_value"],
                    base_unit=IndicatorBaseUnitChoices.PERCENT,
                    include_unit_label=True,
                    digits=2,
                ),
                display_change_value=_format_decision_rate_change(
                    change_value=decision_day_key_rate["change_value"]
                ),
            )
        )

    central_bank_context_entries: list[CentralBankContextEntry] = []
    for central_bank in CENTRAL_BANKS_FOR_CONTEXT:
        figures: list[_CentralBankFigure] = [
            _CentralBankFigure(label=item["label"], value=item["value"])
            for item in list_central_bank_recap_figures(
                central_bank=central_bank, reference_date=as_of
            )
        ]
        central_bank_context_entries.append(
            CentralBankContextEntry(
                central_bank=central_bank,
                reference_date=as_of.isoformat(),
                is_decision_day=central_bank in central_banks_with_meeting,
                decision_rates=decision_rates_by_central_bank.get(central_bank, []),
                figures=figures,
            )
        )
    return central_bank_context_entries


def _format_meeting_dates_for_context(
    meeting_dates: list[date | datetime],
) -> list[str]:
    """Serialize meeting dates as ISO date strings for LLM JSON context."""
    formatted: list[str] = []
    for meeting_date in meeting_dates:
        if isinstance(meeting_date, datetime):
            formatted.append(meeting_date.date().isoformat())
        else:
            formatted.append(meeting_date.isoformat())
    return formatted


class _ProbabilityStepEntry(TypedDict):
    """One rate-step of probabilities or probability changes."""

    expected_rate_step: int
    probabilities: list[float]


class ProbabilityMatrixShiftContextEntry(TypedDict):
    """Current policy-path probabilities and DoD shifts for one central bank."""

    central_bank: CentralBankChoices
    as_of: str
    previous_date: str
    meeting_dates: list[str]
    current_probabilities: list[_ProbabilityStepEntry]
    probability_changes: list[_ProbabilityStepEntry]


def _format_probability_matrix_shift_context_entry(
    *,
    central_bank: CentralBankChoices,
    as_of: date,
    previous_date: date,
    current_matrix: CentralBankProbabilityMatrix,
    change_matrix: CentralBankProbabilityMatrix | None,
) -> ProbabilityMatrixShiftContextEntry:
    """Format loaded matrices into one probability-matrix context block."""
    meeting_dates: list[str] = _format_meeting_dates_for_context(
        meeting_dates=current_matrix["meeting_dates"]
    )
    current_probabilities: list[_ProbabilityStepEntry] = [
        _ProbabilityStepEntry(
            expected_rate_step=entry["expected_rate_step"],
            probabilities=list(entry["probabilities"]),
        )
        for entry in current_matrix["probability_matrix"]
    ]
    probability_changes: list[_ProbabilityStepEntry] = [
        _ProbabilityStepEntry(
            expected_rate_step=entry["expected_rate_step"],
            probabilities=list(entry["probabilities"]),
        )
        for entry in (
            change_matrix["probability_matrix"] if change_matrix is not None else []
        )
    ]
    return ProbabilityMatrixShiftContextEntry(
        central_bank=central_bank,
        as_of=as_of.isoformat(),
        previous_date=previous_date.isoformat(),
        meeting_dates=meeting_dates,
        current_probabilities=current_probabilities,
        probability_changes=probability_changes,
    )


def _build_one_central_bank_probability_matrix_shift_for_context(
    central_bank: CentralBankChoices,
    as_of: date,
    previous_date: date,
) -> ProbabilityMatrixShiftContextEntry | None:
    """Build one probability-matrix context block for a central bank."""
    try:
        current_matrix: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_for_central_bank(
                central_bank=central_bank, reference_date=as_of
            )
        )
        previous_matrix: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_for_central_bank(
                central_bank=central_bank, reference_date=previous_date
            )
        )
        change_matrix: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_changes(
                probability_matrix=current_matrix,
                previous_probability_matrix=previous_matrix,
                previous_date=previous_date,
            )
        )
    except Exception as error:
        logger.warning(
            "Skipping probability-matrix context for %s on %s: %s",
            central_bank,
            as_of.isoformat(),
            error,
        )
        return None

    if current_matrix is None:
        return None

    return _format_probability_matrix_shift_context_entry(
        central_bank=central_bank,
        as_of=as_of,
        previous_date=previous_date,
        current_matrix=current_matrix,
        change_matrix=change_matrix,
    )


def build_probability_matrix_shift_context(
    as_of: date,
) -> list[ProbabilityMatrixShiftContextEntry]:
    """FRB / ECB / BOJ probability matrices and DoD shifts for LLM prompts."""
    previous_date: date = get_previous_business_day(as_of=as_of)
    probability_matrix_shift_entries: list[ProbabilityMatrixShiftContextEntry] = []
    for central_bank in CENTRAL_BANKS_FOR_CONTEXT:
        shift_entry: ProbabilityMatrixShiftContextEntry | None = (
            _build_one_central_bank_probability_matrix_shift_for_context(
                central_bank=central_bank, as_of=as_of, previous_date=previous_date
            )
        )
        if shift_entry is not None:
            probability_matrix_shift_entries.append(shift_entry)
    return probability_matrix_shift_entries
