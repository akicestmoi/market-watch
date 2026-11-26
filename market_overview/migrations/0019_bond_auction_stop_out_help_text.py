"""Clarify stop-out rate help text for the US highest-yield convention."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Update BondAuctionModel.stop_out_rate_pct help text only."""

    dependencies = [
        ("market_overview", "0018_bond_auction_twelve_month_bucket"),
    ]

    operations = [
        migrations.AlterField(
            model_name="bondauctionmodel",
            name="stop_out_rate_pct",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Cutoff auction rate in percent. FR/JP: stop-out / marginal rate. "
                    "US: highest accepted yield (notes/bonds) or highest accepted "
                    "discount rate (bills). For bills this is a discount or prepaid "
                    "money-market rate; for bonds it is a yield. Prefer the published "
                    "rate; otherwise derive from stop_price for coupon bonds."
                ),
                null=True,
            ),
        ),
    ]
