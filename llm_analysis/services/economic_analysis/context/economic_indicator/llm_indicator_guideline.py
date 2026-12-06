"""Guidelines for how the LLM should treat each economic indicator."""

from enum import StrEnum

from economic_overview.models.common import IndicatorBaseUnitChoices
from economic_overview.models.economic_indicators import (
    IndicatorMeasureTypeChoices,
)
from economic_overview.services.config.eurostat import NON_SEASONALLY_ADJUSTED_TICKERS

_SIGNED_BALANCE_LABELS: frozenset[str] = frozenset(
    {
        "Net Exports",
        "Current Account",
        "Primary Income Balance",
        "Secondary Income Balance",
        "Trade Balance",
        "Government Budget Balance",
        "Government Primary Balance (IMF)",
        "Government Financing Account",
        "Nominal Household Saving",
    }
)


_SURVEY_SERIES_LABELS: frozenset[str] = frozenset(
    {
        "S&P Composite PMI",
        "S&P Manufacturing PMI",
        "S&P Services PMI",
        "ISM Manufacturing PMI",
        "ISM Services PMI",
        "Michigan Consumer Sentiment",
        "Employment Confidence",
        "CEO Confidence",
        "NAHB Housing Market Index",
        "Consumer Confidence",
        "Aggregate Business Confidence",
        "Service Business Confidence",
        "Retail Business Confidence",
        "Manufacturing Business Confidence",
        "Housing Business Confidence",
        "Tankan Large Employment Conditions DI",
        "Tankan Large Manufacturing DI",
        "Tankan Large Nonmanufacturing DI",
        "Tankan Medium Employment Conditions DI",
        "Tankan Medium Manufacturing DI",
        "Tankan Medium Nonmanufacturing DI",
        "Tankan Small Employment Conditions DI",
        "Tankan Small Manufacturing DI",
        "Tankan Small Nonmanufacturing DI",
    }
)


class StatisticalFamily(StrEnum):
    """How a series is allowed to change in the recap context."""

    POSITIVE_LEVEL = "positive_level"
    RATE = "rate"
    SIGNED_BALANCE = "signed_balance"
    STOCK = "stock"
    FLOW = "flow"
    SURVEY = "survey"


LEVEL_FAMILIES: frozenset[StatisticalFamily] = frozenset(
    {StatisticalFamily.POSITIVE_LEVEL, StatisticalFamily.FLOW}
)


POSITION_FAMILIES: frozenset[StatisticalFamily] = frozenset(
    {
        StatisticalFamily.RATE,
        StatisticalFamily.SIGNED_BALANCE,
        StatisticalFamily.SURVEY,
    }
)


def get_statistical_family(
    *, series_label: str, measure_type: str, base_unit: str
) -> StatisticalFamily:
    """Pick the change rule from the measure type, with signed balances called out."""
    if series_label in _SURVEY_SERIES_LABELS:
        return StatisticalFamily.SURVEY
    if series_label in _SIGNED_BALANCE_LABELS:
        return StatisticalFamily.SIGNED_BALANCE
    if measure_type == IndicatorMeasureTypeChoices.STOCK.value:
        return StatisticalFamily.STOCK
    # Derived currency levels (for example real disposable income) keep relative
    # growth. Percent-denominated derived ratios still follow the rate rule below.
    if (
        measure_type
        in {
            IndicatorMeasureTypeChoices.RATE.value,
            IndicatorMeasureTypeChoices.RATIO.value,
        }
        or base_unit == IndicatorBaseUnitChoices.PERCENT.value
    ):
        return StatisticalFamily.RATE
    if measure_type == IndicatorMeasureTypeChoices.FLOW.value:
        return StatisticalFamily.FLOW
    return StatisticalFamily.POSITIVE_LEVEL


def uses_relative_growth(*, family: StatisticalFamily) -> bool:
    """Return whether percent growth is the right change for this family."""
    return family in {
        StatisticalFamily.POSITIVE_LEVEL,
        StatisticalFamily.FLOW,
        StatisticalFamily.STOCK,
    }


# GDP expenditure components stored as chain-linked real volumes under these labels.
_REAL_VOLUME_SERIES_LABELS: frozenset[str] = frozenset(
    {
        "Household Consumption",
        "Business Investment",
        "Corporate Gross Fixed Capital Formation",
        "Government Expenditure",
        "Exports",
        "Imports",
        "Net Exports",
        "Real GDP",
    }
)


def get_price_basis(*, series_label: str) -> str:
    """Return real or nominal when the series name or catalog role says so."""
    if "Real " in series_label or series_label in _REAL_VOLUME_SERIES_LABELS:
        return "real"
    if series_label.startswith("Nominal "):
        return "nominal"
    return ""


def get_survey_threshold(*, series_label: str) -> float | None:
    """Return the survey's conventional line, or None when it has none."""
    if "PMI" in series_label:
        return 50.0
    if series_label == "NAHB Housing Market Index":
        return 50.0
    if series_label.startswith("Tankan "):
        return 0.0
    if "Business Confidence" in series_label:
        return 100.0
    return None


MARKET_CONTEXT_TICKERS: frozenset[str] = frozenset(
    {
        "POLICY_RATE",
        "GOVERNMENT_YIELD_CURVE",
        "SP500",
        "DJIA",
        "NASDAQ100",
        "CAC40",
        "NIKKEI225",
    }
)


def get_seasonal_adjustment(*, ticker: str) -> str:
    """Return whether this ticker is treated as seasonally adjusted."""
    if ticker in NON_SEASONALLY_ADJUSTED_TICKERS or ticker in MARKET_CONTEXT_TICKERS:
        return "not seasonally adjusted"
    return "seasonally adjusted"
