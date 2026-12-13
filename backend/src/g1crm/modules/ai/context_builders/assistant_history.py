"""Assistant history builder (LLD 6.7.4, D6-21).

The feature service reads the stored messages (this package may not import the AI
repository, C7) and passes the last question and answer pairs here. For each record link of
an earlier answer, **current** visibility is checked through the owning service's ``link``
(scoped by the caller's context). A visible record gets a fresh handle in this answer's
table and its ``[[n]]`` marker becomes ``[[<handle>]]``; a record no longer visible becomes
"(record not available)" and gets no handle (AI-30). Thinking blocks and tool results of
earlier answers are never stored or sent.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.ai.tools.handles import HandleKind, HandleTable
from g1crm.shared.context import RequestContext
from g1crm.shared.errors import NotFound
from g1crm.shared.records import RecordLink

MAX_PAIRS: Final = 3
MAX_CHARS: Final = 12_000
_INDEX: Final = re.compile(r"\[\[(\d{1,4})\]\]")
_KINDS: Final = {
    "lead": HandleKind.LEAD,
    "customer": HandleKind.CUSTOMER,
    "contact": HandleKind.CONTACT,
    "opportunity": HandleKind.OPPORTUNITY,
}


@dataclass(frozen=True, slots=True)
class PriorPair:
    question: str
    answer: str
    links: tuple[tuple[str, UUID], ...]


async def current_link(
    ctx: RequestContext, services: CrmServices, record_type: str, record_id: UUID
) -> RecordLink | None:
    """The record's link under the caller's current scope, or None if not visible."""
    try:
        match record_type:
            case "lead":
                link = await services.leads.link(ctx, record_id)
            case "customer":
                link = await services.customers.link(ctx, record_id)
            case "contact":
                link = await services.contacts.link(ctx, record_id)
            case "opportunity":
                link = await services.opportunities.link(ctx, record_id)
            case _:
                return None
    except NotFound:
        return None
    return link if link.visible else None


class AssistantHistoryBuilder:
    def __init__(self, services: CrmServices) -> None:
        self._services = services

    async def build(
        self, ctx: RequestContext, pairs: Sequence[PriorPair], handles: HandleTable
    ) -> list[tuple[str, str]]:
        """``(question, answer)`` texts, newest last, at most 12,000 characters in total."""
        rendered: list[tuple[str, str]] = []
        for pair in list(pairs)[-MAX_PAIRS:]:
            refs: list[str | None] = []
            for record_type, record_id in pair.links:
                link = await current_link(ctx, self._services, record_type, record_id)
                kind = _KINDS.get(record_type)
                refs.append(
                    handles.issue(kind, link.id, link.label, archived=link.archived)
                    if link is not None and kind is not None
                    else None
                )

            def rewrite(match: re.Match[str], refs: list[str | None] = refs) -> str:
                index = int(match.group(1)) - 1
                ref = refs[index] if 0 <= index < len(refs) else None
                return f"[[{ref}]]" if ref else "(record not available)"

            rendered.append((pair.question, _INDEX.sub(rewrite, pair.answer)))
        while rendered and sum(len(q) + len(a) for q, a in rendered) > MAX_CHARS:
            rendered.pop(0)  # older pairs are dropped first
        return rendered
