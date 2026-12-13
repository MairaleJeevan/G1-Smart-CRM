"""Query-parameter helpers shared by module routers (LLD 3.6 paging and sorting).

Routers stay thin (LLD 3.1 A5): these only turn query strings into ``PageRequest`` and
``SortSpec``. An unknown sort field is a 422 naming ``query.sort`` (LLD 3.6).
"""

from collections.abc import Callable, Collection
from typing import Annotated

from fastapi import Query

from g1crm.shared.errors import ErrorDetail, ValidationFailed
from g1crm.shared.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, PageRequest, SortSpec
from g1crm.shared.search import MAX_QUERY_LENGTH, MIN_QUERY_LENGTH


def page_request(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> PageRequest:
    return PageRequest(page=page, page_size=page_size)


def sort_param(allowed: Collection[str], default: str) -> Callable[[str], SortSpec]:
    def parse(sort: Annotated[str, Query(max_length=60)] = default) -> SortSpec:
        try:
            return SortSpec.parse(sort, allowed)
        except ValueError:
            raise ValidationFailed(
                "Unknown sort field.",
                details=[
                    ErrorDetail(
                        "query.sort",
                        "invalid_choice",
                        "This value is not one of the allowed choices.",
                    )
                ],
            ) from None

    return parse


def search_text(
    q: Annotated[str | None, Query(max_length=MAX_QUERY_LENGTH)] = None,
) -> str | None:
    """LEAD-05: search needs at least 2 characters; shorter text means no search."""
    if q is None:
        return None
    q = q.strip()
    return q if len(q) >= MIN_QUERY_LENGTH else None
