"""Tests for FX heatmap and probability-matrix shift LLM context builders."""

from datetime import UTC, date, datetime, timedelta
from functools import partial
from typing import NamedTuple
from unittest.mock import MagicMock, patch

from django.test import TestCase

from bond_market_overview.models.bond_auctions import (
    BondAuctionBondTypeChoices,
    BondAuctionModel,
    BondAuctionStatusChoices,
    BondAuctionTenorBucketChoices,
)
from central_banks_overview.models import (
    CentralBankChoices,
    CentralBankDataModel,
    CentralBankMeetingModel,
)
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
    ProbabilitiesByStep,
)
from core.models import LocationChoices
from data_visualization.services.config import FX_MATRIX_ORDER
from data_visualization.services.market_recap.prices import FxMatrixEntry
from economic_overview.models.common import (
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
from llm_analysis.services.config import InflationSeriesKey
from llm_analysis.services.market_analysis.context.auction_context import (
    AuctionContextEntry,
    build_auction_context,
)
from llm_analysis.services.market_analysis.context.central_bank_context import (
    CentralBankContextEntry,
    ProbabilityMatrixShiftContextEntry,
    _CentralBankDecisionRate,
    _CentralBankFigure,
    _ProbabilityStepEntry,
    build_central_bank_context,
    build_probability_matrix_shift_context,
)
from llm_analysis.services.market_analysis.context.earnings_context import (
    EarningsContextEntry,
    build_earnings_context,
)
from llm_analysis.services.market_analysis.context.economic_context import (
    EconomicContextEntry,
    InflationContext,
    _EconomicContextModeValues,
    build_economic_context,
    build_inflation_context,
)
from llm_analysis.services.market_analysis.context.fx_context import (
    FxHeatmapContext,
    _get_previous_fx_trading_date,
    get_fx_heatmap_context,
)
from llm_analysis.services.market_analysis.context.market_context import (
    MarketContextEntry,
    build_market_context,
)
from llm_analysis.services.market_analysis.context.market_technical_context import (
    MarketTechnicalContextEntry,
    build_market_technical_context,
)
from llm_analysis.services.market_analysis.context.sector_context import (
    InvestmentStrategyContextEntry,
    SectorContextEntry,
    SectorTopEquityEntry,
    build_investment_strategy_context,
    build_sector_context,
)
from llm_analysis.services.market_analysis.context.statistics import (
    HistoricalMateriality,
)
from llm_analysis.services.market_analysis.context.upcoming_calendar_context import (
    HolidayClosureStretch,
    UpcomingCalendarContext,
    UpcomingEventContextEntry,
    build_upcoming_calendar_context,
)
from market_overview.models.common import EquityIndexChoices
from market_overview.models.earnings import EarningsWatchlistModel
from market_overview.models.holidays import HolidayModel
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceSourceChoices,
    SpecialComment,
)
from market_overview.models.sector_analysis import IndexSubsectorDailyMoveModel
from market_overview.services.config import (
    EquitySectorChoices,
    EquitySubsectorChoices,
    InvestmentStrategyChoices,
)


