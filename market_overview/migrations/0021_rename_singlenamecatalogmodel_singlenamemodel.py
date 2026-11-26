"""Rename SingleNameCatalogModel to SingleNameModel."""

from django.db import migrations


class Migration(migrations.Migration):
    """Rename the single-name catalog model and its database table."""

    dependencies = [
        ("market_overview", "0020_single_name_catalog"),
    ]

    operations = [
        migrations.RenameModel(
            old_name="SingleNameCatalogModel",
            new_name="SingleNameModel",
        ),
    ]
