"""Tests for economic recap views."""

import json
from datetime import UTC, date, datetime
from typing import TypedDict

from django.test import Client, TestCase
from freezegun import freeze_time

from core.models import LocationChoices
from core.testing import DjangoTemplateTestResponse
from data_visualization.services.cache import (
    VisualizationPageCacheName,
    bump_visualization_page_cache,
)
from data_visualization.services.economic_recap.table_content.annual_gdp_growth import (
    EconomicRecapTimeSeriesValue,
)
from data_visualization.services.economic_recap.table_content.table_lines import (
    EconomicRecapItem,
)
from data_visualization.services.economic_recap.table_structure import (
    EconomicRecapCategoryGroup,
    EconomicRecapSubcategoryGroup,
)
from economic_overview.models.common import (
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
    IndicatorMeasureTypeChoices,
)
from economic_overview.models.publication import PublicationScheduleModel


class _EconomicRecapMonthChoice(TypedDict):
    """One month option in the economic recap as-of dropdown."""

    value: int
    label: str


class _ExpectedAsOfLatestContext(TypedDict):
    """Default as-of template context for the economic recap page."""

    as_of_years: list[int]
    as_of_year: int | None
    as_of_quarter: int | None
    as_of_month: int | None
    as_of_month_display: int | None
    as_of_month_choices: list[_EconomicRecapMonthChoice]
    as_of_end_date: str | None
    as_of_query: str
    as_of_available_years: list[int]
    as_of_available_quarters: list[int]
    as_of_available_months: list[int]
    comparison: str
    as_of_json: str


_EXPECTED_REGIONS: list[str] = ["US", "FR", "JP"]
_EXPECTED_LOCATIONS: list[str] = ["US"]
_EXPECTED_AS_OF_YEARS: list[int] = list(range(2025, 2009, -1))
_EXPECTED_AS_OF_MONTH_CHOICES: list[_EconomicRecapMonthChoice] = [
    _EconomicRecapMonthChoice(value=month, label=label)
    for month, label in enumerate(
        [
            "Jan",
            "Feb",
            "Mar",
            "Apr",
            "May",
            "Jun",
            "Jul",
            "Aug",
            "Sep",
            "Oct",
            "Nov",
            "Dec",
        ],
        start=1,
    )
]
_EXPECTED_AS_OF_LATEST: _ExpectedAsOfLatestContext = _ExpectedAsOfLatestContext(
    as_of_years=_EXPECTED_AS_OF_YEARS,
    as_of_year=None,
    as_of_quarter=None,
    as_of_month=None,
    as_of_month_display=None,
    as_of_month_choices=_EXPECTED_AS_OF_MONTH_CHOICES,
    as_of_end_date=None,
    as_of_query="",
    as_of_available_years=[2025],
    as_of_available_quarters=[],
    as_of_available_months=[],
    comparison="Latest",
    as_of_json=json.dumps(
        obj={
            "year": None,
            "quarter": None,
            "month": None,
            "month_display": None,
            "end_date": None,
            "comparison": "Latest",
            "available_years": [2025],
            "available_quarters": [],
            "available_months": [],
            # json.dumps stringifies object keys.
            "quarter_end_month_by_quarter": {
                "1": 3,
                "2": 6,
                "3": 9,
                "4": 12,
            },
        }
    ),
)
_EXPECTED_ECONOMIC_DATA: list[EconomicRecapCategoryGroup] = [
    EconomicRecapCategoryGroup(
        category=EconomicDataCategoryChoices.MACROECONOMICS,
        indicator_row_count=2,
        subcategories=[
            EconomicRecapSubcategoryGroup(
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                indicator_row_count=2,
                entries=[
                    EconomicRecapItem(
                        category=EconomicDataCategoryChoices.MACROECONOMICS,
                        subcategory=EconomicDataSubcategoryChoices.GROWTH,
                        location=LocationChoices.US,
                        name="US Indicator",
                        display_name="US Indicator",
                        frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                        source=EconomicDataSourceChoices.INSEE,
                        technical_name="us_indicator",
                        description="",
                        source_url="",
                        measure_type=IndicatorMeasureTypeChoices.FLOW,
                        is_annualized=False,
                        is_seasonally_adjusted=True,
                        price_basis=None,
                        parent_series_label="",
                        expansion_relation="",
                        base_year=None,
                        base_unit=None,
                        base_currency=None,
                        default_mode=IndicatorDisplayModeChoices.RAW,
                        supports_vs_gdp=False,
                        current=115.0,
                        previous=100.0,
                        change=15.0,
                        period="Jul.25",
                        time_series=[
                            EconomicRecapTimeSeriesValue(
                                period="Jun.25",
                                period_date="2025-06-15",
                                value=100.0,
                            ),
                            EconomicRecapTimeSeriesValue(
                                period="Jul.25",
                                period_date="2025-07-15",
                                value=115.0,
                            ),
                        ],
                    ),
                    EconomicRecapItem(
                        category=EconomicDataCategoryChoices.MACROECONOMICS,
                        subcategory=EconomicDataSubcategoryChoices.GROWTH,
                        location=LocationChoices.US,
                        name="Second US Indicator",
                        display_name="Second US Indicator",
                        frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                        source=EconomicDataSourceChoices.INSEE,
                        technical_name="second_us_indicator",
                        description="",
                        source_url="",
                        measure_type=IndicatorMeasureTypeChoices.FLOW,
                        is_annualized=False,
                        is_seasonally_adjusted=True,
                        price_basis=None,
                        parent_series_label="",
                        expansion_relation="",
                        base_year=None,
                        base_unit=None,
                        base_currency=None,
                        default_mode=IndicatorDisplayModeChoices.RAW,
                        supports_vs_gdp=False,
                        current=None,
                        previous=None,
                        change=None,
                        period=None,
                        time_series=[],
                    ),
                ],
            )
        ],
    )
]