def _get_sample_fx_matrix() -> list[FxMatrixEntry]:
    """Return a two-currency FX matrix for heatmap context tests."""
    return [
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


def _create_fx_spot_asset(
    *,
    short_name: str,
    full_name: str,
    asset_id: int,
    ticker: str,
) -> AssetModel:
    """Create one FX spot asset for previous-session tests."""
    return AssetModel.objects.create(
        short_name=short_name,
        full_name=full_name,
        asset_id=asset_id,
        asset_class=AssetClassChoices.FX,
        asset_type=AssetTypeChoices.FX_SPOT_RATE,
        ticker=ticker,
        source=PriceSourceChoices.YAHOO,
    )


class TestFxHeatmapContext(TestCase):
    """Tests for FX heatmap LLM context."""

    @patch(
        target=(
            "llm_analysis.services.market_analysis.context.fx_context."
            "_get_previous_fx_trading_date"
        )
    )
    @patch(
        target=(
            "llm_analysis.services.market_analysis.context.fx_context."
            "attach_fx_analytics_historical_materiality"
        )
    )
    @patch(
        target=(
            "llm_analysis.services.market_analysis.context.fx_context.list_fx_currency_metrics"
        )
    )
    @patch(
        target="llm_analysis.services.market_analysis.context.fx_context.get_fx_prices_matrix"
    )
    def test_get_fx_heatmap_context(
        self,
        mock_get_fx_prices_matrix: MagicMock,
        mock_list_fx_currency_metrics: MagicMock,
        mock_attach_fx_analytics_historical_materiality: MagicMock,
        mock_get_previous_fx_trading_date: MagicMock,
    ) -> None:
        """
        GIVEN FX matrix entries for a reporting date
        WHEN building FX heatmap context
        THEN matrix, previous business day, and currency analytics are returned
        """
        matrix: list[FxMatrixEntry] = _get_sample_fx_matrix()
        mock_get_fx_prices_matrix.return_value = matrix
        mock_list_fx_currency_metrics.return_value = []
        mock_attach_fx_analytics_historical_materiality.return_value = []
        mock_get_previous_fx_trading_date.return_value = date(
            year=2025, month=12, day=15
        )
        as_of: date = date(year=2025, month=12, day=16)
        result: FxHeatmapContext = get_fx_heatmap_context(as_of=as_of)
        assert result == FxHeatmapContext(
            as_of="2025-12-16",
            previous_date="2025-12-15",
            currencies=list(FX_MATRIX_ORDER),
            matrix=matrix,
            currency_analytics=[],
        )
        mock_get_fx_prices_matrix.assert_called_once_with(
            price_date=date(year=2025, month=12, day=16),
            previous_price_date=date(year=2025, month=12, day=15),
        )
        mock_list_fx_currency_metrics.assert_called_once_with(
            as_of=date(year=2025, month=12, day=16),
            previous_date=date(year=2025, month=12, day=15),
        )
        mock_attach_fx_analytics_historical_materiality.assert_called_once_with(
            as_of=date(year=2025, month=12, day=16),
            analytics_entries=[],
        )

    def test_get_previous_fx_trading_date_skips_holiday_rows(self) -> None:
        """
        GIVEN FX prices for the as-of session, a bank-holiday placeholder, and an earlier real session
        WHEN getting the previous FX trading date
        THEN the latest non-holiday stored session before as-of is returned
        """
        as_of: date = date(year=2026, month=1, day=6)
        eurusd_asset: AssetModel = _create_fx_spot_asset(
            short_name="EURUSD=X",
            full_name="EUR/USD",
            asset_id=9301,
            ticker="EURUSD=X",
        )
        usdjpy_asset: AssetModel = _create_fx_spot_asset(
            short_name="JPY=X",
            full_name="USD/JPY",
            asset_id=9302,
            ticker="JPY=X",
        )
        MarketPriceModel.objects.create(
            asset=eurusd_asset,
            date=date(year=2026, month=1, day=2),
            price=1.09,
        )
        MarketPriceModel.objects.create(
            asset=usdjpy_asset,
            date=date(year=2026, month=1, day=2),
            price=157.0,
        )
        MarketPriceModel.objects.create(
            asset=eurusd_asset,
            date=date(year=2026, month=1, day=5),
            price=1.09,
            comment=SpecialComment.BANK_HOLIDAY,
        )
        MarketPriceModel.objects.create(
            asset=usdjpy_asset,
            date=date(year=2026, month=1, day=5),
            price=157.0,
            comment=SpecialComment.BANK_HOLIDAY,
        )
        MarketPriceModel.objects.create(
            asset=eurusd_asset,
            date=as_of,
            price=1.1,
        )
        MarketPriceModel.objects.create(
            asset=usdjpy_asset,
            date=as_of,
            price=158.0,
        )

        assert _get_previous_fx_trading_date(as_of=as_of) == date(
            year=2026, month=1, day=2
        )


class _FrbShiftMatrices(NamedTuple):
    """Current, previous, and day-over-day change matrices for the FRB shift stub."""

    current: CentralBankProbabilityMatrix
    previous: CentralBankProbabilityMatrix
    changes: CentralBankProbabilityMatrix


def _get_frb_shift_matrices() -> _FrbShiftMatrices:
    """Build the FRB matrices used by the probability-shift context test."""
    meeting_dates: list[date] = [date(year=2026, month=1, day=28)]
    return _FrbShiftMatrices(
        current=CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=meeting_dates,
            probability_matrix=[
                ProbabilitiesByStep(expected_rate_step=0, probabilities=[0.6]),
                ProbabilitiesByStep(expected_rate_step=-25, probabilities=[0.4]),
            ],
        ),
        previous=CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=meeting_dates,
            probability_matrix=[
                ProbabilitiesByStep(expected_rate_step=0, probabilities=[0.5]),
                ProbabilitiesByStep(expected_rate_step=-25, probabilities=[0.5]),
            ],
        ),
        changes=CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=meeting_dates,
            probability_matrix=[
                ProbabilitiesByStep(expected_rate_step=0, probabilities=[0.1]),
                ProbabilitiesByStep(expected_rate_step=-25, probabilities=[-0.1]),
            ],
        ),
    )


def _get_frb_probability_matrix(
    central_bank: CentralBankChoices,
    reference_date: date,
    *,
    current_matrix: CentralBankProbabilityMatrix,
    previous_matrix: CentralBankProbabilityMatrix,
) -> CentralBankProbabilityMatrix | None:
    """Return the current or previous FRB matrix for the shift-context stub."""
    if central_bank != CentralBankChoices.FRB:
        return None
    if reference_date == date(year=2025, month=12, day=16):
        return current_matrix
    return previous_matrix


