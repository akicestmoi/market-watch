"""Helpers for the DB management console (table/metadata summaries)."""

import re
from typing import Protocol, TypedDict

from django.apps import apps
from django.db import connection
from django.db.backends.utils import CursorWrapper
from django.db.models import Model


class DatabaseTableInfo(TypedDict):
    """One database table's name, row count, and on-disk size."""

    name: str
    display_name: str
    count: int
    size: str
    size_bytes: int


class _ModelWithName(Protocol):
    """Django model classes expose a PascalCase '__name__' for display formatting."""

    __name__: str


def _format_model_name(model: _ModelWithName) -> str:
    """Turn a PascalCase model class name into a spaced display label.

    Uses the actual model class name (e.g. 'CentralBankDataModel')
    to ensure correct spacing based on camelCase.
    Example: CentralBankDataModel -> "Central Bank Data".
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
    """Return a human-readable on-disk size label for one table."""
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
    """Return the total on-disk size in bytes for one Postgres table."""
    try:
        cursor.execute(
            sql="""
            SELECT pg_size_pretty(pg_total_relation_size(%s)),
            pg_total_relation_size(%s)
            """,
            params=[table_name, table_name],
        )
        # Usage of tuple: Django cursor.fetchone returns a positional SQL row.
        fetch_result: tuple[str | int, ...] | None = cursor.fetchone()
        if fetch_result is None or len(fetch_result) < 2:
            return 0
        # SELECT lists pretty size first, then the raw byte count used below.
        size_bytes_value: str | int = fetch_result[1]
        if not isinstance(size_bytes_value, int):
            return 0
        return size_bytes_value
    except Exception:
        return 0


def get_database_information() -> list[DatabaseTableInfo]:
    """Return name, count, and size for every app table plus a rolled-up Admin line."""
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

    def _get_table_size_bytes(table_info: DatabaseTableInfo) -> int:
        """Return 'size_bytes' for sorting largest tables first."""
        return table_info["size_bytes"]

    tables_info.sort(key=_get_table_size_bytes, reverse=True)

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
