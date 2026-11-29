"""Thread-pool helpers for I/O-bound scraper fan-out."""

from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor, as_completed

from django.conf import settings
from django.db import connections


def get_scraper_max_workers() -> int:
    """Return the configured max worker count for parallel scrapes."""
    max_workers: int = settings.SCRAPER_MAX_WORKERS
    if max_workers < 1:
        raise ValueError(
            f"SCRAPER_MAX_WORKERS must be a positive int, got {max_workers!r}."
        )
    return max_workers


def _run_with_django_db_cleanup[T, R](function: Callable[[T], R], item: T) -> R:
    """Run 'function' then close this thread's Django DB connections."""
    try:
        return function(item)
    finally:
        connections.close_all()


def map_concurrently[T, R](
    function: Callable[[T], R],
    items: Iterable[T],
    *,
    max_workers: int | None = None,
) -> list[R]:
    """Run 'function' over 'items' in a thread pool and return results in input order.

    Use for I/O-bound HTTP scrapes. Prefer keeping bulk ORM writes on the calling
    thread; each worker still closes its own Django connections after it finishes.
    When 'max_workers' is 1 (or only one item), runs sequentially for
    deterministic tests.
    """
    item_list: list[T] = list(items)
    if not item_list:
        return []

    worker_count: int = (
        max_workers if max_workers is not None else get_scraper_max_workers()
    )
    if worker_count < 1:
        raise ValueError(f"max_workers must be >= 1, got {worker_count}.")

    if worker_count == 1 or len(item_list) == 1:
        return [function(item) for item in item_list]

    # Usage of dict: keys are input indexes; values are per-item scrape results.
    results_by_index: dict[int, R] = {}
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        future_by_index: dict[Future[R], int] = {
            executor.submit(_run_with_django_db_cleanup, function, item): index
            for index, item in enumerate(item_list)
        }
        for future in as_completed(future_by_index):
            index: int = future_by_index[future]
            results_by_index[index] = future.result()
    return [results_by_index[index] for index in range(len(item_list))]
