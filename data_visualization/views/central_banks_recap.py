"""Central banks recap page view."""

import json
from datetime import date
from typing import NotRequired, TypedDict

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from central_banks_overview.models import CentralBankChoices
from core.services.calendar import get_local_today
from data_visualization.services.central_banks_recap.page import (
    CentralBankRecapPagePayload,
    CentralBanksRecapPageResult,
    get_central_banks_recap_page_payload,
)
from data_visualization.views.common import (
    RecapDatesBaseContext,
    RecapReferenceDates,
    get_recap_dates_base_context,
    parse_recap_reference_and_previous_dates,
)


class _CentralBanksRecapPageContext(TypedDict):
    """Template context for the central banks recap page."""

    reference_date: str
    previous_date: str
    default_reference_date: str
    default_previous_date: str
    # Usage of dict: keys are CentralBankChoices; values are page payloads.
    central_banks_data: dict[CentralBankChoices, CentralBankRecapPagePayload]
    error_messages: NotRequired[str]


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

    page_result: CentralBanksRecapPageResult = get_central_banks_recap_page_payload(
        reference_date=recap_dates.reference_date,
        previous_date=recap_dates.previous_date,
    )
    errors.update(page_result.errors)

    # Usage of dict: keys are CentralBankChoices; values are page payloads.
    central_banks_data: dict[CentralBankChoices, CentralBankRecapPagePayload] = {
        central_bank: page_result.payload["central_banks_data"][central_bank.value]
        for central_bank in CentralBankChoices.ordered()
    }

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
        template_name="central_banks_recap.html",
        context=context,
    )
