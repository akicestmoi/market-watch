"""Tests for economic indicator query and delete helpers."""

from datetime import UTC, date, datetime, timedelta

from django.db.models.query import QuerySet
from django.test import TestCase

from core.services.calendar import get_local_today
from core.services.orm import convert_query_to_dictionary_list
from core.testing import parse_query_for_testing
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
    ScheduleSyncStatusChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from economic_overview.services.economic_data.indicators import (
    ScheduleNotSyncedIndicator,
    check_economic_indicator_existence,
    delete_economic_data,
    delete_economic_data_update_logs_before_date,
    get_economic_data,
    get_economic_data_update_logs,
    get_economic_indicators_by_names,
    get_economic_indicators_to_update,
    get_schedule_not_synced_indicators,
    identify_not_existing_indicators,
    list_schedule_not_synced_indicators,
)


def _expected_fr_indicator_dict() -> dict[str, object]:
    """Return the ORM dump shape for the default FR test indicator."""
    # Usage of dict: convert_query_to_dictionary_list ORM dump shape.
    return {
        "location": EconomicDataLocationChoices.FR.value,
        "category": EconomicDataCategoryChoices.BUSINESS.value,
        "subcategory": EconomicDataSubcategoryChoices.CONFIDENCE,
        "series_label": "Test Indicator",
        "full_name": "Test Indicator Name",
        "technical_name": "test_indicator",
        "frequency": EconomicPublicationFrequencyChoices.MONTHLY.value,
        "source": EconomicDataSourceChoices.INSEE.value,
        "ticker": "001565530",
        "base_unit": "",
        "base_year": None,
        "base_currency": "",
        "default_mode": "Raw",
        "measure_type": "FLOW",
        "parent_series_label": "",
        "expansion_relation": "",
        "is_hidden": False,
        "publication_schedule_mode": "CALENDAR",
        "schedule_sync_status": "NOT_SYNCED",
        "description": "",
        "source_url": "",
    }


def _expected_jp_indicator_dict() -> dict[str, object]:
    """Return the ORM dump shape for the JP companion test indicator."""
    # Usage of dict: convert_query_to_dictionary_list ORM dump shape.
    return {
        "location": EconomicDataLocationChoices.JP.value,
        "category": EconomicDataCategoryChoices.GOVERNMENT.value,
        "subcategory": EconomicDataSubcategoryChoices.BUDGET,
        "series_label": "Other Indicator",
        "full_name": "Other Indicator Name",
        "technical_name": "other_indicator",
        "frequency": EconomicPublicationFrequencyChoices.MONTHLY.value,
        "source": EconomicDataSourceChoices.JP_CABINET_OFFICE.value,
        "ticker": "001565531",
        "base_unit": "",
        "base_year": None,
        "base_currency": "",
        "default_mode": "Raw",
        "measure_type": "FLOW",
        "parent_series_label": "",
        "expansion_relation": "",
        "is_hidden": False,
        "publication_schedule_mode": "CALENDAR",
        "schedule_sync_status": "NOT_SYNCED",
        "description": "",
        "source_url": "",
    }


def _create_jp_indicator(*, indicator_id: int = 2) -> EconomicIndicatorInformationModel:
    """Create the JP companion indicator used across several tests."""
    return EconomicIndicatorInformationModel.objects.create(
        id=indicator_id,
        location=EconomicDataLocationChoices.JP,
        category=EconomicDataCategoryChoices.GOVERNMENT,
        subcategory=EconomicDataSubcategoryChoices.BUDGET,
        series_label="Other Indicator",
        full_name="Other Indicator Name",
        technical_name="other_indicator",
        frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        source=EconomicDataSourceChoices.JP_CABINET_OFFICE,
        ticker="001565531",
    )


