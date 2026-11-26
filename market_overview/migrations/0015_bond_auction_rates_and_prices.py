# Generated manually for bond auction raw prices and derived rates.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("market_overview", "0014_bond_auction_model"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="bondauctionmodel",
            name="auction_rate_pct",
        ),
        migrations.RemoveField(
            model_name="bondauctionmodel",
            name="auction_rate_type",
        ),
        migrations.RemoveField(
            model_name="bondauctionmodel",
            name="auction_tail_bps",
        ),
        migrations.AddField(
            model_name="bondauctionmodel",
            name="bond_type",
            field=models.CharField(
                choices=[("ZERO_COUPON", "Zero-coupon"), ("BOND", "Bond")],
                default="BOND",
                help_text=(
                    "Zero-coupon bill versus coupon-paying bond. Zero-coupon stop-out "
                    "quotes are discount rates; bond stop-out quotes are yields."
                ),
                max_length=16,
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="bondauctionmodel",
            name="stop_price",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Raw stop / cutoff clean price as a percent of par when the source "
                    "publishes one. Empty when only rates are published."
                ),
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="bondauctionmodel",
            name="average_price",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Raw average or weighted-average clean price as a percent of par "
                    "when the source publishes one. Empty when only rates are published."
                ),
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="bondauctionmodel",
            name="low_price",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Raw lowest accepted clean price as a percent of par when the "
                    "source publishes one. Empty when not published."
                ),
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="bondauctionmodel",
            name="stop_out_rate_pct",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Stop-out / cutoff auction rate in percent. Prefer the published "
                    "rate; otherwise derived from stop_price for coupon bonds. Empty "
                    "until known."
                ),
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="bondauctionmodel",
            name="realized_rate_pct",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Realized auction rate in percent (weighted-average / average-price "
                    "yield, or equal to stop-out for US single-price auctions). Prefer "
                    "the published rate; otherwise derived from average_price for "
                    "coupon bonds."
                ),
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="bondauctionmodel",
            name="low_rate_pct",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Lowest accepted auction rate in percent when the source publishes "
                    "one. Empty when not published."
                ),
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="bondauctionmodel",
            name="yield_tail_bps",
            field=models.FloatField(
                blank=True,
                help_text=(
                    "Signed internal yield tail in basis points: stop-out rate minus "
                    "realized rate, times 100. Filled for France and Japan when both "
                    "rates exist. Empty for the US (no free when-issued quote)."
                ),
                null=True,
            ),
        ),
    ]
