"""Add the economic-analysis tag on scheduled-task events."""

from django.db import migrations, models

class Migration(migrations.Migration):
    """Let scheduled tasks be tagged as economic analysis."""

    dependencies = [
        ("management", "0004_alter_delayedjob_status_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="scheduledtaskevent",
            name="tag",
            field=models.CharField(
                choices=[
                    ("market_prices", "Market prices"),
                    ("economic_data", "Economic data"),
                    ("stir", "STIR"),
                    ("bond_auctions", "Bond auctions"),
                    ("bond_holders", "Bond holders"),
                    ("sector_analysis", "Sector analysis"),
                    ("earnings", "Earnings"),
                    ("holidays", "Holidays"),
                    ("central_banks", "Central banks"),
                    ("industry_profitability", "Industry profitability"),
                    ("trade_rankings", "Trade rankings"),
                    ("market_analysis", "Market analysis"),
                    ("economic_analysis", "Economic analysis"),
                    ("management", "Management"),
                ],
                help_text="Domain chip used to colour-code this task on the Tasks table.",
                max_length=64,
            ),
        ),
    ]
