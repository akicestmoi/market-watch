"""Management console page view."""

import json
from datetime import date

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render

from central_banks_overview.models import CentralBankChoices
from core.services.calendar import get_local_today, get_market_watch_as_of_date
from data_visualization.services.database_management import (
    DatabaseTableInfo,
    get_database_information,
)
from data_visualization.services.management_tasks import (
    ScheduledTaskRunGroup,
    list_scheduled_task_run_groups_for_run_date,
)
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
)
from market_overview.models.market_prices import AssetModel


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
    database_info: list[DatabaseTableInfo] = get_database_information()
    # Usage of dict: select options for Endpoints forms (asset / indicator / CB).
    endpoint_dropdown_options: dict[str, list[str]] = {
        "assetShortNames": list(
            AssetModel.objects.order_by("short_name").values_list(
                "short_name", flat=True
            )
        ),
        "indicatorNames": list(
            EconomicIndicatorInformationModel.objects.order_by("full_name").values_list(
                "full_name", flat=True
            )
        ),
        "centralBanks": [choice.value for choice in CentralBankChoices.ordered()],
    }
    tasks_run_date: date = _get_tasks_run_date_from_request(request=request)
    tasks_today: date = get_local_today()
    scheduled_task_run_groups: list[ScheduledTaskRunGroup] = (
        list_scheduled_task_run_groups_for_run_date(run_date=tasks_run_date)
    )
    # Usage of dict: Tasks panel payload for the management HTML page.
    scheduled_task_runs: dict[str, object] = {
        "date": tasks_run_date.isoformat(),
        "groups": scheduled_task_run_groups,
    }
    # Usage of dict: Django template context for the management page.
    context: dict[str, str] = {
        "database_info": json.dumps(obj=database_info, default=str),
        "endpoint_dropdown_options": json.dumps(obj=endpoint_dropdown_options),
        "scheduled_task_runs": json.dumps(obj=scheduled_task_runs, default=str),
        "market_watch_as_of_date": get_market_watch_as_of_date().isoformat(),
        "tasks_run_date": tasks_run_date.isoformat(),
        "tasks_today": tasks_today.isoformat(),
        "management_active_panel": _get_management_active_panel(request=request),
    }
    return render(
        request=request,
        template_name="data_visualization/management.html",
        context=context,
    )
