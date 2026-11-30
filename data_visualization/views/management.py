"""Management console page view."""

import json

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

import data_visualization.services.database_management as database_management
from central_banks_overview.models import CentralBankChoices
from core.services.calendar import get_market_watch_as_of_date
from data_visualization.services.database_management import DatabaseTableInfo
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
)
from market_overview.models.market_prices import AssetModel


def management_view(request: HttpRequest) -> HttpResponse:
    """Render the operator management console page."""
    database_info: list[DatabaseTableInfo] = (
        database_management.get_database_information()
    )
    # Usage of dict: catalog lists for the management console front-end.
    management_catalog: dict[str, list[str]] = {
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
    # Usage of dict: Django template context for the management page.
    context: dict[str, str] = {
        "database_info": json.dumps(obj=database_info, default=str),
        "management_catalog": json.dumps(obj=management_catalog),
        "flower_url": settings.FLOWER_URL,
        "market_watch_as_of_date": get_market_watch_as_of_date().isoformat(),
    }
    return render(
        request=request,
        template_name="data_visualization/management.html",
        context=context,
    )
