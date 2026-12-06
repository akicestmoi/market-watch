"""Rename leftover market_analysis tables and add the economic recap."""

from django.db import migrations, models
from django.db.backends.utils import CursorWrapper

def _table_exists(cursor: CursorWrapper, name: str) -> bool:
    """Return whether a table is visible on the current search path."""
    cursor.execute("SELECT to_regclass(%s)", [name])
    found = cursor.fetchone()
    return found is not None and found[0] is not None

def _row_count(cursor: CursorWrapper, name: str) -> int:
    """Return how many records a recap table currently holds."""
    cursor.execute(f'SELECT COUNT(*) FROM "{name}"')
    counted = cursor.fetchone()
    if counted is None:
        raise RuntimeError(f"Could not count records in {name}.")
    count: int = int(counted[0])
    return count

def _keep_saved_recaps(cursor: CursorWrapper, old_name: str, new_name: str) -> None:
    """Rename the old recap table, dropping an empty table that already uses the new name."""
    old_exists: bool = _table_exists(cursor=cursor, name=old_name)
    new_exists: bool = _table_exists(cursor=cursor, name=new_name)
    if not old_exists:
        return
    if new_exists and _row_count(cursor=cursor, name=new_name) > 0:
        if _row_count(cursor=cursor, name=old_name) > 0:
            raise RuntimeError(
                f"Both {old_name} and {new_name} already hold recaps, "
                "so neither table was dropped."
            )
        cursor.execute(f'DROP TABLE "{old_name}"')
        return
    if new_exists:
        cursor.execute(f'DROP TABLE "{new_name}"')
    cursor.execute(f'ALTER TABLE "{old_name}" RENAME TO "{new_name}"')

def _relabel_content_type(
    cursor: CursorWrapper, content_type_id: int, model_name: str
) -> None:
    """Point one old content type at llm_analysis, or delete it when that label already exists."""
    cursor.execute(
        """
        SELECT id FROM django_content_type
        WHERE app_label = 'llm_analysis' AND model = %s
        """,
        [model_name],
    )
    if cursor.fetchone() is None:
        cursor.execute(
            """
            UPDATE django_content_type
            SET app_label = 'llm_analysis'
            WHERE id = %s
            """,
            [content_type_id],
        )
        return
    cursor.execute(
        "DELETE FROM auth_permission WHERE content_type_id = %s",
        [content_type_id],
    )
    cursor.execute(
        "DELETE FROM django_content_type WHERE id = %s",
        [content_type_id],
    )

def _point_content_types_at_llm_analysis(cursor: CursorWrapper) -> None:
    """Move leftover content types onto llm_analysis without colliding with ones already created."""
    cursor.execute(
        """
        SELECT id, model FROM django_content_type
        WHERE app_label = 'market_analysis'
        """
    )
    old_content_types: list[tuple[int, str]] = [
        (int(content_type_id), str(model_name))
        for content_type_id, model_name in cursor.fetchall()
    ]
    for content_type_id, model_name in old_content_types:
        _relabel_content_type(
            cursor=cursor,
            content_type_id=content_type_id,
            model_name=model_name,
        )

def rename_market_analysis_tables(apps, schema_editor) -> None:
    """Keep saved recaps and point their content types at llm_analysis."""
    table_names: tuple[tuple[str, str], ...] = (
        ("market_analysis_dailyrecapmodel", "llm_analysis_dailyrecapmodel"),
        ("market_analysis_weeklyrecapmodel", "llm_analysis_weeklyrecapmodel"),
    )
    with schema_editor.connection.cursor() as cursor:
        for old_name, new_name in table_names:
            _keep_saved_recaps(cursor=cursor, old_name=old_name, new_name=new_name)
        _point_content_types_at_llm_analysis(cursor=cursor)

class Migration(migrations.Migration):
    """Point stored tables at llm_analysis and add EconomicRecapModel."""

    dependencies = [
        ("llm_analysis", "0008_dailyrecap_input_fingerprint"),
    ]

    operations = [
        migrations.RunPython(
            code=rename_market_analysis_tables,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.CreateModel(
            name="EconomicRecapModel",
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
                    "location",
                    models.CharField(
                        choices=[
                            ("US", "United States"),
                            ("FR", "France"),
                            ("JP", "Japan"),
                        ],
                        help_text=(
                            "Country this recap covers: the United States, France, "
                            "or Japan."
                        ),
                        max_length=8,
                    ),
                ),
                (
                    "horizon",
                    models.CharField(
                        choices=[
                            ("quarterly", "Quarterly"),
                            ("yearly", "Yearly"),
                        ],
                        help_text=(
                            "Whether this recap covers one calendar quarter "
                            "or one calendar year."
                        ),
                        max_length=16,
                    ),
                ),
                (
                    "year",
                    models.PositiveIntegerField(
                        help_text="Calendar year the recap is about.",
                    ),
                ),
                (
                    "quarter",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        help_text=(
                            "Calendar quarter (1 to 4) when the recap is quarterly. "
                            "Empty for a yearly recap."
                        ),
                        null=True,
                    ),
                ),
                (
                    "title",
                    models.CharField(
                        help_text="Short headline for this economic recap.",
                        max_length=300,
                    ),
                ),
                (
                    "analysis",
                    models.JSONField(
                        help_text=(
                            "The written report: opening diagnosis, four pillars, "
                            "synthesis, and risks. Prose answers, not a dump of "
                            "every statistic."
                        ),
                    ),
                ),
                (
                    "model_name",
                    models.CharField(
                        help_text="LLM model id that wrote this recap.",
                        max_length=100,
                    ),
                ),
                (
                    "prompt_version",
                    models.CharField(
                        blank=True,
                        default="",
                        help_text=(
                            "Version of the economic-analysis skill used, "
                            "so we can reproduce the run."
                        ),
                        max_length=64,
                    ),
                ),
            ],
            options={
                "ordering": ["-year", "-quarter", "-date_added"],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(quarter__isnull=False),
                        fields=("location", "horizon", "year", "quarter"),
                        name="llm_analysis_economic_recap_quarter_unique",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(horizon="yearly"),
                        fields=("location", "horizon", "year"),
                        name="llm_analysis_economic_recap_year_unique",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            horizon="quarterly",
                            quarter__gte=1,
                            quarter__lte=4,
                        )
                        | models.Q(horizon="yearly", quarter__isnull=True),
                        name="llm_analysis_economic_recap_quarter_matches_horizon",
                    ),
                ],
            },
        ),
    ]