def _create_us_indicator(*, indicator_id: int = 2) -> EconomicIndicatorInformationModel:
    """Create the US companion indicator used across several tests."""
    return EconomicIndicatorInformationModel.objects.create(
        id=indicator_id,
        location=EconomicDataLocationChoices.US,
        category=EconomicDataCategoryChoices.MACROECONOMICS,
        subcategory=EconomicDataSubcategoryChoices.GROWTH,
        series_label="Other Indicator",
        full_name="Other Indicator Name",
        technical_name="other_indicator",
        frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        source=EconomicDataSourceChoices.INSEE,
        ticker="001565531",
    )


class TestEconomicDataIndicators(TestCase):
    """Test cases for economic_data indicator helpers."""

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
        self.period: date = date(year=2024, month=1, day=15)
        self.economic_data: EconomicDataModel = EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=self.period,
            data_value=100.0,
            comment="Test comment",
        )

    def test_get_economic_indicators_by_names_with_names(self) -> None:
        """
        GIVEN existing indicator names
        WHEN getting economic indicators by names
        THEN the correct indicators are returned
        """
        _create_us_indicator()
        result: QuerySet[EconomicIndicatorInformationModel] = (
            get_economic_indicators_by_names(indicator_names=[self.indicator.full_name])
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )

        assert result_dict == [_expected_fr_indicator_dict()]

    def test_get_economic_indicators_by_names_empty_list(self) -> None:
        """
        GIVEN an empty list of indicator names
        WHEN getting economic indicators by names
        THEN all indicators are returned
        """
        _create_jp_indicator()
        result: QuerySet[EconomicIndicatorInformationModel] = (
            get_economic_indicators_by_names(indicator_names=[])
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        assert result_dict == [
            _expected_fr_indicator_dict(),
            _expected_jp_indicator_dict(),
        ]

    def test_get_economic_indicators_by_names_no_match(self) -> None:
        """
        GIVEN non-existent indicator names
        WHEN getting economic indicators by names
        THEN an empty queryset is returned
        """
        result: QuerySet[EconomicIndicatorInformationModel] = (
            get_economic_indicators_by_names(indicator_names=["NonExistent"])
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        assert result_dict == []

    def test_get_economic_indicators_to_update_with_dates(self) -> None:
        """
        GIVEN a publication schedule with dates
        WHEN getting indicators to update
        THEN the correct indicators are returned
        """
        today: date = get_local_today()
        self.indicator.schedule_sync_status = ScheduleSyncStatusChoices.SYNCED
        self.indicator.save(update_fields=["schedule_sync_status"])
        PublicationScheduleModel.objects.create(
            indicator=self.indicator,
            current_publication_date=today + timedelta(days=1),
        )
        new_indicator: EconomicIndicatorInformationModel = _create_us_indicator()
        new_indicator.schedule_sync_status = ScheduleSyncStatusChoices.SYNCED
        new_indicator.save(update_fields=["schedule_sync_status"])
        PublicationScheduleModel.objects.create(
            indicator=new_indicator,
            current_publication_date=today + timedelta(days=3),
        )

        result: QuerySet[EconomicIndicatorInformationModel] = (
            get_economic_indicators_to_update(
                start_date=today, due_before=today + timedelta(days=2)
            )
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        expected_fr_indicator: dict[str, object] = _expected_fr_indicator_dict()
        expected_fr_indicator["schedule_sync_status"] = (
            ScheduleSyncStatusChoices.SYNCED.value
        )
        assert result_dict == [expected_fr_indicator]

    def test_get_economic_indicators_to_update_no_publication_date(self) -> None:
        """
        GIVEN indicators with no publication date
        WHEN getting indicators to update
        THEN indicators that have no publication date are returned
        """
        self.indicator.schedule_sync_status = ScheduleSyncStatusChoices.SYNCED
        self.indicator.save(update_fields=["schedule_sync_status"])
        new_indicator: EconomicIndicatorInformationModel = _create_jp_indicator()
        PublicationScheduleModel.objects.create(
            indicator=new_indicator,
            current_publication_date=None,
        )

        result: QuerySet[EconomicIndicatorInformationModel] = (
            get_economic_indicators_to_update()
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        assert result_dict == [_expected_jp_indicator_dict()]

    def test_get_economic_indicators_to_update_excludes_future_not_synced(
        self,
    ) -> None:
        """
        GIVEN a synced overdue indicator and a not-synced indicator outside the window
        WHEN getting indicators to update for that window
        THEN only the overdue indicator is returned for data ingest
        """
        today: date = get_local_today()
        self.indicator.schedule_sync_status = ScheduleSyncStatusChoices.SYNCED
        self.indicator.save(update_fields=["schedule_sync_status"])
        PublicationScheduleModel.objects.create(
            indicator=self.indicator,
            current_publication_date=today - timedelta(days=1),
        )
        not_synced_indicator: EconomicIndicatorInformationModel = _create_us_indicator()
        PublicationScheduleModel.objects.create(
            indicator=not_synced_indicator,
            current_publication_date=today + timedelta(days=10),
        )

        result: QuerySet[EconomicIndicatorInformationModel] = (
            get_economic_indicators_to_update(
                start_date=today - timedelta(days=2),
                due_before=today,
            )
        )
        result_names: list[str] = [indicator.full_name for indicator in result]
        assert result_names == [self.indicator.full_name]

    def test_get_schedule_not_synced_indicators(self) -> None:
        """
        GIVEN one synced and one not-synced indicator
        WHEN getting schedule-not-synced indicators
        THEN only the not-synced indicator is returned
        """
        self.indicator.schedule_sync_status = ScheduleSyncStatusChoices.SYNCED
        self.indicator.save(update_fields=["schedule_sync_status"])
        not_synced_indicator: EconomicIndicatorInformationModel = _create_us_indicator()

        result: QuerySet[EconomicIndicatorInformationModel] = (
            get_schedule_not_synced_indicators()
        )
        result_names: list[str] = [indicator.full_name for indicator in result]
        assert result_names == [not_synced_indicator.full_name]

    def test_list_schedule_not_synced_indicators(self) -> None:
        """
        GIVEN visible and hidden not-synced indicators plus one synced indicator
        WHEN listing schedule-not-synced indicators
        THEN both not-synced indicators are returned, including the hidden one
        """
        past_publication: datetime = datetime(
            year=2026, month=12, day=1, hour=15, minute=0, tzinfo=UTC
        )
        PublicationScheduleModel.objects.create(
            indicator=self.indicator,
            current_publication_date=past_publication,
            next_publication_date=None,
        )
        hidden_indicator: EconomicIndicatorInformationModel = _create_jp_indicator()
        hidden_indicator.is_hidden = True
        hidden_indicator.save(update_fields=["is_hidden"])
        PublicationScheduleModel.objects.create(
            indicator=hidden_indicator,
            current_publication_date=None,
            next_publication_date=None,
        )
        synced_indicator: EconomicIndicatorInformationModel = _create_us_indicator(
            indicator_id=3
        )
        synced_indicator.schedule_sync_status = ScheduleSyncStatusChoices.SYNCED
        synced_indicator.save(update_fields=["schedule_sync_status"])

        result: list[ScheduleNotSyncedIndicator] = list_schedule_not_synced_indicators()

        assert result == [
            ScheduleNotSyncedIndicator(
                full_name="Other Indicator Name",
                location=EconomicDataLocationChoices.JP.value,
                source=EconomicDataSourceChoices.JP_CABINET_OFFICE.value,
                is_hidden=True,
                schedule_sync_status=ScheduleSyncStatusChoices.NOT_SYNCED.value,
                current_publication_date=None,
                next_publication_date=None,
            ),
            ScheduleNotSyncedIndicator(
                full_name="Test Indicator Name",
                location=EconomicDataLocationChoices.FR.value,
                source=EconomicDataSourceChoices.INSEE.value,
                is_hidden=False,
                schedule_sync_status=ScheduleSyncStatusChoices.NOT_SYNCED.value,
                current_publication_date=past_publication.isoformat(),
                next_publication_date=None,
            ),
        ]

    def test_check_economic_indicator_existence_true(self) -> None:
        """
        GIVEN an existing indicator name
        WHEN checking if it exists
        THEN True is returned
        """
        result: bool = check_economic_indicator_existence(
            indicator_name=self.indicator.full_name
        )

        assert result is True

    def test_check_economic_indicator_existence_false(self) -> None:
        """
        GIVEN a non-existent indicator name
        WHEN checking if it exists
        THEN False is returned
        """
        result: bool = check_economic_indicator_existence(indicator_name="NonExistent")

        assert result is False

    def test_identify_not_existing_indicators_all_exist(self) -> None:
        """
        GIVEN a list of existing indicator names
        WHEN identifying not existing indicators
        THEN an empty list is returned
        """
        result: list[str] = identify_not_existing_indicators(
            indicator_names=[self.indicator.full_name]
        )

        assert result == []

    def test_identify_not_existing_indicators_some_not_exist(self) -> None:
        """
        GIVEN a list with some non-existent indicator names
        WHEN identifying not existing indicators
        THEN only non-existent names are returned
        """
        result: list[str] = identify_not_existing_indicators(
            indicator_names=[self.indicator.full_name, "NonExistent1", "NonExistent2"]
        )

        assert result == ["NonExistent1", "NonExistent2"]

    def test_get_economic_data_with_indicator_names(self) -> None:
        """
        GIVEN existing economic data and indicator names
        WHEN getting economic data
        THEN the correct data is returned
        """
        new_indicator: EconomicIndicatorInformationModel = _create_jp_indicator()
        EconomicDataModel.objects.create(
            indicator=new_indicator,
            period=self.period,
            data_value=200.0,
            comment="Other comment",
        )
        result: QuerySet[EconomicDataModel] = get_economic_data(
            indicator_names=[self.indicator.full_name]
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": self.period,
                "data_value": 100.0,
                "comment": "Test comment",
            }
        ]

    def test_get_economic_data_with_period(self) -> None:
        """
        GIVEN existing economic data and a period
        WHEN getting economic data
        THEN the correct data for that period is returned
        """
        other_period: date = date(year=2024, month=2, day=15)
        EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=other_period,
            data_value=200.0,
        )

        result: QuerySet[EconomicDataModel] = get_economic_data(
            period=self.period.isoformat()
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": self.period,
                "data_value": 100.0,
                "comment": "Test comment",
            }
        ]

    def test_get_economic_data_with_indicator_names_and_period(self) -> None:
        """
        GIVEN existing economic data, indicator names, and a period
        WHEN getting economic data
        THEN the correct filtered data is returned
        """
        other_indicator: EconomicIndicatorInformationModel = _create_us_indicator()
        EconomicDataModel.objects.create(
            indicator=other_indicator,
            period=self.period,
            data_value=300.0,
        )

        result: QuerySet[EconomicDataModel] = get_economic_data(
            indicator_names=[self.indicator.full_name],
            period=self.period.isoformat(),
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": self.period,
                "data_value": 100.0,
                "comment": "Test comment",
            }
        ]

    def test_get_economic_data_no_filters(self) -> None:
        """
        GIVEN existing economic data
        WHEN getting economic data without filters
        THEN all data is returned
        """
        new_indicator: EconomicIndicatorInformationModel = _create_jp_indicator()
        EconomicDataModel.objects.create(
            indicator=new_indicator,
            period=self.period,
            data_value=200.0,
            comment="Other comment",
        )

        result: QuerySet[EconomicDataModel] = get_economic_data()
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        assert result_dict == [
            {
                "indicator_id": self.indicator.id,
                "period": self.period,
                "data_value": 100.0,
                "comment": "Test comment",
            },
            {
                "indicator_id": new_indicator.id,
                "period": self.period,
                "data_value": 200.0,
                "comment": "Other comment",
            },
        ]

    def test_delete_economic_data_by_ids(self) -> None:
        """
        GIVEN existing economic data
        WHEN deleting economic data by IDs
        THEN the specified data is deleted
        """
        deleted_count: int = delete_economic_data(ids=[self.economic_data.pk])

        assert deleted_count == 1
        result: QuerySet[EconomicDataModel] = get_economic_data(
            indicator_names=[self.indicator.full_name]
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        assert result_dict == []

    def test_delete_economic_data_by_ids_multiple(self) -> None:
        """
        GIVEN existing economic data for multiple periods
        WHEN deleting economic data by multiple IDs
        THEN all specified data is deleted
        """
        other_period: date = date(year=2024, month=2, day=15)
        other_data: EconomicDataModel = EconomicDataModel.objects.create(
            indicator=self.indicator,
            period=other_period,
            data_value=200.0,
        )

        deleted_count: int = delete_economic_data(
            ids=[self.economic_data.pk, other_data.pk]
        )

        assert deleted_count == 2
        result: QuerySet[EconomicDataModel] = get_economic_data(
            indicator_names=[self.indicator.full_name]
        )
        result_dict: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=result
        )
        assert result_dict == []

    def test_delete_economic_data_update_logs_before_date(self) -> None:
        """
        GIVEN economic data update logs with different dates
        WHEN delete_economic_data_update_logs_before_date is called with a cutoff date
        THEN logs before the cutoff date should be deleted
        """
        cutoff_date: date = date(year=2024, month=1, day=10)

        log_before: EconomicDataUpdateLogModel = (
            EconomicDataUpdateLogModel.objects.create(
                economic_data=self.economic_data,
                logs="Log before cutoff",
            )
        )
        log_before.date_added = datetime(
            year=2024, month=1, day=5, hour=12, minute=0, second=0
        )
        log_before.save()

        log_after: EconomicDataUpdateLogModel = (
            EconomicDataUpdateLogModel.objects.create(
                economic_data=self.economic_data,
                logs="Log after cutoff",
            )
        )
        log_after.date_added = datetime(
            year=2024, month=1, day=15, hour=12, minute=0, second=0
        )
        log_after.save()

        delete_economic_data_update_logs_before_date(logs_date=cutoff_date)

        result: QuerySet[EconomicDataUpdateLogModel] = (
            EconomicDataUpdateLogModel.objects.all()
        )
        assert parse_query_for_testing(queryset=result) == [
            {
                "economic_data_id": self.economic_data.pk,
                "logs": "Log after cutoff",
            }
        ]

    def test_delete_economic_data_update_logs_before_date_no_logs(self) -> None:
        """
        GIVEN no economic data update logs exist
        WHEN delete_economic_data_update_logs_before_date is called
        THEN no error should occur
        """
        cutoff_date: date = date(year=2024, month=1, day=10)
        EconomicDataUpdateLogModel.objects.all().delete()

        delete_economic_data_update_logs_before_date(logs_date=cutoff_date)

        assert EconomicDataUpdateLogModel.objects.count() == 0

    def test_get_economic_data_update_logs_filters_by_ticker(self) -> None:
        """
        GIVEN update logs for one indicator ticker
        WHEN get_economic_data_update_logs is called with that ticker
        THEN only those logs are returned newest-first
        """
        EconomicDataUpdateLogModel.objects.create(
            economic_data=self.economic_data,
            logs="Updated data_value from 1.0 to 2.0.",
        )
        result: list[EconomicDataUpdateLogModel] = get_economic_data_update_logs(
            ticker=self.indicator.ticker
        )
        assert [
            {
                "economic_data_id": log.economic_data.pk,
                "logs": log.logs,
            }
            for log in result
        ] == [
            {
                "economic_data_id": self.economic_data.pk,
                "logs": "Updated data_value from 1.0 to 2.0.",
            }
        ]
