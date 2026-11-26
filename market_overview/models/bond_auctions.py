"""Sovereign bond auction calendar rows and published results."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel
from market_overview.models.common import LocationChoices


class BondAuctionTenorBucketChoices(models.TextChoices):
    """Fixed tenor buckets used on the Bond Auction page and charts."""

    ONE_MONTH = "1M", _("1M")
    THREE_MONTH = "3M", _("3M")
    SIX_MONTH = "6M", _("6M")
    TWELVE_MONTH = "12M", _("12M")
    TWO_YEAR = "2Y", _("2Y")
    THREE_YEAR = "3Y", _("3Y")
    FIVE_YEAR = "5Y", _("5Y")
    SEVEN_YEAR = "7Y", _("7Y")
    TEN_YEAR = "10Y", _("10Y")
    TWENTY_YEAR = "20Y", _("20Y")
    OVER_TWENTY_YEAR = ">20Y", _("> 20Y")


class BondAuctionStatusChoices(models.TextChoices):
    """Where an auction sits in the calendar-to-results lifecycle."""

    SCHEDULED = "SCHEDULED", _("Scheduled")
    ANNOUNCED = "ANNOUNCED", _("Announced")
    COMPLETED = "COMPLETED", _("Completed")
    CANCELLED = "CANCELLED", _("Cancelled")
    POSTPONED = "POSTPONED", _("Postponed")


class BondAuctionBondTypeChoices(models.TextChoices):
    """Whether the auctioned security pays coupons or is a zero-coupon bill."""

    ZERO_COUPON = "ZERO_COUPON", _("Zero-coupon")
    BOND = "BOND", _("Bond")


class BondAuctionModel(BaseModel):
    """One sovereign bill, note, or bond auction for US, France, or Japan."""

    location = models.CharField(
        max_length=2,
        choices=LocationChoices.choices,
        help_text="Country of the auction (United States, France, or Japan).",
    )
    auction_date = models.DateField(
        help_text="Calendar day when the auction is held.",
    )
    maturity_date = models.DateField(
        help_text="Calendar day when the auctioned security matures.",
    )
    security_identifier = models.CharField(
        max_length=64,
        help_text=(
            "Source-native security id when published (CUSIP, ISIN, or Japan issue id). "
            "When the source has no id, a deterministic fallback key is stored instead."
        ),
    )
    announced_tenor_label = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        help_text=(
            "Official term label from the announcement (for example '10-Year' or "
            "'13-week'). Empty when the source does not publish one."
        ),
    )
    tenor_bucket = models.CharField(
        max_length=8,
        choices=BondAuctionTenorBucketChoices.choices,
        help_text=(
            "Fixed tenor bucket used on cards and charts. Chosen by nearest remaining "
            "maturity between auction date and maturity date "
            "(1M, 3M, 6M, 12M, 2Y, 3Y, 5Y, 7Y, 10Y, 20Y, or > 20Y)."
        ),
    )
    bond_type = models.CharField(
        max_length=16,
        choices=BondAuctionBondTypeChoices.choices,
        help_text=(
            "Zero-coupon bill versus coupon-paying bond. Zero-coupon stop-out quotes "
            "are discount rates; bond stop-out quotes are yields."
        ),
    )
    status = models.CharField(
        max_length=16,
        choices=BondAuctionStatusChoices.choices,
        help_text=(
            "Lifecycle state for this auction (scheduled, announced, completed, "
            "cancelled, or postponed)."
        ),
    )
    announced_amount = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Face value offered in local currency (USD, EUR, or JPY). "
            "Empty before the offer size is published."
        ),
    )
    amount_bid = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Total face value bid in local currency. Empty until results are published."
        ),
    )
    amount_allotted = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Face value allotted in local currency. Empty until results are published."
        ),
    )
    stop_price = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Marginal / clearing clean price as a percent of par. Published for "
            "OATs, JGBs, JP bills, and US Treasuries; derived from the marginal "
            "ACT/360 rate for French BTFs. US stores Fiscal Data high_price."
        ),
    )
    average_price = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Average auction clean price as a percent of par. Weighted-average "
            "price for FR OATs and multiple-price JGBs; derived from the weighted "
            "average ACT/360 rate for French BTFs; US stores Fiscal Data "
            "average/median price when published."
        ),
    )
    low_price = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Best (highest) accepted clean price as a percent of par when the "
            "source publishes one (US only today). Empty when not published."
        ),
    )
    stop_out_rate_pct = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Cutoff auction rate in percent. FR/JP: stop-out / marginal rate. "
            "US: highest accepted yield (notes/bonds) or highest accepted discount "
            "rate (bills). For bills this is a discount or prepaid money-market "
            "rate; for bonds it is a yield. Prefer the published rate; otherwise "
            "derive from stop_price for coupon bonds."
        ),
    )
    realized_rate_pct = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Realized auction rate in percent. FR publishes a weighted-average "
            "rate; JP derives the average-price yield (or uses the clearing yield "
            "on uniform-price JGBs); US uses Fiscal Data average/median accepted "
            "yield or discount rate when published."
        ),
    )
    low_rate_pct = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Best accepted auction rate in percent when published (US lowest "
            "accepted yield or discount rate). Empty for FR and JP — neither "
            "publishes a separate best-accepted level."
        ),
    )
    bid_to_cover = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Bid-to-cover ratio from the official source when published, otherwise "
            "derived as total bid face value divided by allotted face value."
        ),
    )
    yield_tail_bps = models.FloatField(
        null=True,
        blank=True,
        help_text=(
            "Signed internal yield tail in basis points: stop-out rate minus "
            "realized rate, times 100. Filled for France and Japan when both rates "
            "are published. Empty for the US (the page uses high-minus-low bid "
            "width instead). Not the when-issued market tail."
        ),
    )

    class Meta:
        """Uniqueness and common lookup indexes for bond auctions."""

        constraints = [
            models.UniqueConstraint(
                fields=["location", "auction_date", "security_identifier"],
                name="uniq_bond_auction_location_date_security",
            ),
        ]
        indexes = [
            models.Index(fields=["location", "auction_date"]),
            models.Index(fields=["location", "tenor_bucket", "auction_date"]),
            models.Index(fields=["location", "status", "auction_date"]),
        ]
