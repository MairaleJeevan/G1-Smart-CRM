"""Pagination bounds and sorting (LLD 3.6)."""

import pytest

from g1crm.shared.pagination import Page, PageRequest, SortDirection, SortSpec

ALLOWED = ("created_at", "name", "id")


def test_defaults_are_page_1_and_size_25() -> None:
    request = PageRequest()

    assert (request.page, request.page_size) == (1, 25)
    assert (request.offset, request.limit) == (0, 25)


@pytest.mark.parametrize(("page", "size"), [(1, 1), (1, 100), (7, 50)])
def test_valid_bounds(page: int, size: int) -> None:
    request = PageRequest(page=page, page_size=size)

    assert request.offset == (page - 1) * size


@pytest.mark.parametrize(
    ("page", "size"), [(0, 25), (-1, 25), (1, 0), (1, 101), (True, 25), (1, 2.5), ("1", 25)]
)
def test_invalid_bounds_are_refused(page: object, size: object) -> None:
    with pytest.raises(ValueError):
        PageRequest(page=page, page_size=size)  # type: ignore[arg-type]


def test_sort_ascending_and_descending_with_id_tie_breaker() -> None:
    ascending = SortSpec.parse("name", ALLOWED)
    descending = SortSpec.parse("-created_at", ALLOWED)

    assert ascending == SortSpec("name", SortDirection.ASC)
    assert descending == SortSpec("created_at", SortDirection.DESC)
    assert descending.order_fields() == (
        ("created_at", SortDirection.DESC),
        ("id", SortDirection.DESC),
    )
    assert SortSpec.parse("id", ALLOWED).order_fields() == (("id", SortDirection.ASC),)


@pytest.mark.parametrize("value", ["unknown", "-unknown", "", "-", "--name", "name,id", " name"])
def test_unknown_sort_fields_are_refused(value: str) -> None:
    with pytest.raises(ValueError):
        SortSpec.parse(value, ALLOWED)


def test_a_page_past_the_end_is_empty_with_correct_totals() -> None:
    page: Page[int] = Page.of([], PageRequest(page=9, page_size=25), total_items=132)

    assert page.items == ()
    assert page.total_items == 132
    assert page.total_pages == 6


def test_total_pages() -> None:
    assert Page.of([], PageRequest(), 0).total_pages == 0
    assert Page.of([1], PageRequest(page_size=1), 1).total_pages == 1
    assert Page.of([1, 2], PageRequest(page_size=25), 26).total_pages == 2


def test_a_page_cannot_hold_more_than_page_size_or_negative_totals() -> None:
    with pytest.raises(ValueError):
        Page.of([1, 2], PageRequest(page_size=1), 2)
    with pytest.raises(ValueError):
        Page.of([], PageRequest(), -1)
