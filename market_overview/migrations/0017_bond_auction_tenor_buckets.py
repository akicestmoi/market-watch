"""Replace bond-auction tenor buckets with the fixed proximity set."""

from django.db import migrations, models


_TENOR_DAY_ANCHORS = [
    ("1M", 30),
    ("3M", 91),
    ("6M", 182),
    ("1Y", 365),
    ("2Y", 730),
    ("3Y", 1095),
    ("5Y", 1825),
    ("7Y", 2555),
    ("10Y", 3650),
    ("20Y", 7300),
    (">20Y", 10950),
]


def _get_tenor_bucket_from_remaining_days(remaining_days: int) -> str:
    """Map remaining maturity in days to the nearest fixed tenor bucket."""
    if remaining_days <= 0:
        return "1M"

    nearest_bucket = _TENOR_DAY_ANCHORS[0][0]
    nearest_distance = abs(remaining_days - _TENOR_DAY_ANCHORS[0][1])
    for bucket, anchor_days in _TENOR_DAY_ANCHORS[1:]:
        distance = abs(remaining_days - anchor_days)
        if distance < nearest_distance:
            nearest_bucket = bucket
            nearest_distance = distance
    return nearest_bucket


def remap_tenor_buckets(apps, schema_editor):
    """Recompute every stored auction bucket from auction and maturity dates."""
    BondAuctionModel = apps.get_model("market_overview", "BondAuctionModel")
    auctions = BondAuctionModel.objects.all().only(
        "id",
        "auction_date",
        "maturity_date",
        "tenor_bucket",
    )
    auctions_to_update = []
    for auction in auctions.iterator():
        remaining_days = (auction.maturity_date - auction.auction_date).days
        new_bucket = _get_tenor_bucket_from_remaining_days(remaining_days)
        if auction.tenor_bucket != new_bucket:
            auction.tenor_bucket = new_bucket
            auctions_to_update.append(auction)
    if auctions_to_update:
        BondAuctionModel.objects.bulk_update(auctions_to_update, ["tenor_bucket"])


class Migration(migrations.Migration):
    """Switch tenor_bucket choices and remap existing auctions by date proximity."""

    dependencies = [
        (
            "market_overview",
            "0016_alter_bondauctionmodel_price_and_rate_help_text",
        ),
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
                    ("1Y", "1Y"),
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
                    "(1M, 3M, 6M, 1Y, 2Y, 3Y, 5Y, 7Y, 10Y, 20Y, or >20Y)."
                ),
                max_length=8,
            ),
        ),
        migrations.RunPython(remap_tenor_buckets, migrations.RunPython.noop),
    ]
