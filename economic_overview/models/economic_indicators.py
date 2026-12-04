"""Economic indicator catalog, stored values, update logs, and indicator choices."""

from datetime import date

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import (
    BaseLogModel,
    BaseModel,
    get_choice_from_label,
    get_choice_labels,
)
from economic_overview.models.common import (
    INDICATOR_CURRENCY_SYMBOL_BY_CODE,
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
    IndicatorBaseCurrencyChoices,
    IndicatorBaseUnitChoices,
)


class EconomicDataCategoryChoices(models.TextChoices):
    """Top-level economic indicator categories."""

    HOUSEHOLD = "HOUSEHOLD", _(message="Household")
    BUSINESS = "BUSINESS", _(message="Business")
    MACROECONOMICS = "MACROECONOMICS", _(message="Macroeconomics")
    GOVERNMENT = "GOVERNMENT", _(message="Government")

    @classmethod
    def from_label(cls, label: str) -> EconomicDataCategoryChoices:
        """Return the category choice matching the given display label."""
        return get_choice_from_label(choices=cls, label=label)

    @classmethod
    def ordered(cls) -> list[EconomicDataCategoryChoices]:
        """Ordered list of economic data category choices."""
        order: list[str] = [
            "MACROECONOMICS",
            "HOUSEHOLD",
            "BUSINESS",
            "GOVERNMENT",
        ]
        return [cls[value] for value in order]

    @classmethod
    def get_labels(cls) -> list[str]:
        """Display labels in 'ordered()' order."""
        return get_choice_labels(choices=cls)


class EconomicDataSubcategoryChoices(models.TextChoices):
    """Thematic subcategory under a top-level economic category."""

    GROWTH = "GROWTH", _(message="Growth")
    TRADE = "TRADE", _(message="Trade")
    LABOUR = "LABOUR", _(message="Labour")
    INEQUALITY = "INEQUALITY", _(message="Inequality")
    INCOME = "INCOME", _(message="Income")
    SAVING = "SAVING", _(message="Saving")
    DEBT = "DEBT", _(message="Debt")
    SALES = "SALES", _(message="Sales")
    PRICES = "PRICES", _(message="Prices")
    HOUSING = "HOUSING", _(message="Housing")
    CONFIDENCE = "CONFIDENCE", _(message="Confidence")
    INVESTMENT = "INVESTMENT", _(message="Investment")
    COST = "COST", _(message="Cost")
    PRODUCTION = "PRODUCTION", _(message="Production")
    BUDGET = "BUDGET", _(message="Budget")
    FINANCING = "FINANCING", _(message="Financing")

    @classmethod
    def from_label(cls, label: str) -> EconomicDataSubcategoryChoices:
        """Return the subcategory choice matching the given display label."""
        return get_choice_from_label(choices=cls, label=label)

    @classmethod
    def ordered(cls) -> list[EconomicDataSubcategoryChoices]:
        """Ordered list of economic data subcategory choices."""
        order: list[str] = [
            "GROWTH",
            "TRADE",
            "LABOUR",
            "INEQUALITY",
            "INCOME",
            "SAVING",
            "DEBT",
            "SALES",
            "PRICES",
            "HOUSING",
            "CONFIDENCE",
            "INVESTMENT",
            "COST",
            "PRODUCTION",
            "BUDGET",
            "FINANCING",
        ]
        return [cls[value] for value in order]

    @classmethod
    def get_labels(cls) -> list[str]:
        """Display labels in 'ordered()' order."""
        return get_choice_labels(choices=cls)


class IndicatorMeasureTypeChoices(models.TextChoices):
    """How an indicator value should be read."""

    FLOW = "FLOW", _(message="Flow")
    STOCK = "STOCK", _(message="Stock")
    RATE = "RATE", _(message="Rate")
    INDEX = "INDEX", _(message="Index")
    RATIO = "RATIO", _(message="Ratio")
    DERIVED = "DERIVED", _(message="Derived")


