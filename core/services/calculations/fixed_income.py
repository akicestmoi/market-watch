"""Fixed-income price and yield helpers for bills and coupon bonds.

ACT/360 prepaid money-market bills (rate → clean price) and annual
fixed-coupon bonds (clean price → Act/Act ICMA annually compounded yield).
"""

from datetime import date
from typing import NamedTuple

from dateutil.relativedelta import relativedelta


def _get_act_360_day_count(start_date: date, end_date: date) -> int:
    """Return the exact calendar day count used by ACT/360 money-market formulas."""
    if end_date < start_date:
        raise ValueError(
            f"end_date {end_date.isoformat()} is before start_date "
            f"{start_date.isoformat()}."
        )
    return (end_date - start_date).days


def get_act_360_bill_clean_price_pct_from_rate(
    *,
    rate_pct: float,
    settlement_date: date,
    maturity_date: date,
) -> float:
    """Convert an ACT/360 prepaid money-market rate into a clean price.

    Used for short bills quoted as a prepaid ACT/360 money-market rate. The
    equivalent clean price per 100 face is:

        price = 100 / (1 + rate_pct/100 * days/360)

    rounded commercially to seven decimal places.
    """
    day_count: int = _get_act_360_day_count(
        start_date=settlement_date,
        end_date=maturity_date,
    )
    denominator: float = 1.0 + (rate_pct / 100.0) * (day_count / 360.0)
    if denominator == 0:
        raise ValueError(
            "ACT/360 bill price denominator is zero for "
            f"rate_pct={rate_pct}, settlement={settlement_date.isoformat()}, "
            f"maturity={maturity_date.isoformat()}."
        )
    return round(number=100.0 / denominator, ndigits=7)


class _AnnualBondCashflow(NamedTuple):
    """One remaining coupon or redemption cashflow on a 100 face amount."""

    payment_date: date
    amount: float


class _AnnualBondCashflowsAndAccrued(NamedTuple):
    """Remaining annual cashflows plus accrued interest on a 100 face amount."""

    cashflows: list[_AnnualBondCashflow]
    accrued_interest: float


def _add_coupon_years(coupon_date: date, years: int) -> date:
    """Shift a coupon anniversary by whole years, clamping month-end days."""
    return coupon_date + relativedelta(years=years)


def _list_annual_coupon_dates_after(
    *,
    settlement_date: date,
    maturity_date: date,
) -> list[date]:
    """List annual coupon dates strictly after settlement, ending at maturity."""
    if maturity_date <= settlement_date:
        raise ValueError(
            "maturity_date must be after settlement_date to solve a bond yield."
        )
    coupon_dates: list[date] = []
    years_before_maturity: int = 0
    while True:
        coupon_date: date = _add_coupon_years(
            coupon_date=maturity_date,
            years=-years_before_maturity,
        )
        if coupon_date <= settlement_date:
            break
        coupon_dates.append(coupon_date)
        years_before_maturity += 1
        if years_before_maturity > 100:
            raise ValueError(
                "Failed to walk annual coupon dates back from "
                f"{maturity_date.isoformat()} to {settlement_date.isoformat()}."
            )
    coupon_dates.reverse()
    return coupon_dates


def _get_previous_coupon_date(
    *,
    next_coupon_date: date,
    maturity_date: date,
) -> date:
    """Return the coupon anniversary immediately before 'next_coupon_date'."""
    if next_coupon_date == maturity_date:
        return _add_coupon_years(coupon_date=maturity_date, years=-1)
    return _add_coupon_years(coupon_date=next_coupon_date, years=-1)


def _get_actual_actual_icma_year_fraction(
    start_date: date,
    end_date: date,
    *,
    coupon_period_start: date,
    coupon_period_end: date,
) -> float:
    """Return the Act/Act ICMA year fraction inside one annual coupon period."""
    period_days: int = (coupon_period_end - coupon_period_start).days
    if period_days <= 0:
        raise ValueError(
            "Coupon period end must be after coupon period start for Act/Act ICMA."
        )
    return (end_date - start_date).days / period_days


def _list_annual_bond_cashflows(
    *,
    settlement_date: date,
    maturity_date: date,
    coupon_rate_pct: float,
) -> _AnnualBondCashflowsAndAccrued:
    """Build remaining annual cashflows and accrued interest on a 100 face."""
    coupon_dates: list[date] = _list_annual_coupon_dates_after(
        settlement_date=settlement_date,
        maturity_date=maturity_date,
    )
    # First upcoming coupon date anchors accrued interest in the current period.
    next_coupon_date: date = coupon_dates[0]
    previous_coupon_date: date = _get_previous_coupon_date(
        next_coupon_date=next_coupon_date,
        maturity_date=maturity_date,
    )
    coupon_payment: float = coupon_rate_pct
    accrued_interest: float = coupon_payment * _get_actual_actual_icma_year_fraction(
        start_date=previous_coupon_date,
        end_date=settlement_date,
        coupon_period_start=previous_coupon_date,
        coupon_period_end=next_coupon_date,
    )
    cashflows: list[_AnnualBondCashflow] = [
        _AnnualBondCashflow(payment_date=coupon_date, amount=coupon_payment)
        for coupon_date in coupon_dates
    ]
    # Redemption is paid with the final coupon on maturity.
    final_cashflow: _AnnualBondCashflow = cashflows[-1]
    # coupon_dates always has at least one date, so -1 is the terminal cashflow line.
    cashflows[-1] = _AnnualBondCashflow(
        payment_date=final_cashflow.payment_date,
        amount=final_cashflow.amount + 100.0,
    )
    return _AnnualBondCashflowsAndAccrued(
        cashflows=cashflows,
        accrued_interest=accrued_interest,
    )


