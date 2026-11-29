"""Shared TextChoices and helpers used by more than one economic overview model."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import get_choice_from_label, get_choice_labels


class EconomicDataLocationChoices(models.TextChoices):
    """Country or region codes for economic data and charts."""

    US = "US", _(message="United States")
    EU = "EU", _(message="Europe")
    DE = "DE", _(message="Germany")
    ES = "ES", _(message="Spain")
    IT = "IT", _(message="Italy")
    FR = "FR", _(message="France")
    JP = "JP", _(message="Japan")

    @classmethod
    def from_label(cls, label: str) -> EconomicDataLocationChoices:
        """Return the location choice matching the given display label."""
        return get_choice_from_label(choices=cls, label=label)

    @classmethod
    def ordered(cls) -> list[EconomicDataLocationChoices]:
        """Ordered list of economic data location choices."""
        order: list[str] = ["US", "EU", "FR", "JP", "DE", "ES", "IT"]
        return [cls[value] for value in order]

    @classmethod
    def get_labels(cls) -> list[str]:
        """Display labels in 'ordered()' order."""
        return get_choice_labels(choices=cls)


class EconomicDataSourceChoices(models.TextChoices):
    """Publishers and APIs we ingest economic series from."""

    INSEE = (
        "INSEE",
        _(message="Institut National de la Statistique et des Études Économiques"),
    )
    EUROSTAT = "EUROSTAT", _(message="Statistical Office of the European Union")
    FRED = "FRED", _(message="Federal Reserve Economic Data")
    UNIV_MICHIGAN = "UNIV_MICHIGAN", _(message="University of Michigan")
    JP_CABINET_OFFICE = "JP_CABINET_OFFICE", _(message="Japan Cabinet Office (ESRI)")
    STAT_OF_JP = "STAT_OF_JP", _(message="Statistics of Japan")
    MLIT = (
        "MLIT",
        _(message="Japan Ministry of Land, Infrastructure, Transport and Tourism"),
    )
    METI = "METI", _(message="Japan Ministry of Economy, Trade and Industry")
    BOJ = "BOJ", _(message="Bank of Japan")
    MOF = "MOF", _(message="Japan Ministry of Finance")
    ECB = "ECB", _(message="European Central Bank")
    IMF = "IMF", _(message="International Monetary Fund")
    OECD = "OECD", _(message="Organisation for Economic Co-operation and Development")
    BEA = "BEA", _(message="Bureau of Economic Analysis")
    BANQUE_DE_FRANCE = "BANQUE_DE_FRANCE", _(message="Banque de France")
    NAHB = "NAHB", _(message="United States National Association of Home Builders")
    ISM = "ISM", _(message="United States Institute for Supply Management")
    CONFERENCE_BOARD = "CONFERENCE_BOARD", _(message="United States Conference Board")
    CENSUS = "CENSUS", _(message="United States Census Bureau")
    JP_CUSTOMS = "JP_CUSTOMS", _(message="Japan Customs")
    TRADING_ECONOMICS = "TRADING_ECONOMICS", _(message="Trading Economics")
    WID = "WID", _(message="World Inequality Database")


class IndicatorBaseUnitChoices(models.TextChoices):
    """Information about the base unit of the indicator.

    INDEX — index based on 100 for the base year
    PERCENT — rate / ratio stored as percent points
    K / M / B — currency magnitude at which the value is stored;
    """

    INDEX = "INDEX", _(message="Index")
    PERCENT = "PERCENT", _(message="Percent")
    K = "K", _(message="Thousands")
    M = "M", _(message="Millions")
    B = "B", _(message="Billions")


class IndicatorAmountMagnitudeChoices(models.TextChoices):
    """Currency amount magnitude for storage (K/M/B) or display scaling (+T)."""

    K = "K", _(message="Thousands")
    M = "M", _(message="Millions")
    B = "B", _(message="Billions")
    T = "T", _(message="Trillions")

    @classmethod
    def ordered(cls) -> list[IndicatorAmountMagnitudeChoices]:
        """Ascending magnitude ladder for display scaling (K → M → B → T)."""
        return [cls.K, cls.M, cls.B, cls.T]


class IndicatorBaseCurrencyChoices(models.TextChoices):
    """Currency for amount-based indicators (K / M / B base units)."""

    USD = "USD", _(message="USD")
    EUR = "EUR", _(message="EUR")
    JPY = "JPY", _(message="JPY")


# Compact display symbols for amount cells / axis labels (e.g. 't$', 'b€', 'm¥').
INDICATOR_CURRENCY_SYMBOL_BY_CODE: dict[IndicatorBaseCurrencyChoices, str] = {
    IndicatorBaseCurrencyChoices.USD: "$",
    IndicatorBaseCurrencyChoices.EUR: "€",
    IndicatorBaseCurrencyChoices.JPY: "¥",
}
