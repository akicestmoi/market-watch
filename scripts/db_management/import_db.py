#!/usr/bin/env python
"""
Standalone script to import a database from a SQL dump file.

This script will:
1. Validate that the SQL file exists
2. Ask for user confirmation before proceeding
3. Clean the entire database (drop all tables)
4. Run migrations to recreate the schema
5. Import the SQL data
6. Reset sequences to avoid duplicate key violations

Usage:
    python scripts/db_management/import_db.py <sql_file_path>
    [--no-confirm] [--skip-migrations]

Or via Docker:
    docker compose -f scripts/docker-compose.yml exec webapp python
    scripts/db_management/import_db.py <sql_file_path>
    [--no-confirm] [--skip-migrations]
"""

import argparse
import gzip
import os
import subprocess
import sys
from pathlib import Path

import django
from django.conf import settings
from django.core.management import call_command
from django.db import connection

project_root: Path = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(project_root))

os.environ.setdefault(key="DJANGO_SETTINGS_MODULE", value="core.settings")

django.setup()


def drop_all_tables() -> None:
    """Drop all tables in the database."""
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

        if tables:
            for table in tables:
                cursor.execute(sql=f'DROP TABLE IF EXISTS "{table}" CASCADE;')
                print(f"  Dropped table: {table}")

        cursor.execute(sql="SET session_replication_role = 'origin';")


# Usage of dict: keys are Django DATABASES setting names (ENGINE, NAME, USER, …).
def import_sql_file(sql_path: Path, db_config: dict[str, object]) -> None:
    """Import SQL file using psql."""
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

    if str(sql_path).endswith(".gz"):
        print("  Detected compressed file, decompressing...")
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
        psql_args.append("--file")
        psql_args.append(str(sql_path))
        result = subprocess.run(
            args=psql_args,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )

    if result.returncode != 0:
        raise RuntimeError(f"psql error: {result.stderr}")


def reset_sequences() -> None:
    """Reset all PostgreSQL sequences to avoid duplicate key violations."""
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
                max_id_row = cursor.fetchone()
                max_id: int | None = max_id_row[0] if max_id_row is not None else None

                if max_id is None:
                    cursor.execute(
                        sql=f'ALTER SEQUENCE "{table}_id_seq" RESTART WITH 1;'
                    )
                    print(f"  Reset {table} sequence to start from: 1")
                else:
                    next_id: int = max_id + 1
                    cursor.execute(
                        sql=f'ALTER SEQUENCE "{table}_id_seq" RESTART WITH {next_id};'
                    )
                    print(f"  Reset {table} sequence to start from: {next_id}")
            except Exception:
                continue


def main() -> None:
    """Import a database from a SQL dump file."""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Import a database from a SQL dump file"
    )
    parser.add_argument(
        "sql_file",
        type=str,
        help="Path to the SQL dump file to import",
    )
    parser.add_argument(
        "--no-confirm",
        action="store_true",
        help="Skip confirmation prompt (useful for scripts)",
    )
    parser.add_argument(
        "--skip-migrations",
        action="store_true",
        help="Skip running migrations (use with caution)",
    )
    args: argparse.Namespace = parser.parse_args()

    sql_file: str = args.sql_file
    no_confirm: bool = args.no_confirm
    skip_migrations: bool = args.skip_migrations

    sql_path: Path = Path(sql_file)
    if not sql_path.is_absolute():
        sql_path = project_root / sql_file

    if not sql_path.exists():
        print(f"ERROR: SQL file not found: {sql_path}")
        print("Please provide the correct path to your SQL dump file.")
        sys.exit(1)

    if not sql_path.is_file():
        print(f"ERROR: Path is not a file: {sql_path}")
        sys.exit(1)

    file_size: int = sql_path.stat().st_size
    file_size_mb: float = file_size / (1024 * 1024)

    print(
        f"\n{'=' * 60}\n"
        f"IMPORT DATABASE\n"
        f"{'=' * 60}\n"
        f"File: {sql_path}\n"
        f"Size: {file_size_mb:.2f} MB\n"
        f"\nWARNING: This will:\n"
        f"  1. DELETE ALL existing data in the database\n"
        f"  2. Drop all tables\n"
        f"  3. Run migrations to recreate schema\n"
        f"  4. Import data from the SQL file\n"
        f"  5. Reset sequences\n"
        f"\nDatabase: {settings.DATABASES['default']['NAME']}\n"
        f"{'=' * 60}\n"
    )

    if not no_confirm:
        confirm: str = input("\nAre you sure you want to proceed? (y/n): ")
        if confirm != "y":
            print("Import cancelled.")
            sys.exit(0)

    # Usage of dict: keys are Django DATABASES setting names (ENGINE, NAME, USER, …).
    db_config: dict[str, object] = settings.DATABASES["default"]

    try:
        subprocess.run(
            args=["psql", "--version"],
            capture_output=True,
            check=True,
        )
    except subprocess.CalledProcessError, FileNotFoundError:
        print(
            "ERROR: psql not found. Please ensure PostgreSQL client "
            "tools are installed."
        )
        sys.exit(1)

    print("\nStep 1: Cleaning database...")
    try:
        drop_all_tables()
        print("✓ Database cleaned successfully")
    except Exception as clean_error:
        print(f"ERROR: Error cleaning database: {clean_error!s}")
        sys.exit(1)

    print("\nStep 2: Importing SQL data...")
    try:
        import_sql_file(sql_path=sql_path, db_config=db_config)
        print("✓ Data imported successfully")
    except Exception as import_error:
        print(f"ERROR: Error importing SQL file: {import_error!s}")
        sys.exit(1)

    if not skip_migrations:
        print("\nStep 3: Checking for new migrations...")
        try:
            call_command("migrate", "--fake-initial", verbosity=1)
            call_command("migrate", verbosity=1)
            print("✓ Migrations completed successfully")
        except Exception as migration_error:
            print(f"Warning: Migration check failed: {migration_error!s}")
            print("Database should still be functional if SQL dump was complete.")
    else:
        print("Step 3: Skipping migrations (--skip-migrations)")

    print("\nStep 4: Resetting sequences...")
    try:
        reset_sequences()
        print("✓ Sequences reset successfully")
    except Exception as sequence_error:
        print(f"Warning: Could not reset sequences: {sequence_error!s}")
        print("You may need to run reset_sequences manually.")

    print(f"\n{'=' * 60}\nDatabase import completed successfully!\n{'=' * 60}\n")


if __name__ == "__main__":
    main()
