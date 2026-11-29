"""Central banks recap page view."""

import json
from datetime import date
from typing import NotRequired, TypedDict

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

import data_visualization.services.central_banks_recap as central_banks_recap
from central_banks_overview.models import CentralBankChoices
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
)
from core.services.calendar import get_local_today
from data_visualization.services.central_banks_recap import CentralBankRecapFigure
from data_visualization.views.common import (
    RecapDatesBaseContext,
    RecapReferenceDates,
    get_recap_dates_base_context,
    parse_recap_reference_and_previous_dates,
)


class _CentralBankRecapPagePayload(TypedDict):
    """One central bank block in the central banks recap template context."""

    display_name: str
    data: list[CentralBankRecapFigure]
    probability_matrix: CentralBankProbabilityMatrix | None
    probability_change_matrix: CentralBankProbabilityMatrix | None


class _CentralBanksRecapPageContext(TypedDict):
    """Template context for the central banks recap page."""

    reference_date: str
    previous_date: str
    default_reference_date: str
    default_previous_date: str
    # Usage of dict: keys are CentralBankChoices; values are page payloads.
    central_banks_data: dict[CentralBankChoices, _CentralBankRecapPagePayload]
    error_messages: NotRequired[str]


def _get_central_bank_recap_payload(
    central_bank: CentralBankChoices,
    reference_date: date,
    previous_date: date,
    # Usage of dict: keys are form field names or '{bank}_*' scrape error keys.
    errors: dict[str, str],
) -> _CentralBankRecapPagePayload:
    """Load recap figures and probability matrices for one central bank."""
    central_bank_recap_figures: list[CentralBankRecapFigure] = []
    probability_matrix: CentralBankProbabilityMatrix | None = None
    probability_change_matrix: CentralBankProbabilityMatrix | None = None

    try:
        central_bank_recap_figures = (
            central_banks_recap.list_central_bank_recap_figures(
                central_bank=central_bank, reference_date=reference_date
            )
        )
    except Exception as e:
        errors[f"{central_bank.value}_data_item"] = (
            f"Error getting central bank data item for {central_bank.label}: {e}"
        )

    try:
        probability_matrix = (
            central_banks_recap.get_formatted_probability_matrix_for_central_bank(
                central_bank=central_bank, reference_date=reference_date
            )
        )
    except Exception as e:
        errors[f"{central_bank.value}_probability_matrix"] = (
            f"Error getting probability matrix for {central_bank.label}: {e}"
        )

    try:
        previous_probability_matrix: CentralBankProbabilityMatrix | None = (
            central_banks_recap.get_formatted_probability_matrix_for_central_bank(
                central_bank=central_bank, reference_date=previous_date
            )
        )
        probability_change_matrix = (
            central_banks_recap.get_formatted_probability_matrix_changes(
                probability_matrix=probability_matrix,
                previous_probability_matrix=previous_probability_matrix,
                previous_date=previous_date,
            )
        )
    except Exception as e:
        errors[f"{central_bank.value}_probability_change_matrix"] = (
            f"Error getting probability change matrix for {central_bank.label}: {e}"
        )

    return _CentralBankRecapPagePayload(
        display_name=str(central_bank.label),
        data=central_bank_recap_figures,
        probability_matrix=probability_matrix,
        probability_change_matrix=probability_change_matrix,
    )


def central_banks_recap_view(request: HttpRequest) -> HttpResponse:
    """Central Banks Overview View."""
    recap_dates: RecapReferenceDates = parse_recap_reference_and_previous_dates(
        request=request
    )
    # Usage of dict: keys are form field names or '{bank}_*' scrape error keys.
    errors: dict[str, str] = {}

    base_context: RecapDatesBaseContext = get_recap_dates_base_context(
        dates=recap_dates
    )
    paris_today: date = get_local_today()
    if recap_dates.reference_date >= paris_today:
        errors["reference_date"] = f"Reference date: {
            recap_dates.reference_date
        } must be before today: {paris_today}."

    # Usage of dict: keys are CentralBankChoices; values are page payloads.
    central_banks_data: dict[CentralBankChoices, _CentralBankRecapPagePayload] = {}
    for central_bank in CentralBankChoices.ordered():
        central_banks_data[central_bank] = _get_central_bank_recap_payload(
            central_bank=central_bank,
            reference_date=recap_dates.reference_date,
            previous_date=recap_dates.previous_date,
            errors=errors,
        )

    context: _CentralBanksRecapPageContext = _CentralBanksRecapPageContext(
        reference_date=base_context["reference_date"],
        previous_date=base_context["previous_date"],
        default_reference_date=base_context["default_reference_date"],
        default_previous_date=base_context["default_previous_date"],
        central_banks_data=central_banks_data,
    )
    if errors:
        context["error_messages"] = json.dumps(obj=errors)
    return render(
        request=request,
        template_name="data_visualization/central_banks_recap.html",
        context=context,
    )