class IndicatorPriceBasisChoices(models.TextChoices):
    """Whether an Abs amount is at current prices or volume / chain-linked.

    Used in the recap hover bubble and to pick Nominal vs Real GDP for vsGDP /
    percent-of-GDP maths. Not a DB column — resolved from the series label.
    """

    NOMINAL = "NOMINAL", _(message="Nominal")
    REAL = "REAL", _(message="Real")


class IndicatorExpansionRelationChoices(models.TextChoices):
    """How a nested indicator relates to its parent on expandable recap lines."""

    COMPONENT = "COMPONENT", _(message="Component")
    RELATED = "RELATED", _(message="Related")


class EconomicPublicationFrequencyChoices(models.TextChoices):
    """How often an economic indicator is published (monthly, quarterly, or annual)."""

    MONTHLY = "MONTHLY", _(message="Monthly")
    QUARTERLY = "QUARTERLY", _(message="Quarterly")
    ANNUAL = "ANNUAL", _(message="Annual")


class IndicatorDisplayModeChoices(models.TextChoices):
    """Default / selectable transform for an indicator's displayed values."""

    RAW = "Raw", _(message="Raw")
    MONTH = "MoM", _(message="MoM")
    QUARTER = "QoQ", _(message="QoQ")
    ANNUALIZED_QUARTER = "QoQy", _(message="QoQy")
    ANNUAL = "YoY", _(message="YoY")
    VS_GDP = "vsGDP", _(message="vsGDP")
    YTD_RAW = "YTDRaw", _(message="YTDRaw")
    YTD_YOY = "YTDYoY", _(message="YTDYoY")
    YTD_VS_GDP = "YTDvsGDP", _(message="YTDvsGDP")
    REL_QOQ = "Rel QoQ", _(message="Rel QoQ")
    REL_YOY = "Rel YoY", _(message="Rel YoY")
    CONTR_QOQ = "Contr QoQ", _(message="Contr QoQ")
    CONTR_YOY = "Contr YoY", _(message="Contr YoY")
    YTD_REL_QOQ = "YTDRelQoQ", _(message="YTDRelQoQ")
    YTD_REL_YOY = "YTDRelYoY", _(message="YTDRelYoY")
    YTD_CONTR_QOQ = "YTDContrQoQ", _(message="YTDContrQoQ")
    YTD_CONTR_YOY = "YTDContrYoY", _(message="YTDContrYoY")


class PublicationScheduleModeChoices(models.TextChoices):
    """How this indicator gets release timing for ingest scheduling."""

    CALENDAR = "CALENDAR", _(message="Official calendar")
    MONTHLY_UPDATE = "MONTHLY_UPDATE", _(message="Monthly update")


class ScheduleSyncStatusChoices(models.TextChoices):
    """Whether this indicator's release calendar has a usable upcoming slot."""

    NOT_SCHEDULED = "NOT_SCHEDULED", _(message="Not scheduled")
    NOT_SYNCED = "NOT_SYNCED", _(message="Not synced")
    SYNCED = "SYNCED", _(message="Synced")