def _get_dirty_price_from_yield(
    *,
    yield_decimal: float,
    settlement_date: date,
    cashflows: list[_AnnualBondCashflow],
    next_coupon_date: date,
    previous_coupon_date: date,
) -> float:
    """Discount remaining cashflows at a flat annually compounded yield."""
    stub_fraction: float = _get_actual_actual_icma_year_fraction(
        start_date=settlement_date,
        end_date=next_coupon_date,
        coupon_period_start=previous_coupon_date,
        coupon_period_end=next_coupon_date,
    )
    dirty_price: float = 0.0
    for cashflow_index, cashflow in enumerate(cashflows):
        time_in_years: float = stub_fraction + cashflow_index
        dirty_price += cashflow.amount / ((1.0 + yield_decimal) ** time_in_years)
    return dirty_price


def _solve_annual_bond_yield_decimal(
    *,
    target_dirty_price: float,
    settlement_date: date,
    maturity_date: date,
    cashflows: list[_AnnualBondCashflow],
    initial_yield_decimal: float,
    accuracy: float,
    max_iterations: int,
) -> float:
    """Newton-solve the flat annually compounded yield for a target dirty price."""
    # Cashflows are chronological, so index 0 is the next coupon date.
    next_coupon_date: date = cashflows[0].payment_date
    previous_coupon_date: date = _get_previous_coupon_date(
        next_coupon_date=next_coupon_date,
        maturity_date=maturity_date,
    )
    yield_decimal: float = initial_yield_decimal
    for _ in range(max_iterations):
        dirty_price: float = _get_dirty_price_from_yield(
            yield_decimal=yield_decimal,
            settlement_date=settlement_date,
            cashflows=cashflows,
            next_coupon_date=next_coupon_date,
            previous_coupon_date=previous_coupon_date,
        )
        price_error: float = dirty_price - target_dirty_price
        if abs(price_error) <= accuracy:
            return yield_decimal

        bump: float = max(abs(yield_decimal) * 1e-6, 1e-8)
        dirty_price_up: float = _get_dirty_price_from_yield(
            yield_decimal=yield_decimal + bump,
            settlement_date=settlement_date,
            cashflows=cashflows,
            next_coupon_date=next_coupon_date,
            previous_coupon_date=previous_coupon_date,
        )
        derivative: float = (dirty_price_up - dirty_price) / bump
        if derivative == 0:
            raise ValueError("Bond yield Newton solve hit a flat derivative.")
        yield_decimal -= price_error / derivative
        if yield_decimal <= -1.0:
            yield_decimal = -1.0 + 1e-6

    raise ValueError(
        "Bond yield Newton solve did not converge within "
        f"{max_iterations} iterations for dirty_price={target_dirty_price}."
    )


def get_annual_bond_yield_pct_from_clean_price(
    *,
    clean_price: float,
    coupon_rate_pct: float,
    settlement_date: date,
    maturity_date: date,
    accuracy: float = 1e-10,
    max_iterations: int = 100,
) -> float:
    """Solve the annually compounded Act/Act ICMA yield from a clean price.

    Mirrors QuantLib 'bondYield(cleanPrice, ActualActual(ISMA), Compounded,
    Annual)'. Prices and coupons are quoted per 100 face (e.g. clean 91.80,
    coupon 3.70). Returns the yield in percent (e.g. 4.74).
    """
    if clean_price <= 0:
        raise ValueError(f"clean_price must be positive, got {clean_price}.")
    if coupon_rate_pct < 0:
        raise ValueError(f"coupon_rate_pct must be >= 0, got {coupon_rate_pct}.")

    cashflows_and_accrued: _AnnualBondCashflowsAndAccrued = _list_annual_bond_cashflows(
        settlement_date=settlement_date,
        maturity_date=maturity_date,
        coupon_rate_pct=coupon_rate_pct,
    )
    # First guess: coupon / clean price, floored away from -100% compounding.
    yield_decimal: float = _solve_annual_bond_yield_decimal(
        target_dirty_price=clean_price + cashflows_and_accrued.accrued_interest,
        settlement_date=settlement_date,
        maturity_date=maturity_date,
        cashflows=cashflows_and_accrued.cashflows,
        initial_yield_decimal=max(
            coupon_rate_pct / max(clean_price, 1.0),
            -0.5 + 1e-6,
        ),
        accuracy=accuracy,
        max_iterations=max_iterations,
    )
    return yield_decimal * 100.0
