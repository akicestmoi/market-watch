"""Build the management console page payload."""

from datetime import date
from typing import TypedDict

from central_banks_overview.models import CentralBankChoices
from core.services.calendar import get_local_today, get_market_watch_as_of_date
from data_visualization.services.management.database import (
    DatabaseTableInfo,
    get_database_information,
)
from data_visualization.services.management.tasks import (
    ScheduledTaskRunGroup,
    list_scheduled_task_run_groups_for_run_date,
)
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
)
from market_overview.models.market_prices import AssetModel


class ManagementEndpointDropdownOptions(TypedDict):
    """Select options for Endpoints forms (asset / indicator / central bank)."""

    assetShortNames: list[str]
    indicatorNames: list[str]
    centralBanks: list[str]


class ManagementScheduledTaskRunsPayload(TypedDict):
    """Tasks panel date chip plus run groups for that day."""

    date: str
    groups: list[ScheduledTaskRunGroup]


class ManagementPagePayload(TypedDict):
    """Display payload for the management console page."""

    database_info: list[DatabaseTableInfo]
    endpoint_dropdown_options: ManagementEndpointDropdownOptions
    scheduled_task_runs: ManagementScheduledTaskRunsPayload
    market_watch_as_of_date: str
    tasks_run_date: str
    tasks_today: str
    management_active_panel: str


def _get_endpoint_dropdown_options() -> ManagementEndpointDropdownOptions:
    """Return asset, indicator, and central-bank names for Endpoints forms."""
    return ManagementEndpointDropdownOptions(
        assetShortNames=list(
            AssetModel.objects.order_by("short_name").values_list(
                "short_name", flat=True
            )
        ),
        indicatorNames=list(
            EconomicIndicatorInformationModel.objects.order_by("full_name").values_list(
                "full_name", flat=True
            )
        ),
        centralBanks=[choice.value for choice in CentralBankChoices.ordered()],
    )


def get_management_page_payload(
    *,
    tasks_run_date: date,
    active_panel: str,
) -> ManagementPagePayload:
    """Return management console page data for one tasks date and open panel."""
    tasks_today: date = get_local_today()
    scheduled_task_run_groups: list[ScheduledTaskRunGroup] = (
        list_scheduled_task_run_groups_for_run_date(run_date=tasks_run_date)
    )
    return ManagementPagePayload(
        database_info=get_database_information(),
        endpoint_dropdown_options=_get_endpoint_dropdown_options(),
        scheduled_task_runs=ManagementScheduledTaskRunsPayload(
            date=tasks_run_date.isoformat(),
            groups=scheduled_task_run_groups,
        ),
        market_watch_as_of_date=get_market_watch_as_of_date().isoformat(),
        tasks_run_date=tasks_run_date.isoformat(),
        tasks_today=tasks_today.isoformat(),
        management_active_panel=active_panel,
    )
