"""Rename economic-recap horizon wire value from yearly to annual."""

from django.db import migrations, models


def rename_yearly_horizon_to_annual(apps, schema_editor) -> None:
    """Rewrite stored horizon 'yearly' to 'annual' on recaps and drafts."""
    EconomicRecapModel = apps.get_model("llm_analysis", "EconomicRecapModel")
    EconomicRecapPillarModel = apps.get_model(
        "llm_analysis", "EconomicRecapPillarModel"
    )
    EconomicRecapModel.objects.filter(horizon="yearly").update(horizon="annual")
    EconomicRecapPillarModel.objects.filter(horizon="yearly").update(
        horizon="annual"
    )


def rename_annual_horizon_to_yearly(apps, schema_editor) -> None:
    """Rewrite stored horizon 'annual' back to 'yearly'."""
    EconomicRecapModel = apps.get_model("llm_analysis", "EconomicRecapModel")
    EconomicRecapPillarModel = apps.get_model(
        "llm_analysis", "EconomicRecapPillarModel"
    )
    EconomicRecapModel.objects.filter(horizon="annual").update(horizon="yearly")
    EconomicRecapPillarModel.objects.filter(horizon="annual").update(
        horizon="yearly"
    )


class Migration(migrations.Migration):
    """Switch EconomicRecapHorizonChoices from yearly to annual."""

    dependencies = [
        ("llm_analysis", "0011_economic_recap_pillar_scoped_drafts"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="economicrecapmodel",
            name="llm_analysis_economic_recap_year_unique",
        ),
        migrations.RemoveConstraint(
            model_name="economicrecapmodel",
            name="llm_analysis_economic_recap_quarter_matches_horizon",
        ),
        migrations.RemoveConstraint(
            model_name="economicrecappillarmodel",
            name="llm_analysis_economic_recap_pillar_year_unique",
        ),
        migrations.RemoveConstraint(
            model_name="economicrecappillarmodel",
            name="llm_analysis_economic_recap_pillar_quarter_matches_horizon",
        ),
        migrations.RunPython(
            code=rename_yearly_horizon_to_annual,
            reverse_code=rename_annual_horizon_to_yearly,
        ),
        migrations.AlterField(
            model_name="economicrecapmodel",
            name="horizon",
            field=models.CharField(
                choices=[("quarterly", "Quarterly"), ("annual", "Annual")],
                help_text=(
                    "Whether this recap covers one calendar quarter or one calendar year."
                ),
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="economicrecapmodel",
            name="quarter",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text=(
                    "Calendar quarter (1 to 4) when the recap is quarterly. "
                    "Empty for an annual recap."
                ),
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="economicrecappillarmodel",
            name="horizon",
            field=models.CharField(
                choices=[("quarterly", "Quarterly"), ("annual", "Annual")],
                help_text="Whether this draft is for a quarterly or annual recap.",
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="economicrecappillarmodel",
            name="quarter",
            field=models.PositiveSmallIntegerField(
                blank=True,
                help_text=(
                    "Calendar quarter (1 to 4) when the draft is quarterly. "
                    "Empty for an annual draft."
                ),
                null=True,
            ),
        ),
        migrations.AddConstraint(
            model_name="economicrecapmodel",
            constraint=models.UniqueConstraint(
                condition=models.Q(horizon="annual"),
                fields=("location", "horizon", "year"),
                name="llm_analysis_economic_recap_year_unique",
            ),
        ),
        migrations.AddConstraint(
            model_name="economicrecapmodel",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        horizon="quarterly",
                        quarter__gte=1,
                        quarter__lte=4,
                    )
                    | models.Q(horizon="annual", quarter__isnull=True)
                ),
                name="llm_analysis_economic_recap_quarter_matches_horizon",
            ),
        ),
        migrations.AddConstraint(
            model_name="economicrecappillarmodel",
            constraint=models.UniqueConstraint(
                condition=models.Q(horizon="annual"),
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
                    | models.Q(horizon="annual", quarter__isnull=True)
                ),
                name="llm_analysis_economic_recap_pillar_quarter_matches_horizon",
            ),
        ),
    ]