class TestProbabilityMatrixShiftContext(TestCase):
    """Tests for probability-matrix shift LLM context."""

    @patch(
        target=(
            "llm_analysis.services.market_analysis.context.central_bank_context."
            "get_formatted_probability_matrix_changes"
        )
    )
    @patch(
        target=(
            "llm_analysis.services.market_analysis.context.central_bank_context."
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
        matrices: _FrbShiftMatrices = _get_frb_shift_matrices()
        mock_get_matrix.side_effect = partial(
            _get_frb_probability_matrix,
            current_matrix=matrices.current,
            previous_matrix=matrices.previous,
        )
        mock_get_changes.return_value = matrices.changes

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
            "llm_analysis.services.market_analysis.context.central_bank_context."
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
                location=LocationChoices.US,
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
                location=LocationChoices.US,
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

    def test_build_economic_context_allows_amount_unit_without_currency(
        self,
    ) -> None:
        """
        GIVEN an employment stock in thousands with no base_currency
        WHEN building economic context
        THEN Raw display uses bare magnitude ('k') and does not raise
        """
        as_of: date = date(year=2025, month=12, day=16)
        publication_datetime: datetime = datetime(
            year=2025, month=12, day=16, hour=7, minute=30, second=0, tzinfo=UTC
        )
        indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=9002,
                location=LocationChoices.FR,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.LABOUR,
                series_label="Employment Level",
                full_name="INSEE Quarterly Employment Level",
                technical_name="fr_employment",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                source=EconomicDataSourceChoices.INSEE,
                ticker="001796852",
                base_unit=IndicatorBaseUnitChoices.K,
                base_currency="",
                default_mode=IndicatorDisplayModeChoices.ANNUAL,
            )
        )
        PublicationScheduleModel.objects.create(
            indicator=indicator,
            current_publication_date=publication_datetime,
        )
        for period, data_value in (
            (date(year=2025, month=10, day=1), 28_500.0),
            (date(year=2025, month=7, day=1), 28_400.0),
            (date(year=2024, month=10, day=1), 28_000.0),
        ):
            EconomicDataModel.objects.create(
                indicator=indicator,
                period=period,
                data_value=data_value,
            )

        result: list[EconomicContextEntry] = build_economic_context(as_of=as_of)
        assert result == [
            EconomicContextEntry(
                name="INSEE Quarterly Employment Level",
                location=LocationChoices.FR,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.LABOUR,
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
                period="2025-10-01",
                period_display="25Q4",
                default_mode="YoY",
                base_unit="K",
                base_currency="",
                raw_current_value=28500.0,
                raw_previous_value=28400.0,
                values_by_mode=[
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.RAW,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28.50 m",
                        display_previous_value="28.40 m",
                        display_change_value="0.10 m",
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
                        current_value=0.35211267605633806,
                        previous_value=None,
                        change_value=None,
                        display_current_value="0.35 %",
                        display_previous_value="",
                        display_change_value="",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.ANNUALIZED_QUARTER,
                        is_default=False,
                        current_value=1.415907182237408,
                        previous_value=None,
                        change_value=None,
                        display_current_value="1.42 %",
                        display_previous_value="",
                        display_change_value="",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.ANNUAL,
                        is_default=True,
                        current_value=1.7857142857142856,
                        previous_value=None,
                        change_value=None,
                        display_current_value="1.79 %",
                        display_previous_value="",
                        display_change_value="",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.VS_GDP,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_RAW,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28.50 m",
                        display_previous_value="28.40 m",
                        display_change_value="100.00 k",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_YOY,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_VS_GDP,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.REL_QOQ,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.REL_YOY,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.CONTR_QOQ,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.CONTR_YOY,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_REL_QOQ,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_REL_YOY,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_CONTR_QOQ,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.YTD_CONTR_YOY,
                        is_default=False,
                        current_value=28500.0,
                        previous_value=28400.0,
                        change_value=100.0,
                        display_current_value="28 500.00 %",
                        display_previous_value="28 400.00 %",
                        display_change_value="100.00 %",
                    ),
                ],
                comment=None,
                publication_date="2025-12-16T07:30:00+00:00",
            )
        ]

    def test_build_economic_context_includes_euro_area_skips_de(self) -> None:
        """
        GIVEN euro-area and Germany HICP releases on the reporting date
        WHEN building economic context for the LLM daily recap
        THEN only the euro-area entry is included (US / FR / JP / EU allowlist)
        """
        as_of: date = date(year=2025, month=12, day=16)
        publication_datetime: datetime = datetime(
            year=2025, month=12, day=16, hour=10, minute=0, second=0, tzinfo=UTC
        )
        euro_hicp: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=9100,
                location=LocationChoices.EU,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.PRICES,
                series_label="Consumer Price Index",
                full_name="Euro Area HICP",
                technical_name="Inflation (HICP)",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.EUROSTAT,
                ticker="prc_hicp_minr",
                base_year=2025,
                base_unit=IndicatorBaseUnitChoices.INDEX,
                default_mode=IndicatorDisplayModeChoices.ANNUAL,
            )
        )
        germany_hicp: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=9101,
                location=LocationChoices.DE,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.PRICES,
                series_label="Consumer Price Index",
                full_name="Germany HICP",
                technical_name="Inflation (HICP)",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.EUROSTAT,
                ticker="prc_hicp_minr",
                base_year=2025,
                base_unit=IndicatorBaseUnitChoices.INDEX,
                default_mode=IndicatorDisplayModeChoices.ANNUAL,
            )
        )
        for indicator in (euro_hicp, germany_hicp):
            PublicationScheduleModel.objects.create(
                indicator=indicator,
                current_publication_date=publication_datetime,
            )
            for period, data_value in (
                (date(year=2025, month=11, day=1), 102.0),
                (date(year=2025, month=10, day=1), 101.5),
                (date(year=2024, month=11, day=1), 100.0),
                (date(year=2024, month=10, day=1), 99.5),
            ):
                EconomicDataModel.objects.create(
                    indicator=indicator,
                    period=period,
                    data_value=data_value,
                )

        result: list[EconomicContextEntry] = build_economic_context(as_of=as_of)
        passthrough_mode_values: list[_EconomicContextModeValues] = [
            _EconomicContextModeValues(
                mode=mode,
                is_default=False,
                current_value=102.0,
                previous_value=101.5,
                change_value=0.5,
                display_current_value=display_current_value,
                display_previous_value=display_previous_value,
                display_change_value=display_change_value,
            )
            for mode, display_current_value, display_previous_value, display_change_value in (
                (IndicatorDisplayModeChoices.VS_GDP, "102.00 %", "101.50 %", "0.50 %"),
                (IndicatorDisplayModeChoices.YTD_RAW, "102.00", "101.50", "0.50"),
                (IndicatorDisplayModeChoices.YTD_YOY, "102.00 %", "101.50 %", "0.50 %"),
                (
                    IndicatorDisplayModeChoices.YTD_VS_GDP,
                    "102.00 %",
                    "101.50 %",
                    "0.50 %",
                ),
                (IndicatorDisplayModeChoices.REL_QOQ, "102.00 %", "101.50 %", "0.50 %"),
                (IndicatorDisplayModeChoices.REL_YOY, "102.00 %", "101.50 %", "0.50 %"),
                (
                    IndicatorDisplayModeChoices.CONTR_QOQ,
                    "102.00 %",
                    "101.50 %",
                    "0.50 %",
                ),
                (
                    IndicatorDisplayModeChoices.CONTR_YOY,
                    "102.00 %",
                    "101.50 %",
                    "0.50 %",
                ),
                (
                    IndicatorDisplayModeChoices.YTD_REL_QOQ,
                    "102.00 %",
                    "101.50 %",
                    "0.50 %",
                ),
                (
                    IndicatorDisplayModeChoices.YTD_REL_YOY,
                    "102.00 %",
                    "101.50 %",
                    "0.50 %",
                ),
                (
                    IndicatorDisplayModeChoices.YTD_CONTR_QOQ,
                    "102.00 %",
                    "101.50 %",
                    "0.50 %",
                ),
                (
                    IndicatorDisplayModeChoices.YTD_CONTR_YOY,
                    "102.00 %",
                    "101.50 %",
                    "0.50 %",
                ),
            )
        ]
        assert result == [
            EconomicContextEntry(
                name="Euro Area HICP",
                location=LocationChoices.EU,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.PRICES,
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                period="2025-11-01",
                period_display="Nov.25",
                default_mode="YoY",
                base_unit="INDEX",
                base_currency="",
                raw_current_value=102.0,
                raw_previous_value=101.5,
                values_by_mode=[
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.RAW,
                        is_default=False,
                        current_value=102.0,
                        previous_value=101.5,
                        change_value=0.5,
                        display_current_value="102.00",
                        display_previous_value="101.50",
                        display_change_value="0.50",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.MONTH,
                        is_default=False,
                        current_value=0.49261083743842365,
                        previous_value=None,
                        change_value=None,
                        display_current_value="0.49 %",
                        display_previous_value="",
                        display_change_value="",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.QUARTER,
                        is_default=False,
                        current_value=None,
                        previous_value=None,
                        change_value=None,
                        display_current_value="",
                        display_previous_value="",
                        display_change_value="",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.ANNUALIZED_QUARTER,
                        is_default=False,
                        current_value=None,
                        previous_value=None,
                        change_value=None,
                        display_current_value="",
                        display_previous_value="",
                        display_change_value="",
                    ),
                    _EconomicContextModeValues(
                        mode=IndicatorDisplayModeChoices.ANNUAL,
                        is_default=True,
                        current_value=2.0,
                        previous_value=2.0100502512562812,
                        change_value=-0.010050251256281229,
                        display_current_value="2.00 %",
                        display_previous_value="2.01 %",
                        display_change_value="-0.01 %",
                    ),
                    *passthrough_mode_values,
                ],
                comment=None,
                publication_date=publication_datetime.isoformat(),
            )
        ]