class EconomicIndicatorInformationModel(BaseModel):
    """Catalog metadata for one economic indicator series."""

    id: models.IntegerField[int, int] = models.IntegerField(
        primary_key=True,
        help_text="Fixed id from the economic catalog file.",
    )
    location: models.CharField[str, str] = models.CharField(
        max_length=255,
        choices=EconomicDataLocationChoices.choices,
        help_text="Country or region this indicator covers.",
    )
    category: models.CharField[str, str] = models.CharField(
        max_length=255,
        choices=EconomicDataCategoryChoices.choices,
        help_text="Main theme: household, business, macroeconomics, or government.",
    )
    subcategory: models.CharField[str, str] = models.CharField(
        max_length=255,
        choices=EconomicDataSubcategoryChoices.choices,
        help_text=(
            "Finer theme within the category (growth, inflation, labour, and so on)."
        ),
    )
    series_label: models.CharField[str, str] = models.CharField(
        max_length=255,
        help_text=(
            "Short shared label used on charts and in dropdowns "
            "(same across countries)."
        ),
    )
    full_name: models.CharField[str, str] = models.CharField(
        max_length=255,
        help_text="Full display name, usually including the country.",
    )
    technical_name: models.CharField[str, str] = models.CharField(
        max_length=255,
        help_text="Name used by the publisher when it differs from our display name.",
    )
    frequency: models.CharField[str, str] = models.CharField(
        max_length=255,
        choices=EconomicPublicationFrequencyChoices.choices,
        help_text="Publication frequency (monthly / quarterly / annual).",
    )
    source: models.CharField[str, str] = models.CharField(
        max_length=255,
        choices=EconomicDataSourceChoices.choices,
        help_text="Where we fetch this indicator from.",
    )
    ticker: models.CharField[str, str] = models.CharField(
        max_length=255,
        help_text="Publisher series code used when fetching data.",
    )
    base_unit: models.CharField[str, str] = models.CharField(
        max_length=16,
        choices=IndicatorBaseUnitChoices.choices,
        blank=True,
        default="",
        help_text=(
            "Unit of the stored value: index, percent, or an amount scale "
            "(thousands / millions / billions)."
        ),
    )
    base_year: models.PositiveIntegerField[int | None, int | None] = (
        models.PositiveIntegerField(
            null=True,
            blank=True,
            help_text=(
                "For index series, the year when the index equals 100 "
                "(for example 2010)."
            ),
        )
    )
    base_currency: models.CharField[str, str] = models.CharField(
        max_length=8,
        choices=IndicatorBaseCurrencyChoices.choices,
        blank=True,
        default="",
        help_text=(
            "Currency for amount series (for example USD). Empty for "
            "indexes and percents."
        ),
    )
    default_mode: models.CharField[str, str] = models.CharField(
        max_length=32,
        choices=IndicatorDisplayModeChoices.choices,
        default=IndicatorDisplayModeChoices.RAW,
        help_text="How the value is shown by default on the recap and charts pages.",
    )
    measure_type: models.CharField[str, str] = models.CharField(
        max_length=16,
        choices=IndicatorMeasureTypeChoices.choices,
        default=IndicatorMeasureTypeChoices.FLOW,
        help_text=(
            "What kind of number this is: a flow, stock, rate, index, ratio, "
            "or a value we build ourselves (for example an OECD output gap)."
        ),
    )
    parent_series_label: models.CharField[str, str] = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text=(
            "Parent indicator's series label in the same location for expandable "
            "recap lines; empty when this indicator is top-level."
        ),
    )
    expansion_relation: models.CharField[str, str] = models.CharField(
        max_length=16,
        choices=IndicatorExpansionRelationChoices.choices,
        blank=True,
        default="",
        help_text=(
            "How a nested indicator relates to its parent. Component children can use "
            "share and contribution modes; related children only nest for "
            "detail. Empty when this is not a child."
        ),
    )
    is_hidden: models.BooleanField[bool, bool] = models.BooleanField(
        default=False,
        help_text=(
            "When true, we still store and fetch the series (for example Nominal "
            "GDP used for percent-of-GDP), but it never appears on the recap or charts."
        ),
    )
    publication_schedule_mode: models.CharField[str, str] = models.CharField(
        max_length=32,
        choices=PublicationScheduleModeChoices.choices,
        default=PublicationScheduleModeChoices.CALENDAR,
        help_text=(
            "How we learn when a new value is out. Calendar mode reads an official "
            "release calendar. Monthly update mode has no dated calendar, so a "
            "first-of-month job checks for a newer value and stores it only when "
            "one appears."
        ),
    )
    schedule_sync_status: models.CharField[str, str] = models.CharField(
        max_length=32,
        choices=ScheduleSyncStatusChoices.choices,
        default=ScheduleSyncStatusChoices.NOT_SYNCED,
        help_text=(
            "Whether this indicator's release calendar is current. "
            "Not scheduled means there is no official calendar (monthly update). "
            "Not synced means we still need a successful calendar roll. "
            "Synced means the last roll left a usable release slot."
        ),
    )
    description: models.TextField[str, str] = models.TextField(
        blank=True,
        default="",
        help_text=(
            "Short plain-English text shown in the recap hover bubble: what it "
            "measures, survey scope when useful, how the published level is "
            "expressed, how to read it, who publishes it, and any own-calculation "
            "details. See docs/ECONOMIC_INDICATORS.md."
        ),
    )
    source_url: models.CharField[str, str] = models.CharField(
        max_length=500,
        blank=True,
        default="",
        help_text=(
            "Link or label shown in the hover bubble for the publisher page, "
            "or for a series we build ourselves."
        ),
    )

    def __str__(self) -> str:
        return f"{self.full_name}"

    def get_amount_unit_label(self) -> str | None:
        """Compact amount unit such as 'b$', or 'None' when not an amount."""
        if self.base_unit not in {
            IndicatorBaseUnitChoices.K,
            IndicatorBaseUnitChoices.M,
            IndicatorBaseUnitChoices.B,
        }:
            return None
        magnitude: str = self.base_unit.lower()
        if self.base_currency:
            currency_symbol: str = INDICATOR_CURRENCY_SYMBOL_BY_CODE.get(
                IndicatorBaseCurrencyChoices(value=self.base_currency),
                self.base_currency,
            )
            return f"{magnitude}{currency_symbol}"
        return magnitude

    def get_display_name(self) -> str:
        """Default display name; amount and percent units live on value cells."""
        if self.base_unit == IndicatorBaseUnitChoices.INDEX.value and self.base_year:
            return f"{self.series_label} (base year: {self.base_year})"
        return self.series_label


