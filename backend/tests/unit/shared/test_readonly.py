"""``@read_only`` marker (LLD 1.8.1, 1.11)."""

import inspect

import pytest

from g1crm.shared.readonly import is_read_only, read_only


class _Service:
    @read_only
    async def get(self, item_id: int) -> int:
        return item_id

    async def update(self, item_id: int) -> int:
        return item_id


def test_marked_methods_are_read_only_on_the_class_and_the_instance() -> None:
    service = _Service()

    assert is_read_only(_Service.get)
    assert is_read_only(service.get)


def test_unmarked_methods_are_not_read_only() -> None:
    assert not is_read_only(_Service.update)
    assert not is_read_only(_Service().update)
    assert not is_read_only(None)
    assert not is_read_only("get")


def test_the_marker_keeps_the_function_unchanged() -> None:
    async def fetch(x: int) -> int:
        return x

    marked = read_only(fetch)

    assert marked is fetch
    assert inspect.iscoroutinefunction(marked)
    assert inspect.signature(marked) == inspect.signature(fetch)


async def _call(service: _Service) -> int:
    return await service.get(3)


def test_marked_coroutines_still_run() -> None:
    import asyncio

    assert asyncio.run(_call(_Service())) == 3


def test_a_truthy_non_true_attribute_does_not_count() -> None:
    def f() -> None: ...

    f.__g1crm_read_only__ = "yes"  # type: ignore[attr-defined]

    assert not is_read_only(f)


def test_non_callables_are_refused() -> None:
    with pytest.raises(TypeError):
        read_only(42)  # type: ignore[type-var]
