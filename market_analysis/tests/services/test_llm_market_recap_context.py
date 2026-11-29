"""Tests for FX heatmap and probability-matrix shift LLM context builders."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

from django.test import TestCase

from central_banks_overview.models import (
    CentralBankChoices,
    CentralBankDataModel,
    CentralBankMeetingModel,
)
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
)
from data_visualization.services.config import FX_MATRIX_ORDER
from data_visualization.services.market_recap.prices import FxMatrixEntry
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
    IndicatorDisplayModeChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from market_analysis.services.llm_market_recap.central_bank_context import (
    CentralBankContextEntry,
    ProbabilityMatrixShiftContextEntry,
    _CentralBankDecisionRate,
    _CentralBankFigure,
    _ProbabilityStepEntry,
    build_central_bank_context,
    build_probability_matrix_shift_context,
)
from market_analysis.services.llm_market_recap.economic_context import (
    EconomicContextEntry,
    _EconomicContextModeValues,
    build_economic_context,
)
from market_analysis.services.llm_market_recap.market_context import (
    FxHeatmapContext,
    _compute_fx_currency_strength,
    _FxCurrencyStrength,
    get_fx_heatmap_context,
)


class TestFxHeatmapContext(TestCase):
    """Tests for FX heatmap LLM context."""

    def test_compute_fx_currency_strength_rms_off_diagonal(self) -> None:
        """
        GIVEN an FX matrix entry with known pairwise DoD % changes
        WHEN computing currency strength
        THEN the RMS excludes the diagonal and matches sqrt(mean of squares)
        """
        matrix: list[FxMatrixEntry] = [
            FxMatrixEntry(
                currency="USD",
                EUR=1.0,
                USD=0.0,
                GBP=2.0,
                JPY=3.0,
                CHF=4.0,
                AUD=5.0,
                CNY=6.0,
            )
        ]
        # sqrt((1+4+9+16+25+36)/6) = sqrt(91/6)
        expected_rms: float = round((91 / 6) ** 0.5, 4)
        result: list[_FxCurrencyStrength] = _compute_fx_currency_strength(matrix=matrix)
        assert result == [
            _FxCurrencyStrength(
                currency="USD",
                rms_change_pct=expected_rms,
            )
        ]

    def test_compute_fx_currency_strength_rms_ignores_sign_cancellation(self) -> None:
        """
        GIVEN equal-magnitude opposing pairwise moves
        WHEN computing currency strength
        THEN the RMS stays large instead of averaging to zero
        """
        matrix: list[FxMatrixEntry] = [
            FxMatrixEntry(
                currency="USD",
                EUR=3.0,
                USD=0.0,
                GBP=-3.0,
                JPY=3.0,
                CHF=-3.0,
                AUD=3.0,
                CNY=-3.0,
            )
        ]
        result: list[_FxCurrencyStrength] = _compute_fx_currency_strength(matrix=matrix)
        assert result == [
            _FxCurrencyStrength(
                currency="USD",
                rms_change_pct=3.0,
            )
        ]

    @patch(
        target="market_analysis.services.llm_market_recap.market_context.get_fx_prices_matrix"
    )
    def test_get_fx_heatmap_context(self, mock_get_fx_prices_matrix: MagicMock) -> None:
        """
        GIVEN FX matrix entries for a reporting date
        WHEN building FX heatmap context
        THEN matrix, previous business day, and currency strength are returned
        """
        matrix: list[FxMatrixEntry] = [
            FxMatrixEntry(
                currency="EUR",
                EUR=0.0,
                USD=-0.5,
                GBP=0.0,
                JPY=0.0,
                CHF=0.0,
                AUD=0.0,
                CNY=0.0,
            ),
            FxMatrixEntry(
                currency="USD",
                EUR=0.5,
                USD=0.0,
                GBP=0.5,
                JPY=0.5,
                CHF=0.5,
                AUD=0.5,
                CNY=0.5,
            ),
        ]
        mock_get_fx_prices_matrix.return_value = matrix
        as_of: date = date(year=2025, month=12, day=16)
        result: FxHeatmapContext = get_fx_heatmap_context(as_of=as_of)
        assert result == FxHeatmapContext(
            as_of="2025-12-16",
            previous_date="2025-12-15",
            currencies=list(FX_MATRIX_ORDER),
            matrix=matrix,
            currency_strength=[
                _FxCurrencyStrength(
                    currency="EUR",
                    rms_change_pct=round((0.25 / 6) ** 0.5, 4),
                ),
                _FxCurrencyStrength(
                    currency="USD",
                    rms_change_pct=0.5,
                ),
            ],
        )
        mock_get_fx_prices_matrix.assert_called_once_with(
            price_date=date(year=2025, month=12, day=16),
            previous_price_date=date(year=2025, month=12, day=15),
        )


class TestProbabilityMatrixShiftContext(TestCase):
    """Tests for probability-matrix shift LLM context."""

    @patch(
        target=(
            "market_analysis.services.llm_market_recap.central_bank_context."
            "get_formatted_probability_matrix_changes"
        )
    )
    @patch(
        target=(
            "market_analysis.services.llm_market_recap.central_bank_context."
            "get_formatted_probability_matrix_for_central_bank"
        )
    )
    def test_build_probability_matrix_shift_context(
        self, mock_get_matrix: MagicMock, mock_get_changes: MagicMock
    ) -> None:
        """
        GIVEN current and previous probability matrices for FRB / ECB / BOJ
        WHEN building probability-matrix shift context
        THEN current probabilities and DoD shifts are included per bank
        """
        current: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2026, month=1, day=28)],
            "probability_matrix": [
                {"expected_rate_step": 0, "probabilities": [0.6]},
                {"expected_rate_step": -25, "probabilities": [0.4]},
            ],
        }
        previous: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2026, month=1, day=28)],
            "probability_matrix": [
                {"expected_rate_step": 0, "probabilities": [0.5]},
                {"expected_rate_step": -25, "probabilities": [0.5]},
            ],
        }
        changes: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2026, month=1, day=28)],
            "probability_matrix": [
                {"expected_rate_step": 0, "probabilities": [0.1]},
                {"expected_rate_step": -25, "probabilities": [-0.1]},
            ],
        }

        def _matrix_side_effect(
            central_bank: CentralBankChoices,
            reference_date: date,
            meeting_dates_override: list[date] | None = None,
        ):
            if central_bank != CentralBankChoices.FRB:
                return None
            if reference_date == date(year=2025, month=12, day=16):
                return current
            return previous

        mock_get_matrix.side_effect = _matrix_side_effect
        mock_get_changes.return_value = changes

        result: list[ProbabilityMatrixShiftContextEntry] = (
            build_probability_matrix_shift_context(
                as_of=date(year=2025, month=12, day=16)
            )
        )
        assert result == [
            ProbabilityMatrixShiftContextEntry(
                central_bank=CentralBankChoices.FRB,
                as_of="2025-12-16",
                previous_date="2025-12-15",
                meeting_dates=["2026-01-28"],
                current_probabilities=[
                    _ProbabilityStepEntry(expected_rate_step=0, probabilities=[0.6]),
                    _ProbabilityStepEntry(expected_rate_step=-25, probabilities=[0.4]),
                ],
                probability_changes=[
                    _ProbabilityStepEntry(expected_rate_step=0, probabilities=[0.1]),
                    _ProbabilityStepEntry(expected_rate_step=-25, probabilities=[-0.1]),
                ],
            )
        ]

    @patch(
        target=(
            "market_analysis.services.llm_market_recap.central_bank_context."
            "get_formatted_probability_matrix_for_central_bank"
        )
    )
    def test_build_probability_matrix_shift_context_skips_failures(
        self, mock_get_matrix: MagicMock
    ) -> None:
        """
        GIVEN probability-matrix calculation raises for every bank
        WHEN building probability-matrix shift context
        THEN an empty list is returned without propagating the error
        """
        mock_get_matrix.side_effect = ValueError("missing futures")
        result: list[ProbabilityMatrixShiftContextEntry] = (
            build_probability_matrix_shift_context(
                as_of=date(year=2025, month=12, day=16)
            )
        )
        assert result == []


class TestEconomicContext(TestCase):
    """Tests for scheduled economic-release LLM context."""

    def test_build_economic_context_includes_all_display_modes(self) -> None:
        """
        GIVEN a quarterly GDP indicator scheduled on the reporting date
        WHEN building economic context
        THEN values_by_mode has Raw/MoM/QoQ/QoQy/YoY with is_default on the main mode
        """
        as_of: date = date(year=2025, month=12, day=16)
        publication_datetime: datetime = datetime(
            year=2025, month=12, day=16, hour=13, minute=30, second=0, tzinfo=UTC
        )
        indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=9001,
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                series_label="GDP",
                full_name="US GDP",
                technical_name="us_gdp",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="GDP",
                base_unit=IndicatorBaseUnitChoices.B,
                base_currency="USD",
                default_mode=IndicatorDisplayModeChoices.ANNUALIZED_QUARTER,
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=indicator,
            current_publication_date=publication_datetime,
        )
        for period, data_value in (
            (date(year=2025, month=10, day=1), 110.0),
            (date(year=2025, month=7, day=1), 100.0),
            (date(year=2025, month=4, day=1), 95.0),
            (date(year=2025, month=1, day=1), 90.0),
            (date(year=2024, month=10, day=1), 85.0),
            (date(year=2024, month=7, day=1), 80.0),
        ):
            EconomicDataModel.objects.create(
                indicator=indicator,
                period=period,
                data_value=data_value,
            )

        result: list[EconomicContextEntry] = build_economic_context(as_of=as_of)
        assert result == [
            EconomicContextEntry(
                name="US GDP",
                location=EconomicDataLocationChoices.US,
                category=EconomicDataCategoryChoices.MACROECONOMICS,
                subcategory=EconomicDataSubcategoryChoices.GROWTH,
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                period="2025-10-01",
                period_display="25Q4",
                default_mode=IndicatorDisplayModeChoices.ANNUALIZED_QUARTER,
                base_unit="B",
                base_currency="USD",
                raw_current_value=110.0,
                raw_previous_value=100.0,
                values_by_mode=[
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.RAW,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 b$",
                        display_previous_value="100.00 b$",
                        display_change_value="10.00 b$",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.MONTH,
                        is_default=False,
                        current_value=None,
                        previous_value=None,
                        change_value=None,
                        display_current_value="",
                        display_previous_value="",
                        display_change_value="",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.QUARTER,
                        is_default=False,
                        current_value=10.0,
                        previous_value=5.263157894736842,
                        change_value=4.736842105263158,
                        display_current_value="10.00 %",
                        display_previous_value="5.26 %",
                        display_change_value="4.74 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.ANNUALIZED_QUARTER,
                        is_default=True,
                        current_value=46.41000000000004,
                        previous_value=22.77376631548251,
                        change_value=23.636233684517528,
                        display_current_value="46.41 %",
                        display_previous_value="22.77 %",
                        display_change_value="23.64 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.ANNUAL,
                        is_default=False,
                        current_value=29.411764705882355,
                        previous_value=25.0,
                        change_value=4.411764705882355,
                        display_current_value="29.41 %",
                        display_previous_value="25.00 %",
                        display_change_value="4.41 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.VS_GDP,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_RAW,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 b$",
                        display_previous_value="100.00 b$",
                        display_change_value="10.00 b$",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_YOY,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_VS_GDP,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.REL_QOQ,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.REL_YOY,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.CONTR_QOQ,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.CONTR_YOY,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_REL_QOQ,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_REL_YOY,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_CONTR_QOQ,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_CONTR_YOY,
                        is_default=False,
                        current_value=110.0,
                        previous_value=100.0,
                        change_value=10.0,
                        display_current_value="110.00 %",
                        display_previous_value="100.00 %",
                        display_change_value="10.00 %",
                    ),
                ],
                comment=None,
                publication_date=publication_datetime.isoformat(),
            )
        ]


class TestCentralBankContext(TestCase):
    """Tests for central-bank LLM context including decision-day rates."""

    @patch(
        target=(
            "market_analysis.services.llm_market_recap.central_bank_context."
            "list_central_bank_recap_figures"
        )
    )
    def test_build_central_bank_context_includes_decision_rates(
        self, mock_list_central_bank_recap_figures: MagicMock
    ) -> None:
        """
        GIVEN an ECB meeting and key rates on the reporting date
        WHEN building central-bank context
        THEN ECB is_decision_day with decision_rates current/previous/change
        """
        as_of: date = date(year=2025, month=12, day=15)
        mock_list_central_bank_recap_figures.return_value = [
            {"label": "Effective Rate", "value": "2.00 %"},
        ]
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            date=datetime(
                year=2025, month=12, day=15, hour=12, minute=15, second=0, tzinfo=UTC
            ),
        )
        CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=date(year=2025, month=10, day=30),
            value=2.0,
        )
        CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=as_of,
            value=1.75,
        )

        result: list[CentralBankContextEntry] = build_central_bank_context(as_of=as_of)
        assert result == [
            CentralBankContextEntry(
                central_bank=CentralBankChoices.FRB,
                reference_date="2025-12-15",
                is_decision_day=False,
                decision_rates=[],
                figures=[
                    _CentralBankFigure(label="Effective Rate", value="2.00 %"),
                ],
            ),
            CentralBankContextEntry(
                central_bank=CentralBankChoices.ECB,
                reference_date="2025-12-15",
                is_decision_day=True,
                decision_rates=[
                    _CentralBankDecisionRate(
                        name="ECB Deposit Facility Rate",
                        current_value=1.75,
                        previous_value=2.0,
                        change_value=-0.25,
                        display_current_value="1.75 %",
                        display_previous_value="2.00 %",
                        display_change_value="-0.25 %",
                    )
                ],
                figures=[
                    _CentralBankFigure(label="Effective Rate", value="2.00 %"),
                ],
            ),
            CentralBankContextEntry(
                central_bank=CentralBankChoices.BOJ,
                reference_date="2025-12-15",
                is_decision_day=False,
                decision_rates=[],
                figures=[
                    _CentralBankFigure(label="Effective Rate", value="2.00 %"),
                ],
            ),
        ]
