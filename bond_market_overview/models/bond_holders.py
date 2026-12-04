"""Quarterly sovereign-debt holder amounts for the United States, France, and Japan."""

from datetime import date
from decimal import Decimal
from enum import StrEnum

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import BaseLogModel, BaseModel
from market_overview.models.common import LocationChoices


class BondHolderInstrumentTypeChoices(models.TextChoices):
    """Which slice of sovereign securities an amount covers."""

    ALL = "ALL", _(message="All")
    BILL = "BILL", _(message="Bills")
    BOND = "BOND", _(message="Bonds")


class BondHolderTypeChoices(models.TextChoices):
    """Official holder categories stored as mutually exclusive leaves.

    The list is the union of the series scraped, not a custom taxonomy: US
    Federal Reserve Z.1 table L.210 via FRED, Banque de France DET2 ESA
    sectors, and Bank of Japan Flow of Funds holder codes. Series maps live in
    'bond_market_overview.services.config'.
    """

    US_FEDERAL_RESERVE = "US_FEDERAL_RESERVE", _(message="US Federal Reserve")
    US_REST_OF_WORLD = "US_REST_OF_WORLD", _(message="US rest of the world")
    US_HOUSEHOLDS = "US_HOUSEHOLDS", _(message="US households")
    US_NONFINANCIAL_CORPORATE = (
        "US_NONFINANCIAL_CORPORATE",
        _(message="US nonfinancial corporations"),
    )
    US_NONFINANCIAL_NONCORPORATE = (
        "US_NONFINANCIAL_NONCORPORATE",
        _(message="US nonfinancial noncorporate business"),
    )
    US_STATE_AND_LOCAL_GOVERNMENTS = (
        "US_STATE_AND_LOCAL_GOVERNMENTS",
        _(message="US state and local governments"),
    )
    US_CHARTERED_BANKS = "US_CHARTERED_BANKS", _(message="US-chartered banks")
    US_FOREIGN_BANKING_OFFICES = (
        "US_FOREIGN_BANKING_OFFICES",
        _(message="Foreign banking offices in the US"),
    )
    US_BANKS_IN_AFFILIATED_AREAS = (
        "US_BANKS_IN_AFFILIATED_AREAS",
        _(message="Banks in US-affiliated areas"),
    )
    US_CREDIT_UNIONS = "US_CREDIT_UNIONS", _(message="US credit unions")
    US_PROPERTY_CASUALTY_INSURERS = (
        "US_PROPERTY_CASUALTY_INSURERS",
        _(message="US property and casualty insurers"),
    )
    US_LIFE_INSURERS = "US_LIFE_INSURERS", _(message="US life insurers")
    US_PRIVATE_PENSION_FUNDS = (
        "US_PRIVATE_PENSION_FUNDS",
        _(message="US private pension funds"),
    )
    US_FEDERAL_GOVERNMENT_PENSIONS = (
        "US_FEDERAL_GOVERNMENT_PENSIONS",
        _(message="US federal government retirement funds"),
    )
    US_STATE_AND_LOCAL_PENSIONS = (
        "US_STATE_AND_LOCAL_PENSIONS",
        _(message="US state and local government retirement funds"),
    )
    US_MONEY_MARKET_FUNDS = "US_MONEY_MARKET_FUNDS", _(message="US money market funds")
    US_MUTUAL_FUNDS = "US_MUTUAL_FUNDS", _(message="US mutual funds")
    US_CLOSED_END_FUNDS = "US_CLOSED_END_FUNDS", _(message="US closed-end funds")
    US_ETFS = "US_ETFS", _(message="US exchange-traded funds")
    US_GSES = "US_GSES", _(message="US government-sponsored enterprises")
    US_ABS_ISSUERS = "US_ABS_ISSUERS", _(message="US asset-backed security issuers")
    US_BROKERS_AND_DEALERS = (
        "US_BROKERS_AND_DEALERS",
        _(message="US brokers and dealers"),
    )
    US_HOLDING_COMPANIES = "US_HOLDING_COMPANIES", _(message="US holding companies")
    US_OTHER_FINANCIAL_BUSINESS = (
        "US_OTHER_FINANCIAL_BUSINESS",
        _(message="Other US financial business"),
    )
    FR_BANQUE_DE_FRANCE = "FR_BANQUE_DE_FRANCE", _(message="Banque de France")
    FR_DOMESTIC_BANKS = (
        "FR_DOMESTIC_BANKS",
        _(message="French banks other than Banque de France"),
    )
    FR_MONEY_MARKET_FUNDS = (
        "FR_MONEY_MARKET_FUNDS",
        _(message="French money market funds"),
    )
    FR_INVESTMENT_FUNDS = "FR_INVESTMENT_FUNDS", _(message="French investment funds")
    FR_OTHER_FINANCIAL_INTERMEDIARIES = (
        "FR_OTHER_FINANCIAL_INTERMEDIARIES",
        _(message="Other French financial intermediaries"),
    )
    FR_FINANCIAL_AUXILIARIES = (
        "FR_FINANCIAL_AUXILIARIES",
        _(message="French financial auxiliaries"),
    )
    FR_CAPTIVE_FINANCIAL_INSTITUTIONS = (
        "FR_CAPTIVE_FINANCIAL_INSTITUTIONS",
        _(message="French captive financial institutions"),
    )
    FR_INSURANCE = "FR_INSURANCE", _(message="French insurance corporations")
    FR_PENSION_FUNDS = "FR_PENSION_FUNDS", _(message="French pension funds")
    FR_GENERAL_GOVERNMENT = (
        "FR_GENERAL_GOVERNMENT",
        _(message="French general government"),
    )
    FR_NONFINANCIAL_CORPORATIONS = (
        "FR_NONFINANCIAL_CORPORATIONS",
        _(message="French nonfinancial corporations"),
    )
    FR_HOUSEHOLDS_AND_NPISH = (
        "FR_HOUSEHOLDS_AND_NPISH",
        _(message="French households and nonprofits"),
    )
    FR_NON_RESIDENTS = "FR_NON_RESIDENTS", _(message="Non-residents")
    JP_BANK_OF_JAPAN = "JP_BANK_OF_JAPAN", _(message="Bank of Japan")
    JP_BANKS = "JP_BANKS", _(message="Japanese banks")
    JP_INSURANCE = "JP_INSURANCE", _(message="Japanese insurance")
    JP_PRIVATE_PENSION_FUNDS = (
        "JP_PRIVATE_PENSION_FUNDS",
        _(message="Japanese private pension funds"),
    )
    JP_SECURITIES_INVESTMENT_TRUSTS = (
        "JP_SECURITIES_INVESTMENT_TRUSTS",
        _(message="Japanese securities investment trusts"),
    )
    JP_FISCAL_LOAN_FUND = "JP_FISCAL_LOAN_FUND", _(message="Japanese Fiscal Loan Fund")
    JP_FINANCIAL_AUXILIARIES = (
        "JP_FINANCIAL_AUXILIARIES",
        _(message="Japanese financial auxiliaries"),
    )
    JP_GENERAL_GOVERNMENT = (
        "JP_GENERAL_GOVERNMENT",
        _(message="Japanese general government"),
    )
    JP_SOCIAL_SECURITY_FUNDS = (
        "JP_SOCIAL_SECURITY_FUNDS",
        _(message="Japanese social security funds"),
    )
    JP_HOUSEHOLDS = "JP_HOUSEHOLDS", _(message="Japanese households")
    JP_OVERSEAS = (
        "JP_OVERSEAS",
        _(message="Overseas holders of Japanese government debt"),
    )


