"""Management console page view."""

import json
from datetime import date

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render

from core.services.calendar import get_local_today
from data_visualization.services.management.page import (
    ManagementPagePayload,
    get_management_page_payload,
)


def _get_tasks_run_date_from_request(*, request: HttpRequest) -> date:
    """Return the Tasks panel run date from the query string, or Paris today."""
    raw_tasks_run_date: str | None = request.GET.get("tasks_run_date")
    if raw_tasks_run_date is None or raw_tasks_run_date.strip() == "":
        return get_local_today()
    try:
        return date.fromisoformat(raw_tasks_run_date)
    except ValueError as exc:
        raise Http404("tasks_run_date must be a valid YYYY-MM-DD") from exc


def _get_management_active_panel(*, request: HttpRequest) -> str:
    """Return which management tab should open; default Database & Operations."""
    raw_panel: str | None = request.GET.get("panel")
    if raw_panel in {"monitoring", "tasks", "endpoints"}:
        return raw_panel
    return "monitoring"


def management_view(request: HttpRequest) -> HttpResponse:
    """Render the operator management console page."""
    page_payload: ManagementPagePayload = get_management_page_payload(
        tasks_run_date=_get_tasks_run_date_from_request(request=request),
        active_panel=_get_management_active_panel(request=request),
    )
    # Usage of dict: Django template context for the management page.
    context: dict[str, str] = {
        "database_info": json.dumps(obj=page_payload["database_info"], default=str),
        "endpoint_dropdown_options": json.dumps(
            obj=page_payload["endpoint_dropdown_options"]
        ),
        "scheduled_task_runs": json.dumps(
            obj=page_payload["scheduled_task_runs"], default=str
        ),
        "market_watch_as_of_date": page_payload["market_watch_as_of_date"],
        "tasks_run_date": page_payload["tasks_run_date"],
        "tasks_today": page_payload["tasks_today"],
        "management_active_panel": page_payload["management_active_panel"],
    }
    return render(
        request=request,
        template_name="management.html",
        context=context,
    )
