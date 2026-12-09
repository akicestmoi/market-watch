"""Tests for economic events visualization views."""

from datetime import date, timedelta

from django.test import Client, TestCase
from freezegun import freeze_time

from core.testing import DjangoTemplateTestResponse, read_file_content
from data_visualization.services.cache import (
    VisualizationPageCacheName,
    bump_visualization_page_cache,
)
from data_visualization.services.config import (
    ECONOMIC_EVENTS_CACHED_WEEKS,
    ECONOMIC_EVENTS_INITIAL_WEEK_PAIR_INDEX,
    ECONOMIC_EVENTS_PAST_WEEKS,
)
from data_visualization.services.economic_events.common import UpcomingEventGroup
from data_visualization.services.economic_events.page import (
    UpcomingWeekGroup,
    _format_day_label,
    _format_week_label,
)
from data_visualization.views.economic_events import _EconomicEventsPageContext

_EXPECTED_HTML: bytes = read_file_content(
    file_path="data_visualization/tests/mock_web_data/economic_events/empty_weeks.html"
)


def _expected_empty_cached_weeks(today: date) -> list[UpcomingWeekGroup]:
    """Build the empty past-2 + forward-8 week window for the frozen view date."""
    focus_week_start: date = today - timedelta(days=today.weekday())
    window_week_start: date = focus_week_start - timedelta(
        weeks=ECONOMIC_EVENTS_PAST_WEEKS
    )
    upcoming_week_groups: list[UpcomingWeekGroup] = []
    for week_offset in range(ECONOMIC_EVENTS_CACHED_WEEKS):
        week_start: date = window_week_start + timedelta(weeks=week_offset)
        week_day_slots: list[UpcomingEventGroup] = []
        for day_offset in range(5):
            day: date = week_start + timedelta(days=day_offset)
            week_day_slots.append(
                UpcomingEventGroup(
                    date=day.isoformat(),
                    date_display=_format_day_label(day=day),
                    events=[],
                    is_today=day == today,
                )
            )
        upcoming_week_groups.append(
            UpcomingWeekGroup(
                week_start=week_start.isoformat(),
                week_label=_format_week_label(week_start=week_start),
                is_current_week=week_start == focus_week_start,
                days=week_day_slots,
            )
        )
    return upcoming_week_groups


@freeze_time(time_to_freeze="2025-12-16")
class TestEconomicEventsView(TestCase):
    """Test cases for economic_events_view."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        bump_visualization_page_cache(
            cache_name=VisualizationPageCacheName.ECONOMIC_EVENTS_PAGE
        )
        self.client: Client = Client()
        self.base_url: str = "/economic-events/"

    def test_economic_events_view_success(self) -> None:
        """
        GIVEN the economic events page with no scheduled events
        WHEN accessing the view
        THEN the cached week window is in context and the page renders
        """
        today: date = date(year=2025, month=12, day=16)
        response: DjangoTemplateTestResponse = self.client.get(path=self.base_url)
        assert response.status_code == 200
        assert _EconomicEventsPageContext(
            upcoming_weeks=response.context["upcoming_weeks"],
            initial_week_pair_index=response.context["initial_week_pair_index"],
        ) == _EconomicEventsPageContext(
            upcoming_weeks=_expected_empty_cached_weeks(today=today),
            initial_week_pair_index=ECONOMIC_EVENTS_INITIAL_WEEK_PAIR_INDEX,
        )
        assert response.content == _EXPECTED_HTML
