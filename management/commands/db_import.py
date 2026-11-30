"""Django management command to import a Postgres SQL dump."""

from argparse import ArgumentParser
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from management.services.db_backup import get_import_sql_path, import_database


class Command(BaseCommand):
    """Replace the database from a SQL dump (destructive)."""

    help: str = (
        "Import a SQL dump into the database. Drops all tables first; "
        "requires confirmation unless --no-confirm is set."
    )

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Register dump path and confirmation / migration flags."""
        parser.add_argument(
            "sql_file",
            type=str,
            help="Path to the SQL dump file to import (.sql or .sql.gz).",
        )
        parser.add_argument(
            "--no-confirm",
            action="store_true",
            help="Skip the interactive confirmation prompt.",
        )
        parser.add_argument(
            "--skip-migrations",
            action="store_true",
            help="Skip running migrations after import.",
        )

    def handle(self, *args: object, **options: object) -> None:
        """Confirm, then import the dump via the backup service."""
        sql_file_value: object = options["sql_file"]
        if not isinstance(sql_file_value, str):
            raise CommandError("sql_file must be a string.")
        sql_file: str = sql_file_value
        no_confirm: bool = bool(options["no_confirm"])
        skip_migrations: bool = bool(options["skip_migrations"])

        try:
            sql_path: Path = get_import_sql_path(sql_file=sql_file)
        except (FileNotFoundError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        size_mb: float = sql_path.stat().st_size / (1024 * 1024)
        self.stdout.write(
            f"\n{'=' * 60}\n"
            f"IMPORT DATABASE\n"
            f"{'=' * 60}\n"
            f"File: {sql_path}\n"
            f"Size: {size_mb:.2f} MB\n"
            f"\nWARNING: This will:\n"
            f"  1. DELETE ALL existing data in the database\n"
            f"  2. Drop all tables\n"
            f"  3. Import data from the SQL file\n"
            f"  4. Optionally run migrations\n"
            f"  5. Reset sequences\n"
            f"\nDatabase: {settings.DATABASES['default']['NAME']}\n"
            f"{'=' * 60}\n"
        )
        if not no_confirm:
            confirm: str = input("\nAre you sure you want to proceed? (y/n): ")
            if confirm != "y":
                self.stdout.write("Import cancelled.")
                return

        try:
            import_database(sql_file=str(sql_path), skip_migrations=skip_migrations)
        except Exception as exc:
            raise CommandError(f"Database import failed: {exc}") from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"\n{'=' * 60}\nDatabase import completed successfully!\n{'=' * 60}\n"
            )
        )
