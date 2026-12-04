"""Rename the Stocks asset class to Equity Index."""

from django.db import migrations, models


def rename_stocks_to_equity_index(apps, schema_editor) -> None:
    """Rewrite stored 'STOCKS' asset-class values to 'EQUITY_INDEX'."""
    AssetModel = apps.get_model("market_overview", "AssetModel")
    AssetModel.objects.filter(asset_class="STOCKS").update(asset_class="EQUITY_INDEX")


def rename_equity_index_to_stocks(apps, schema_editor) -> None:
    """Rewrite stored 'EQUITY_INDEX' asset-class values back to 'STOCKS'."""
    AssetModel = apps.get_model("market_overview", "AssetModel")
    AssetModel.objects.filter(asset_class="EQUITY_INDEX").update(asset_class="STOCKS")


class Migration(migrations.Migration):
    """Switch AssetModel.asset_class from STOCKS to EQUITY_INDEX."""

    dependencies = [
        ("market_overview", "0024_move_bond_auction_model"),
    ]

    operations = [
        migrations.AlterField(
            model_name="assetmodel",
            name="asset_class",
            field=models.CharField(
                choices=[
                    ("EQUITY_INDEX", "Equity Index"),
                    ("RATES", "Interest Rates"),
                    ("FX", "Exchange Rates"),
                    ("CRYPTO", "Crypto Exchange Rates"),
                    ("COMMODITIES", "Commodities"),
                    ("OTHERS", "Others"),
                ],
                help_text=(
                    "Broad asset class (equity index, rates, FX, crypto, commodities, …)."
                ),
                max_length=50,
            ),
        ),
        migrations.RunPython(
            rename_stocks_to_equity_index,
            rename_equity_index_to_stocks,
        ),
    ]
