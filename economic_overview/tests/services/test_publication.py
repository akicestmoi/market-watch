"""Tests for publication schedule services."""

from datetime import date, datetime, timedelta
from unittest.mock import MagicMock, Mock, patch

from django.db.models import QuerySet
from django.test import TestCase
from django.utils import timezone as django_timezone

from core.services.calendar import get_local_today
from core.services.orm import convert_query_to_dictionary_list
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    ScheduleSyncStatusChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from economic_overview.services.economic_data.indicators import (
    get_publication_schedules_for_dates,
)
from economic_overview.services.publication import update_publication_schedules


class TestPublicationServices(TestCase):
    """Test cases for publication functions."""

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
        self.schedule: PublicationScheduleModel = (
            PublicationScheduleModel.objects.create(
                indicator=self.indicator,
                previous_publication_date=None,
                current_publication_date=None,
                next_publication_date=None,
            )
        )

    @patch(
        target="economic_overview.services.publication.PUBLICATION_SOURCE_MAP",
        new_callable=dict,
    )
    def test_update_publication_schedules_success(
        self, mock_publication_source_map: MagicMock
    ) -> None:
        """
        GIVEN an indicator with a publication function
        WHEN updating publication schedules
        THEN the schedule is updated
        """
        next_date1: datetime = django_timezone.now() + timedelta(days=1)
        next_date2: datetime = django_timezone.now() + timedelta(days=2)
        mock_publication_function: Mock = Mock()
        mock_publication_function.return_value = [next_date1, next_date2]
        mock_publication_source_map[EconomicDataSourceChoices.INSEE] = (
            mock_publication_function
        )

        result: list[str] = update_publication_schedules(indicators=[self.indicator])

        assert result == []
        self.schedule.refresh_from_db()
        assert self.schedule.convert_to_dict() == {
            "indicator_id": self.indicator.id,
            "previous_publication_date": None,
            "current_publication_date": next_date1,
            "next_publication_date": next_date2,
        }
        self.indicator.refresh_from_db()
        assert (
            self.indicator.schedule_sync_status
            == ScheduleSyncStatusChoices.SYNCED.value
        )

    @patch(
        target="economic_overview.services.publication.PUBLICATION_SOURCE_MAP",
        new_callable=dict,
    )
    def test_update_publication_schedules_future_date_not_reached(
        self, mock_publication_source_map: MagicMock
    ) -> None:
        """
        GIVEN an indicator with a current publication date in the future
        WHEN updating publication schedules
        THEN the schedule is not updated
        """
        future_date: datetime = django_timezone.now() + timedelta(days=5)
        self.schedule.current_publication_date = future_date
        self.schedule.save()

        next_date1: datetime = django_timezone.now() + timedelta(days=1)
        next_date2: datetime = django_timezone.now() + timedelta(days=2)
        mock_publication_function: Mock = Mock()
        mock_publication_function.return_value = [next_date1, next_date2]
        mock_publication_source_map[EconomicDataSourceChoices.INSEE] = (
            mock_publication_function
        )

        result: list[str] = update_publication_schedules(indicators=[self.indicator])

        assert result == [self.indicator.full_name]
        self.schedule.refresh_from_db()
        assert self.schedule.convert_to_dict() == {
            "indicator_id": self.indicator.id,
            "previous_publication_date": None,
            "current_publication_date": future_date,
            "next_publication_date": None,
        }
        self.indicator.refresh_from_db()
        assert (
            self.indicator.schedule_sync_status
            == ScheduleSyncStatusChoices.SYNCED.value
        )

    @patch(
        target="economic_overview.services.publication.PUBLICATION_SOURCE_MAP",
        new_callable=dict,
    )
    def test_update_publication_schedules_past_date(
        self, mock_publication_source_map: MagicMock
    ) -> None:
        """
        GIVEN an indicator with a current publication date in the past
        WHEN updating publication schedules
        THEN the schedule is updated
        """
        past_date: datetime = django_timezone.now() - timedelta(days=5)
        self.schedule.current_publication_date = past_date
        self.schedule.save()

        next_date1: datetime = django_timezone.now() + timedelta(days=1)
        next_date2: datetime = django_timezone.now() + timedelta(days=2)
        mock_publication_function: Mock = Mock()
        mock_publication_function.return_value = [next_date1, next_date2]
        mock_publication_source_map[EconomicDataSourceChoices.INSEE] = (
            mock_publication_function
        )

        result: list[str] = update_publication_schedules(indicators=[self.indicator])

        assert result == []
        self.schedule.refresh_from_db()
        assert self.schedule.convert_to_dict() == {
            "indicator_id": self.indicator.id,
            "previous_publication_date": past_date,
            "current_publication_date": next_date1,
            "next_publication_date": next_date2,
        }

    @patch(
        target="economic_overview.services.publication.PUBLICATION_SOURCE_MAP",
        new_callable=dict,
    )
    def test_update_publication_schedules_no_publication_function(
        self, mock_publication_source_map: MagicMock
    ) -> None:
        """
        GIVEN an indicator with no publication function
        WHEN updating publication schedules
        THEN the indicator is reported as not updated (batch continues)
        """
        indicator_no_source: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=2,
                location=EconomicDataLocationChoices.JP,
                category=EconomicDataCategoryChoices.GOVERNMENT,
                subcategory=EconomicDataSubcategoryChoices.BUDGET,
                series_label="Test Indicator",
                full_name="JP Indicator Name",
                technical_name="test_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.JP_CABINET_OFFICE,
                ticker="001565531",
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=indicator_no_source,
            previous_publication_date=None,
            current_publication_date=None,
            next_publication_date=None,
        )
        result: list[str] = update_publication_schedules(
            indicators=[indicator_no_source]
        )

        assert result == [indicator_no_source.full_name]
        indicator_no_source.refresh_from_db()
        assert (
            indicator_no_source.schedule_sync_status
            == ScheduleSyncStatusChoices.NOT_SYNCED.value
        )

    @patch(
        target="economic_overview.services.publication.PUBLICATION_SOURCE_MAP",
        new_callable=dict,
    )
    def test_update_publication_schedules_single_upcoming_date(
        self, mock_publication_source_map: MagicMock
    ) -> None:
        """
        GIVEN INSEE returns only one upcoming embargo (e.g. ILO unemployment)
        WHEN updating publication schedules
        THEN current is set and next is null (no IndexError)
        """
        next_date: datetime = django_timezone.now() + timedelta(days=1)
        mock_publication_function: Mock = Mock()
        mock_publication_function.return_value = [next_date]
        mock_publication_source_map[EconomicDataSourceChoices.INSEE] = (
            mock_publication_function
        )

        result: list[str] = update_publication_schedules(indicators=[self.indicator])

        assert result == []
        self.schedule.refresh_from_db()
        assert self.schedule.convert_to_dict() == {
            "indicator_id": self.indicator.id,
            "previous_publication_date": None,
            "current_publication_date": next_date,
            "next_publication_date": None,
        }

    def test_get_publication_schedules_for_dates_with_dates(self) -> None:
        """
        GIVEN publication schedules with dates
        WHEN getting schedules for a date range
        THEN the correct schedules are returned
        """
        start_date: date = get_local_today()
        due_before: date = get_local_today() + timedelta(days=10)
        schedule_date: datetime = django_timezone.now() + timedelta(days=5)
        out_of_range_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=3,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Out Of Range",
                full_name="Out Of Range Indicator",
                technical_name="out_of_range",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="OOR",
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=out_of_range_indicator,
            previous_publication_date=None,
            current_publication_date=django_timezone.now() + timedelta(days=-1),
            next_publication_date=None,
        )

        self.schedule.current_publication_date = schedule_date
        self.schedule.save()

        result: QuerySet[PublicationScheduleModel] = (
            get_publication_schedules_for_dates(
                start_date=start_date, due_before=due_before
            )
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result, remove_specific_fields=["date_added", "last_modified"]
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "previous_publication_date": None,
                "current_publication_date": schedule_date,
                "next_publication_date": None,
            }
        ]

    def test_get_publication_schedules_for_dates_start_date_only(self) -> None:
        """
        GIVEN publication schedules with dates
        WHEN getting schedules with only start date
        THEN schedules on or after start date are returned
        """
        start_date: date = get_local_today()
        schedule_date: datetime = django_timezone.now() + timedelta(days=5)
        before_start_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=4,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="Before Start",
                full_name="Before Start Indicator",
                technical_name="before_start",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="BEFORE",
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=before_start_indicator,
            previous_publication_date=None,
            current_publication_date=django_timezone.now() + timedelta(days=-1),
            next_publication_date=None,
        )
        new_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=2,
                location=EconomicDataLocationChoices.JP,
                category=EconomicDataCategoryChoices.GOVERNMENT,
                subcategory=EconomicDataSubcategoryChoices.BUDGET,
                series_label="Test Indicator",
                full_name="Test Indicator Name",
                technical_name="test_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.JP_CABINET_OFFICE,
                ticker="001565531",
            )
        )
        new_date: datetime = django_timezone.now() + timedelta(days=50)
        PublicationScheduleModel.objects.create(
            indicator=new_indicator,
            previous_publication_date=None,
            current_publication_date=new_date,
            next_publication_date=None,
        )

        self.schedule.current_publication_date = schedule_date
        self.schedule.save()

        result: QuerySet[PublicationScheduleModel] = (
            get_publication_schedules_for_dates(start_date=start_date)
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result, remove_specific_fields=["date_added", "last_modified"]
        )
        assert result_dict == [
            {
                "indicator_id": new_indicator.id,
                "previous_publication_date": None,
                "current_publication_date": new_date,
                "next_publication_date": None,
            },
            {
                "indicator_id": self.indicator.id,
                "previous_publication_date": None,
                "current_publication_date": schedule_date,
                "next_publication_date": None,
            },
        ]

    def test_get_publication_schedules_for_dates_due_before_only(self) -> None:
        """
        GIVEN publication schedules with dates
        WHEN getting schedules with only due_before
        THEN schedules before due_before are returned
        """
        due_before: date = get_local_today() + timedelta(days=10)
        schedule_date: datetime = django_timezone.now() + timedelta(days=5)
        after_due_before_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=5,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="After Due Before",
                full_name="After Due Before Indicator",
                technical_name="after_due_before",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="AFTER",
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=after_due_before_indicator,
            previous_publication_date=None,
            current_publication_date=django_timezone.now() + timedelta(days=11),
            next_publication_date=None,
        )
        new_indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=2,
                location=EconomicDataLocationChoices.JP,
                category=EconomicDataCategoryChoices.GOVERNMENT,
                subcategory=EconomicDataSubcategoryChoices.BUDGET,
                series_label="Test Indicator",
                full_name="Test Indicator Name",
                technical_name="test_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.JP_CABINET_OFFICE,
                ticker="001565531",
            )
        )
        new_date: datetime = django_timezone.now() + timedelta(days=-50)
        PublicationScheduleModel.objects.create(
            indicator=new_indicator,
            previous_publication_date=None,
            current_publication_date=new_date,
            next_publication_date=None,
        )

        self.schedule.current_publication_date = schedule_date
        self.schedule.save()

        result: QuerySet[PublicationScheduleModel] = (
            get_publication_schedules_for_dates(due_before=due_before)
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result, remove_specific_fields=["date_added", "last_modified"]
        )

        assert result_dict == [
            {
                "indicator_id": new_indicator.id,
                "previous_publication_date": None,
                "current_publication_date": new_date,
                "next_publication_date": None,
            },
            {
                "indicator_id": self.indicator.id,
                "previous_publication_date": None,
                "current_publication_date": schedule_date,
                "next_publication_date": None,
            },
        ]

    def test_get_publication_schedules_for_dates_no_filters(self) -> None:
        """
        GIVEN publication schedules
        WHEN getting schedules without date filters
        THEN all schedules are returned
        """
        schedule_date: datetime = django_timezone.now() + timedelta(days=5)
        self.schedule.current_publication_date = schedule_date
        self.schedule.save()
        result: QuerySet[PublicationScheduleModel] = (
            get_publication_schedules_for_dates()
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result, remove_specific_fields=["date_added", "last_modified"]
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "previous_publication_date": None,
                "current_publication_date": schedule_date,
                "next_publication_date": None,
            },
        ]

    def test_get_publication_schedules_for_dates_out_of_range(self) -> None:
        """
        GIVEN publication schedules with dates
        WHEN getting schedules for a date range that doesn't include them
        THEN no schedules are returned
        """
        start_date: date = get_local_today() + timedelta(days=20)
        due_before: date = get_local_today() + timedelta(days=30)
        schedule_date: datetime = django_timezone.now() + timedelta(days=5)

        self.schedule.current_publication_date = schedule_date
        self.schedule.save()

        result: QuerySet[PublicationScheduleModel] = (
            get_publication_schedules_for_dates(
                start_date=start_date, due_before=due_before
            )
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        assert result_dict == []
