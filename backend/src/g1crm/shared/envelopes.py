"""Response envelopes (LLD 3.3.2) and the shared ``Warning`` shape (3.3.4).

``data`` always, ``meta`` on paged lists, ``warnings`` always. Pydantic models only; the
routers of every module use them, so they live in the kernel.
"""

from collections.abc import Sequence
from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from g1crm.shared.pagination import Page
from g1crm.shared.records import RecordType

POSSIBLE_DUPLICATE: Final = "possible_duplicate"


class Warning(BaseModel):  # the LLD 3.3.4 shape name
    model_config = ConfigDict(frozen=True)

    code: str
    message: str
    details: dict[str, Any] | None = None


class DuplicateMatch(BaseModel):
    """A visible possible duplicate (LEAD-07, CUST-04). Hidden matches are only counted (D9)."""

    model_config = ConfigDict(frozen=True)

    type: RecordType
    id: UUID
    label: str
    visible: bool = True
    archived: bool = False
    matched_on: list[str]


def possible_duplicate(visible: Sequence[DuplicateMatch], hidden_count: int) -> list[Warning]:
    if not visible and hidden_count == 0:
        return []
    return [
        Warning(
            code=POSSIBLE_DUPLICATE,
            message="A record with the same details already exists.",
            details={
                "visible_matches": [m.model_dump(mode="json") for m in visible],
                "hidden_match_count": hidden_count,
            },
        )
    ]


class PageMeta(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class DataEnvelope[T](BaseModel):
    model_config = ConfigDict(frozen=True)

    data: T
    warnings: list[Warning] = Field(default_factory=list)


class PagedEnvelope[T](BaseModel):
    model_config = ConfigDict(frozen=True)

    data: list[T]
    meta: PageMeta
    warnings: list[Warning] = Field(default_factory=list)


def paged[T](page: Page[T]) -> PagedEnvelope[T]:
    return PagedEnvelope[T](
        data=list(page.items),
        meta=PageMeta(
            page=page.page,
            page_size=page.page_size,
            total_items=page.total_items,
            total_pages=page.total_pages,
        ),
    )
