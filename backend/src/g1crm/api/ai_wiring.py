"""The AI orchestrator of the authenticated API (LLD Section 6; AI-6; Project Owner decision
2026-12-16: AI off unless the operator enables it, with their own Claude key or, for local
demonstrations, an Ollama model: ``g1crm.api.ai_gateway``).

No transaction is ever open during a model call (AIP8):

- AI routes use ``get_ai_context``: the request's unit of work ends as soon as the context is
  built;
- the CRM services the AI reads through (C3, C7) are proxies: each call opens its own short
  ``crm_app`` unit of work with the caller's organization and user, runs the real module
  service under RLS and the visibility rules, and commits before returning;
- usage, conversations, score records and AI logs are stored in their own short units of
  work (``g1crm.modules.ai.repository.sql``).

The AI never reaches PostgreSQL itself: only the module services and the AI repository do.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any, cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from g1crm.api.ai_gateway import build_gateway, build_switch
from g1crm.api.container import ServiceContainer
from g1crm.api.deps import build_uow, uow_scope
from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.ai.gateway.client import ClientFactory
from g1crm.modules.ai.gateway.ollama import OllamaClientFactory
from g1crm.modules.ai.repository.sql import (
    SqlAIRecords,
    SqlConversationStore,
    SqlUsageMeter,
    Unit,
)
from g1crm.modules.ai.service.impl import AIOrchestrator
from g1crm.shared.clock import Clock
from g1crm.shared.context import RequestContext
from g1crm.shared.db.engine import Database
from g1crm.shared.events import EventBus
from g1crm.shared.settings import Settings

# CrmServices field -> ServiceContainer attribute.
_CONTAINER_NAMES = {
    "leads": "leads",
    "customers": "customers",
    "contacts": "contacts",
    "opportunities": "opportunities",
    "tasks": "tasks",
    "activities": "activities",
    "reporting": "reporting",
    "directory": "users",
    "pipeline": "pipeline",
}


def short_unit(database: Database, bus: EventBus) -> Unit:
    """One short ``crm_app`` transaction with ``app.org_id`` (and ``app.user_id``) set."""

    @asynccontextmanager
    async def unit(organization_id: UUID, user_id: UUID | None) -> AsyncIterator[AsyncSession]:
        async with uow_scope(build_uow(database, bus)) as uow:
            await uow.begin(organization_id, user_id)
            yield uow.session

    return unit


class _ShortService:
    """Every method call of one module service in its own short unit of work."""

    def __init__(
        self, name: str, database: Database, bus: EventBus, settings: Settings, clock: Clock
    ) -> None:
        self._name = name
        self._database = database
        self._bus = bus
        self._settings = settings
        self._clock = clock

    def __getattr__(self, method: str) -> Callable[..., Awaitable[Any]]:
        async def call(*args: Any, **kwargs: Any) -> Any:
            ctx = args[0] if args else kwargs.get("ctx")
            if not isinstance(ctx, RequestContext) or ctx.user_id is None:
                raise RuntimeError("An AI service call needs the caller's user context.")
            async with uow_scope(build_uow(self._database, self._bus)) as uow:
                await uow.begin(ctx.organization_id, ctx.user_id)
                container = ServiceContainer(uow, self._settings, self._clock)
                uow.bind(ctx, container)
                service = getattr(container, self._name)
                return await getattr(service, method)(*args, **kwargs)

        call.__name__ = method
        return call


def short_crm_services(
    database: Database, bus: EventBus, settings: Settings, clock: Clock
) -> CrmServices:
    proxies = {
        field: _ShortService(name, database, bus, settings, clock)
        for field, name in _CONTAINER_NAMES.items()
    }
    return CrmServices(**cast(dict[str, Any], proxies))


def build_api_ai(
    settings: Settings,
    database: Database,
    bus: EventBus,
    client_factory: ClientFactory,
    ollama_client_factory: OllamaClientFactory,
    clock: Clock,
) -> AIOrchestrator:
    """AI stays off unless ``G1CRM_AI_ENABLED`` is true. ``build_gateway`` chooses the
    provider, as in demo mode. The Claude key is read only by the gateway."""
    unit = short_unit(database, bus)
    return AIOrchestrator(
        services=short_crm_services(database, bus, settings, clock),
        gateway=build_gateway(settings, client_factory, ollama_client_factory),
        switch=build_switch(settings),
        meter=SqlUsageMeter(unit, settings.ai_monthly_token_limit),
        clock=clock,
        conversations=SqlConversationStore(unit),
        records=SqlAIRecords(unit),
    )
