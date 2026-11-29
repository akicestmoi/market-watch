"""Tests for central-bank recap visualization services."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

from django.test import TestCase
from freezegun import freeze_time

from central_banks_overview.models import (
    CentralBankChoices,
    CentralBankDataModel,
    CentralBankMeetingModel,
)
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
    ProbabilitiesByStep,
)
from data_visualization.services.central_banks_recap import (
    CentralBankRecapFigure,
    get_formatted_probability_matrix_changes,
    get_formatted_probability_matrix_for_central_bank,
    list_central_bank_recap_figures,
)
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
    IndicatorBaseUnitChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
)
from market_overview.models.common import LocationChoices
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
)


@freeze_time(time_to_freeze="2024-01-15")
class TestCentralBankRecapServices(TestCase):
    """Test cases for central_banks_recap functions."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.test_date: date = date(year=2024, month=1, day=15)

        # Create EFFR asset for FRB effective rate
        self.effr_asset: AssetModel = AssetModel.objects.create(
            short_name="EFFR",
            full_name="Effective Fed Funds Rate",
            asset_id=7,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.INTERBANK_RATE,
            location=LocationChoices.US,
            ticker="500",
        )

        # Create ESTR asset for ECB effective rate
        self.estr_asset: AssetModel = AssetModel.objects.create(
            short_name="ESTR",
            full_name="Euro Short-Term Rate",
            asset_id=8,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.INTERBANK_RATE,
            location=LocationChoices.EU,
            ticker="ESTR",
        )

        # Create MUTAN asset for BOJ effective rate
        self.mutan_asset: AssetModel = AssetModel.objects.create(
            short_name="MUTAN",
            full_name="Uncollateralized Overnight Call Rate",
            asset_id=9,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.INTERBANK_RATE,
            location=LocationChoices.JP,
            ticker="MUTAN",
        )

        # Create market prices for effective rates
        self.effr_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.effr_asset,
            date=self.test_date,
            price=5.25,
        )

        # Create central bank data
        self.frb_data: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.test_date,
            value=5.25,
            comment="",
        )

        # Create meeting dates
        self.frb_meeting: CentralBankMeetingModel = (
            CentralBankMeetingModel.objects.create(
                central_bank=CentralBankChoices.FRB,
                date=datetime(
                    year=2024, month=3, day=20, hour=13, minute=0, second=0, tzinfo=UTC
                ),
            )
        )

    def test_list_central_bank_recap_figures_frb_success(self) -> None:
        """
        GIVEN central bank data, effective rate, meeting date, and US CPI YoY inputs
        WHEN getting central bank data item
        THEN the correct data items are returned with live US inflation
        """
        us_cpi: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=26,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.PRICES,
                series_label="Consumer Price Index",
                full_name="United States CPI",
                technical_name="Consumer Price Index for All Urban Consumers",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="CPIAUCSL",
                base_year=1982,
                base_unit=IndicatorBaseUnitChoices.INDEX,
            )
        )
        EconomicDataModel.objects.create(
            indicator=us_cpi,
            period=date(year=2025, month=9, day=1),
            data_value=102.5,
        )
        EconomicDataModel.objects.create(
            indicator=us_cpi,
            period=date(year=2024, month=9, day=1),
            data_value=100.0,
        )
        result: list[CentralBankRecapFigure] = list_central_bank_recap_figures(
            central_bank=CentralBankChoices.FRB, reference_date=self.test_date
        )
        assert result == [
            CentralBankRecapFigure(
                label="Effective Rate",
                value="5.25 %",
            ),
            CentralBankRecapFigure(
                label="FRB Target Fed Funds Rate",
                value="5.25 %",
            ),
            CentralBankRecapFigure(
                label="Next Meeting",
                value="2024-03-20",
            ),
            CentralBankRecapFigure(
                label="US Inflation Rate",
                value="2.5 % (Sep 25)",
            ),
        ]

    def test_list_central_bank_recap_figures_ecb_success(self) -> None:
        """
        GIVEN central bank data, effective rate, meeting date, and HICP YoY inputs
        WHEN getting central bank data item
        THEN ECB-specific additional data uses live France/Eurozone YoY rates
        """
        CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=self.test_date,
            value=4.0,
            comment="",
        )
        MarketPriceModel.objects.create(
            asset=self.estr_asset,
            date=self.test_date,
            price=4.0,
        )
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            date=datetime(
                year=2024, month=4, day=15, hour=13, minute=15, second=0, tzinfo=UTC
            ),
        )
        france_hicp: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=8,
                location=EconomicDataLocationChoices.FR,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.PRICES,
                series_label="Consumer Price Index",
                full_name="France Consumer Price Index",
                technical_name="Consumer price index - all households",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="011814630",
                base_year=2025,
                base_unit=IndicatorBaseUnitChoices.INDEX,
            )
        )
        euro_hicp: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=24,
                location=EconomicDataLocationChoices.EU,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.PRICES,
                series_label="Consumer Price Index",
                full_name="Euro Area HICP",
                technical_name="Inflation (HICP)",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.EUROSTAT,
                ticker="prc_hicp_minr",
                base_year=2015,
                base_unit=IndicatorBaseUnitChoices.INDEX,
            )
        )
        EconomicDataModel.objects.create(
            indicator=france_hicp,
            period=date(year=2025, month=9, day=1),
            data_value=100.9,
        )
        EconomicDataModel.objects.create(
            indicator=france_hicp,
            period=date(year=2024, month=9, day=1),
            data_value=100.0,
        )
        EconomicDataModel.objects.create(
            indicator=euro_hicp,
            period=date(year=2025, month=9, day=1),
            data_value=102.1,
        )
        EconomicDataModel.objects.create(
            indicator=euro_hicp,
            period=date(year=2024, month=9, day=1),
            data_value=100.0,
        )

        result: list[CentralBankRecapFigure] = list_central_bank_recap_figures(
            central_bank=CentralBankChoices.ECB, reference_date=self.test_date
        )
        assert result == [
            CentralBankRecapFigure(
                label="Effective Rate",
                value="4.0 %",
            ),
            CentralBankRecapFigure(
                label="ECB Deposit Facility Rate",
                value="4.0 %",
            ),
            CentralBankRecapFigure(
                label="Next Meeting",
                value="2024-04-15",
            ),
            CentralBankRecapFigure(
                label="France Inflation Rate",
                value="0.9 % (Sep 25)",
            ),
            CentralBankRecapFigure(
                label="Eurozone Inflation Rate",
                value="2.1 % (Sep 25)",
            ),
        ]

    def test_list_central_bank_recap_figures_boj_success(self) -> None:
        """
        GIVEN central bank data, effective rate, meeting date, and Japan CPI YoY inputs
        WHEN getting central bank data item
        THEN the correct data items are returned with live Japan inflation
        """
        CentralBankDataModel.objects.create(
            cb_data_id=5,
            central_bank=CentralBankChoices.BOJ,
            short_name="BOJ_MUTAN",
            full_name="BOJ Target Uncollateralized Overnight Rate",
            date=self.test_date,
            value=0.1,
            comment="",
        )
        MarketPriceModel.objects.create(
            asset=self.mutan_asset,
            date=self.test_date,
            price=0.1,
        )
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.BOJ,
            date=datetime(
                year=2024, month=5, day=1, hour=4, minute=0, second=0, tzinfo=UTC
            ),
        )
        japan_cpi: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=34,
                location=EconomicDataLocationChoices.JP,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.PRICES,
                series_label="Consumer Price Index",
                full_name="Japan CPI",
                technical_name="Consumer Price Index",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.STAT_OF_JP,
                ticker="0703010601010090000",
                base_year=2025,
                base_unit=IndicatorBaseUnitChoices.INDEX,
            )
        )
        EconomicDataModel.objects.create(
            indicator=japan_cpi,
            period=date(year=2025, month=9, day=1),
            data_value=101.2,
        )
        EconomicDataModel.objects.create(
            indicator=japan_cpi,
            period=date(year=2024, month=9, day=1),
            data_value=100.0,
        )

        result: list[CentralBankRecapFigure] = list_central_bank_recap_figures(
            central_bank=CentralBankChoices.BOJ, reference_date=self.test_date
        )
        assert result == [
            CentralBankRecapFigure(
                label="Effective Rate",
                value="0.1 %",
            ),
            CentralBankRecapFigure(
                label="BOJ Target Uncollateralized Overnight Rate",
                value="0.1 %",
            ),
            CentralBankRecapFigure(
                label="Next Meeting",
                value="2024-05-01",
            ),
            CentralBankRecapFigure(
                label="Japan Inflation Rate",
                value="1.2 % (Sep 25)",
            ),
        ]

    @patch(
        target="data_visualization.services.central_banks_recap.central_banks_meetings.get_central_bank_next_meeting_date"
    )
    def test_list_central_bank_recap_figures_no_next_meeting(
        self, mock_next_meeting: MagicMock
    ) -> None:
        """
        GIVEN central bank data without next meeting date
        WHEN getting central bank data item
        THEN N/A is returned for the next meeting
        """
        mock_next_meeting.return_value = None
        result: list[CentralBankRecapFigure] = list_central_bank_recap_figures(
            central_bank=CentralBankChoices.FRB, reference_date=self.test_date
        )
        assert result == [
            CentralBankRecapFigure(
                label="Effective Rate",
                value="5.25 %",
            ),
            CentralBankRecapFigure(
                label="FRB Target Fed Funds Rate",
                value="5.25 %",
            ),
            CentralBankRecapFigure(
                label="Next Meeting",
                value="N/A",
            ),
            CentralBankRecapFigure(
                label="US Inflation Rate",
                value="-",
            ),
        ]

    def test_list_central_bank_recap_figures_no_value(self) -> None:
        """
        GIVEN central bank data with None value
        WHEN getting central bank data item
        THEN N/A is returned for that value
        """
        # Create data with None value
        CentralBankDataModel.objects.create(
            cb_data_id=3,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_TEST",
            full_name="FRB Test Rate",
            date=self.test_date,
            value=None,
            comment="No data",
        )

        result: list[CentralBankRecapFigure] = list_central_bank_recap_figures(
            central_bank=CentralBankChoices.FRB, reference_date=self.test_date
        )
        assert result == [
            CentralBankRecapFigure(
                label="Effective Rate",
                value="5.25 %",
            ),
            CentralBankRecapFigure(
                label="FRB Target Fed Funds Rate",
                value="5.25 %",
            ),
            CentralBankRecapFigure(
                label="FRB Test Rate",
                value="N/A",
            ),
            CentralBankRecapFigure(
                label="Next Meeting",
                value="2024-03-20",
            ),
            CentralBankRecapFigure(
                label="US Inflation Rate",
                value="-",
            ),
        ]

    @patch(
        target="data_visualization.services.central_banks_recap.get_central_bank_probability_matrices"
    )
    def test_get_formatted_probability_matrix_for_central_bank_success(
        self, mock_get_matrices: MagicMock
    ) -> None:
        """
        GIVEN probability matrices from inference service
        WHEN getting formatted probability matrix
        THEN the matrix is sorted by expected_rate_step and returned
        """
        mock_get_matrices.return_value = [
            {
                "central_bank": CentralBankChoices.FRB,
                "meeting_dates": [
                    date(year=2024, month=3, day=20),
                    date(year=2024, month=5, day=1),
                ],
                "probability_matrix": [
                    {
                        "expected_rate_step": 25,
                        "probabilities": [0.3, 0.25],
                    },
                    {
                        "expected_rate_step": 0,
                        "probabilities": [0.7, 0.75],
                    },
                    {
                        "expected_rate_step": -25,
                        "probabilities": [0.0, 0.0],
                    },
                ],
            }
        ]

        result: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_for_central_bank(
                central_bank=CentralBankChoices.FRB, reference_date=self.test_date
            )
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2024, month=3, day=20),
                date(year=2024, month=5, day=1),
            ],
            probability_matrix=[
                ProbabilitiesByStep(expected_rate_step=-25, probabilities=[0.0, 0.0]),
                ProbabilitiesByStep(expected_rate_step=0, probabilities=[0.7, 0.75]),
                ProbabilitiesByStep(expected_rate_step=25, probabilities=[0.3, 0.25]),
            ],
        )

    @patch(
        target="data_visualization.services.central_banks_recap.get_central_bank_probability_matrices"
    )
    def test_get_formatted_probability_matrix_for_central_bank_not_found(
        self, mock_get_matrices: MagicMock
    ) -> None:
        """
        GIVEN no probability matrix for central bank
        WHEN getting formatted probability matrix
        THEN None is returned
        """
        mock_get_matrices.return_value = []
        result: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_for_central_bank(
                central_bank=CentralBankChoices.FRB, reference_date=self.test_date
            )
        )
        assert result is None

    @patch(
        target="data_visualization.services.central_banks_recap.get_central_bank_probability_matrices"
    )
    def test_get_formatted_probability_matrix_for_central_bank_all_empty_probabilities(
        self, mock_get_matrices: MagicMock
    ) -> None:
        """
        GIVEN probability matrix with all probabilities empty
        WHEN getting formatted probability matrix
        THEN None is returned (empty probabilities are treated as no matrix)
        """
        mock_get_matrices.return_value = [
            {
                "central_bank": CentralBankChoices.FRB,
                "meeting_dates": [date(year=2024, month=3, day=20)],
                "probability_matrix": [
                    {
                        "expected_rate_step": 0,
                        "probabilities": [],
                    },
                    {
                        "expected_rate_step": 25,
                        "probabilities": [],
                    },
                ],
            }
        ]
        result: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_for_central_bank(
                central_bank=CentralBankChoices.FRB, reference_date=self.test_date
            )
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[date(year=2024, month=3, day=20)],
            probability_matrix=[],
        )

    def test_get_formatted_probability_matrix_changes_success(self) -> None:
        """
        GIVEN current and previous probability matrices
        WHEN getting formatted probability matrix changes
        THEN the changes are calculated and sorted by expected_rate_step
        """
        previous_matrix: CentralBankProbabilityMatrix = CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2024, month=3, day=20),
                date(year=2024, month=5, day=1),
            ],
            probability_matrix=[
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.7, 0.75],
                },
                {
                    "expected_rate_step": 25,
                    "probabilities": [0.3, 0.25],
                },
            ],
        )
        current_matrix: CentralBankProbabilityMatrix = CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2024, month=3, day=20),
                date(year=2024, month=5, day=1),
            ],
            probability_matrix=[
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.75, 0.80],
                },
                {
                    "expected_rate_step": 25,
                    "probabilities": [0.25, 0.20],
                },
            ],
        )

        result: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_changes(
                probability_matrix=current_matrix,
                previous_probability_matrix=previous_matrix,
            )
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2024, month=3, day=20),
                date(year=2024, month=5, day=1),
            ],
            probability_matrix=[
                ProbabilitiesByStep(
                    expected_rate_step=0,
                    probabilities=[0.05, 0.05],
                ),
                ProbabilitiesByStep(
                    expected_rate_step=25,
                    probabilities=[-0.05, -0.05],
                ),
            ],
        )

    def test_get_formatted_probability_matrix_changes_none_current(self) -> None:
        """
        GIVEN None current probability matrix
        WHEN getting formatted probability matrix changes
        THEN None is returned
        """
        previous_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2024, month=3, day=20)],
            "probability_matrix": [
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.7],
                },
            ],
        }

        result: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_changes(
                probability_matrix=None, previous_probability_matrix=previous_matrix
            )
        )
        assert result is None

    def test_get_formatted_probability_matrix_changes_none_previous(self) -> None:
        """
        GIVEN None previous probability matrix
        WHEN getting formatted probability matrix changes
        THEN None is returned
        """
        current_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2024, month=3, day=20)],
            "probability_matrix": [
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.75],
                },
            ],
        }

        result: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_changes(
                probability_matrix=current_matrix, previous_probability_matrix=None
            )
        )
        assert result is None

    def test_get_formatted_probability_matrix_changes_empty_current(self) -> None:
        """
        GIVEN current probability matrix with empty probability_matrix list
        WHEN getting formatted probability matrix changes
        THEN the empty probability_matrix list is returned
        """
        current_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2024, month=3, day=20)],
            "probability_matrix": [],
        }
        previous_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2024, month=3, day=20)],
            "probability_matrix": [
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.7],
                },
            ],
        }

        result: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_changes(
                probability_matrix=current_matrix,
                previous_probability_matrix=previous_matrix,
            )
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[date(year=2024, month=3, day=20)],
            probability_matrix=[],
        )

    def test_get_formatted_probability_matrix_changes_empty_previous(self) -> None:
        """
        GIVEN previous probability matrix with empty probability_matrix list
        WHEN getting formatted probability matrix changes
        THEN the empty probability_matrix list is returned
        """
        current_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2024, month=3, day=20)],
            "probability_matrix": [
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.75],
                },
            ],
        }
        previous_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2024, month=3, day=20)],
            "probability_matrix": [],
        }

        result: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_changes(
                probability_matrix=current_matrix,
                previous_probability_matrix=previous_matrix,
            )
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[date(year=2024, month=3, day=20)],
            probability_matrix=[],
        )

    def test_get_formatted_probability_matrix_changes_no_changes(self) -> None:
        """
        GIVEN current and previous probability matrices with same probabilities
        WHEN getting formatted probability matrix changes
        THEN the change matrix shows zero differences
        """
        current_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [
                date(year=2024, month=3, day=20),
                date(year=2024, month=5, day=1),
            ],
            "probability_matrix": [
                {"expected_rate_step": 0, "probabilities": [0.7, 0.75]},
                {"expected_rate_step": 25, "probabilities": [0.3, 0.25]},
            ],
        }
        previous_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [
                date(year=2024, month=3, day=20),
                date(year=2024, month=5, day=1),
            ],
            "probability_matrix": [
                {"expected_rate_step": 0, "probabilities": [0.7, 0.75]},
                {"expected_rate_step": 25, "probabilities": [0.3, 0.25]},
            ],
        }

        result: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_changes(
                probability_matrix=current_matrix,
                previous_probability_matrix=previous_matrix,
            )
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2024, month=3, day=20),
                date(year=2024, month=5, day=1),
            ],
            probability_matrix=[
                ProbabilitiesByStep(expected_rate_step=0, probabilities=[0.0, 0.0]),
                ProbabilitiesByStep(expected_rate_step=25, probabilities=[0.0, 0.0]),
            ],
        )

    @patch(
        target="data_visualization.services.central_banks_recap.get_central_bank_probability_matrices"
    )
    def test_get_formatted_probability_matrix_changes_with_meeting_dates_override(
        self, mock_get_matrices: MagicMock
    ) -> None:
        """
        GIVEN current and previous probability matrices with different meeting dates
        WHEN getting formatted probability matrix changes with previous_date
        THEN the previous matrix is recalculated using current meeting dates
        """
        # Current matrix has meeting dates after a meeting occurred
        current_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [
                date(year=2024, month=5, day=1),
                date(year=2024, month=6, day=15),
            ],
            "probability_matrix": [
                {"expected_rate_step": 0, "probabilities": [0.75, 0.80]},
                {"expected_rate_step": 25, "probabilities": [0.25, 0.20]},
            ],
        }
        # Previous matrix has old meeting dates (before meeting occurred)
        previous_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [
                date(year=2024, month=3, day=20),
                date(year=2024, month=5, day=1),
            ],
            "probability_matrix": [
                {"expected_rate_step": 0, "probabilities": [0.7, 0.75]},
                {"expected_rate_step": 25, "probabilities": [0.3, 0.25]},
            ],
        }

        # Mock the recalculation to return a matrix with current meeting dates
        mock_get_matrices.return_value = [
            {
                "central_bank": CentralBankChoices.FRB,
                "meeting_dates": [
                    date(year=2024, month=5, day=1),
                    date(year=2024, month=6, day=15),
                ],
                "probability_matrix": [
                    {"expected_rate_step": 0, "probabilities": [0.7, 0.75]},
                    {"expected_rate_step": 25, "probabilities": [0.3, 0.25]},
                ],
            }
        ]

        previous_date: date = date(year=2024, month=1, day=10)
        result: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_changes(
                probability_matrix=current_matrix,
                previous_probability_matrix=previous_matrix,
                previous_date=previous_date,
            )
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2024, month=5, day=1),
                date(year=2024, month=6, day=15),
            ],
            probability_matrix=[
                ProbabilitiesByStep(
                    expected_rate_step=0,
                    probabilities=[0.05, 0.05],
                ),
                ProbabilitiesByStep(
                    expected_rate_step=25,
                    probabilities=[-0.05, -0.05],
                ),
            ],
        )
