"""Tests for sector-analysis API views."""

from datetime import date

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from core.models import LocationChoices
from market_overview.models.common import EquityIndexChoices
from market_overview.models.sector_analysis import IndexSubsectorDailyMoveModel
from market_overview.services.config import (
    EquitySectorChoices,
    EquitySubsectorChoices,
)
from market_overview.services.sector_analysis import (
    SubsectorDailyMove,
    SubsectorDailyMovesForLocation,
    SubsectorTopMover,
)


class TestGetSectorAnalysisView(APITestCase):
    """Test cases for GetSectorAnalysisView."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/markets/sector-analysis"

    def test_get_sector_analysis_empty(self) -> None:
        """
        GIVEN no stored subsector moves for the requested date
        WHEN GET /markets/sector-analysis is called
        THEN an empty subsectors list is returned for that region and date
        """
        response: Response = self.client.get(
            path=self.base_url,
            data={"date": "2026-11-19", "location": "US"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == SubsectorDailyMovesForLocation(
            location=LocationChoices.US,
            date="2026-11-19",
            equity_index=EquityIndexChoices.SPX,
            subsectors=[],
        )

    def test_get_sector_analysis_with_data(self) -> None:
        """
        GIVEN stored subsector moves for US on one date
        WHEN GET /markets/sector-analysis is called for that location and date
        THEN the stored subsector day moves are returned
        """
        IndexSubsectorDailyMoveModel.objects.bulk_create(
            objs=[
                IndexSubsectorDailyMoveModel(
                    date=date(year=2026, month=11, day=19),
                    equity_index=EquityIndexChoices.SPX.value,
                    sector=EquitySectorChoices.TECHNOLOGY,
                    subsector=EquitySubsectorChoices.SOFTWARE,
                    weight=40.0,
                    daily_return=1.5,
                    contribution=0.6,
                    top_movers=[
                        SubsectorTopMover(
                            company="Soft Co",
                            ticker="SOFT",
                            weight=40.0,
                            daily_return=1.5,
                            contribution=0.6,
                        )
                    ],
                ),
                IndexSubsectorDailyMoveModel(
                    date=date(year=2026, month=11, day=19),
                    equity_index=EquityIndexChoices.SPX.value,
                    sector=EquitySectorChoices.ENERGY,
                    subsector=EquitySubsectorChoices.INTEGRATED_OIL_AND_GAS,
                    weight=10.0,
                    daily_return=-3.0,
                    contribution=-0.3,
                    top_movers=[
                        SubsectorTopMover(
                            company="Oil Co",
                            ticker="OIL",
                            weight=10.0,
                            daily_return=-3.0,
                            contribution=-0.3,
                        )
                    ],
                ),
            ],
        )

        response: Response = self.client.get(
            path=self.base_url,
            data={"date": "2026-11-19", "location": "US"},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == SubsectorDailyMovesForLocation(
            location=LocationChoices.US,
            date="2026-11-19",
            equity_index=EquityIndexChoices.SPX,
            subsectors=[
                SubsectorDailyMove(
                    date="2026-11-19",
                    equity_index=EquityIndexChoices.SPX,
                    sector=EquitySectorChoices.ENERGY,
                    subsector=EquitySubsectorChoices.INTEGRATED_OIL_AND_GAS,
                    weight=10.0,
                    daily_return=-3.0,
                    contribution=-0.3,
                    top_movers=[
                        SubsectorTopMover(
                            company="Oil Co",
                            ticker="OIL",
                            weight=10.0,
                            daily_return=-3.0,
                            contribution=-0.3,
                        )
                    ],
                ),
                SubsectorDailyMove(
                    date="2026-11-19",
                    equity_index=EquityIndexChoices.SPX,
                    sector=EquitySectorChoices.TECHNOLOGY,
                    subsector=EquitySubsectorChoices.SOFTWARE,
                    weight=40.0,
                    daily_return=1.5,
                    contribution=0.6,
                    top_movers=[
                        SubsectorTopMover(
                            company="Soft Co",
                            ticker="SOFT",
                            weight=40.0,
                            daily_return=1.5,
                            contribution=0.6,
                        )
                    ],
                ),
            ],
        )

    def test_get_sector_analysis_missing_params(self) -> None:
        """
        GIVEN a request without date or location
        WHEN GET /markets/sector-analysis is called
        THEN a 400 response is returned
        """
        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "date": ["This field is required."],
                "location": ["This field is required."],
            }
        }
