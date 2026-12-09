"""Tests for the sector-analysis page view."""

from unittest.mock import MagicMock, patch

from django.test import Client, TestCase
from django.urls import resolve
from freezegun import freeze_time

from core.models import LocationChoices
from core.testing import DjangoTemplateTestResponse, read_file_content
from data_visualization.services.cache import (
    VisualizationPageCacheName,
    bump_visualization_page_cache,
)
from data_visualization.services.sector_analysis.page import SectorAnalysisPageData
from data_visualization.views.sector_analysis import (
    _SectorAnalysisPageContext,
    sector_analysis_view,
)
from market_overview.models.common import EquityIndexChoices

_EXPECTED_US_HTML: bytes = read_file_content(
    file_path="data_visualization/tests/mock_web_data/sector_analysis/placeholder.html"
)
_EXPECTED_FR_HTML: bytes = read_file_content(
    file_path="data_visualization/tests/mock_web_data/sector_analysis/france_on_date.html"
)


def _get_empty_page_context(
    location: LocationChoices,
    equity_index: EquityIndexChoices,
    reference_date: str,
    default_reference_date: str,
) -> _SectorAnalysisPageContext:
    """Return an empty sector-analysis page context for one region and date."""
    return _SectorAnalysisPageContext(
        region=location.value,
        reference_date=reference_date,
        default_reference_date=default_reference_date,
        page_data=SectorAnalysisPageData(
            location=location,
            equity_index=equity_index,
            as_of=reference_date,
            selected_sector=None,
            selected_subsector=None,
            selected_strategy=None,
            sector_history=[],
            strategy_history=[],
            sector_day=[],
            strategy_day=[],
            subsector_day=[],
            earnings_card=[],
        ),
    )


@freeze_time(time_to_freeze="2025-12-16")
class TestSectorAnalysisView(TestCase):
    """Test cases for 'sector_analysis_view'."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        bump_visualization_page_cache(
            cache_name=VisualizationPageCacheName.SECTOR_ANALYSIS_PAGE
        )
        self.client: Client = Client()
        self.base_url: str = "/sector-analysis/"

    @patch(
        target="data_visualization.services.sector_analysis.page.list_earnings_watchlist_companies_for_location"
    )
    def test_sector_analysis_view_success(
        self, mock_list_earnings_watchlist_companies_for_location: MagicMock
    ) -> None:
        """
        GIVEN the sector analysis page with no stored subsector moves
        WHEN accessing the view with defaults
        THEN the empty US page renders for the market-watch as-of date
        """
        mock_list_earnings_watchlist_companies_for_location.return_value = []
        response: DjangoTemplateTestResponse = self.client.get(path=self.base_url)

        assert resolve(self.base_url).func is sector_analysis_view
        assert response.status_code == 200
        assert _SectorAnalysisPageContext(
            region=response.context["region"],
            reference_date=response.context["reference_date"],
            default_reference_date=response.context["default_reference_date"],
            page_data=response.context["page_data"],
        ) == _get_empty_page_context(
            location=LocationChoices.US,
            equity_index=EquityIndexChoices.SPX,
            reference_date="2025-12-15",
            default_reference_date="2025-12-15",
        )
        assert response.content == _EXPECTED_US_HTML

    @patch(
        target="data_visualization.services.sector_analysis.page.list_earnings_watchlist_companies_for_location"
    )
    def test_sector_analysis_view_region_and_date(
        self, mock_list_earnings_watchlist_companies_for_location: MagicMock
    ) -> None:
        """
        GIVEN a FR region and explicit target date with no stored moves
        WHEN accessing the view
        THEN the page context and HTML use that region and date
        """
        mock_list_earnings_watchlist_companies_for_location.return_value = []
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url,
            data={"region": "FR", "reference_date": "2026-11-19"},
        )

        assert response.status_code == 200
        assert _SectorAnalysisPageContext(
            region=response.context["region"],
            reference_date=response.context["reference_date"],
            default_reference_date=response.context["default_reference_date"],
            page_data=response.context["page_data"],
        ) == _get_empty_page_context(
            location=LocationChoices.FR,
            equity_index=EquityIndexChoices.CAC40,
            reference_date="2026-11-19",
            default_reference_date="2025-12-15",
        )
        assert response.content == _EXPECTED_FR_HTML
