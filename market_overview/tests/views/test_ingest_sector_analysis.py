"""Tests for sector-analysis ingestion API views."""

from datetime import date
from unittest.mock import MagicMock, patch, sentinel

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from market_overview.models.common import EquityIndexChoices
from market_overview.services.sector_analysis import SectorAnalysisIngestionResult

LOCK_ACQUIRED = sentinel.LOCK_ACQUIRED


class TestIngestSectorAnalysisView(APITestCase):
    """Test cases for one-day IngestSectorAnalysisView."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/markets/sector-analysis/ingest"

    @patch(target="market_overview.views.sector_analysis.release_redis_lock")
    @patch(target="market_overview.views.sector_analysis.try_acquire_redis_lock")
    @patch(
        target="market_overview.views.sector_analysis."
        "ingest_all_equity_index_subsector_daily_moves_for_date_range"
    )
    def test_ingest_sector_analysis_all_indexes(
        self,
        mock_ingest_all_range: MagicMock,
        mock_try_acquire: MagicMock,
        mock_release: MagicMock,
    ) -> None:
        """
        GIVEN a date with no equity_index
        WHEN POST /markets/sector-analysis/ingest is called
        THEN every equity index is ingested for that day
        """
        mock_try_acquire.return_value = LOCK_ACQUIRED
        mock_ingest_all_range.return_value = [
            {
                "date": "2026-11-18",
                "equity_index": "SPX",
                "subsectors_upserted": 2,
                "names_missing_weight": [],
                "names_missing_return": [],
            }
        ]

        response: Response = self.client.post(
            path=self.base_url,
            data={"date": "2026-11-18"},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Sector analysis ingested successfully for 2026-11-18.",
            "status": "success",
            "results": [
                SectorAnalysisIngestionResult(
                    date="2026-11-18",
                    equity_index=EquityIndexChoices.SPX,
                    subsectors_upserted=2,
                    names_missing_weight=[],
                    names_missing_return=[],
                )
            ],
        }
        mock_ingest_all_range.assert_called_once_with(
            start_date=date(year=2026, month=11, day=18),
            end_date=date(year=2026, month=11, day=18),
        )
        mock_release.assert_called_once()

    @patch(target="market_overview.views.sector_analysis.release_redis_lock")
    @patch(target="market_overview.views.sector_analysis.try_acquire_redis_lock")
    @patch(
        target="market_overview.views.sector_analysis."
        "ingest_equity_index_subsector_daily_moves_for_date_range"
    )
    def test_ingest_sector_analysis_one_index(
        self,
        mock_ingest_index_range: MagicMock,
        mock_try_acquire: MagicMock,
        mock_release: MagicMock,
    ) -> None:
        """
        GIVEN a date and equity_index
        WHEN POST /markets/sector-analysis/ingest is called
        THEN only that equity index is ingested for that day
        """
        mock_try_acquire.return_value = LOCK_ACQUIRED
        mock_ingest_index_range.return_value = [
            {
                "date": "2026-11-18",
                "equity_index": "CAC40",
                "subsectors_upserted": 1,
                "names_missing_weight": [],
                "names_missing_return": [],
            }
        ]

        response: Response = self.client.post(
            path=self.base_url,
            data={"date": "2026-11-18", "equity_index": "CAC40"},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "Sector analysis ingested successfully for 2026-11-18.",
            "status": "success",
            "results": [
                SectorAnalysisIngestionResult(
                    date="2026-11-18",
                    equity_index=EquityIndexChoices.CAC40,
                    subsectors_upserted=1,
                    names_missing_weight=[],
                    names_missing_return=[],
                )
            ],
        }
        mock_ingest_index_range.assert_called_once_with(
            equity_index=EquityIndexChoices.CAC40,
            start_date=date(year=2026, month=11, day=18),
            end_date=date(year=2026, month=11, day=18),
        )
        mock_release.assert_called_once()

    @patch(target="market_overview.views.sector_analysis.release_redis_lock")
    @patch(target="market_overview.views.sector_analysis.try_acquire_redis_lock")
    @patch(
        target="market_overview.views.sector_analysis."
        "ingest_all_equity_index_subsector_daily_moves_for_date_range"
    )
    def test_ingest_sector_analysis_empty_catalog_returns_400(
        self,
        mock_ingest_all_range: MagicMock,
        mock_try_acquire: MagicMock,
        mock_release: MagicMock,
    ) -> None:
        """
        GIVEN an empty single-name catalog
        WHEN POST /markets/sector-analysis/ingest is called
        THEN a 400 response points at generate-base-catalog
        """
        mock_try_acquire.return_value = LOCK_ACQUIRED
        mock_ingest_all_range.side_effect = ValueError(
            "Single-name catalog is empty. "
            "POST /markets/sector-analysis/generate-base-catalog first."
        )

        response: Response = self.client.post(
            path=self.base_url,
            data={"date": "2026-11-18"},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "generate-base-catalog" in str(response.json())
        mock_release.assert_called_once()

    def test_ingest_sector_analysis_missing_date(self) -> None:
        """
        GIVEN no date
        WHEN POST /markets/sector-analysis/ingest is called
        THEN a 400 response is returned
        """
        response: Response = self.client.post(
            path=self.base_url,
            data={},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST


class TestIngestHistoricalSectorAnalysisView(APITestCase):
    """Test cases for IngestHistoricalSectorAnalysisView."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/markets/sector-analysis/ingest-historical"

    @patch(target="market_overview.views.sector_analysis.release_redis_lock")
    @patch(target="market_overview.views.sector_analysis.try_acquire_redis_lock")
    @patch(
        target="market_overview.views.sector_analysis."
        "ingest_all_equity_index_subsector_daily_moves_for_date_range"
    )
    def test_ingest_historical_sector_analysis_all_indexes(
        self,
        mock_ingest_all_range: MagicMock,
        mock_try_acquire: MagicMock,
        mock_release: MagicMock,
    ) -> None:
        """
        GIVEN a start_date and end_date window with no equity_index
        WHEN POST /markets/sector-analysis/ingest-historical is called
        THEN every equity index is ingested across the window
        """
        mock_try_acquire.return_value = LOCK_ACQUIRED
        mock_ingest_all_range.return_value = [
            {
                "date": "2026-11-18",
                "equity_index": "SPX",
                "subsectors_upserted": 2,
                "names_missing_weight": [],
                "names_missing_return": [],
            }
        ]

        response: Response = self.client.post(
            path=self.base_url,
            data={"start_date": "2026-11-17", "end_date": "2026-11-18"},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": (
                "Sector analysis ingested successfully for 2026-11-17 .. 2026-11-18."
            ),
            "status": "success",
            "results": [
                SectorAnalysisIngestionResult(
                    date="2026-11-18",
                    equity_index=EquityIndexChoices.SPX,
                    subsectors_upserted=2,
                    names_missing_weight=[],
                    names_missing_return=[],
                )
            ],
        }
        mock_ingest_all_range.assert_called_once_with(
            start_date=date(year=2026, month=11, day=17),
            end_date=date(year=2026, month=11, day=18),
        )
        mock_release.assert_called_once()

    @patch(target="market_overview.views.sector_analysis.release_redis_lock")
    @patch(target="market_overview.views.sector_analysis.try_acquire_redis_lock")
    @patch(
        target="market_overview.views.sector_analysis."
        "ingest_equity_index_subsector_daily_moves_for_date_range"
    )
    def test_ingest_historical_sector_analysis_one_index(
        self,
        mock_ingest_index_range: MagicMock,
        mock_try_acquire: MagicMock,
        mock_release: MagicMock,
    ) -> None:
        """
        GIVEN a date window and equity_index
        WHEN POST /markets/sector-analysis/ingest-historical is called
        THEN only that equity index is ingested across the window
        """
        mock_try_acquire.return_value = LOCK_ACQUIRED
        mock_ingest_index_range.return_value = [
            {
                "date": "2026-11-18",
                "equity_index": "CAC40",
                "subsectors_upserted": 1,
                "names_missing_weight": [],
                "names_missing_return": [],
            }
        ]

        response: Response = self.client.post(
            path=self.base_url,
            data={
                "start_date": "2026-11-18",
                "end_date": "2026-11-18",
                "equity_index": "CAC40",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        mock_ingest_index_range.assert_called_once_with(
            equity_index=EquityIndexChoices.CAC40,
            start_date=date(year=2026, month=11, day=18),
            end_date=date(year=2026, month=11, day=18),
        )
        mock_release.assert_called_once()

    def test_ingest_historical_sector_analysis_invalid_window(self) -> None:
        """
        GIVEN an end_date before start_date
        WHEN POST /markets/sector-analysis/ingest-historical is called
        THEN a 400 response is returned
        """
        response: Response = self.client.post(
            path=self.base_url,
            data={"start_date": "2026-11-19", "end_date": "2026-11-18"},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {
                "non_field_errors": [
                    "end_date must be greater than or equal to start_date.",
                ],
            },
        }


class TestGenerateBaseSingleNameCatalogView(APITestCase):
    """Test cases for GenerateBaseSingleNameCatalogView."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/markets/sector-analysis/generate-base-catalog"

    @patch(
        target="market_overview.views.sector_analysis.seed_single_name_catalog_from_json"
    )
    def test_generate_base_catalog_success(self, mock_seed: MagicMock) -> None:
        """
        GIVEN a valid single_names.json seed
        WHEN POST /markets/sector-analysis/generate-base-catalog is called
        THEN the catalog entry count is returned
        """
        mock_seed.return_value = 42

        response: Response = self.client.post(
            path=self.base_url, data={}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "Single-name catalog successfully generated.",
            "catalog_entries": 42,
        }
        mock_seed.assert_called_once_with()

    @patch(
        target="market_overview.views.sector_analysis.seed_single_name_catalog_from_json"
    )
    def test_generate_base_catalog_invalid_json(self, mock_seed: MagicMock) -> None:
        """
        GIVEN invalid single_names.json
        WHEN POST /markets/sector-analysis/generate-base-catalog is called
        THEN a 400 response is returned
        """
        mock_seed.side_effect = ValueError("Invalid single_names.json: bad payload")

        response: Response = self.client.post(
            path=self.base_url, data={}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "Invalid single_names.json" in str(response.json())
