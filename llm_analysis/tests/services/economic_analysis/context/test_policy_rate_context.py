"""Tests for economic-recap policy-rate month-start history."""

from datetime import date

from django.test import TestCase

from central_banks_overview.models import CentralBankChoices, CentralBankDataModel
from llm_analysis.services.economic_analysis.context.policy_rate_context import (
    list_policy_rate_month_start_points,
)


class PolicyRateContextTests(TestCase):
    """Policy-rate prints are carried forward through empty months."""

    def test_list_policy_rate_month_start_points_forward_fills(self) -> None:
        """
        GIVEN Fed funds prints in October 2025 and January 2026
        WHEN month-start points are listed through June 2026
        THEN the October rate fills November–December and the January rate fills through June
        """
        CentralBankDataModel.objects.create(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="Federal Funds Rate",
            date=date(year=2025, month=10, day=29),
            value=4.0,
        )
        CentralBankDataModel.objects.create(
            cb_data_id=1,
            central_bank=CentralBankChoices.FRB,
            short_name="FRB_FEDFUNDS",
            full_name="Federal Funds Rate",
            date=date(year=2026, month=1, day=15),
            value=3.75,
        )
        assert list_policy_rate_month_start_points(
            location="US",
            period_end=date(year=2026, month=6, day=30),
        ) == [
            (date(year=2025, month=10, day=1), 4.0),
            (date(year=2025, month=11, day=1), 4.0),
            (date(year=2025, month=12, day=1), 4.0),
            (date(year=2026, month=1, day=1), 3.75),
            (date(year=2026, month=2, day=1), 3.75),
            (date(year=2026, month=3, day=1), 3.75),
            (date(year=2026, month=4, day=1), 3.75),
            (date(year=2026, month=5, day=1), 3.75),
            (date(year=2026, month=6, day=1), 3.75),
        ]
