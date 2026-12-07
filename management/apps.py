"""Django app config for operator management APIs and backup tooling."""

from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from types import ModuleType

import django.core.management as django_management
from django.apps import AppConfig
from django.conf import settings as django_settings
from django.core.management.base import BaseCommand


class ManagementConfig(AppConfig):
    """App configuration for cross-domain operator management.

    Commands live in 'management/commands/' (not the Django-default nested
    'management/management/commands/') because this app is itself named
    'management'. AppConfig.ready() registers that flat package with Django.
    """

    # django-stubs: AppConfig.default_auto_field is typed as str | _Getter[str].
    default_auto_field: str = "django.db.models.BigAutoField"  # pyright: ignore[reportIncompatibleVariableOverride]
    name: str = "management"

    def ready(self) -> None:
        """Register models, delayed jobs, Beat schedule, tasks, and flat commands."""
        import_module(name=f"{self.name}.models.celery_tasks")
        # Celery autodiscover looks for tasks.py by default; this app also uses delayed.py.
        import_module(name=f"{self.name}.delayed")
        import_module(name=f"{self.name}.tasks")
        self._load_celery_beat_schedule()

        command_names: frozenset[str] = frozenset(
            path.stem
            for path in (Path(self.path) / "commands").glob("*.py")
            if path.stem != "__init__" and not path.stem.startswith("_")
        )
        if not command_names:
            return

        original_get_commands: Callable[[], dict[str, str]] = (
            django_management.get_commands
        )
        # Django 6 load_command_class returns a Command *instance*, not the class.
        original_load_command_class: Callable[[str, str], BaseCommand] = (
            django_management.load_command_class
        )

        def get_commands() -> dict[str, str]:
            """Return Django's command map including this app's flat commands."""
            # Usage of dict: Django command registry; keys are command names.
            commands: dict[str, str] = original_get_commands()
            for command_name in command_names:
                commands[command_name] = self.name
            return commands

        def load_command_class(app_name: str, name: str) -> BaseCommand:
            """Load a management Command instance, including flat app commands."""
            if app_name == self.name and name in command_names:
                command_module: ModuleType = import_module(
                    name=f"{self.name}.commands.{name}"
                )
                command_class: type[BaseCommand] = getattr(command_module, "Command")
                return command_class()
            return original_load_command_class(app_name=app_name, name=name)

        django_management.get_commands = get_commands
        django_management.load_command_class = load_command_class

    def _load_celery_beat_schedule(self) -> None:
        """Build Beat entries after apps are ready (scheduled_tasks imports ORM)."""
        scheduled_tasks_module: ModuleType = import_module(
            name=f"{self.name}.services.celery_tasks.scheduled_tasks"
        )
        celery_module: ModuleType = import_module(name="core.celery")
        beat_schedule: dict[str, dict[str, object]] = (
            scheduled_tasks_module.build_celery_beat_schedule()
        )
        scheduled_tasks_module.clear_stale_celery_beat_schedule_file(
            beat_schedule=beat_schedule
        )
        django_settings.CELERY_BEAT_SCHEDULE = beat_schedule
        celery_module.app.conf.beat_schedule = beat_schedule
