"""Economic events calendar page view."""

from typing import TypedDict

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from data_visualization.services.config import ECONOMIC_EVENTS_INITIAL_WEEK_PAIR_INDEX
from data_visualization.services.economic_events import events_recap
from data_visualization.services.economic_events.events_recap import UpcomingWeekGroup


class _EconomicEventsPageContext(TypedDict):
    """Template context for the economic events page."""

    upcoming_weeks: list[UpcomingWeekGroup]
    initial_week_pair_index: int


def economic_events_view(request: HttpRequest) -> HttpResponse:
    """Render the economic events calendar page."""
    upcoming_weeks: list[UpcomingWeekGroup] = (
        events_recap.group_upcoming_events_by_week()
    )
    context: _EconomicEventsPageContext = _EconomicEventsPageContext(
        upcoming_weeks=upcoming_weeks,
        initial_week_pair_index=ECONOMIC_EVENTS_INITIAL_WEEK_PAIR_INDEX,
    )
    return render(
        request=request,
        template_name="data_visualization/economic_events.html",
        context=context,
    )
