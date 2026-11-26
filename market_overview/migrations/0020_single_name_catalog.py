"""Add the Postgres single-name catalog used by sector-analysis ingest."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Create SingleNameCatalogModel and its uniqueness constraint."""

    dependencies = [
        ("market_overview", "0019_bond_auction_stop_out_help_text"),
    ]

    operations = [
        migrations.CreateModel(
            name="SingleNameCatalogModel",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "date_added",
                    models.DateTimeField(
                        auto_now_add=True,
                        help_text="UTC timestamp when this record was first created.",
                    ),
                ),
                (
                    "last_modified",
                    models.DateTimeField(
                        auto_now=True,
                        help_text="UTC timestamp of the most recent save of this record.",
                    ),
                ),
                (
                    "company",
                    models.CharField(
                        help_text="Company display name used on sector-analysis pages.",
                        max_length=255,
                    ),
                ),
                (
                    "ticker",
                    models.CharField(
                        help_text=(
                            "Yahoo / weight-source ticker for this name "
                            "(for example AAPL or AC.PA)."
                        ),
                        max_length=64,
                    ),
                ),
                (
                    "sector",
                    models.CharField(
                        help_text="Parent sector name for this company in the index.",
                        max_length=100,
                    ),
                ),
                (
                    "subsector",
                    models.CharField(
                        help_text="Subsector name for this company in the index.",
                        max_length=100,
                    ),
                ),
                (
                    "equity_index",
                    models.CharField(
                        choices=[
                            ("SPX", "S&P 500"),
                            ("CAC40", "CAC 40"),
                            ("NIKKEI225", "Nikkei 225"),
                        ],
                        help_text=(
                            "Equity index this catalog entry belongs to "
                            "(S&P 500, CAC 40, or Nikkei 225)."
                        ),
                        max_length=16,
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="singlenamecatalogmodel",
            constraint=models.UniqueConstraint(
                fields=("equity_index", "ticker"),
                name="unique_single_name_catalog_equity_index_ticker",
            ),
        ),
    ]
