"""Helpers for the DB management console (table/metadata summaries)."""

import re
from typing import Protocol, TypedDict

from django.apps import apps
from django.db import connection
from django.db.backends.utils import CursorWrapper
from django.db.models import Model


class DatabaseTableInfo(TypedDict):
    """Information about a database table."""

    name: str
    display_name: str
    count: int
    size: str
    size_bytes: int


class _ModelWithName(Protocol):
    """Protocol for objects that have a __name__ attribute."""

    __name__: str


def _format_model_name(model: _ModelWithName) -> str:
    """Format model class name for display.

    Uses the actual model class name (e.g., CentralBankDataModel)
    to ensure correct spacing based on camelCase.
    Example: CentralBankDataModel -> "Central Bank Data"
    """
    model_name: str = model.__name__

    # Remove "Model" suffix (case-sensitive, as model names are always PascalCase)
    if model_name.endswith("Model"):
        model_name = model_name[:-5]

    # Split camelCase: insert space before capital letters
    # that follows a lowercase letter or digit
    formatted: str = re.sub(pattern=r"(?<!^)(?=[A-Z])", repl=" ", string=model_name)

    # Split by spaces and capitalize each word
    words: list[str] = formatted.split()
    capitalized_words: list[str] = [word.capitalize() for word in words]

    return " ".join(capitalized_words)


def _format_table_size(size_bytes: int) -> str:
    """Format table size in bytes."""
    if size_bytes < 1024:
        return f"{size_bytes} bytes"
    if size_bytes < 1024 * 1024:
        # Whole kB only — decimals start at MB.
        return f"{round(size_bytes / 1024)} kB"
    if size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.2f} MB"
    if size_bytes < 1024 * 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
    return f"{size_bytes / (1024 * 1024 * 1024 * 1024):.2f} TB"


def _get_table_size(cursor: CursorWrapper, table_name: str) -> int:
    """Get table size."""
    try:
        cursor.execute(
            sql="""
            SELECT pg_size_pretty(pg_total_relation_size(%s)),
            pg_total_relation_size(%s)
            """,
            params=[table_name, table_name],
        )
        result: tuple[object, ...] | None = cursor.fetchone()
        if result is None or len(result) < 2:
            return 0
        size_value: object = result[1]
        return int(size_value) if isinstance(size_value, int) else 0
    except Exception:
        return 0


def get_database_information() -> list[DatabaseTableInfo]:
    """Get information about all database tables."""
    tables_info: list[DatabaseTableInfo] = []
    admin_total_count: int = 0
    admin_total_size_bytes: int = 0

    all_models: list[type[Model]] = list(apps.get_models())
    with connection.cursor() as cursor:
        for model in all_models:
            # Skip if model doesn't have a database table
            if not hasattr(model, "_meta") or not model._meta.db_table:
                continue

            table_name: str = model._meta.db_table
            count: int = model.objects.count()

            is_admin: bool = (
                table_name.startswith("auth_")
                or table_name.startswith("django_")
                or table_name.startswith("admin_")
            )
            size_bytes: int = _get_table_size(cursor=cursor, table_name=table_name)

            if is_admin:
                admin_total_count += count
                admin_total_size_bytes += size_bytes
            else:
                display_name: str = _format_model_name(model=model)
                tables_info.append(
                    DatabaseTableInfo(
                        name=table_name,
                        display_name=display_name,
                        count=count,
                        size=_format_table_size(size_bytes=size_bytes),
                        size_bytes=size_bytes,
                    )
                )

    tables_info.sort(key=lambda x: x["size_bytes"], reverse=True)

    if admin_total_count > 0 or admin_total_size_bytes > 0:
        tables_info.append(
            DatabaseTableInfo(
                name="admin",
                display_name="Admin",
                count=admin_total_count,
                size=_format_table_size(size_bytes=admin_total_size_bytes),
                size_bytes=admin_total_size_bytes,
            )
        )

    return tables_info
