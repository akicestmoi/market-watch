"""Tests for monthly calendar-less publication update."""

from unittest.mock import MagicMock, patch

from django.test import TestCase
from freezegun import freeze_time

from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    PublicationScheduleModeChoices,
)
from economic_overview.services.economic_data.monthly_update import (
    MonthlyUpdateIndicatorResult,
    MonthlyUpdateIndicatorStatus,
    MonthlyUpdateReport,
    MonthlyUpdateRunStatus,
    run_monthly_publication_update,
)


class TestRunMonthlyPublicationUpdate(TestCase):
    """Test cases for 'run_monthly_publication_update'."""

    def setUp(self) -> None:
        """Create one monthly-update indicator."""
        self.indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=9001,
                location=EconomicDataLocationChoices.FR,
                category=EconomicDataCategoryChoices.BUSINESS,
                subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                series_label="Update Indicator",
                full_name="France Update Indicator",
                technical_name="update_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.BANQUE_DE_FRANCE,
                ticker="update_ticker",
                publication_schedule_mode=PublicationScheduleModeChoices.MONTHLY_UPDATE,
            )
        )

    @freeze_time(time_to_freeze="2026-11-11")
    def test_run_monthly_publication_update_skips_when_not_first_of_month(self) -> None:
        """
        GIVEN a mid-month day
        WHEN run_monthly_publication_update is called without force
        THEN the run is skipped with an empty report
        """
        assert run_monthly_publication_update() == MonthlyUpdateReport(
            as_of="2026-11-11",
            status=MonthlyUpdateRunStatus.SKIPPED_NOT_FIRST_OF_MONTH.value,
            message="Skipped: 2026-11-11 is not the first calendar day of the month.",
            checked=0,
            updated=[],
            failed=[],
            results=[],
        )

    @freeze_time(time_to_freeze="2026-11-01")
    @patch(
        target="economic_overview.services.economic_data.monthly_update.ingest_economic_data"
    )
    def test_run_monthly_publication_update_ingests_on_first_of_month(
        self, mock_ingest_latest: MagicMock
    ) -> None:
        """
        GIVEN the first calendar day of the month
        WHEN run_monthly_publication_update is called
        THEN the indicator is ingested and reported as updated
        """
        mock_ingest_latest.return_value = []

        assert run_monthly_publication_update() == MonthlyUpdateReport(
            as_of="2026-11-01",
            status=MonthlyUpdateRunStatus.SUCCESS.value,
            message="Checked 1 indicator(s): 1 updated, 0 failed.",
            checked=1,
            updated=["France Update Indicator"],
            failed=[],
            results=[
                MonthlyUpdateIndicatorResult(
                    name="France Update Indicator",
                    status=MonthlyUpdateIndicatorStatus.SUCCESS.value,
                )
            ],
        )
        mock_ingest_latest.assert_called_once_with(
            indicators=[self.indicator],
            use_frequency_lookback=False,
        )

    @freeze_time(time_to_freeze="2026-11-11")
    @patch(
        target="economic_overview.services.economic_data.monthly_update.ingest_economic_data"
    )
    def test_run_monthly_publication_update_force_reports_failed(
        self, mock_ingest_latest: MagicMock
    ) -> None:
        """
        GIVEN force=True mid-month and ingest fails for the indicator
        WHEN run_monthly_publication_update is called
        THEN the indicator is reported as failed
        """
        mock_ingest_latest.return_value = ["France Update Indicator"]

        assert run_monthly_publication_update(force=True) == MonthlyUpdateReport(
            as_of="2026-11-11",
            status=MonthlyUpdateRunStatus.SUCCESS.value,
            message="Checked 1 indicator(s): 0 updated, 1 failed.",
            checked=1,
            updated=[],
            failed=["France Update Indicator"],
            results=[
                MonthlyUpdateIndicatorResult(
                    name="France Update Indicator",
                    status=MonthlyUpdateIndicatorStatus.FAILED.value,
                )
            ],
        )
