"""Tests for fixed-income bill price and bond yield helpers."""

from datetime import date

from django.test import SimpleTestCase, TestCase

from core.services.calculations.fixed_income import (
    get_act_360_bill_clean_price_pct_from_rate,
    get_annual_bond_yield_pct_from_clean_price,
)


class TestGetAct360BillCleanPricePctFromRate(SimpleTestCase):
    """Test cases for get_act_360_bill_clean_price_pct_from_rate."""

    def test_get_act_360_bill_clean_price_pct_from_rate(self):
        """
        GIVEN a 91-day ACT/360 money-market rate of 2.795 percent
        WHEN converting to a clean price
        THEN the ACT/360 prepaid formula rounded to 7 decimals is returned
        """
        assert (
            get_act_360_bill_clean_price_pct_from_rate(
                rate_pct=2.795,
                settlement_date=date(2026, 11, 4),
                maturity_date=date(2027, 2, 3),
            )
            == 99.2984427
        )


class TestGetAnnualBondYieldPctFromCleanPrice(TestCase):
    """Test cases for get_annual_bond_yield_pct_from_clean_price."""

    def test_get_annual_bond_yield_pct_from_clean_price(self):
        """
        GIVEN an OAT-like annual coupon bond clean price near a published AFT WA rate
        WHEN solving the Act/Act ICMA annually compounded yield
        THEN the yield matches the published weighted-average rate within a basis point
        """
        yield_pct = get_annual_bond_yield_pct_from_clean_price(
            clean_price=91.81,
            coupon_rate_pct=3.70,
            settlement_date=date(2026, 11, 9),
            maturity_date=date(2036, 11, 25),
        )

        assert abs(yield_pct - 4.74) < 0.01
