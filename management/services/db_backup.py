"""Export and import the Postgres database used by Market Watch."""

import gzip
import logging
import os
import subprocess
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from django.conf import settings
from django.core.management import call_command
from django.db import connection

logger: logging.Logger = logging.getLogger(name=__name__)

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent.parent


class DatabaseExportResult(TypedDict):
    """Outcome of a Postgres dump export."""

    output_path: str
    size_bytes: int


def _default_database_settings() -> dict[str, object]:
    """Return the Django default database settings bag."""
    # Usage of dict: Django DATABASES['default'] bag; keys are ENGINE/NAME/USER/….
    return settings.DATABASES["default"]


def _ensure_postgres_client(tool_name: str) -> None:
    """Raise RuntimeError when a required Postgres client binary is missing."""
    try:
        subprocess.run(
            args=[tool_name, "--version"],
            capture_output=True,
            check=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        raise RuntimeError(
            f"{tool_name} not found. Please ensure PostgreSQL client tools "
            "are installed."
        ) from exc


def resolve_export_output_path(output_path: str | None = None) -> Path:
    """Resolve the SQL dump destination, defaulting under the project root."""
    if output_path:
        resolved: Path = Path(output_path)
        if not resolved.is_absolute():
            resolved = PROJECT_ROOT / resolved
        if resolved.parent != Path():
            resolved.parent.mkdir(parents=True, exist_ok=True)
        return resolved
    timestamp: str = datetime.now().strftime("%Y%m%d_%H%M%S")
    return PROJECT_ROOT / f"db_backup_{timestamp}.sql"


def export_database(output_path: str | None = None) -> DatabaseExportResult:
    """Dump the default Postgres database to a plain SQL file."""
    _ensure_postgres_client(tool_name="pg_dump")
    db_config: dict[str, object] = _default_database_settings()
    resolved_output: Path = resolve_export_output_path(output_path=output_path)

    pg_dump_args: list[str] = [
        "pg_dump",
        "--host",
        str(db_config["HOST"]),
        "--port",
        str(db_config["PORT"]),
        "--username",
        str(db_config["USER"]),
        "--dbname",
        str(db_config["NAME"]),
        "--file",
        str(resolved_output),
        "--verbose",
        "--no-owner",
        "--no-acl",
        "--format=plain",
    ]
    # Usage of dict: subprocess environment copy; keys are OS environment variable names.
    env: dict[str, str] = os.environ.copy()
    env["PGPASSWORD"] = str(db_config["PASSWORD"])

    logger.info("Exporting database to %s", resolved_output)
    try:
        subprocess.run(
            args=pg_dump_args,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
    except subprocess.CalledProcessError as export_error:
        if resolved_output.exists():
            resolved_output.unlink()
        raise RuntimeError(
            f"Error exporting database: {export_error.stderr}"
        ) from export_error

    size_bytes: int = resolved_output.stat().st_size
    return DatabaseExportResult(
        output_path=str(resolved_output),
        size_bytes=size_bytes,
    )


def _drop_all_tables() -> list[str]:
    """Drop every public table and return the dropped table names."""
    dropped_tables: list[str] = []
    with connection.cursor() as cursor:
        cursor.execute(sql="SET session_replication_role = 'replica';")
        cursor.execute(
            sql="""
            SELECT tablename FROM pg_tables
            WHERE schemaname = 'public'
            AND tablename NOT LIKE 'pg_%';
            """
        )
        tables: list[str] = [row[0] for row in cursor.fetchall()]
        for table in tables:
            cursor.execute(sql=f'DROP TABLE IF EXISTS "{table}" CASCADE;')
            dropped_tables.append(table)
        cursor.execute(sql="SET session_replication_role = 'origin';")
    return dropped_tables


def _import_sql_file(sql_path: Path, db_config: dict[str, object]) -> None:
    """Import one SQL dump (plain or gzip) with psql."""
    psql_args: list[str] = [
        "psql",
        "--host",
        str(db_config["HOST"]),
        "--port",
        str(db_config["PORT"]),
        "--username",
        str(db_config["USER"]),
        "--dbname",
        str(db_config["NAME"]),
        "--quiet",
    ]
    # Usage of dict: subprocess environment copy; keys are OS environment variable names.
    env: dict[str, str] = os.environ.copy()
    env["PGPASSWORD"] = str(db_config["PASSWORD"])

    if sql_path.suffix == ".gz" or str(sql_path).endswith(".sql.gz"):
        with gzip.open(filename=sql_path, mode="rt") as compressed_file:
            sql_content: str = compressed_file.read()
        result: subprocess.CompletedProcess[str] = subprocess.run(
            args=psql_args,
            input=sql_content,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
    else:
        psql_args.extend(["--file", str(sql_path)])
        result = subprocess.run(
            args=psql_args,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
    if result.returncode != 0:
        raise RuntimeError(f"psql error: {result.stderr}")


def _reset_sequences() -> list[str]:
    """Reset public table id sequences and return tables that were reset."""
    reset_tables: list[str] = []
    with connection.cursor() as cursor:
        cursor.execute(
            sql="""
            SELECT tablename FROM pg_tables
            WHERE schemaname = 'public'
            AND tablename NOT LIKE 'pg_%'
            AND tablename != 'django_migrations';
            """
        )
        tables: list[str] = [row[0] for row in cursor.fetchall()]
        for table in tables:
            try:
                cursor.execute(sql=f'SELECT MAX(id) FROM "{table}";')
                max_id_row: tuple[int | None, ...] | None = cursor.fetchone()
                max_id: int | None = max_id_row[0] if max_id_row is not None else None
                next_id: int = 1 if max_id is None else max_id + 1
                cursor.execute(
                    sql=f'ALTER SEQUENCE "{table}_id_seq" RESTART WITH {next_id};'
                )
                reset_tables.append(table)
            except Exception as exc:
                # Tables without an integer 'id' / '{table}_id_seq' are skipped.
                logger.warning(
                    "Skipping sequence reset for table %s: %s",
                    table,
                    exc,
                )
                continue
    return reset_tables


def get_import_sql_path(sql_file: str) -> Path:
    """Return an absolute dump path, joining against the project root when relative."""
    sql_path: Path = Path(sql_file)
    if not sql_path.is_absolute():
        sql_path = PROJECT_ROOT / sql_file
    if not sql_path.exists():
        raise FileNotFoundError(f"SQL file not found: {sql_path}")
    if not sql_path.is_file():
        raise ValueError(f"Path is not a file: {sql_path}")
    return sql_path


def import_database(
    *,
    sql_file: str,
    skip_migrations: bool = False,
) -> Path:
    """Replace the database contents from a SQL dump file.

    Drops all public tables, imports the dump, optionally runs migrations, then
    resets id sequences. Destructive — callers must confirm before invoking.
    """
    _ensure_postgres_client(tool_name="psql")
    sql_path: Path = get_import_sql_path(sql_file=sql_file)
    db_config: dict[str, object] = _default_database_settings()

    logger.info("Cleaning database before import from %s", sql_path)
    _drop_all_tables()

    logger.info("Importing SQL data from %s", sql_path)
    _import_sql_file(sql_path=sql_path, db_config=db_config)

    if not skip_migrations:
        logger.info("Running migrations after import")
        call_command("migrate", *("--fake-initial",), verbosity=1)
        call_command("migrate", verbosity=1)

    logger.info("Resetting sequences after import")
    _reset_sequences()
    return sql_path
