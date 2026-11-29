"""Tests for parallel scrape fan-out helpers."""

from unittest.mock import MagicMock, patch

from core.services.concurrency import map_concurrently


def test_map_concurrently_preserves_input_order() -> None:
    """
    GIVEN a list of items processed by a slow-ish identity function
    WHEN map_concurrently runs with several workers
    THEN results match the input order
    """

    def _double(value: int) -> int:
        return value * 2

    assert map_concurrently(function=_double, items=[1, 2, 3, 4, 5], max_workers=3) == [
        2,
        4,
        6,
        8,
        10,
    ]


@patch(target="core.services.concurrency.ThreadPoolExecutor")
def test_map_concurrently_runs_sequentially_when_max_workers_is_one(
    mock_executor: MagicMock,
) -> None:
    """
    GIVEN max_workers=1
    WHEN map_concurrently runs
    THEN ThreadPoolExecutor is not used and results stay ordered
    """
    assert map_concurrently(
        function=lambda value: value + 1,
        items=[10, 20],
        max_workers=1,
    ) == [
        11,
        21,
    ]
    mock_executor.assert_not_called()


def test_map_concurrently_empty_items() -> None:
    """
    GIVEN an empty iterable
    WHEN map_concurrently runs
    THEN an empty list is returned
    """
    assert map_concurrently(function=lambda value: value, items=[], max_workers=4) == []
