"""Pagination and sorting types (LLD 1.2, 3.6).

- ``page`` >= 1 (default 1); ``page_size`` 1-100 (default 25, LEAD-05).
- One sort field, ``field`` ascending or ``-field`` descending, from an endpoint allow-list;
  ``id`` is always the final tie-breaker so pages are stable.
- A page past the end is an empty page with correct totals, not an error.

Invalid input raises ``ValueError``. Mapping it to a 422 response is the API's job (F4).
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

DEFAULT_PAGE: Final = 1
DEFAULT_PAGE_SIZE: Final = 25
MAX_PAGE_SIZE: Final = 100
TIE_BREAKER_FIELD: Final = "id"


class SortDirection(StrEnum):
    ASC = "asc"
    DESC = "desc"


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True, slots=True, kw_only=True)
class PageRequest:
    page: int = DEFAULT_PAGE
    page_size: int = DEFAULT_PAGE_SIZE

    def __post_init__(self) -> None:
        if not _is_int(self.page) or self.page < 1:
            raise ValueError("page must be an integer of at least 1.")
        if not _is_int(self.page_size) or not 1 <= self.page_size <= MAX_PAGE_SIZE:
            raise ValueError("page_size must be an integer from 1 to 100.")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def limit(self) -> int:
        return self.page_size


@dataclass(frozen=True, slots=True)
class SortSpec:
    field: str
    direction: SortDirection = SortDirection.ASC

    @classmethod
    def parse(cls, value: str, allowed: Collection[str]) -> "SortSpec":
        """Parse ``field`` or ``-field``; the field must be in ``allowed``."""
        if not isinstance(value, str):
            raise ValueError("sort must be a string.")
        if value.startswith("-"):
            field, direction = value[1:], SortDirection.DESC
        else:
            field, direction = value, SortDirection.ASC
        if not field or field not in allowed:
            raise ValueError("Unknown sort field.")
        return cls(field=field, direction=direction)

    def order_fields(self) -> tuple[tuple[str, SortDirection], ...]:
        """The sort field followed by ``id`` as the tie-breaker (same direction)."""
        if self.field == TIE_BREAKER_FIELD:
            return ((self.field, self.direction),)
        return ((self.field, self.direction), (TIE_BREAKER_FIELD, self.direction))


@dataclass(frozen=True, slots=True, kw_only=True)
class Page[T]:
    items: tuple[T, ...]
    page: int
    page_size: int
    total_items: int

    def __post_init__(self) -> None:
        PageRequest(page=self.page, page_size=self.page_size)  # same bounds
        if not _is_int(self.total_items) or self.total_items < 0:
            raise ValueError("total_items must be a non-negative integer.")
        if len(self.items) > self.page_size:
            raise ValueError("A page holds at most page_size items.")

    @classmethod
    def of(cls, items: Sequence[T], request: PageRequest, total_items: int) -> "Page[T]":
        return cls(
            items=tuple(items),
            page=request.page,
            page_size=request.page_size,
            total_items=total_items,
        )

    @property
    def total_pages(self) -> int:
        return -(-self.total_items // self.page_size)
