"""Tests for core management commands (e.g. trigger_task)."""

from io import StringIO
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from core.management.commands.trigger_task import TASK_MAP


class TestTriggerTask(TestCase):
    """Test cases for trigger_task management command."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.stdout: StringIO = StringIO()
        self.stderr: StringIO = StringIO()

    @patch.dict("core.management.commands.trigger_task.TASK_MAP", clear=True)
    def test_trigger_task_success_sync(self) -> None:
        """
        GIVEN a valid task name
        WHEN trigger_task is called without --async flag
        THEN the task should run synchronously and return success
        """
        mock_task: MagicMock = MagicMock()
        mock_task.return_value = {"status": "success", "message": "Task completed"}
        TASK_MAP["scheduled_market_prices_ingestion"] = mock_task

        # Django call_command: command name and positional argparse args stay
        # positional; option dest 'async' is a Python keyword so use **{}.
        call_command(
            "trigger_task",
            "scheduled_market_prices_ingestion",
            stdout=self.stdout,
            stderr=self.stderr,
        )

        output: str = self.stdout.getvalue()
        assert "Triggering task: scheduled_market_prices_ingestion" in output
        assert "Running task synchronously" in output
        assert (
            "Task 'scheduled_market_prices_ingestion' completed successfully" in output
        )
        mock_task.assert_called_once()

    @patch.dict("core.management.commands.trigger_task.TASK_MAP", clear=True)
    def test_trigger_task_success_async(self) -> None:
        """
        GIVEN a valid task name
        WHEN trigger_task is called with --async flag
        THEN the task should be queued via Celery
        """
        mock_task: MagicMock = MagicMock()
        mock_result: MagicMock = MagicMock()
        mock_result.id = "task-123"
        mock_task.delay.return_value = mock_result
        TASK_MAP["scheduled_market_prices_ingestion"] = mock_task

        call_command(
            "trigger_task",
            "scheduled_market_prices_ingestion",
            stdout=self.stdout,
            stderr=self.stderr,
            **{"async": True},
        )

        output: str = self.stdout.getvalue()
        assert "Triggering task: scheduled_market_prices_ingestion" in output
        assert "Task 'scheduled_market_prices_ingestion' queued successfully" in output
        assert "Task ID: task-123" in output
        mock_task.delay.assert_called_once()

    def test_trigger_task_invalid_task_name(self) -> None:
        """
        GIVEN an invalid task name
        WHEN trigger_task is called
        THEN a CommandError should be raised
        """
        with pytest.raises(CommandError):
            call_command(
                "trigger_task",
                "invalid_task_name",
                stdout=self.stdout,
                stderr=self.stderr,
            )

    @patch.dict("core.management.commands.trigger_task.TASK_MAP", clear=True)
    def test_trigger_task_error(self) -> None:
        """
        GIVEN a task that raises an exception
        WHEN trigger_task is called
        THEN a CommandError should be raised
        """
        mock_task: MagicMock = MagicMock()
        mock_task.side_effect = Exception("Task execution error")
        TASK_MAP["scheduled_market_prices_ingestion"] = mock_task

        with pytest.raises(CommandError) as exc_info:
            call_command(
                "trigger_task",
                "scheduled_market_prices_ingestion",
                stdout=self.stdout,
                stderr=self.stderr,
            )

        assert "Error executing task 'scheduled_market_prices_ingestion'" in str(
            exc_info.value
        )
        assert "Task execution error" in str(exc_info.value)

    @patch.dict("core.management.commands.trigger_task.TASK_MAP", clear=True)
    def test_trigger_task_all_available_tasks(self) -> None:
        """
        GIVEN all available tasks in the task map
        WHEN trigger_task help is displayed
        THEN all task names should be listed
        """
        mock_tasks: dict[str, MagicMock] = {
            "scheduled_market_prices_ingestion": MagicMock(),
            "scheduled_stir_prices_ingestion": MagicMock(),
            "scheduled_economic_data_and_schedule_update": MagicMock(),
        }
        for task_name, mock_task in mock_tasks.items():
            mock_task.return_value = {"status": "success"}
            TASK_MAP[task_name] = mock_task

        for task_name, mock_task in mock_tasks.items():
            call_command(
                "trigger_task",
                task_name,
                stdout=self.stdout,
                stderr=self.stderr,
            )

            assert f"Triggering task: {task_name}" in self.stdout.getvalue()
            mock_task.assert_called_once()
            self.stdout = StringIO()