class TestInflationContext(TestCase):
    """Tests for always-on inflation context LLM context."""

    @patch(
        target=(
            "llm_analysis.services.market_analysis.context.economic_context."
            "INFLATION_CONTEXT_SERIES"
        ),
        new=(
            InflationSeriesKey(
                location=LocationChoices.US,
                ticker="CPIAUCSL",
            ),
        ),
    )
    def test_build_inflation_context_uses_default_mode(self) -> None:
        """
        GIVEN a configured CPI series with stored prints
        WHEN building inflation context
        THEN the latest default-mode values are returned
        """
        indicator: EconomicIndicatorInformationModel = (
            EconomicIndicatorInformationModel.objects.create(
                id=9101,
                location=LocationChoices.US,
                category=EconomicDataCategoryChoices.HOUSEHOLD,
                subcategory=EconomicDataSubcategoryChoices.PRICES,
                series_label="Consumer Price Index",
                full_name="United States CPI",
                technical_name="cpi",
                frequency=EconomicPublicationFrequencyChoices.MONTHLY,
                source=EconomicDataSourceChoices.FRED,
                ticker="CPIAUCSL",
                base_unit=IndicatorBaseUnitChoices.INDEX,
                base_currency="",
                default_mode=IndicatorDisplayModeChoices.RAW,
            )
        )
        for period, data_value in (
            (date(year=2026, month=2, day=1), 110.0),
            (date(year=2026, month=1, day=1), 100.0),
        ):
            EconomicDataModel.objects.create(
                indicator=indicator,
                period=period,
                data_value=data_value,
            )

        result: list[InflationContext] = build_inflation_context()
        assert result == [
            InflationContext(
                name="United States CPI",
                location=LocationChoices.US,
                period="2026-02-01",
                default_mode=IndicatorDisplayModeChoices.RAW.value,
                current_value=110.0,
                previous_value=100.0,
                change_value=10.0,
            )
        ]

    @patch(
        target=(
            "llm_analysis.services.market_analysis.context.economic_context."
            "INFLATION_CONTEXT_SERIES"
        ),
        new=(
            InflationSeriesKey(
                location=LocationChoices.US,
                ticker="CPIAUCSL",
            ),
        ),
    )
    def test_build_inflation_context_skips_series_without_prints(
        self,
    ) -> None:
        """
        GIVEN a configured inflation series with no stored prints
        WHEN building inflation context
        THEN that series is omitted
        """
        EconomicIndicatorInformationModel.objects.create(
            id=9102,
            location=LocationChoices.US,
            category=EconomicDataCategoryChoices.HOUSEHOLD,
            subcategory=EconomicDataSubcategoryChoices.PRICES,
            series_label="Consumer Price Index",
            full_name="United States CPI",
            technical_name="cpi",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
            source=EconomicDataSourceChoices.FRED,
            ticker="CPIAUCSL",
            base_unit=IndicatorBaseUnitChoices.INDEX,
            base_currency="",
            default_mode=IndicatorDisplayModeChoices.RAW,
        )

        result: list[InflationContext] = build_inflation_context()
        assert result == []

    @patch(
        target=(
            "llm_analysis.services.market_analysis.context.economic_context."
            "INFLATION_CONTEXT_SERIES"
        ),
        new=(
            InflationSeriesKey(
                location=LocationChoices.US,
                ticker="MISSING_TICKER",
            ),
        ),
    )
    def test_build_inflation_context_raises_when_indicator_missing(
        self,
    ) -> None:
        """
        GIVEN a configured inflation series with no matching indicator
        WHEN building inflation context
        THEN a ValueError is raised
        """
        with self.assertRaises(expected_exception=ValueError):
            build_inflation_context()


