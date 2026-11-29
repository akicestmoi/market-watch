"""Economic events calendar page view."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from data_visualization.services.economic_events import events_recap
from data_visualization.services.economic_events.events_recap import UpcomingWeekGroup


def economic_events_view(request: HttpRequest) -> HttpResponse:
    """Economic events calendar view."""
    upcoming_weeks: list[UpcomingWeekGroup] = (
        events_recap.group_upcoming_events_by_week()
    )
    # Usage of dict: Django template context for the economic events page.
    context: dict[str, list[UpcomingWeekGroup]] = {
        "upcoming_weeks": upcoming_weeks,
    }
    return render(
        request=request,
        template_name="data_visualization/economic_events.html",
        context=context,
    )
