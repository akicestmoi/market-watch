"""Tests for economic_overview Celery tasks."""

import json
from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch, sentinel

import pytest
from django.test import TestCase
from freezegun import freeze_time

from core.models import OperationOutcomeChoices
from core.testing import MockResponse, parse_query_for_testing, read_file_content
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicDataUpdateLogModel,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from economic_overview.services.industry_profitability import (
    IndustryProfitabilityIngestReport,
)
from economic_overview.services.scrapers.insee import (
    _get_insee_publication_schedule,
    get_data_from_insee,
    get_publication_dates_from_insee,
)
from economic_overview.tasks import (
    _CeleryTaskResult,
    scheduled_economic_data_and_schedule_update,
    scheduled_economic_data_lookback_reingest,
    scheduled_economic_data_update_logs_cleanup,
    scheduled_industry_profitability_ingest,
)

LOCK_ACQUIRED = sentinel.LOCK_ACQUIRED


class TestScheduledEconomicDataAndScheduleUpdate(TestCase):
    """Test cases for scheduled_economic_data_and_schedule_update task."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=1,
                location=EconomicDataLocationChoices.FR,
                category=EconomicDataCategoryChoices.BUSINESS,
                subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                series_label="Test Indicator",
                full_name="Test Indicator Name",
                technical_name="test_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="001565530",
            )
        )
        mock_insee_zip: bytes = read_file_content(
            file_path="economic_overview/tests/mock_web_data/insee/data/success.zip"
        )
        self.mock_insee_response: MockResponse = MockResponse(
            status_code=200, content=mock_insee_zip, text=""
        )
        publication_data: dict[str, object] = {
            "documents": [
                {
                    "famille": {
                        "facetteConjoncture": {
                            "libelleEn": "test_indicator",
                        }
                    },
                    "embargo": "2025-12-15T10:00:00Z",
                },
                {
                    "famille": {
                        "facetteConjoncture": {
                            "libelleEn": "test_indicator",
                        }
                    },
                    "embargo": "2026-01-15T10:00:00Z",
                },
            ]
        }
        self.mock_publication_response: MockResponse = MockResponse(
            status_code=200,
            content=json.dumps(obj=publication_data).encode(encoding="utf-8"),
            json_data=publication_data,
        )

    def tearDown(self) -> None:
        """Tear down test fixtures."""
        # Clear all caches to prevent state leakage between tests
        get_data_from_insee.cache_clear()
        _get_insee_publication_schedule.cache_clear()
        get_publication_dates_from_insee.cache_clear()

    def _expected_latest_economic_data(self) -> list[dict[str, object]]:
        """Return the newest INSEE fixture period upserted by due-day ingest."""
        # Usage of dict: parse_query_for_testing ORM dump shape for EconomicDataModel.
        return [
            {
                "indicator_id": self.indicator.pk,
                "period": date(year=2025, month=11, day=1),
                "data_value": 97.6,
                "comment": "",
            },
        ]

    def _expected_lookback_economic_data(self) -> list[dict[str, object]]:
        """Return the six newest INSEE fixture periods upserted by weekly lookback."""
        # Usage of dict: parse_query_for_testing ORM dump shape for EconomicDataModel.
        return [
            {
                "indicator_id": self.indicator.pk,
                "period": date(year=2025, month=11, day=1),
                "data_value": 97.6,
                "comment": "",
            },
            {
                "indicator_id": self.indicator.pk,
                "period": date(year=2025, month=10, day=1),
                "data_value": 96.5,
                "comment": "",
            },
            {
                "indicator_id": self.indicator.pk,
                "period": date(year=2025, month=9, day=1),
                "data_value": 95.9,
                "comment": "",
            },
            {
                "indicator_id": self.indicator.pk,
                "period": date(year=2025, month=8, day=1),
                "data_value": 96.2,
                "comment": "",
            },
            {
                "indicator_id": self.indicator.pk,
                "period": date(year=2025, month=7, day=1),
                "data_value": 95.8,
                "comment": "",
            },
            {
                "indicator_id": self.indicator.pk,
                "period": date(year=2025, month=6, day=1),
                "data_value": 96.0,
                "comment": "",
            },
        ]

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_scheduled_economic_data_update_success_update_publication_schedule(
        self, mock_requests_get: MagicMock, mock_requests_post: MagicMock
    ) -> None:
        """
        GIVEN a single economic indicator to update exists and scraping succeeds
        WHEN scheduled_economic_data_and_schedule_update is called
        THEN the task should successfully ingest data, update schedules, and create logs
        """
        PublicationScheduleModel.objects.create(
            indicator=self.indicator,
            current_publication_date=datetime(
                year=2025, month=11, day=14, hour=10, minute=0, second=0, tzinfo=UTC
            ),
        )

        mock_requests_get.return_value = self.mock_insee_response
        mock_requests_post.return_value = self.mock_publication_response

        assert EconomicDataModel.objects.all().count() == 0

        result: _CeleryTaskResult = scheduled_economic_data_and_schedule_update()
        assert result == _CeleryTaskResult(
            status="success",
            message="Economic data ingested successfully.",
            date="2025-12-12",
            indicator_not_updated=[],
            schedule_not_updated=[],
        )
        assert (
            parse_query_for_testing(queryset=EconomicDataModel.objects.all())
            == self._expected_latest_economic_data()
        )
        assert parse_query_for_testing(
            queryset=PublicationScheduleModel.objects.all()
        ) == [
            {
                "indicator_id": self.indicator.pk,
                "previous_publication_date": "2025-11-14 10:00:00+0000",
                "current_publication_date": "2025-12-15 10:00:00+0000",
                "next_publication_date": "2026-01-15 10:00:00+0000",
            }
        ]

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_scheduled_economic_data_update_creates_publication_schedule(
        self, mock_requests_get: MagicMock, mock_requests_post: MagicMock
    ) -> None:
        """
        GIVEN an indicator without a publication schedule
        WHEN scheduled_economic_data_and_schedule_update is called
        THEN the task should create a new publication schedule
        """
        PublicationScheduleModel.objects.create(
            indicator=self.indicator,
            current_publication_date=None,
        )
        assert parse_query_for_testing(
            queryset=PublicationScheduleModel.objects.all()
        ) == [
            {
                "indicator_id": self.indicator.pk,
                "current_publication_date": None,
                "previous_publication_date": None,
                "next_publication_date": None,
            }
        ]

        mock_requests_get.return_value = self.mock_insee_response
        mock_requests_post.return_value = self.mock_publication_response

        result: _CeleryTaskResult = scheduled_economic_data_and_schedule_update()

        assert result == _CeleryTaskResult(
            status="success",
            message="Economic data ingested successfully.",
            date="2025-12-12",
            indicator_not_updated=[],
            schedule_not_updated=[],
        )
        assert parse_query_for_testing(
            queryset=PublicationScheduleModel.objects.all()
        ) == [
            {
                "indicator_id": self.indicator.pk,
                "current_publication_date": "2025-12-15 10:00:00+0000",
                "previous_publication_date": None,
                "next_publication_date": "2026-01-15 10:00:00+0000",
            }
        ]
        assert (
            parse_query_for_testing(queryset=EconomicDataModel.objects.all())
            == self._expected_latest_economic_data()
        )

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_scheduled_economic_data_update_no_indicators(
        self, mock_requests_post: MagicMock
    ) -> None:
        """
        GIVEN no economic indicators to update exist
        WHEN scheduled_economic_data_and_schedule_update is called
        THEN the task should return success with no update message and no data created
        """
        EconomicIndicatorInformationModel.objects.all().delete()
        PublicationScheduleModel.objects.all().delete()
        mock_requests_post.return_value = self.mock_publication_response

        result: _CeleryTaskResult = scheduled_economic_data_and_schedule_update()

        assert result == _CeleryTaskResult(
            status="success",
            message="No economic indicators to update found.",
            date="2025-12-12",
        )
        assert mock_requests_post.call_count == 0
        assert EconomicDataModel.objects.all().count() == 0
        assert PublicationScheduleModel.objects.all().count() == 0

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_scheduled_economic_data_update_error_during_ingestion(
        self, mock_requests_get: MagicMock, mock_requests_post: MagicMock
    ) -> None:
        """
        GIVEN an error occurs during data ingestion
        WHEN scheduled_economic_data_and_schedule_update is called
        THEN the exception is re-raised and no data should be saved
        """
        PublicationScheduleModel.objects.create(
            indicator=self.indicator,
            current_publication_date=datetime(
                year=2025, month=11, day=14, hour=10, minute=0, second=0, tzinfo=UTC
            ),
        )
        initial_publication_data: list[dict[str, object]] = [
            {
                "indicator_id": self.indicator.pk,
                "current_publication_date": "2025-11-14 10:00:00+0000",
                "previous_publication_date": None,
                "next_publication_date": None,
            }
        ]
        assert (
            parse_query_for_testing(queryset=PublicationScheduleModel.objects.all())
            == initial_publication_data
        )

        mock_requests_get.side_effect = Exception("Network error")
        mock_requests_post.return_value = self.mock_publication_response

        with pytest.raises(expected_exception=Exception, match="Network error"):
            scheduled_economic_data_and_schedule_update()
        assert (
            parse_query_for_testing(queryset=PublicationScheduleModel.objects.all())
            == initial_publication_data
        )
        assert EconomicDataModel.objects.all().count() == 0
        assert mock_requests_post.call_count == 0

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_scheduled_economic_data_update_error_during_schedule_update(
        self, mock_requests_get: MagicMock, mock_requests_post: MagicMock
    ) -> None:
        """
        GIVEN an error occurs during publication schedule update
        WHEN scheduled_economic_data_and_schedule_update is called
        THEN data ingest still succeeds and the schedule is left unchanged
        (per-indicator schedule failures are logged, not fatal to the task)
        """
        PublicationScheduleModel.objects.create(
            indicator=self.indicator,
            current_publication_date=datetime(
                year=2025, month=11, day=14, hour=10, minute=0, second=0, tzinfo=UTC
            ),
        )

        mock_requests_get.return_value = self.mock_insee_response
        mock_requests_post.side_effect = Exception("Publication schedule error")
        initial_publication_data: list[dict[str, object]] = [
            {
                "indicator_id": self.indicator.pk,
                "current_publication_date": "2025-11-14 10:00:00+0000",
                "previous_publication_date": None,
                "next_publication_date": None,
            }
        ]

        assert (
            parse_query_for_testing(queryset=PublicationScheduleModel.objects.all())
            == initial_publication_data
        )

        result: _CeleryTaskResult = scheduled_economic_data_and_schedule_update()
        assert result == _CeleryTaskResult(
            status="partial",
            message="Economic data ingested successfully.",
            date="2025-12-12",
            indicator_not_updated=[],
            schedule_not_updated=["Test Indicator Name"],
        )
        assert (
            parse_query_for_testing(queryset=PublicationScheduleModel.objects.all())
            == initial_publication_data
        )
        assert (
            parse_query_for_testing(queryset=EconomicDataModel.objects.all())
            == self._expected_latest_economic_data()
        )

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_scheduled_economic_data_lookback_reingest_upserts_recent_periods(
        self, mock_requests_get: MagicMock, mock_requests_post: MagicMock
    ) -> None:
        """
        GIVEN an indicator and successful INSEE scrapes
        WHEN scheduled_economic_data_lookback_reingest is called
        THEN the frequency lookback window of periods is upserted
        """
        mock_requests_get.return_value = self.mock_insee_response
        mock_requests_post.return_value = self.mock_publication_response

        result: _CeleryTaskResult = scheduled_economic_data_lookback_reingest()

        assert result == _CeleryTaskResult(
            status="success",
            message="Economic data lookback reingest finished. Not updated: 0.",
            date="2025-12-15",
            indicator_not_updated=[],
        )
        assert (
            parse_query_for_testing(queryset=EconomicDataModel.objects.all())
            == self._expected_lookback_economic_data()
        )


class TestScheduledEconomicDataUpdateLogsCleanup(TestCase):
    """Test cases for scheduled_economic_data_update_logs_cleanup task."""

    @freeze_time(time_to_freeze="2025-12-15")
    def test_scheduled_economic_data_update_logs_cleanup_success_not_january(
        self,
    ) -> None:
        """
        GIVEN it's not January
        WHEN scheduled_economic_data_update_logs_cleanup is called
        THEN the task should clean up logs from the previous month
        """
        logs_date: date = date(year=2025, month=11, day=1)  # Previous month
        # Create test logs before cutoff date
        indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=2,
                location=EconomicDataLocationChoices.FR,
                category=EconomicDataCategoryChoices.BUSINESS,
                subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                series_label="Test Indicator",
                full_name="Test Indicator Name",
                technical_name="test_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="001565530",
            )
        )
        economic_data: EconomicDataModel = EconomicDataModel.objects.create(
            indicator=indicator,
            period=date(year=2025, month=12, day=15),
            data_value=100.0,
        )
        log_before: EconomicDataUpdateLogModel = (
            EconomicDataUpdateLogModel.objects.create(
                economic_data=economic_data,
                logs="Test log before cutoff",
            )
        )
        log_before.date_added = datetime(
            year=2025, month=10, day=15, hour=12, minute=0, second=0, tzinfo=UTC
        )
        log_before.save()

        log_after: EconomicDataUpdateLogModel = (
            EconomicDataUpdateLogModel.objects.create(
                economic_data=economic_data,
                logs="Test log after cutoff",
            )
        )
        log_after.date_added = datetime(
            year=2025, month=12, day=1, hour=12, minute=0, second=0, tzinfo=UTC
        )
        log_after.save()

        # Verify logs exist before cleanup
        assert parse_query_for_testing(
            queryset=EconomicDataUpdateLogModel.objects.all()
        ) == [
            {
                "economic_data_id": economic_data.pk,
                "logs": "Test log after cutoff",
            },
            {
                "economic_data_id": economic_data.pk,
                "logs": "Test log before cutoff",
            },
        ]

        result: _CeleryTaskResult = scheduled_economic_data_update_logs_cleanup()
        assert result == _CeleryTaskResult(
            status="success",
            message="Economic data update logs deleted successfully for 2025-11-01",
            date=logs_date.isoformat(),
        )
        assert parse_query_for_testing(
            queryset=EconomicDataUpdateLogModel.objects.all()
        ) == [
            {
                "economic_data_id": economic_data.pk,
                "logs": "Test log after cutoff",
            }
        ]

    @freeze_time(time_to_freeze="2025-01-15")
    def test_scheduled_economic_data_update_logs_cleanup_success_january(self) -> None:
        """
        GIVEN it's January
        WHEN scheduled_economic_data_update_logs_cleanup is called
        THEN the task should clean up logs from December of the previous year
        """
        logs_date: date = date(year=2024, month=12, day=1)  # December of previous year
        # Create test logs before cutoff date
        indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=2,
                location=EconomicDataLocationChoices.FR,
                category=EconomicDataCategoryChoices.BUSINESS,
                subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                series_label="Test Indicator",
                full_name="Test Indicator Name",
                technical_name="test_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="001565530",
            )
        )
        economic_data: EconomicDataModel = EconomicDataModel.objects.create(
            indicator=indicator,
            period=date(year=2025, month=1, day=15),
            data_value=100.0,
        )
        log_before: EconomicDataUpdateLogModel = (
            EconomicDataUpdateLogModel.objects.create(
                economic_data=economic_data,
                logs="Test log before cutoff",
            )
        )
        log_before.date_added = datetime(
            year=2024, month=11, day=15, hour=12, minute=0, second=0, tzinfo=UTC
        )
        log_before.save()

        log_after: EconomicDataUpdateLogModel = (
            EconomicDataUpdateLogModel.objects.create(
                economic_data=economic_data,
                logs="Test log after cutoff",
            )
        )
        log_after.date_added = datetime(
            year=2025, month=1, day=1, hour=12, minute=0, second=0, tzinfo=UTC
        )
        log_after.save()

        # Verify logs exist before cleanup
        assert parse_query_for_testing(
            queryset=EconomicDataUpdateLogModel.objects.all()
        ) == [
            {
                "economic_data_id": economic_data.pk,
                "logs": "Test log after cutoff",
            },
            {
                "economic_data_id": economic_data.pk,
                "logs": "Test log before cutoff",
            },
        ]

        result: _CeleryTaskResult = scheduled_economic_data_update_logs_cleanup()
        assert result == _CeleryTaskResult(
            status="success",
            message="Economic data update logs deleted successfully for 2024-12-01",
            date=logs_date.isoformat(),
        )
        assert parse_query_for_testing(
            queryset=EconomicDataUpdateLogModel.objects.all()
        ) == [
            {
                "economic_data_id": economic_data.pk,
                "logs": "Test log after cutoff",
            }
        ]

    @freeze_time(time_to_freeze="2025-12-15")
    @patch(
        target="economic_overview.tasks.delete_economic_data_update_logs_before_date"
    )
    def test_scheduled_economic_data_update_logs_cleanup_error(
        self, mock_delete: MagicMock
    ) -> None:
        """
        GIVEN an error occurs during log cleanup
        WHEN scheduled_economic_data_update_logs_cleanup is called
        THEN the exception is re-raised so Celery marks the task as FAILURE
        """
        mock_delete.side_effect = Exception("Database error")

        with pytest.raises(expected_exception=Exception, match="Database error"):
            scheduled_economic_data_update_logs_cleanup()


class TestScheduledIndustryProfitabilityIngest(TestCase):
    """Tests for scheduled_industry_profitability_ingest."""

    @freeze_time(time_to_freeze="2025-11-03")
    @patch(target="economic_overview.tasks.release_redis_lock")
    @patch(target="economic_overview.tasks.try_acquire_redis_lock")
    @patch(target="economic_overview.tasks.ingest_industry_profitability")
    def test_scheduled_industry_profitability_ingest_success(
        self,
        mock_ingest: MagicMock,
        mock_acquire_lock: MagicMock,
        mock_release_lock: MagicMock,
    ) -> None:
        """
        GIVEN the Redis lock is free and ingest returns a success report
        WHEN scheduled_industry_profitability_ingest runs
        THEN the ingest report is returned and the lock is released
        """
        mock_acquire_lock.return_value = LOCK_ACQUIRED
        mock_ingest.return_value = IndustryProfitabilityIngestReport(
            as_of="2025-11-03",
            status=OperationOutcomeChoices.SUCCESS,
            message=("Industry profitability ingest: 1 location(s) updated, 0 failed."),
            results=[],
        )
        result: IndustryProfitabilityIngestReport = (
            scheduled_industry_profitability_ingest()
        )
        assert result == IndustryProfitabilityIngestReport(
            as_of="2025-11-03",
            status=OperationOutcomeChoices.SUCCESS,
            message=("Industry profitability ingest: 1 location(s) updated, 0 failed."),
            results=[],
        )
        mock_ingest.assert_called_once_with()
        mock_release_lock.assert_called_once()

    @freeze_time(time_to_freeze="2025-11-03")
    @patch(target="economic_overview.tasks.try_acquire_redis_lock")
    @patch(target="economic_overview.tasks.ingest_industry_profitability")
    def test_scheduled_industry_profitability_ingest_lock_held(
        self,
        mock_ingest: MagicMock,
        mock_acquire_lock: MagicMock,
    ) -> None:
        """
        GIVEN the Redis lock is already held
        WHEN scheduled_industry_profitability_ingest runs
        THEN ingest is skipped with a locked report
        """
        mock_acquire_lock.return_value = None
        result: IndustryProfitabilityIngestReport = (
            scheduled_industry_profitability_ingest()
        )
        assert result == IndustryProfitabilityIngestReport(
            as_of="2025-11-03",
            status=OperationOutcomeChoices.SKIPPED,
            message="Industry profitability ingest already in progress.",
            results=[],
        )
        mock_ingest.assert_not_called()