class TestEconomicRecapView(TestCase):
    """Test cases for economic_recap_view."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        bump_visualization_page_cache(
            cache_name=VisualizationPageCacheName.ECONOMIC_DATA_DISPLAY
        )
        EconomicDataModel.objects.all().delete()
        EconomicIndicatorInformationModel.objects.all().delete()
        self.client: Client = Client()
        self.base_url: str = "/economic-recap/"
        self.indicator_us: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=1,
                location=LocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="US Indicator",
                full_name="US Indicator Name",
                technical_name="us_indicator",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="001565531",
            )
        )
        EconomicIndicatorInformationModel.objects.create(
            id=2,
            location=LocationChoices.US,
            category=EconomicDataCategoryChoices.MACROECONOMICS,
            subcategory=EconomicDataSubcategoryChoices.GROWTH,
            series_label="Second US Indicator",
            full_name="Second US Indicator Name",
            technical_name="second_us_indicator",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
            source=EconomicDataSourceChoices.INSEE,
            ticker="001565531",
        )
        self.indicator_fr: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=3,
                location=LocationChoices.FR,
                category=EconomicDataCategoryChoices.BUSINESS,
                subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                series_label="FR Indicator",
                full_name="FR Indicator Name",
                technical_name="fr_indicator",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="001565530",
            )
        )
        self.indicator_jp: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=4,
                location=LocationChoices.JP,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="JP Indicator",
                full_name="JP Indicator Name",
                technical_name="jp_indicator",
                frequency=EconomicPublicationFrequencyChoices.ANNUAL,
                source=EconomicDataSourceChoices.JP_CABINET_OFFICE,
                ticker="001565532",
            )
        )
        past_period: date = date(year=2024, month=6, day=15)
        first_period: date = date(year=2025, month=6, day=15)
        second_period: date = date(year=2025, month=7, day=15)
        EconomicDataModel.objects.create(
            indicator=self.indicator_us,
            period=first_period,
            data_value=100.0,
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator_us,
            period=second_period,
            data_value=115.0,
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator_fr,
            period=past_period,
            data_value=180.0,
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator_fr,
            period=first_period,
            data_value=200.0,
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator_fr,
            period=second_period,
            data_value=210.0,
        )
        EconomicDataModel.objects.create(
            indicator=self.indicator_jp,
            period=first_period,
            data_value=55.0,
        )
        PublicationScheduleModel.objects.create(
            indicator=self.indicator_fr,
            current_publication_date=datetime(
                year=2025, month=6, day=15, hour=0, minute=0, second=0, tzinfo=UTC
            ),
            next_publication_date=None,
        )
        PublicationScheduleModel.objects.create(
            indicator=self.indicator_us,
            current_publication_date=datetime(
                year=2025, month=7, day=15, hour=0, minute=0, second=0, tzinfo=UTC
            ),
            next_publication_date=datetime(
                year=2025, month=8, day=14, hour=0, minute=0, second=0, tzinfo=UTC
            ),
        )

    @freeze_time(time_to_freeze="2025-07-01")
    def test_economic_recap_view_success(self) -> None:
        """
        GIVEN economic data services
        WHEN accessing economic recap view
        THEN the view renders successfully with the default US region
        """
        response: DjangoTemplateTestResponse = self.client.get(path=self.base_url)

        assert response.status_code == 200
        assert {
            "regions": response.context["regions"],
            "selected_region": response.context["selected_region"],
            "locations": response.context["locations"],
            "economic_data": response.context["economic_data"],
            "economic_data_json": response.context["economic_data_json"],
            "nominal_gdp_json": response.context["nominal_gdp_json"],
            "locations_json": response.context["locations_json"],
            "as_of_years": response.context["as_of_years"],
            "as_of_year": response.context["as_of_year"],
            "as_of_quarter": response.context["as_of_quarter"],
            "as_of_month": response.context["as_of_month"],
            "as_of_month_display": response.context["as_of_month_display"],
            "as_of_month_choices": response.context["as_of_month_choices"],
            "as_of_end_date": response.context["as_of_end_date"],
            "as_of_query": response.context["as_of_query"],
            "as_of_available_years": response.context["as_of_available_years"],
            "as_of_available_quarters": response.context["as_of_available_quarters"],
            "as_of_available_months": response.context["as_of_available_months"],
            "comparison": response.context["comparison"],
            "as_of_json": response.context["as_of_json"],
        } == {
            "regions": _EXPECTED_REGIONS,
            "selected_region": "US",
            "locations": _EXPECTED_LOCATIONS,
            "economic_data": _EXPECTED_ECONOMIC_DATA,
            "economic_data_json": json.dumps(obj=_EXPECTED_ECONOMIC_DATA, default=str),
            "nominal_gdp_json": json.dumps(obj=[], default=str),
            "locations_json": json.dumps(obj=_EXPECTED_LOCATIONS),
            **_EXPECTED_AS_OF_LATEST,
        }
        assert "upcoming_events" not in response.context

    @freeze_time(time_to_freeze="2025-07-01")
    def test_economic_recap_view_region_query(self) -> None:
        """
        GIVEN economic data for FR
        WHEN accessing economic recap with region=FR
        THEN only the France region payload is returned
        """
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data={"region": "FR"}
        )

        assert response.status_code == 200
        expected_economic_data: list[EconomicRecapCategoryGroup] = [
            EconomicRecapCategoryGroup(
                category=EconomicDataCategoryChoices.BUSINESS,
                indicator_row_count=1,
                subcategories=[
                    EconomicRecapSubcategoryGroup(
                        subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                        indicator_row_count=1,
                        entries=[
                            EconomicRecapItem(
                                category=EconomicDataCategoryChoices.BUSINESS,
                                subcategory=EconomicDataSubcategoryChoices.CONFIDENCE,
                                location=LocationChoices.FR,
                                name="FR Indicator",
                                display_name="FR Indicator",
                                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                                source=EconomicDataSourceChoices.INSEE,
                                technical_name="fr_indicator",
                                description="",
                                source_url="",
                                measure_type=IndicatorMeasureTypeChoices.FLOW,
                                is_annualized=False,
                                is_seasonally_adjusted=True,
                                price_basis=None,
                                parent_series_label="",
                                expansion_relation="",
                                base_year=None,
                                base_unit=None,
                                base_currency=None,
                                default_mode=IndicatorDisplayModeChoices.RAW,
                                supports_vs_gdp=False,
                                current=210.0,
                                previous=200.0,
                                change=10.0,
                                period="25Q3",
                                time_series=[
                                    EconomicRecapTimeSeriesValue(
                                        period="24Q2",
                                        period_date="2024-06-15",
                                        value=180.0,
                                    ),
                                    EconomicRecapTimeSeriesValue(
                                        period="25Q2",
                                        period_date="2025-06-15",
                                        value=200.0,
                                    ),
                                    EconomicRecapTimeSeriesValue(
                                        period="25Q3",
                                        period_date="2025-07-15",
                                        value=210.0,
                                    ),
                                ],
                            )
                        ],
                    )
                ],
            )
        ]
        assert {
            "selected_region": response.context["selected_region"],
            "locations": response.context["locations"],
            "economic_data": response.context["economic_data"],
        } == {
            "selected_region": "FR",
            "locations": ["FR"],
            "economic_data": expected_economic_data,
        }

    @freeze_time(time_to_freeze="2025-07-01")
    def test_economic_recap_view_unknown_region_falls_back_to_default(self) -> None:
        """
        GIVEN an unknown region query value
        WHEN accessing economic recap
        THEN the default US region is used
        """
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url, data={"region": "ZZ"}
        )

        assert response.status_code == 200
        assert {
            "selected_region": response.context["selected_region"],
            "locations": response.context["locations"],
            "economic_data": response.context["economic_data"],
        } == {
            "selected_region": "US",
            "locations": _EXPECTED_LOCATIONS,
            "economic_data": _EXPECTED_ECONOMIC_DATA,
        }

    @freeze_time(time_to_freeze="2025-08-01")
    def test_economic_recap_view_no_upcoming_events_in_context(self) -> None:
        """
        GIVEN publication schedules (including past ones)
        WHEN accessing economic recap view
        THEN upcoming releases are not part of the economic recap context
        """
        response: DjangoTemplateTestResponse = self.client.get(path=self.base_url)

        assert response.status_code == 200
        assert {
            "regions": response.context["regions"],
            "selected_region": response.context["selected_region"],
            "locations": response.context["locations"],
            "economic_data": response.context["economic_data"],
            "economic_data_json": response.context["economic_data_json"],
            "nominal_gdp_json": response.context["nominal_gdp_json"],
            "locations_json": response.context["locations_json"],
            "as_of_years": response.context["as_of_years"],
            "as_of_year": response.context["as_of_year"],
            "as_of_quarter": response.context["as_of_quarter"],
            "as_of_month": response.context["as_of_month"],
            "as_of_month_display": response.context["as_of_month_display"],
            "as_of_month_choices": response.context["as_of_month_choices"],
            "as_of_end_date": response.context["as_of_end_date"],
            "as_of_query": response.context["as_of_query"],
            "as_of_available_years": response.context["as_of_available_years"],
            "as_of_available_quarters": response.context["as_of_available_quarters"],
            "as_of_available_months": response.context["as_of_available_months"],
            "comparison": response.context["comparison"],
            "as_of_json": response.context["as_of_json"],
        } == {
            "regions": _EXPECTED_REGIONS,
            "selected_region": "US",
            "locations": _EXPECTED_LOCATIONS,
            "economic_data": _EXPECTED_ECONOMIC_DATA,
            "economic_data_json": json.dumps(obj=_EXPECTED_ECONOMIC_DATA, default=str),
            "nominal_gdp_json": json.dumps(obj=[], default=str),
            "locations_json": json.dumps(obj=_EXPECTED_LOCATIONS),
            **{
                **_EXPECTED_AS_OF_LATEST,
                "as_of_years": list(range(2025, 2009, -1)),
            },
        }
        assert "upcoming_events" not in response.context

    @freeze_time(time_to_freeze="2025-07-01")
    def test_economic_recap_view_as_of_quarter_query(self) -> None:
        """
        GIVEN as_of_year and as_of_quarter query params
        WHEN accessing economic recap
        THEN the as-of context uses that quarter end and omits as_of_month
        """
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url,
            data={"region": "US", "as_of_year": "2025", "as_of_quarter": "2"},
        )

        assert response.status_code == 200
        assert {
            "as_of_year": response.context["as_of_year"],
            "as_of_quarter": response.context["as_of_quarter"],
            "as_of_month": response.context["as_of_month"],
            "as_of_month_display": response.context["as_of_month_display"],
            "as_of_end_date": response.context["as_of_end_date"],
            "as_of_query": response.context["as_of_query"],
            "as_of_available_years": response.context["as_of_available_years"],
            "as_of_available_quarters": response.context["as_of_available_quarters"],
            "as_of_available_months": response.context["as_of_available_months"],
        } == {
            "as_of_year": 2025,
            "as_of_quarter": 2,
            "as_of_month": None,
            "as_of_month_display": None,
            "as_of_end_date": "2025-06-30",
            "as_of_query": "as_of_year=2025&as_of_quarter=2",
            "as_of_available_years": [2025],
            "as_of_available_quarters": [2, 3],
            "as_of_available_months": [6, 7],
        }

    @freeze_time(time_to_freeze="2025-07-01")
    def test_economic_recap_view_as_of_month_wins_over_quarter(self) -> None:
        """
        GIVEN both as_of_quarter and as_of_month in the query
        WHEN accessing economic recap
        THEN month wins and quarter is cleared from the as-of context
        """
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url,
            data={
                "region": "US",
                "as_of_year": "2025",
                "as_of_quarter": "2",
                "as_of_month": "5",
            },
        )

        assert response.status_code == 200
        assert {
            "as_of_year": response.context["as_of_year"],
            "as_of_quarter": response.context["as_of_quarter"],
            "as_of_month": response.context["as_of_month"],
            "as_of_month_display": response.context["as_of_month_display"],
            "as_of_end_date": response.context["as_of_end_date"],
            "as_of_query": response.context["as_of_query"],
        } == {
            "as_of_year": 2025,
            "as_of_quarter": None,
            "as_of_month": 5,
            "as_of_month_display": 5,
            "as_of_end_date": "2025-05-31",
            "as_of_query": "as_of_year=2025&as_of_month=5",
        }
