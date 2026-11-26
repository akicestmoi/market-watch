"""Clarify bond-auction price and rate field help text for country conventions."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("market_overview", "0015_bond_auction_rates_and_prices"),
    ]

    operations = [
        migrations.AlterField(
            model_name="bondauctionmodel",
            name="stop_price",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Marginal / clearing clean price as a percent of par. Published for "
                    "OATs, JGBs, JP bills, and US Treasuries; derived from the marginal "
                    "ACT/360 rate for French BTFs. On US single-price auctions this equals "
                    "average_price."
                ),
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="bondauctionmodel",
            name="average_price",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Average auction clean price as a percent of par. Weighted-average "
                    "price for FR OATs and multiple-price JGBs; derived from the weighted "
                    "average ACT/360 rate for French BTFs; common clearing price for "
                    "uniform-price JGBs and all US single-price auctions."
                ),
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="bondauctionmodel",
            name="low_price",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Best (highest) accepted clean price as a percent of par when the "
                    "source publishes one (US only today). Empty when not published."
                ),
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="bondauctionmodel",
            name="stop_out_rate_pct",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Stop-out / cutoff auction rate in percent. For bills this is a "
                    "discount or prepaid money-market rate; for bonds it is a yield. Prefer "
                    "the published rate; otherwise derive from stop_price for coupon bonds."
                ),
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="bondauctionmodel",
            name="realized_rate_pct",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Realized auction rate in percent. FR publishes a weighted-average "
                    "rate; JP derives the average-price yield (or uses the clearing yield "
                    "on uniform-price JGBs); US single-price auctions set this equal to "
                    "stop_out_rate_pct."
                ),
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="bondauctionmodel",
            name="low_rate_pct",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Best accepted auction rate in percent when published (US low yield / "
                    "low discount rate). Empty for FR and JP."
                ),
                null=True,
            ),
        ),
    ]