class TestCentralBankContext(TestCase):
    """Tests for central-bank LLM context including decision-day rates."""

    @patch(
        target=(
            "llm_analysis.services.market_analysis.context.central_bank_context."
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


class TestAuctionContext(TestCase):
    """Tests for bond-auction LLM context strength assessments."""

    def test_build_auction_context_flags_weak_cover_and_wide_tail(self) -> None:
        """
        GIVEN a completed FR auction with weak bid-to-cover and wide tail vs priors
        WHEN building auction context
        THEN demand_assessment is weak
        """
        as_of: date = date(year=2026, month=3, day=10)
        for offset in range(1, 11):
            BondAuctionModel.objects.create(
                location=LocationChoices.FR.value,
                auction_date=as_of - timedelta(days=offset * 30),
                maturity_date=as_of + timedelta(days=3650),
                security_identifier=f"FR-PRIOR-{offset}",
                announced_tenor_label="10-Year",
                tenor_bucket=BondAuctionTenorBucketChoices.TEN_YEAR.value,
                bond_type=BondAuctionBondTypeChoices.BOND.value,
                status=BondAuctionStatusChoices.COMPLETED.value,
                bid_to_cover=2.0,
                yield_tail_bps=1.0,
            )
        BondAuctionModel.objects.create(
            location=LocationChoices.FR.value,
            auction_date=as_of,
            maturity_date=as_of + timedelta(days=3650),
            security_identifier="FR-TODAY",
            announced_tenor_label="10-Year",
            tenor_bucket=BondAuctionTenorBucketChoices.TEN_YEAR.value,
            bond_type=BondAuctionBondTypeChoices.BOND.value,
            status=BondAuctionStatusChoices.COMPLETED.value,
            bid_to_cover=1.5,
            yield_tail_bps=1.5,
        )

        result: list[AuctionContextEntry] = build_auction_context(as_of=as_of)
        assert result == [
            AuctionContextEntry(
                location=LocationChoices.FR.value,
                auction_date="2026-03-10",
                tenor_bucket=BondAuctionTenorBucketChoices.TEN_YEAR.value,
                announced_tenor_label="10-Year",
                security_identifier="FR-TODAY",
                bid_to_cover=1.5,
                bid_to_cover_avg_prior=2.0,
                bid_to_cover_vs_avg_pct=-25.0,
                bid_to_cover_assessment="weak",
                spread_metric="yield_tail_bps",
                spread_bps=1.5,
                spread_avg_prior_bps=1.0,
                spread_vs_avg_pct=50.0,
                spread_assessment="weak",
                demand_assessment="weak",
            )
        ]


class TestEarningsContext(TestCase):
    """Tests for earnings LLM context surprise and weight."""

    def test_build_earnings_context_uses_current_announcement_after_roll(self) -> None:
        """
        GIVEN a rolled watchlist entry with current_announcement on as_of and a beat
        WHEN building earnings context
        THEN surprise_assessment is beat and weight is included
        """
        as_of: date = date(year=2026, month=10, day=30)
        EarningsWatchlistModel.objects.create(
            company="Apple",
            ticker="AAPL",
            equity_index=EquityIndexChoices.SPX.value,
            weight_pct=7.5,
            upcoming_announcement_datetime=datetime(
                year=2027, month=1, day=28, hour=21, minute=0, tzinfo=UTC
            ),
            upcoming_eps_expected=3.05,
            current_announcement_datetime=datetime(
                year=2026, month=10, day=30, hour=20, minute=30, tzinfo=UTC
            ),
            current_reporting_period_end=date(year=2026, month=9, day=30),
            current_eps=2.10,
            current_eps_expected=1.98,
            current_revenue=114_000_000_000.0,
            current_revenue_expected=110_000_000_000.0,
        )

        result: list[EarningsContextEntry] = build_earnings_context(as_of=as_of)
        assert result == [
            EarningsContextEntry(
                company="Apple",
                ticker="AAPL",
                location="US",
                equity_index=EquityIndexChoices.SPX.value,
                weight_pct=7.5,
                announcement_datetime="2026-10-30T20:30:00+00:00",
                eps_actual=2.10,
                eps_expected=1.98,
                eps_surprise=0.12,
                revenue_actual=114_000_000_000.0,
                revenue_expected=110_000_000_000.0,
                surprise_assessment="beat",
                equity_day_return_pct=None,
            )
        ]


def _create_spx_information_technology_move(
    *,
    as_of: date,
    subsector: EquitySubsectorChoices,
    weight: float,
    daily_return: float,
    contribution: float,
    top_equity: SectorTopEquityEntry,
) -> None:
    """Store one SPX Information Technology subsector move and its top equity."""
    IndexSubsectorDailyMoveModel.objects.create(
        date=as_of,
        equity_index=EquityIndexChoices.SPX.value,
        sector=EquitySectorChoices.INFORMATION_TECHNOLOGY,
        subsector=subsector,
        weight=weight,
        daily_return=daily_return,
        contribution=contribution,
        top_movers=[top_equity],
    )


class TestSectorContext(TestCase):
    """Tests for sector LLM context with top equities."""

    def test_build_sector_context_aggregates_subsectors_and_top_equities(self) -> None:
        """
        GIVEN two SPX subsector moves under one sector
        WHEN building sector context
        THEN the sector aggregates and keeps the top equity by contribution
        """
        as_of: date = date(year=2026, month=3, day=10)
        nvidia: SectorTopEquityEntry = SectorTopEquityEntry(
            company="Nvidia",
            ticker="NVDA",
            weight=5.0,
            daily_return=3.0,
            contribution=0.15,
        )
        microsoft: SectorTopEquityEntry = SectorTopEquityEntry(
            company="Microsoft",
            ticker="MSFT",
            weight=4.0,
            daily_return=-1.0,
            contribution=-0.04,
        )
        _create_spx_information_technology_move(
            as_of=as_of,
            subsector=EquitySubsectorChoices.SEMICONDUCTORS,
            weight=8.0,
            daily_return=2.0,
            contribution=0.16,
            top_equity=nvidia,
        )
        _create_spx_information_technology_move(
            as_of=as_of,
            subsector=EquitySubsectorChoices.SOFTWARE,
            weight=4.0,
            daily_return=-1.0,
            contribution=-0.04,
            top_equity=microsoft,
        )

        result: list[SectorContextEntry] = build_sector_context(as_of=as_of)
        assert result == [
            SectorContextEntry(
                location=LocationChoices.US,
                equity_index=EquityIndexChoices.SPX,
                sector=EquitySectorChoices.INFORMATION_TECHNOLOGY,
                weight=12.0,
                daily_return=1.0,
                contribution=0.12,
                top_equities=[nvidia, microsoft],
                materiality=None,
            )
        ]

    def test_build_investment_strategy_context_rolls_subsectors_into_strategies(
        self,
    ) -> None:
        """
        GIVEN SPX software and semiconductor moves on one date
        WHEN building investment-strategy context
        THEN Sensitive carries the combined weight, return, and history
        """
        as_of: date = date(year=2026, month=3, day=12)
        _create_spx_information_technology_move(
            as_of=as_of,
            subsector=EquitySubsectorChoices.SEMICONDUCTORS,
            weight=8.0,
            daily_return=2.0,
            contribution=0.16,
            top_equity=SectorTopEquityEntry(
                company="Nvidia",
                ticker="NVDA",
                weight=5.0,
                daily_return=3.0,
                contribution=0.15,
            ),
        )
        _create_spx_information_technology_move(
            as_of=as_of,
            subsector=EquitySubsectorChoices.SOFTWARE,
            weight=4.0,
            daily_return=-1.0,
            contribution=-0.04,
            top_equity=SectorTopEquityEntry(
                company="Microsoft",
                ticker="MSFT",
                weight=4.0,
                daily_return=-1.0,
                contribution=-0.04,
            ),
        )

        result: list[InvestmentStrategyContextEntry] = (
            build_investment_strategy_context(as_of=as_of)
        )
        assert result == [
            InvestmentStrategyContextEntry(
                location=LocationChoices.US,
                equity_index=EquityIndexChoices.SPX,
                strategy=InvestmentStrategyChoices.SENSITIVE,
                weight=12.0,
                daily_return=1.0,
                contribution=0.12,
                daily_returns=[1.0],
                materiality=None,
            )
        ]


class TestUpcomingCalendarContext(TestCase):
    """Tests for forward calendar and holiday / weekend positioning notes."""

    def test_build_upcoming_calendar_flags_friday_and_thanksgiving_break(
        self,
    ) -> None:
        """
        GIVEN a Friday session with US Thanksgiving the following Thursday
        WHEN building upcoming calendar context
        THEN weekend note and a Thanksgiving closure stretch are present
        """
        as_of: date = date(year=2025, month=11, day=21)  # Friday
        thanksgiving: date = date(year=2025, month=11, day=27)
        HolidayModel.objects.create(
            date=thanksgiving,
            name="Thanksgiving Day",
            location=LocationChoices.US.value,
        )

        result: UpcomingCalendarContext = build_upcoming_calendar_context(as_of=as_of)
        assert result == UpcomingCalendarContext(
            as_of="2025-11-21",
            window_start="2025-11-22",
            window_end="2025-11-28",
            lookahead_days=7,
            weekday="Friday",
            is_friday=True,
            days_until_weekend=0,
            events=[
                UpcomingEventContextEntry(
                    date="2025-11-27",
                    time_str="Holiday",
                    name="Thanksgiving Day",
                    location="United States",
                    event_type="holiday",
                    period="",
                    is_holiday=True,
                )
            ],
            holiday_closure_stretches=[
                HolidayClosureStretch(
                    location="United States",
                    start_date="2025-11-27",
                    end_date="2025-11-27",
                    closed_calendar_days=1,
                    holiday_names=["Thanksgiving Day"],
                    precedes_reporting_session=False,
                )
            ],
            positioning_notes=[
                "Reporting session is Friday; weekend positioning can dampen risk "
                "appetite into the close.",
                "United States markets close for Thanksgiving Day (1 calendar days, "
                "from 2025-11-27 through 2025-11-27); sessions before the break can "
                "see position adjustment / de-risking.",
            ],
        )

    def test_build_upcoming_calendar_includes_cb_decision_anticipation_note(
        self,
    ) -> None:
        """
        GIVEN an FOMC decision within the next 7 days
        WHEN building upcoming calendar context
        THEN positioning_notes mention the policy decision ahead
        """
        as_of: date = date(year=2025, month=12, day=10)
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            date=datetime(
                year=2025, month=12, day=17, hour=19, minute=0, second=0, tzinfo=UTC
            ),
        )

        result: UpcomingCalendarContext = build_upcoming_calendar_context(as_of=as_of)
        assert result == UpcomingCalendarContext(
            as_of="2025-12-10",
            window_start="2025-12-11",
            window_end="2025-12-17",
            lookahead_days=7,
            weekday="Wednesday",
            is_friday=False,
            days_until_weekend=2,
            events=[
                UpcomingEventContextEntry(
                    date="2025-12-17",
                    time_str="20:00",
                    name="Federal Reserve (FRB) Rates Decision",
                    location="United States",
                    event_type="economic",
                    period="",
                    is_holiday=False,
                )
            ],
            holiday_closure_stretches=[],
            positioning_notes=[
                "Major policy decisions ahead (2025-12-17 Federal Reserve (FRB) "
                "Rates Decision); markets often quiet or adjust positioning in the "
                "sessions before."
            ],
        )


class TestMarketTechnicalContext(TestCase):
    """Tests for equity-index market technical LLM context."""

    def test_build_market_technical_context_flags_multi_day_bullish_run(self) -> None:
        """
        GIVEN an equity index with four consecutive up sessions
        WHEN building market technical context
        THEN a bullish entry with streak_sessions=4 is returned
        """
        as_of: date = date(year=2026, month=3, day=10)
        asset: AssetModel = AssetModel.objects.create(
            short_name="SPX",
            full_name="S&P 500",
            asset_id=9101,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            ticker="^GSPC",
            source=PriceSourceChoices.YAHOO,
        )
        # Newest-first path: 100 → 101 → 102 → 103 → 104 over five closes = 4 up days.
        for offset, price in (
            (4, 100.0),
            (3, 101.0),
            (2, 102.0),
            (1, 103.0),
            (0, 104.0),
        ):
            MarketPriceModel.objects.create(
                asset=asset,
                date=as_of - timedelta(days=offset),
                price=price,
            )

        result: list[MarketTechnicalContextEntry] = build_market_technical_context(
            as_of=as_of
        )
        assert result == [
            MarketTechnicalContextEntry(
                short_name="SPX",
                ticker="^GSPC",
                direction="bullish",
                streak_sessions=4,
                streak_return_pct=4.0,
                as_of_date="2026-03-10",
                streak_start_date="2026-03-06",
            )
        ]

    def test_build_market_technical_context_ignores_short_runs(self) -> None:
        """
        GIVEN an equity index with only two consecutive up sessions
        WHEN building market technical context
        THEN no technical entry is returned
        """
        as_of: date = date(year=2026, month=3, day=10)
        asset: AssetModel = AssetModel.objects.create(
            short_name="CAC",
            full_name="CAC 40",
            asset_id=9102,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            ticker="^FCHI",
            source=PriceSourceChoices.YAHOO,
        )
        for offset, price in ((2, 100.0), (1, 101.0), (0, 102.0)):
            MarketPriceModel.objects.create(
                asset=asset,
                date=as_of - timedelta(days=offset),
                price=price,
            )

        assert build_market_technical_context(as_of=as_of) == []


class TestMarketContext(TestCase):
    """Tests for verified market-price LLM context including prior-session DoD."""

    def _get_one_observation_materiality(
        self, *, change_unit: str
    ) -> HistoricalMateriality:
        """Return materiality when only one prior change exists and the absolute threshold is met."""
        return HistoricalMateriality(
            change_unit=change_unit,
            historical_mean_15d=None,
            historical_std_15d=None,
            z_score_15d=None,
            z_score_band_15d=None,
            abs_change_percentile_15d=None,
            percentile_band_15d=None,
            historical_mean_60d=None,
            historical_std_60d=None,
            z_score_60d=None,
            z_score_band_60d=None,
            abs_change_percentile_60d=None,
            percentile_band_60d=None,
            historical_mean_252d=None,
            historical_std_252d=None,
            z_score_252d=None,
            z_score_band_252d=None,
            abs_change_percentile_252d=None,
            percentile_band_252d=None,
            historical_observation_count_15d=1,
            historical_observation_count_60d=1,
            historical_observation_count_252d=1,
            is_material=True,
            materiality_reasons=["absolute_threshold"],
        )

    def test_build_market_context_includes_prior_session_dod(self) -> None:
        """
        GIVEN an equity with three consecutive session closes
        WHEN building market context
        THEN as-of DoD and previous_change_dod* are both populated
        """
        as_of: date = date(year=2026, month=3, day=10)
        asset: AssetModel = AssetModel.objects.create(
            short_name="SPX",
            full_name="S&P 500",
            asset_id=9201,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            ticker="^GSPC",
            source=PriceSourceChoices.YAHOO,
        )
        for offset, price in ((2, 100.0), (1, 102.0), (0, 104.0)):
            MarketPriceModel.objects.create(
                asset=asset,
                date=as_of - timedelta(days=offset),
                price=price,
            )

        result: list[MarketContextEntry] = build_market_context(as_of=as_of)
        assert result == [
            MarketContextEntry(
                short_name="SPX",
                ticker="^GSPC",
                asset_class=AssetClassChoices.EQUITY_INDEX,
                date="2026-03-10",
                price=104.0,
                source=PriceSourceChoices.YAHOO,
                previous_date="2026-03-09",
                previous_price=102.0,
                previous_previous_date="2026-03-08",
                previous_previous_price=100.0,
                change_dod=2.0,
                change_dod_pct=(2.0 / 102.0) * 100,
                change_dod_bps=None,
                change_dod_pts=None,
                previous_change_dod=2.0,
                previous_change_dod_pct=2.0,
                previous_change_dod_bps=None,
                previous_change_dod_pts=None,
                # History does not reach as_of-7d / as_of-30d, so WoW/MoM stay null.
                change_wow_pct=None,
                change_wow_bps=None,
                change_wow_pts=None,
                change_mom_pct=None,
                change_mom_bps=None,
                change_mom_pts=None,
                materiality=self._get_one_observation_materiality(change_unit="%"),
            )
        ]

    def test_build_market_context_prior_session_dod_null_without_two_back(
        self,
    ) -> None:
        """
        GIVEN an equity with only two session closes
        WHEN building market context
        THEN previous_change_dod* and previous_previous_* are null
        """
        as_of: date = date(year=2026, month=3, day=10)
        asset: AssetModel = AssetModel.objects.create(
            short_name="CAC",
            full_name="CAC 40",
            asset_id=9202,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
            ticker="^FCHI",
            source=PriceSourceChoices.YAHOO,
        )
        for offset, price in ((1, 100.0), (0, 101.0)):
            MarketPriceModel.objects.create(
                asset=asset,
                date=as_of - timedelta(days=offset),
                price=price,
            )

        result: list[MarketContextEntry] = build_market_context(as_of=as_of)
        assert result == [
            MarketContextEntry(
                short_name="CAC",
                ticker="^FCHI",
                asset_class=AssetClassChoices.EQUITY_INDEX,
                date="2026-03-10",
                price=101.0,
                source=PriceSourceChoices.YAHOO,
                previous_date="2026-03-09",
                previous_price=100.0,
                previous_previous_date=None,
                previous_previous_price=None,
                change_dod=1.0,
                change_dod_pct=1.0,
                change_dod_bps=None,
                change_dod_pts=None,
                previous_change_dod=None,
                previous_change_dod_pct=None,
                previous_change_dod_bps=None,
                previous_change_dod_pts=None,
                change_wow_pct=None,
                change_wow_bps=None,
                change_wow_pts=None,
                change_mom_pct=None,
                change_mom_bps=None,
                change_mom_pts=None,
                # Absolute threshold (>1.25%) is not met; history too short for stats.
                materiality=None,
            )
        ]

    def test_build_market_context_prior_session_dod_bps_for_rates(self) -> None:
        """
        GIVEN a rates asset with three session closes
        WHEN building market context
        THEN prior-session DoD is expressed in bps, not percent
        """
        as_of: date = date(year=2026, month=3, day=10)
        asset: AssetModel = AssetModel.objects.create(
            short_name="UST10Y",
            full_name="US 10Y",
            asset_id=9203,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.GOVERNMENT_BOND_RATE,
            ticker="^TNX",
            source=PriceSourceChoices.YAHOO,
        )
        for offset, price in ((2, 4.0), (1, 5.0), (0, 4.5)):
            MarketPriceModel.objects.create(
                asset=asset,
                date=as_of - timedelta(days=offset),
                price=price,
            )

        result: list[MarketContextEntry] = build_market_context(as_of=as_of)
        assert result == [
            MarketContextEntry(
                short_name="UST10Y",
                ticker="^TNX",
                asset_class=AssetClassChoices.RATES,
                date="2026-03-10",
                price=4.5,
                source=PriceSourceChoices.YAHOO,
                previous_date="2026-03-09",
                previous_price=5.0,
                previous_previous_date="2026-03-08",
                previous_previous_price=4.0,
                change_dod=-0.5,
                change_dod_pct=None,
                change_dod_bps=-50.0,
                change_dod_pts=None,
                previous_change_dod=1.0,
                previous_change_dod_pct=None,
                previous_change_dod_bps=100.0,
                previous_change_dod_pts=None,
                change_wow_pct=None,
                change_wow_bps=None,
                change_wow_pts=None,
                change_mom_pct=None,
                change_mom_bps=None,
                change_mom_pts=None,
                materiality=self._get_one_observation_materiality(change_unit="bps"),
            )
        ]