class EconomicDataModel(BaseModel):
    """One stored observation for an economic indicator and period."""

    indicator: models.ForeignKey[
        EconomicIndicatorInformationModel, EconomicIndicatorInformationModel
    ] = models.ForeignKey(
        to=EconomicIndicatorInformationModel,
        on_delete=models.CASCADE,
        related_name="economic_data",
        help_text="Indicator this data point belongs to.",
    )
    period: models.DateField[date | None, date | None] = models.DateField(
        null=True,
        blank=True,
        help_text="Start of the period this value covers (month, quarter, or year).",
    )
    data_value: models.FloatField[float | None, float | None] = models.FloatField(
        null=True,
        blank=True,
        help_text="Stored value for that period. Empty when the value is missing.",
    )
    comment: models.TextField[str | None, str | None] = models.TextField(
        null=True,
        blank=True,
        help_text="Optional note from fetching or saving this value.",
    )

    def get_period_display(self) -> str | None:
        """Return a short period label for this observation's frequency."""
        if not self.period:
            return None
        frequency: EconomicPublicationFrequencyChoices = (
            EconomicPublicationFrequencyChoices(value=self.indicator.frequency)
        )
        match frequency:
            case EconomicPublicationFrequencyChoices.MONTHLY:
                month_str: str = self.period.strftime(format="%b")
                year_short: str = self.period.strftime(format="%y")
                return f"{month_str}.{year_short}"
            case EconomicPublicationFrequencyChoices.QUARTERLY:
                quarter: int = (self.period.month - 1) // 3 + 1
                year_mod: int = self.period.year % 100
                return f"{year_mod:02d}Q{quarter}"
            case EconomicPublicationFrequencyChoices.ANNUAL:
                return self.period.strftime(format="%Y")


class EconomicDataUpdateLogModel(BaseLogModel):
    """Change log for one stored economic indicator value."""

    fk_name: str = "economic_data"
    economic_data: models.ForeignKey[EconomicDataModel, EconomicDataModel] = (
        models.ForeignKey(
            to="EconomicDataModel",
            on_delete=models.CASCADE,
            related_name="economic_data_update_logs",
            help_text="Stored economic value this change log belongs to.",
        )
    )
