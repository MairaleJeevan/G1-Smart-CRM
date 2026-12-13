"""T-ARCH-10: every public method of every service Protocol takes ``ctx: RequestContext``
(or ``pctx: PlatformContext`` on platform ports) as its first parameter (LLD 1.8.1, 1.17).

Service Protocols live in ``g1crm/modules/<module>/service/interface.py``. None exists yet,
so the scan of the real code passes vacuously until F6 adds them; the checker itself is
tested on planted Protocols below.
"""

import importlib
import inspect
import pkgutil
import typing
from typing import Any, Protocol

import g1crm.modules
from g1crm.shared.context import PlatformContext, RequestContext

ALLOWED_FIRST = {"ctx": RequestContext, "pctx": PlatformContext}


def service_interface_modules() -> list[str]:
    names: list[str] = []
    for module in pkgutil.iter_modules(g1crm.modules.__path__):
        candidate = f"g1crm.modules.{module.name}.service.interface"
        try:
            importlib.import_module(candidate)
        except ModuleNotFoundError as exc:
            if exc.name is not None and candidate.startswith(exc.name):
                continue  # the module has no service interface yet
            raise
        names.append(candidate)
    return names


def protocols_in(module_name: str) -> list[type[Any]]:
    module = importlib.import_module(module_name)
    return [
        value
        for value in vars(module).values()
        if inspect.isclass(value)
        and value.__module__ == module_name
        and getattr(value, "_is_protocol", False)
    ]


def signature_violations(protocol: type[Any]) -> list[str]:
    found: list[str] = []
    for name, member in vars(protocol).items():
        if name.startswith("_") or not callable(member):
            continue
        parameters = list(inspect.signature(member).parameters.values())[1:]  # drop self
        hints = typing.get_type_hints(member)
        if not parameters:
            found.append(f"{protocol.__name__}.{name}: no context parameter")
            continue
        first = parameters[0]
        expected = ALLOWED_FIRST.get(first.name)
        positional = first.kind in (first.POSITIONAL_ONLY, first.POSITIONAL_OR_KEYWORD)
        if expected is None or hints.get(first.name) is not expected or not positional:
            found.append(f"{protocol.__name__}.{name}: first parameter is not ctx/pctx")
    return found


def test_every_service_protocol_method_takes_the_context_first() -> None:
    found = [
        violation
        for module_name in service_interface_modules()
        for protocol in protocols_in(module_name)
        for violation in signature_violations(protocol)
    ]
    assert found == []


class _GoodService(Protocol):
    async def get(self, ctx: RequestContext, record_id: int) -> None: ...
    async def platform(self, pctx: PlatformContext) -> None: ...


class _BadService(Protocol):
    async def no_context(self, record_id: int) -> None: ...
    async def wrong_type(self, ctx: PlatformContext) -> None: ...
    async def keyword_only(self, *, ctx: RequestContext) -> None: ...
    async def second(self, record_id: int, ctx: RequestContext) -> None: ...


def test_the_checker_accepts_correct_protocols() -> None:
    assert signature_violations(_GoodService) == []


def test_the_checker_reports_each_planted_violation() -> None:
    assert sorted(signature_violations(_BadService)) == [
        "_BadService.keyword_only: first parameter is not ctx/pctx",
        "_BadService.no_context: first parameter is not ctx/pctx",
        "_BadService.second: first parameter is not ctx/pctx",
        "_BadService.wrong_type: first parameter is not ctx/pctx",
    ]
