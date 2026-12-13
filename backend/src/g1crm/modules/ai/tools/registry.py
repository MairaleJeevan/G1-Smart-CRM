"""Tool specification and registry (LLD 6.8.1, 6.8.6; R-28).

A tool declares the public ``@read_only`` service methods it may call. Its ``run`` function
receives a ``ServiceView`` that exposes only those methods, so a tool cannot reach anything
undeclared, and ``register`` refuses a declared method that is not ``@read_only``
(T-ARCH-05), a non-strict argument model, or an identity-like argument (T-ARCH-06, T-AI-07).
"""

import hashlib
import json
import re
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final, Literal, cast

from pydantic import BaseModel

from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.ai.gateway.requests import ToolDefinition
from g1crm.modules.ai.tools.handles import HandleTable
from g1crm.modules.customers.service import ContactService, CustomerService
from g1crm.modules.leads.service import LeadService
from g1crm.modules.organization.service import PipelineService, UserDirectory
from g1crm.modules.reporting.service import ReportingService
from g1crm.modules.sales.service import OpportunityService
from g1crm.modules.work.service import ActivityService, TaskService
from g1crm.shared.context import RequestContext, Role
from g1crm.shared.readonly import is_read_only

ALL_ROLES: Final = frozenset(Role)
_IDENTITY_FIELD: Final = re.compile(
    r"(_id$|^id$|^organization|^org|^user|^actor$|^owner_id$|^tenant)", re.IGNORECASE
)


_ATTRIBUTE: Final[dict[type, str]] = {
    LeadService: "leads",
    CustomerService: "customers",
    ContactService: "contacts",
    OpportunityService: "opportunities",
    TaskService: "tasks",
    ActivityService: "activities",
    ReportingService: "reporting",
    UserDirectory: "directory",
    PipelineService: "pipeline",
}


@dataclass(frozen=True, slots=True)
class ServiceCall:
    protocol: type
    method: str


class UndeclaredServiceCall(RuntimeError):
    """A tool used a service method it did not declare (a programming error)."""


class _Restricted:
    __slots__ = ("_allowed", "_service")

    def __init__(self, service: object, allowed: frozenset[str]) -> None:
        self._service = service
        self._allowed = allowed

    def __getattr__(self, name: str) -> Any:
        if name not in self._allowed:
            raise UndeclaredServiceCall(f"Undeclared service method: {name}")
        return getattr(self._service, name)


class ServiceView:
    """The declared methods only. Attribute types are the protocols, for type checking."""

    def __init__(self, services: CrmServices, calls: Iterable[ServiceCall]) -> None:
        allowed: dict[str, set[str]] = {}
        for call in calls:
            allowed.setdefault(_ATTRIBUTE[call.protocol], set()).add(call.method)
        self._views = {
            name: _Restricted(getattr(services, name), frozenset(methods))
            for name, methods in allowed.items()
        }

    def _get(self, name: str) -> Any:
        view = self._views.get(name)
        if view is None:
            raise UndeclaredServiceCall(f"Undeclared service: {name}")
        return view

    @property
    def leads(self) -> LeadService:
        return cast(LeadService, self._get("leads"))

    @property
    def customers(self) -> CustomerService:
        return cast(CustomerService, self._get("customers"))

    @property
    def contacts(self) -> ContactService:
        return cast(ContactService, self._get("contacts"))

    @property
    def opportunities(self) -> OpportunityService:
        return cast(OpportunityService, self._get("opportunities"))

    @property
    def tasks(self) -> TaskService:
        return cast(TaskService, self._get("tasks"))

    @property
    def activities(self) -> ActivityService:
        return cast(ActivityService, self._get("activities"))

    @property
    def reporting(self) -> ReportingService:
        return cast(ReportingService, self._get("reporting"))

    @property
    def directory(self) -> UserDirectory:
        return cast(UserDirectory, self._get("directory"))

    @property
    def pipeline(self) -> PipelineService:
        return cast(PipelineService, self._get("pipeline"))


@dataclass(frozen=True, slots=True)
class ToolInvocation[A: BaseModel]:
    ctx: RequestContext
    services: ServiceView
    args: A
    handles: HandleTable
    now: datetime


class ToolResult(BaseModel):
    """Base of every internal result DTO (6.6.6). Handles only, never database IDs."""

    truncated: bool = False
    rows_omitted: int = 0


@dataclass(frozen=True, slots=True)
class ToolSpec[A: BaseModel]:
    name: str
    description: str
    arguments: type[A]
    calls: tuple[ServiceCall, ...]
    run: Callable[[ToolInvocation[A]], Awaitable[ToolResult]]
    allowed_roles: frozenset[Role] = field(default=ALL_ROLES)
    access: Literal["read_only"] = "read_only"
    max_rows: int = 50
    max_result_tokens: int = 4_000


class ToolRegistrationError(ValueError):
    pass


class ToolRegistry:
    def __init__(self, specs: Iterable[ToolSpec[Any]] = ()) -> None:
        self._specs: dict[str, ToolSpec[Any]] = {}
        for spec in specs:
            self.register(spec)

    def register(self, spec: ToolSpec[Any]) -> None:
        if spec.access != "read_only":
            raise ToolRegistrationError(f"{spec.name}: only read-only tools may be registered")
        if spec.name in self._specs:
            raise ToolRegistrationError(f"{spec.name}: registered twice")
        for call in spec.calls:
            method = getattr(call.protocol, call.method, None)
            if call.protocol not in _ATTRIBUTE or method is None or not is_read_only(method):
                raise ToolRegistrationError(
                    f"{spec.name}: {call.protocol.__name__}.{call.method} is not @read_only"
                )
        config = spec.arguments.model_config
        if config.get("extra") != "forbid" or not config.get("strict"):
            raise ToolRegistrationError(f"{spec.name}: argument model must be strict")
        for name in spec.arguments.model_fields:
            if _IDENTITY_FIELD.search(name):
                raise ToolRegistrationError(f"{spec.name}: identity-like argument {name}")
        self._specs[spec.name] = spec

    def get(self, name: str) -> ToolSpec[Any] | None:
        return self._specs.get(name)

    def names(self) -> list[str]:
        return sorted(self._specs)

    def definitions_for(self, ctx: RequestContext) -> list[ToolDefinition]:
        """Role-filtered, sorted by name (6.8.6), so the cached prefix is stable."""
        return [
            ToolDefinition(spec.name, spec.description, spec.arguments)
            for name, spec in sorted(self._specs.items())
            if ctx.role in spec.allowed_roles
        ]

    def fingerprint(self) -> str:
        """Names, descriptions, argument schemas and roles: part of ``tools-v1`` (6.5.2)."""
        payload = [
            {
                "name": spec.name,
                "description": spec.description,
                "schema": spec.arguments.model_json_schema(),
                "roles": sorted(spec.allowed_roles),
            }
            for _, spec in sorted(self._specs.items())
        ]
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
