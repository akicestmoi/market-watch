# Generated manually for scoped economic-recap pillar drafts.

from django.db import migrations, models


def clear_unscoped_pillar_drafts(apps, schema_editor):
    """Drop drafts that only keyed on step; they cannot be mapped to a country."""
    EconomicRecapPillarModel = apps.get_model(
        "llm_analysis",
        "EconomicRecapPillarModel",
    )
    EconomicRecapPillarModel.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("llm_analysis", "0010_economic_recap_pillar_drafts"),
    ]

    operations = [
        migrations.AlterField(
            model_name="economicrecappillarmodel",
            name="pillar",
            field=models.CharField(
                choices=[
                    ("macro", "Macro"),
                    ("households", "Households"),
                    ("businesses", "Businesses"),
                    ("government", "Government"),
                    ("closing", "Closing"),
                ],
                help_text=(
                    "Which draft this is: macro, households, businesses, government, "
                    "or the closing (overview and risks)."
                ),
                max_length=16,
            ),
        ),
        migrations.RunPython(
            code=clear_unscoped_pillar_drafts,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AddField(
            model_name="economicrecappillarmodel",
            name="location",
            field=models.CharField(
                choices=[("US", "United States"), ("FR", "France"), ("JP", "Japan")],
                help_text=(
                    "Country this draft belongs to: the United States, France, or Japan."
                ),
                max_length=8,
            ),
        ),
        migrations.AddField(
            model_name="economicrecappillarmodel",
            name="horizon",
            field=models.CharField(
                choices=[("quarterly", "Quarterly"), ("yearly", "Yearly")],
                help_text="Whether this draft is for a quarterly or yearly recap.",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="economicrecappillarmodel",
            name="year",
            field=models.PositiveIntegerField(
                help_text="Calendar year the draft is about.",
            ),
        ),
        migrations.AddField(
            model_name="economicrecappillarmodel",
            name="quarter",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text=(
                    "Calendar quarter (1 to 4) when the draft is quarterly. "
                    "Empty for a yearly draft."
                ),
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="economicrecappillarmodel",
            name="content_hash",
            field=models.CharField(
                help_text=(
                    "Hash of the country, period, evidence pack, prompt version, "
                    "and model. A matching hash means this draft can be reused."
                ),
                max_length=64,
            ),
        ),
        migrations.AddConstraint(
            model_name="economicrecappillarmodel",
            constraint=models.UniqueConstraint(
                condition=models.Q(quarter__isnull=False),
                fields=("location", "horizon", "year", "quarter", "pillar"),
                name="llm_analysis_economic_recap_pillar_quarter_unique",
            ),
        ),
        migrations.AddConstraint(
            model_name="economicrecappillarmodel",
            constraint=models.UniqueConstraint(
                condition=models.Q(horizon="yearly"),
                fields=("location", "horizon", "year", "pillar"),
                name="llm_analysis_economic_recap_pillar_year_unique",
            ),
        ),
        migrations.AddConstraint(
            model_name="economicrecappillarmodel",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        horizon="quarterly",
                        quarter__gte=1,
                        quarter__lte=4,
                    )
                    | models.Q(horizon="yearly", quarter__isnull=True)
                ),
                name="llm_analysis_economic_recap_pillar_quarter_matches_horizon",
            ),
        ),
    ]
