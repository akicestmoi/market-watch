"""Tests for central bank rate-path inference services."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

import pytest
from django.test import TestCase

from central_banks_overview.models import (
    CentralBankChoices,
    CentralBankMeetingModel,
    StirFuturesModel,
    StirFuturesNameChoices,
    StirFuturesSourceChoices,
)
from central_banks_overview.services.central_banks_meetings import (
    CentralBankMeetingDates,
)
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
    ProbabilitiesByStep,
)
from central_banks_overview.services.probability_inference.output_probability_matrix import (
    calculate_probability_changes,
    get_central_bank_effective_rate,
    get_central_bank_probability_matrices,
    get_fall_back_rate,
)
from market_overview.models.common import LocationChoices
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
)


class TestCentralBankInferenceServices(TestCase):
    """Test cases for central_banks_inference functions."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.test_date: date = date(year=2025, month=12, day=15)
        self.test_date_earlier: date = date(year=2025, month=12, day=10)

        # Create EFFR asset (for FRB)
        self.effr_asset: AssetModel = AssetModel.objects.create(
            short_name="EFFR",
            full_name="Effective Fed Funds Rate",
            asset_id=7,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.INTERBANK_RATE,
            location=LocationChoices.US,
            ticker="500",
        )

        # Create ESTR asset (for ECB)
        self.estr_asset: AssetModel = AssetModel.objects.create(
            short_name="ESTR",
            full_name="Euro Short-Term Rate",
            asset_id=8,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.INTERBANK_RATE,
            location=LocationChoices.EU,
            ticker="ESTR",
        )

        # Create MUTAN asset (for BOJ)
        self.mutan_asset: AssetModel = AssetModel.objects.create(
            short_name="MUTAN",
            full_name="Uncollateralized Overnight Call Rate",
            asset_id=9,
            asset_class=AssetClassChoices.RATES,
            asset_type=AssetTypeChoices.INTERBANK_RATE,
            location=LocationChoices.JP,
            ticker="MUTAN",
        )

        # Create market prices
        self.effr_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.effr_asset,
            date=self.test_date,
            price=3.64,
        )

        self.effr_price_earlier: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.effr_asset,
            date=self.test_date_earlier,
            price=3.5,
        )

    def test_get_central_bank_effective_rate_success(self) -> None:
        """
        GIVEN market price for central bank target rate
        WHEN getting effective rate
        THEN the correct rate is returned
        """
        result: float | None = get_central_bank_effective_rate(
            central_bank=CentralBankChoices.FRB, target_date=self.test_date
        )
        assert result == 3.64

    def test_get_fall_back_rate_success(self) -> None:
        """
        GIVEN no market price for target date but earlier price exists
        WHEN getting fall back rate
        THEN the last available price is returned
        """
        result: float = get_fall_back_rate(
            central_bank=CentralBankChoices.FRB,
            target_date=date(year=2025, month=12, day=20),
        )
        assert result == 3.64

    def test_get_fall_back_rate_with_earlier_date(self) -> None:
        """
        GIVEN multiple market prices
        WHEN getting fall back rate for a date
        THEN the most recent price before or on that date is returned
        """
        result: float = get_fall_back_rate(
            central_bank=CentralBankChoices.FRB, target_date=self.test_date_earlier
        )
        assert result == 3.5

    def test_get_central_bank_effective_rate_missing_price_returns_none(self) -> None:
        """
        GIVEN no market price for central bank target rate on target date
        WHEN getting effective rate
        THEN None is returned so callers can fall back
        """
        MarketPriceModel.objects.all().delete()
        assert (
            get_central_bank_effective_rate(
                central_bank=CentralBankChoices.FRB, target_date=self.test_date
            )
            is None
        )

    def test_get_central_bank_effective_rate_null_price_returns_none(self) -> None:
        """
        GIVEN a MarketPrice row with null price (holiday / T+1 lag)
        WHEN getting effective rate
        THEN None is returned so callers can fall back
        """
        MarketPriceModel.objects.filter(
            date=self.test_date, asset__short_name="EFFR"
        ).update(price=None)
        assert (
            get_central_bank_effective_rate(
                central_bank=CentralBankChoices.FRB, target_date=self.test_date
            )
            is None
        )

    def test_get_fall_back_rate_no_prices_error(self) -> None:
        """
        GIVEN no market prices at all
        WHEN getting fall back rate
        THEN a ValueError is raised
        """
        MarketPriceModel.objects.all().delete()
        with pytest.raises(ValueError) as exc_info:
            get_fall_back_rate(
                central_bank=CentralBankChoices.FRB, target_date=self.test_date
            )
        assert str(exc_info.value) == "No rates found before 2025-12-15 for FRB"

    def test_get_fall_back_rate_only_future_prices_error(self) -> None:
        """
        GIVEN only prices after target date
        WHEN getting fall back rate
        THEN a ValueError is raised
        """
        MarketPriceModel.objects.all().delete()
        MarketPriceModel.objects.create(
            asset=self.effr_asset,
            date=date(year=2026, month=2, day=1),
            price=3.75,
        )
        with pytest.raises(ValueError) as exc_info:
            get_fall_back_rate(
                central_bank=CentralBankChoices.FRB, target_date=self.test_date
            )
        assert str(exc_info.value) == "No rates found before 2025-12-15 for FRB"

    def test_get_fall_back_rate_with_none_prices(self) -> None:
        """
        GIVEN market prices with None values
        WHEN getting fall back rate
        THEN None prices are skipped and last non-None price is returned
        """
        MarketPriceModel.objects.all().delete()

        # Create price with None value
        MarketPriceModel.objects.create(
            asset=self.effr_asset,
            date=date(year=2026, month=1, day=5),
            price=None,
        )

        # Create valid price
        MarketPriceModel.objects.create(
            asset=self.effr_asset,
            date=date(year=2026, month=1, day=10),
            price=3.5,
        )

        # Create another None price
        MarketPriceModel.objects.create(
            asset=self.effr_asset,
            date=date(year=2026, month=1, day=12),
            price=None,
        )

        result: float = get_fall_back_rate(
            central_bank=CentralBankChoices.FRB,
            target_date=date(year=2026, month=1, day=15),
        )
        assert result == 3.5

    def test_calculate_probability_changes(self) -> None:
        """
        GIVEN current and previous probability matrices
        WHEN calculating probability changes
        THEN the differences between probabilities are returned
        """
        previous_matrix: CentralBankProbabilityMatrix = CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2026, month=3, day=20),
                date(year=2026, month=5, day=1),
            ],
            probability_matrix=[
                {
                    "expected_rate_step": -25,
                    "probabilities": [0.1, 0.05],
                },
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.7, 0.75],
                },
                {
                    "expected_rate_step": 25,
                    "probabilities": [0.2, 0.20],
                },
            ],
        )
        current_matrix: CentralBankProbabilityMatrix = CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2026, month=3, day=20),
                date(year=2026, month=5, day=1),
            ],
            probability_matrix=[
                {
                    "expected_rate_step": -25,
                    "probabilities": [0.05, 0.02],
                },
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.75, 0.80],
                },
                {
                    "expected_rate_step": 25,
                    "probabilities": [0.20, 0.18],
                },
            ],
        )

        result: CentralBankProbabilityMatrix = calculate_probability_changes(
            probability_matrix=current_matrix,
            previous_probability_matrix=previous_matrix,
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2026, month=3, day=20),
                date(year=2026, month=5, day=1),
            ],
            probability_matrix=[
                ProbabilitiesByStep(
                    expected_rate_step=-25,
                    probabilities=[-0.05, -0.03],
                ),
                ProbabilitiesByStep(
                    expected_rate_step=0,
                    probabilities=[0.05, 0.05],
                ),
                ProbabilitiesByStep(
                    expected_rate_step=25,
                    probabilities=[0.0, -0.02],
                ),
            ],
        )

    def test_calculate_probability_changes_with_some_different_meeting_dates(
        self,
    ) -> None:
        """
        GIVEN current and previous probability matrices with different meeting dates
        (e.g., after a meeting has occurred)
        WHEN calculating probability changes
        THEN probabilities are aligned by meeting date, not by index
        """
        previous_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [
                date(year=2026, month=1, day=31),
                date(year=2026, month=3, day=20),
                date(year=2026, month=5, day=1),
            ],
            "probability_matrix": [
                {
                    "expected_rate_step": -25,
                    "probabilities": [0.10, 0.12, 0.15],
                },
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.70, 0.68, 0.65],
                },
                {
                    "expected_rate_step": 25,
                    "probabilities": [0.20, 0.20, 0.20],
                },
            ],
        }
        current_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [
                date(year=2026, month=3, day=20),
                date(year=2026, month=5, day=1),
                date(year=2026, month=6, day=12),  # new meeting
            ],
            "probability_matrix": [
                {
                    "expected_rate_step": -25,
                    "probabilities": [0.15, 0.18, 0.20],
                },
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.65, 0.62, 0.60],
                },
                {
                    "expected_rate_step": 25,
                    "probabilities": [0.20, 0.20, 0.20],
                },
            ],
        }

        result: CentralBankProbabilityMatrix = calculate_probability_changes(
            probability_matrix=current_matrix,
            previous_probability_matrix=previous_matrix,
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2026, month=3, day=20),
                date(year=2026, month=5, day=1),
                date(year=2026, month=6, day=12),
            ],
            probability_matrix=[
                ProbabilitiesByStep(
                    expected_rate_step=-25,
                    probabilities=[0.03, 0.03, 0.2],
                ),
                ProbabilitiesByStep(
                    expected_rate_step=0,
                    probabilities=[-0.03, -0.03, 0.6],
                ),
                ProbabilitiesByStep(
                    expected_rate_step=25,
                    probabilities=[0.0, 0.0, 0.2],
                ),
            ],
        )

    def test_calculate_probability_changes_with_all_different_meeting_dates(
        self,
    ) -> None:
        """
        GIVEN current and previous probability matrices with all different meeting dates
        WHEN calculating probability changes
        THEN probabilities and meeting dates are those of the current matrix
        """
        current_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [
                date(year=2026, month=1, day=31),
                date(year=2026, month=3, day=20),
                date(year=2026, month=5, day=1),
            ],
            "probability_matrix": [
                {
                    "expected_rate_step": -25,
                    "probabilities": [0.10, 0.12, 0.15],
                },
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.70, 0.68, 0.65],
                },
                {
                    "expected_rate_step": 25,
                    "probabilities": [0.20, 0.20, 0.20],
                },
            ],
        }
        previous_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [
                date(year=2025, month=3, day=20),
                date(year=2025, month=5, day=1),
                date(year=2025, month=6, day=12),
            ],
            "probability_matrix": [
                {
                    "expected_rate_step": -25,
                    "probabilities": [0.15, 0.18, 0.20],
                },
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.70, 0.68, 0.65],
                },
                {
                    "expected_rate_step": 25,
                    "probabilities": [0.25, 0.28, 0.30],
                },
            ],
        }

        result: CentralBankProbabilityMatrix = calculate_probability_changes(
            probability_matrix=current_matrix,
            previous_probability_matrix=previous_matrix,
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[
                date(year=2026, month=1, day=31),
                date(year=2026, month=3, day=20),
                date(year=2026, month=5, day=1),
            ],
            probability_matrix=[
                ProbabilitiesByStep(
                    expected_rate_step=-25,
                    probabilities=[0.10, 0.12, 0.15],
                ),
                ProbabilitiesByStep(
                    expected_rate_step=0,
                    probabilities=[0.70, 0.68, 0.65],
                ),
                ProbabilitiesByStep(
                    expected_rate_step=25,
                    probabilities=[0.20, 0.20, 0.20],
                ),
            ],
        )

    def test_calculate_probability_changes_single_meeting(self) -> None:
        """
        GIVEN probability matrices with single meeting
        WHEN calculating probability changes
        THEN the differences are calculated correctly
        """
        previous_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.ECB,
            "meeting_dates": [date(year=2026, month=4, day=15)],
            "probability_matrix": [
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.6],
                },
            ],
        }

        current_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.ECB,
            "meeting_dates": [date(year=2026, month=4, day=15)],
            "probability_matrix": [
                {
                    "expected_rate_step": 0,
                    "probabilities": [0.8],
                },
            ],
        }

        result: CentralBankProbabilityMatrix = calculate_probability_changes(
            probability_matrix=current_matrix,
            previous_probability_matrix=previous_matrix,
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.ECB,
            meeting_dates=[date(year=2026, month=4, day=15)],
            probability_matrix=[
                ProbabilitiesByStep(
                    expected_rate_step=0,
                    probabilities=[0.2],
                ),
            ],
        )

    @patch(
        "central_banks_overview.services.probability_inference.output_probability_matrix.stir_prices_ingestion.get_futures_prices"
    )
    @patch(
        "central_banks_overview.services.probability_inference.output_probability_matrix.central_banks_meetings.get_central_bank_meeting_dates"
    )
    def test_get_central_bank_probability_matrices_empty_list_invalid_prices(
        self,
        mock_meetings: MagicMock,
        mock_futures: MagicMock,
    ) -> None:
        """
        GIVEN futures prices with None or <= 0 values
        WHEN getting central bank probability matrices
        THEN empty probability_matrix list is returned
        """
        # Create meeting date
        meeting: CentralBankMeetingModel = CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            date=datetime(
                year=2026,
                month=3,
                day=20,
                hour=13,
                minute=0,
                second=0,
                tzinfo=UTC,
            ),
        )

        # Create futures with invalid prices (None) but that cover the meeting date
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.03",
            first_accrual_date=date(year=2026, month=3, day=1),
            last_accrual_date=date(year=2026, month=3, day=31),
            date=self.test_date,
            price=None,  # Invalid price
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        # Add future after meeting date (required for validation)
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.04",
            first_accrual_date=date(year=2026, month=4, day=1),
            last_accrual_date=date(year=2026, month=4, day=30),
            date=self.test_date,
            price=None,  # Invalid price
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )

        meeting_dates_list: list[CentralBankMeetingDates] = [
            CentralBankMeetingDates(
                central_bank=CentralBankChoices.FRB,
                meeting_dates=[meeting.date],
            )
        ]
        futures_list: list[StirFuturesModel] = list(
            StirFuturesModel.objects.filter(
                central_bank=CentralBankChoices.FRB, date=self.test_date
            )
        )

        mock_meetings.return_value = meeting_dates_list
        mock_futures.return_value = futures_list

        result: list[CentralBankProbabilityMatrix] = (
            get_central_bank_probability_matrices(
                target_date=self.test_date, central_banks=[CentralBankChoices.FRB]
            )
        )
        assert result == [
            CentralBankProbabilityMatrix(
                central_bank=CentralBankChoices.FRB,
                meeting_dates=[date(year=2026, month=3, day=20)],
                probability_matrix=[],
            ),
        ]

    @patch(
        "central_banks_overview.services.probability_inference.output_probability_matrix.stir_prices_ingestion.get_futures_prices"
    )
    @patch(
        "central_banks_overview.services.probability_inference.output_probability_matrix.central_banks_meetings.get_central_bank_meeting_dates"
    )
    def test_get_central_bank_probability_matrices_empty_list_zero_prices(
        self,
        mock_meetings: MagicMock,
        mock_futures: MagicMock,
    ) -> None:
        """
        GIVEN futures prices with 0 or negative values
        WHEN getting central bank probability matrices
        THEN empty probability_matrix list is returned
        """
        # Create meeting date
        meeting: CentralBankMeetingModel = CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            date=datetime(
                year=2026,
                month=3,
                day=20,
                hour=13,
                minute=0,
                second=0,
                tzinfo=UTC,
            ),
        )

        # Create futures with invalid prices (0.0) but that cover the meeting date
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.03",
            first_accrual_date=date(year=2026, month=3, day=1),
            last_accrual_date=date(year=2026, month=3, day=31),
            date=self.test_date,
            price=0.0,  # Invalid price
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        # Add future after meeting date (required for validation)
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.04",
            first_accrual_date=date(year=2026, month=4, day=1),
            last_accrual_date=date(year=2026, month=4, day=30),
            date=self.test_date,
            price=0.0,  # Invalid price
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )

        meeting_dates_list: list[CentralBankMeetingDates] = [
            CentralBankMeetingDates(
                central_bank=CentralBankChoices.FRB,
                meeting_dates=[meeting.date],
            )
        ]
        futures_list: list[StirFuturesModel] = list(
            StirFuturesModel.objects.filter(
                central_bank=CentralBankChoices.FRB, date=self.test_date
            )
        )

        mock_meetings.return_value = meeting_dates_list
        mock_futures.return_value = futures_list

        result: list[CentralBankProbabilityMatrix] = (
            get_central_bank_probability_matrices(
                target_date=self.test_date, central_banks=[CentralBankChoices.FRB]
            )
        )
        assert result == [
            CentralBankProbabilityMatrix(
                central_bank=CentralBankChoices.FRB,
                meeting_dates=[date(year=2026, month=3, day=20)],
                probability_matrix=[],
            ),
        ]

    def test_calculate_probability_changes_empty_matrices(self) -> None:
        """
        GIVEN probability matrices with empty probability_matrix lists
        WHEN calculating probability changes
        THEN empty probability_matrix list is returned
        """
        current_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2026, month=3, day=20)],
            "probability_matrix": [],
        }
        previous_matrix: CentralBankProbabilityMatrix = {
            "central_bank": CentralBankChoices.FRB,
            "meeting_dates": [date(year=2026, month=3, day=20)],
            "probability_matrix": [],
        }

        result: CentralBankProbabilityMatrix = calculate_probability_changes(
            probability_matrix=current_matrix,
            previous_probability_matrix=previous_matrix,
        )
        assert result == CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.FRB,
            meeting_dates=[date(year=2026, month=3, day=20)],
            probability_matrix=[],
        )
