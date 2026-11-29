"""Shared helpers for Django app tests (mocks, queryset asserts)."""

import json
from collections.abc import Iterator, Mapping
from datetime import datetime
from typing import Protocol, TypeVar
from unittest.mock import MagicMock

from django.db.models import QuerySet
from django.test.utils import ContextList

from core.models import BaseModel
from core.services.orm import convert_query_to_dictionary_list

# TypeVars must stay unannotated — `name: TypeVar = TypeVar(...)` makes pyright
# treat the name as the TypeVar class instead of a type variable.
_ModelT = TypeVar(name="_ModelT", bound=BaseModel)


class DjangoTemplateTestResponse(Protocol):
    """Django test client response that exposes template context."""

    status_code: int
    content: bytes

    @property
    def context(self) -> ContextList | Mapping[str, object] | None:
        """Return the template context attached by the test client."""
        ...


def load_json_mock(
    file_path: str,
) -> (
    # Usage of dict: keys are runtime-derived strings; values match the annotated value type.
    dict[str, object] | list[object]
):  # Usage of dict: polymorphic mock JSON until per-fixture TypedDicts exist.
    """Load a JSON mock file whose root is an object or an array."""
    with open(file=file_path, encoding="utf-8") as mock_file:
        return json.load(fp=mock_file)


def read_file_content(file_path: str) -> bytes:
    """Read a file and return its raw bytes."""
    with open(file=file_path, mode="rb") as binary_file:
        return binary_file.read()


def parse_query_for_testing(
    queryset: QuerySet[_ModelT],
    sort_keys: list[str] | None = None,
    date_format: str = "%Y-%m-%d %H:%M:%S%z",
) -> list[
    # Usage of dict: keys are runtime-derived strings; values match the annotated value type.
    dict[str, object]
]:  # Usage of dict: wraps convert_to_dict until per-model TypedDicts exist.
    """Convert a queryset to dictionaries, normalize datetimes, and optionally sort."""
    result: list[dict[str, object]] = convert_query_to_dictionary_list(
        queryset=queryset
    )

    # Usage of dict: keys are model field names; values are normalized assertion dicts.
    parsed_result: list[dict[str, object]] = []
    for item in result:
        # Usage of dict: keys are model field names; values are normalized assertion dicts.
        parsed_item: dict[str, object] = item.copy()
        for key, value in parsed_item.items():
            if isinstance(value, datetime):
                parsed_item[key] = value.strftime(format=date_format)
        parsed_result.append(parsed_item)

    keys_to_sort: list[str] = sort_keys or []
    if keys_to_sort:
        parsed_result.sort(key=lambda item: tuple(item[key] for key in keys_to_sort))

    return parsed_result


class MockResponse:
    """Mock HTTP response object for scraper and client tests."""

    def __init__(
        self,
        status_code: int,
        content: bytes | None = None,
        text: str | None = None,
        json_data: object | None = None,
    ) -> None:
        self.mock: MagicMock = MagicMock()
        self.mock.status_code = status_code
        if content is not None:
            self.mock.content = content

        # If text is not provided and content is provided, decode content to string
        # Used for mocking HTML responses. Binary payloads (xlsx/zip/cp932) should
        # pass text="" explicitly.
        if text is None and content is not None:
            try:
                self.mock.text = content.decode("utf-8")
            except UnicodeDecodeError:
                self.mock.text = ""
        elif text is not None:
            self.mock.text = text

        # Support for JSON responses
        if json_data is not None:
            json_mock: MagicMock = MagicMock()
            json_mock.return_value = json_data
            self.mock.json = json_mock
        else:
            self.mock.json = MagicMock()

    def __getattr__(self, name: str) -> object:
        return getattr(self.mock, name)


class MockRedis:
    """In-memory Redis stand-in for versioned JSON cache tests.

    Covers the redis-py surface used by 'core.services.cache' helpers:
    'get' / 'setex' / 'incr' / 'scan_iter' / 'delete'. Patch
    'core.services.cache.get_redis_client' to return an instance.
    """

    # Usage of dict: MockRedis in-memory store; keys are cache key strings.
    def __init__(self, stored: dict[str, str] | None = None) -> None:
        """Create an in-memory key store; pass 'stored' to seed or share a map."""
        # Usage of dict: MockRedis in-memory store; keys are cache key strings.
        self.stored: dict[str, str] = stored if stored is not None else {}

    def setex(self, name: str, time: int, value: str) -> None:
        """Store a value under key (TTL is ignored in tests)."""
        self.stored[name] = value

    def get(self, name: str) -> str | None:
        """Return a previously stored value."""
        return self.stored.get(name)

    def incr(self, name: str) -> int:
        """Increment an integer version stamp, creating it at 1 when missing."""
        new_version: int = int(self.stored.get(name, "0")) + 1
        self.stored[name] = str(new_version)
        return new_version

    def scan_iter(self, match: str, count: int = 200) -> Iterator[str]:
        """Yield stored keys matching a trailing '*' prefix glob."""
        del count
        if not match.endswith("*"):
            return
        prefix: str = match.removesuffix("*")
        for key in list(self.stored):
            if key.startswith(prefix):
                yield key

    def delete(self, *names: str) -> int:
        """Delete one or more keys and return how many existed."""
        deleted: int = 0
        for name in names:
            deleted += int(self.stored.pop(name, None) is not None)
        return deleted
