"""Rename SingleNameModel to IndexMemberModel and refresh the uniqueness constraint."""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Rename the index-member model and its uniqueness constraint."""

    dependencies = [
        ("market_overview", "0026_single_name_entry_exit_dates"),
    ]

    operations = [
        migrations.RenameModel(
            old_name="SingleNameModel",
            new_name="IndexMemberModel",
        ),
        migrations.RemoveConstraint(
            model_name="indexmembermodel",
            name="unique_single_name_catalog_equity_index_ticker",
        ),
        migrations.AddConstraint(
            model_name="indexmembermodel",
            constraint=models.UniqueConstraint(
                fields=("equity_index", "ticker"),
                name="unique_index_member_equity_index_ticker",
            ),
        ),
    ]
