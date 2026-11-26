"""Rename the 1Y bond-auction tenor bucket to 12M."""

from django.db import migrations, models


def rename_one_year_bucket_to_twelve_month(apps, schema_editor):
    """Rewrite stored '1Y' buckets to '12M'."""
    BondAuctionModel = apps.get_model("market_overview", "BondAuctionModel")
    BondAuctionModel.objects.filter(tenor_bucket="1Y").update(tenor_bucket="12M")


def rename_twelve_month_bucket_to_one_year(apps, schema_editor):
    """Rewrite stored '12M' buckets back to '1Y'."""
    BondAuctionModel = apps.get_model("market_overview", "BondAuctionModel")
    BondAuctionModel.objects.filter(tenor_bucket="12M").update(tenor_bucket="1Y")


class Migration(migrations.Migration):
    """Switch the one-year zero-coupon bucket label from 1Y to 12M."""

    dependencies = [
        ("market_overview", "0017_bond_auction_tenor_buckets"),
    ]

    operations = [
        migrations.AlterField(
            model_name="bondauctionmodel",
            name="tenor_bucket",
            field=models.CharField(
                choices=[
                    ("1M", "1M"),
                    ("3M", "3M"),
                    ("6M", "6M"),
                    ("12M", "12M"),
                    ("2Y", "2Y"),
                    ("3Y", "3Y"),
                    ("5Y", "5Y"),
                    ("7Y", "7Y"),
                    ("10Y", "10Y"),
                    ("20Y", "20Y"),
                    (">20Y", ">20Y"),
                ],
                help_text=(
                    "Fixed tenor bucket used on cards and charts. Chosen by nearest "
                    "remaining maturity between auction date and maturity date "
                    "(1M, 3M, 6M, 12M, 2Y, 3Y, 5Y, 7Y, 10Y, 20Y, or >20Y)."
                ),
                max_length=8,
            ),
        ),
        migrations.RunPython(
            rename_one_year_bucket_to_twelve_month,
            rename_twelve_month_bucket_to_one_year,
        ),
    ]
