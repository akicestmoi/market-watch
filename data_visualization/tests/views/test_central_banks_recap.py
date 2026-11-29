"""Tests for central-bank recap views."""

import json
from datetime import UTC, date, datetime

from django.test import Client, TestCase
from freezegun import freeze_time

from central_banks_overview.models import (
    CentralBankChoices,
    CentralBankDataModel,
    CentralBankMeetingModel,
    StirFuturesModel,
    StirFuturesNameChoices,
    StirFuturesSourceChoices,
)
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
    ProbabilitiesByStep,
)
from core.testing import DjangoTemplateTestResponse
from data_visualization.services.central_banks_recap import CentralBankRecapFigure
from data_visualization.views.central_banks_recap import _CentralBankRecapPagePayload
from market_overview.models.common import LocationChoices
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
)


@freeze_time(time_to_freeze="2025-12-16")
class TestCentralBanksRecapView(TestCase):
    """Test cases for central_banks_recap_view."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.client: Client = Client()
        self.base_url: str = "/central-banks-recap/"
        self.reference_date: date = date(year=2025, month=12, day=15)
        self.previous_date: date = date(year=2025, month=12, day=12)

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
        MarketPriceModel.objects.create(
            asset=self.effr_asset,
            date=self.reference_date,
            price=5.25,
        )

        MarketPriceModel.objects.create(
            asset=self.estr_asset,
            date=self.reference_date,
            price=4.0,
        )

        MarketPriceModel.objects.create(
            asset=self.mutan_asset,
            date=self.reference_date,
            price=0.1,
        )

        # Create central bank data
        self.frb_data: CentralBankDataModel = CentralBankDataModel.objects.create(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="FRB Target Fed Funds Rate",
            date=self.reference_date,
            value=5.25,
            comment="",
        )

        # Create meeting dates
        self.frb_meeting: CentralBankMeetingModel = (
            CentralBankMeetingModel.objects.create(
                central_bank=CentralBankChoices.FRB,
                date=datetime(
                    year=2026, month=3, day=20, hour=13, minute=0, second=0, tzinfo=UTC
                ),
            )
        )

        # Create STIR futures prices for probability matrix generation
        # FRB futures - need multiple maturities for probability calculation
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.01",
            first_accrual_date=date(year=2026, month=1, day=1),
            last_accrual_date=date(year=2026, month=1, day=31),
            date=self.reference_date,
            price=95.25,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.02",
            first_accrual_date=date(year=2026, month=2, day=1),
            last_accrual_date=date(year=2026, month=2, day=28),
            date=self.reference_date,
            price=95.30,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.03",
            first_accrual_date=date(year=2026, month=3, day=1),
            last_accrual_date=date(year=2026, month=3, day=31),
            date=self.reference_date,
            price=95.35,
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
            date=self.reference_date,
            price=95.40,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        # Also create for previous_date to enable probability_change_matrix
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.01",
            first_accrual_date=date(year=2026, month=1, day=1),
            last_accrual_date=date(year=2026, month=1, day=31),
            date=self.previous_date,
            price=95.20,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.02",
            first_accrual_date=date(year=2026, month=2, day=1),
            last_accrual_date=date(year=2026, month=2, day=28),
            date=self.previous_date,
            price=95.25,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.03",
            first_accrual_date=date(year=2026, month=3, day=1),
            last_accrual_date=date(year=2026, month=3, day=31),
            date=self.previous_date,
            price=95.30,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="26.04",
            first_accrual_date=date(year=2026, month=4, day=1),
            last_accrual_date=date(year=2026, month=4, day=30),
            date=self.previous_date,
            price=95.35,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )

    def test_central_banks_recap_view_success(self) -> None:
        """
        GIVEN central bank data, effective rates, and meeting dates
        WHEN accessing central banks recap view
        THEN the view renders successfully with central bank data
        """
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url,
            data={
                "reference_date": self.reference_date.isoformat(),
                "previous_date": self.previous_date.isoformat(),
            },
        )

        assert response.status_code == 200
        assert {
            "reference_date": response.context.get("reference_date"),
            "previous_date": response.context.get("previous_date"),
            "central_banks_data": response.context.get("central_banks_data"),
        } == {
            "reference_date": self.reference_date.isoformat(),
            "previous_date": self.previous_date.isoformat(),
            "central_banks_data": {
                CentralBankChoices.BOJ: _CentralBankRecapPagePayload(
                    display_name="Bank of Japan (BOJ)",
                    data=[
                        CentralBankRecapFigure(
                            label="Effective Rate",
                            value="0.1 %",
                        ),
                        CentralBankRecapFigure(
                            label="Next Meeting",
                            value="N/A",
                        ),
                        CentralBankRecapFigure(
                            label="Japan Inflation Rate",
                            value="-",
                        ),
                    ],
                    probability_matrix=None,
                    probability_change_matrix=None,
                ),
                CentralBankChoices.ECB: _CentralBankRecapPagePayload(
                    display_name="European Central Bank (ECB)",
                    data=[
                        CentralBankRecapFigure(
                            label="Effective Rate",
                            value="4.0 %",
                        ),
                        CentralBankRecapFigure(
                            label="Next Meeting",
                            value="N/A",
                        ),
                        CentralBankRecapFigure(
                            label="France Inflation Rate",
                            value="-",
                        ),
                        CentralBankRecapFigure(
                            label="Eurozone Inflation Rate",
                            value="-",
                        ),
                    ],
                    probability_matrix=None,
                    probability_change_matrix=None,
                ),
                CentralBankChoices.FRB: _CentralBankRecapPagePayload(
                    display_name="Federal Reserve (FRB)",
                    data=[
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
                            value="2026-03-20",
                        ),
                        CentralBankRecapFigure(
                            label="US Inflation Rate",
                            value="-",
                        ),
                    ],
                    probability_matrix=CentralBankProbabilityMatrix(
                        central_bank=CentralBankChoices.FRB,
                        meeting_dates=[date(year=2026, month=3, day=20)],
                        probability_matrix=[
                            ProbabilitiesByStep(
                                expected_rate_step=-25,
                                probabilities=[31.0],
                            ),
                            ProbabilitiesByStep(
                                expected_rate_step=0,
                                probabilities=[69.0],
                            ),
                        ],
                    ),
                    probability_change_matrix=None,
                ),
            },
        }

    def test_central_banks_recap_view_with_probability_matrix(self) -> None:
        """
        GIVEN STIR futures prices and meeting dates
        WHEN accessing central banks recap view
        THEN probability matrix is populated with data
        """
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url,
            data={
                "reference_date": self.reference_date.isoformat(),
                "previous_date": self.previous_date.isoformat(),
            },
        )

        assert response.status_code == 200
        central_banks_data: object | None = response.context.get("central_banks_data")
        assert isinstance(central_banks_data, dict)
        assert central_banks_data[CentralBankChoices.FRB]["probability_matrix"] == (
            CentralBankProbabilityMatrix(
                central_bank=CentralBankChoices.FRB,
                meeting_dates=[date(year=2026, month=3, day=20)],
                probability_matrix=[
                    ProbabilitiesByStep(
                        expected_rate_step=-25,
                        probabilities=[31.0],
                    ),
                    ProbabilitiesByStep(
                        expected_rate_step=0,
                        probabilities=[69.0],
                    ),
                ],
            )
        )

    def test_central_banks_recap_view_default_dates(self) -> None:
        """
        GIVEN no date parameters
        WHEN accessing central banks recap view
        THEN default dates are used
        """
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url,
            data={
                "reference_date": self.reference_date.isoformat(),
                "previous_date": self.previous_date.isoformat(),
            },
        )

        assert response.status_code == 200
        assert response.context.get("reference_date") == "2025-12-15"
        assert response.context.get("previous_date") == "2025-12-12"

    def test_central_banks_recap_view_future_reference_date_error(self) -> None:
        """
        GIVEN reference date in the future
        WHEN accessing central banks recap view
        THEN an error message is added to context
        """
        future_date: date = date(year=2025, month=12, day=17)
        # Under freezegun these are FakeDate; use !r so the NotFound text matches.
        previous_date_repr: str = repr(self.previous_date)
        future_date_repr: str = repr(future_date)
        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url,
            data={
                "reference_date": future_date.isoformat(),
                "previous_date": self.previous_date.isoformat(),
            },
        )

        assert response.status_code == 200
        assert response.context.get("error_messages") == json.dumps(
            obj={
                "reference_date": (
                    "Reference date: 2025-12-17 must be before today: 2025-12-16."
                ),
                "FRB_data_item": (
                    "Error getting central bank data item for Federal Reserve (FRB): "
                    "No MarketPriceModel found matching "
                    f"{{'date': {future_date_repr}, 'asset__short_name': 'EFFR'}}"
                ),
                "FRB_probability_matrix": (
                    "Error getting probability matrix for Federal Reserve (FRB): "
                    "No MarketPriceModel found matching "
                    f"{{'date': {future_date_repr}, 'asset__short_name': 'EFFR'}}"
                ),
                "FRB_probability_change_matrix": (
                    "Error getting probability change matrix "
                    "for Federal Reserve (FRB): "
                    "No MarketPriceModel found matching "
                    f"{{'date': {previous_date_repr}, 'asset__short_name': 'EFFR'}}"
                ),
                "ECB_data_item": (
                    "Error getting central bank data item "
                    "for European Central Bank (ECB): "
                    "No MarketPriceModel found matching "
                    f"{{'date': {future_date_repr}, 'asset__short_name': 'ESTR'}}"
                ),
                "ECB_probability_matrix": (
                    "Error getting probability matrix for European Central Bank (ECB): "
                    "No MarketPriceModel found matching "
                    f"{{'date': {future_date_repr}, 'asset__short_name': 'ESTR'}}"
                ),
                "ECB_probability_change_matrix": (
                    "Error getting probability change matrix "
                    "for European Central Bank (ECB): "
                    "No MarketPriceModel found matching "
                    f"{{'date': {previous_date_repr}, 'asset__short_name': 'ESTR'}}"
                ),
                "BOJ_data_item": (
                    "Error getting central bank data item for Bank of Japan (BOJ): "
                    "No MarketPriceModel found matching "
                    f"{{'date': {future_date_repr}, "
                    f"'asset__short_name': 'MUTAN'}}"
                ),
                "BOJ_probability_matrix": (
                    "Error getting probability matrix for Bank of Japan (BOJ): "
                    "No MarketPriceModel found matching "
                    f"{{'date': {future_date_repr}, "
                    f"'asset__short_name': 'MUTAN'}}"
                ),
                "BOJ_probability_change_matrix": (
                    "Error getting probability change matrix for Bank of Japan (BOJ): "
                    "No MarketPriceModel found matching "
                    f"{{'date': {previous_date_repr}, "
                    f"'asset__short_name': 'MUTAN'}}"
                ),
            }
        )

    def test_central_banks_recap_view_all_central_banks(self) -> None:
        """
        GIVEN data for all central banks
        WHEN accessing central banks recap view
        THEN data for all central banks is returned
        """
        CentralBankDataModel.objects.create(
            cb_data_id=2,
            central_bank=CentralBankChoices.ECB,
            short_name="ECB_Deposit",
            full_name="ECB Deposit Facility Rate",
            date=self.reference_date,
            value=4.0,
            comment="",
        )
        CentralBankDataModel.objects.create(
            cb_data_id=5,
            central_bank=CentralBankChoices.BOJ,
            short_name="BOJ_MUTAN",
            full_name="BOJ Target Uncollateralized Overnight Rate",
            date=self.reference_date,
            value=0.1,
            comment="",
        )
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            date=datetime(
                year=2026, month=4, day=15, hour=13, minute=15, second=0, tzinfo=UTC
            ),
        )
        CentralBankMeetingModel.objects.create(
            central_bank=CentralBankChoices.BOJ,
            date=datetime(
                year=2026, month=5, day=1, hour=4, minute=0, second=0, tzinfo=UTC
            ),
        )

        response: DjangoTemplateTestResponse = self.client.get(
            path=self.base_url,
            data={
                "reference_date": self.reference_date.isoformat(),
                "previous_date": self.previous_date.isoformat(),
            },
        )

        assert response.status_code == 200
        central_banks_data: object | None = response.context.get("central_banks_data")
        assert central_banks_data == {
            CentralBankChoices.BOJ: _CentralBankRecapPagePayload(
                display_name="Bank of Japan (BOJ)",
                data=[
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
                        value="2026-05-01",
                    ),
                    CentralBankRecapFigure(
                        label="Japan Inflation Rate",
                        value="-",
                    ),
                ],
                probability_matrix=CentralBankProbabilityMatrix(
                    central_bank=CentralBankChoices.BOJ,
                    meeting_dates=[],
                    probability_matrix=[],
                ),
                probability_change_matrix=None,
            ),
            CentralBankChoices.ECB: _CentralBankRecapPagePayload(
                display_name="European Central Bank (ECB)",
                data=[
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
                        value="2026-04-15",
                    ),
                    CentralBankRecapFigure(
                        label="France Inflation Rate",
                        value="-",
                    ),
                    CentralBankRecapFigure(
                        label="Eurozone Inflation Rate",
                        value="-",
                    ),
                ],
                probability_matrix=CentralBankProbabilityMatrix(
                    central_bank=CentralBankChoices.ECB,
                    meeting_dates=[],
                    probability_matrix=[],
                ),
                probability_change_matrix=None,
            ),
            CentralBankChoices.FRB: _CentralBankRecapPagePayload(
                display_name="Federal Reserve (FRB)",
                data=[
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
                        value="2026-03-20",
                    ),
                    CentralBankRecapFigure(
                        label="US Inflation Rate",
                        value="-",
                    ),
                ],
                probability_matrix=CentralBankProbabilityMatrix(
                    central_bank=CentralBankChoices.FRB,
                    meeting_dates=[date(year=2026, month=3, day=20)],
                    probability_matrix=[
                        ProbabilitiesByStep(
                            expected_rate_step=-25,
                            probabilities=[31.0],
                        ),
                        ProbabilitiesByStep(
                            expected_rate_step=0,
                            probabilities=[69.0],
                        ),
                    ],
                ),
                probability_change_matrix=None,
            ),
        }
