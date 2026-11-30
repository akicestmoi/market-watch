"""Django management command to export the Postgres database to SQL."""

from argparse import ArgumentParser

from django.core.management.base import BaseCommand, CommandError

from management.services.db_backup import DatabaseExportResult, export_database


class Command(BaseCommand):
    """Export the default Postgres database to a plain SQL dump."""

    help: str = "Export the database to a SQL dump file."

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Register optional --output path."""
        parser.add_argument(
            "--output",
            "-o",
            type=str,
            default=None,
            help=(
                "Output file path (default: db_backup_YYYYMMDD_HHMMSS.sql "
                "in the project root)."
            ),
        )

    def handle(self, *args: object, **options: object) -> None:
        """Run the export and print the resulting file path / size."""
        output_path_value: object = options.get("output")
        output_path: str | None = (
            output_path_value if isinstance(output_path_value, str) else None
        )
        try:
            result: DatabaseExportResult = export_database(output_path=output_path)
        except RuntimeError as exc:
            raise CommandError(str(exc)) from exc

        size_mb: float = result["size_bytes"] / (1024 * 1024)
        self.stdout.write(self.style.SUCCESS("Database exported successfully."))
        self.stdout.write(f"File: {result['output_path']}")
        self.stdout.write(f"Size: {size_mb:.2f} MB")
        if size_mb > 10:
            self.stdout.write(
                f"Tip: compress large dumps with gzip {result['output_path']}"
            )