class BondHolderMetricChoices(StrEnum):
    """Cross-country ownership metrics computed from stored holder amounts."""

    FOREIGN = "FOREIGN"
    DOMESTIC_CENTRAL_BANK = "DOMESTIC_CENTRAL_BANK"
    DOMESTIC_BANKS = "DOMESTIC_BANKS"
    INSURANCE_AND_PENSIONS = "INSURANCE_AND_PENSIONS"


class BondHolderModel(BaseModel):
    """One outstanding sovereign-debt amount held by one category in one quarter."""

    location: models.CharField[str, str] = models.CharField(
        max_length=2,
        choices=LocationChoices.choices,
        help_text="Country whose sovereign debt is held (United States, France, or Japan).",
    )
    reference_date: models.DateField[date, date] = models.DateField(
        help_text="Quarter-end date the outstanding amount refers to.",
    )
    holder_type: models.CharField[str, str] = models.CharField(
        max_length=64,
        choices=BondHolderTypeChoices.choices,
        help_text="Who holds the debt, using that country's official holder categories.",
    )
    instrument_type: models.CharField[str, str] = models.CharField(
        max_length=8,
        choices=BondHolderInstrumentTypeChoices.choices,
        help_text=(
            "Whether the amount covers all sovereign securities, bills only, or bonds "
            "only. United States amounts are stored as all securities."
        ),
    )
    amount: models.DecimalField[Decimal, Decimal] = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        help_text="Outstanding amount in absolute local currency (US dollars, euros, or yen).",
    )

    # django-stubs: nested Meta options are invariant vs Model.Meta; no alternate stub found.
    class Meta:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Uniqueness and lookup indexes for sovereign-debt holder amounts."""

        constraints: list[models.BaseConstraint] = [
            models.UniqueConstraint(
                fields=[
                    "location",
                    "reference_date",
                    "holder_type",
                    "instrument_type",
                ],
                name="uniq_bond_holder_location_date_holder_instrument",
            ),
        ]
        indexes: list[models.Index] = [
            models.Index(fields=["location", "reference_date"]),
            models.Index(fields=["location", "instrument_type", "reference_date"]),
        ]


class BondHolderUpdateLogModel(BaseLogModel):
    """Change log for one sovereign-debt holder amount revision."""

    fk_name: str = "bond_holder"
    bond_holder: models.ForeignKey[BondHolderModel, BondHolderModel] = (
        models.ForeignKey(
            to="BondHolderModel",
            on_delete=models.CASCADE,
            related_name="bond_holder_update_logs",
            help_text="Bond holder amount this update log belongs to.",
        )
    )
