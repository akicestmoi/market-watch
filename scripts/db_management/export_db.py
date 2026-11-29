#!/usr/bin/env python
"""
Standalone script to export the database to a SQL file.

This script exports the entire PostgreSQL database to a SQL dump file
that can be easily transferred and imported on another machine.

Usage:
    python scripts/db_management/export_db.py [--output OUTPUT_PATH]

Or via Docker:
    docker compose -f scripts/docker-compose.yml exec webapp python
    scripts/db_management/export_db.py [--output OUTPUT_PATH]
"""

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import django
from django.conf import settings

project_root: Path = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(project_root))

os.environ.setdefault(key="DJANGO_SETTINGS_MODULE", value="core.settings")

django.setup()


def main() -> None:
    """Export the database to a SQL dump file."""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Export the database to a SQL dump file"
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        help=(
            "Output file path (default: db_backup_YYYYMMDD_HHMMSS.sql in project root)"
        ),
    )
    args: argparse.Namespace = parser.parse_args()

    # Usage of dict: keys are Django DATABASES setting names (ENGINE, NAME, USER, …).
    db_config: dict[str, object] = settings.DATABASES["default"]
    output_path: str | None = args.output

    if not output_path:
        timestamp: str = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename: str = f"db_backup_{timestamp}.sql"
        output_path = str(project_root / filename)
    else:
        output_dir: str = os.path.dirname(os.path.abspath(output_path))
        if output_dir:
            os.makedirs(name=output_dir, exist_ok=True)

    try:
        subprocess.run(
            args=["pg_dump", "--version"],
            capture_output=True,
            check=True,
        )
    except subprocess.CalledProcessError, FileNotFoundError:
        print(
            "ERROR: pg_dump not found. Please ensure PostgreSQL client "
            "tools are installed."
        )
        sys.exit(1)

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
        output_path,
        "--verbose",
        "--no-owner",
        "--no-acl",
        "--format=plain",
    ]

    # Usage of dict: subprocess environment copy; keys are OS environment variable names.
    env: dict[str, str] = os.environ.copy()
    env["PGPASSWORD"] = str(db_config["PASSWORD"])

    print(f"Exporting database to: {output_path}")
    print("This may take a few moments...")

    try:
        _ = subprocess.run(
            args=pg_dump_args,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )

        file_size: int = os.path.getsize(output_path)
        file_size_mb: float = file_size / (1024 * 1024)

        print("\n✓ Database exported successfully!")
        print(f"File: {output_path}")
        print(f"Size: {file_size_mb:.2f} MB")

        if file_size_mb > 10:
            print(
                f"\nTip: File is large. Consider compressing it with:"
                f"\n  gzip {output_path}"
                f"\nThis will create: {output_path}.gz"
            )

    except subprocess.CalledProcessError as export_error:
        print(f"ERROR: Error exporting database: {export_error.stderr}")
        if os.path.exists(path=output_path):
            os.remove(path=output_path)
            print(f"Removed incomplete file: {output_path}")
        sys.exit(1)


if __name__ == "__main__":
    main()
