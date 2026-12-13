"""In-memory conversation store (LLD 2.3.10 ``ai_conversations``, ``ai_messages`` shape).

PostgreSQL is not available in this build, so conversations live in process memory and
are lost on restart. Each conversation is private to its user (the restrictive RLS rule):
another user's conversation is reported as not found. Only question and answer texts and
the answer's ``record_links`` as ``(type, id)`` are kept; thinking blocks and tool results
are never stored.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Final, Literal
from uuid import UUID, uuid4

MAX_CONVERSATIONS_PER_USER: Final = 50


@dataclass(slots=True)
class StoredMessage:
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    record_links: tuple[tuple[str, UUID], ...]
    created_at: datetime


@dataclass(slots=True)
class StoredConversation:
    id: UUID
    organization_id: UUID
    user_id: UUID
    title: str
    created_at: datetime
    last_message_at: datetime
    messages: list[StoredMessage] = field(default_factory=list)


class ConversationStore:
    def __init__(self) -> None:
        self._rows: dict[UUID, StoredConversation] = {}

    def get(self, org_id: UUID, user_id: UUID, conversation_id: UUID) -> StoredConversation | None:
        row = self._rows.get(conversation_id)
        if row is None or row.organization_id != org_id or row.user_id != user_id:
            return None
        return row

    def create(self, org_id: UUID, user_id: UUID, title: str, now: datetime) -> StoredConversation:
        row = StoredConversation(uuid4(), org_id, user_id, title[:200], now, now)
        self._rows[row.id] = row
        mine = sorted(self.list(org_id, user_id), key=lambda c: c.last_message_at)
        for old in mine[:-MAX_CONVERSATIONS_PER_USER]:
            del self._rows[old.id]
        return row

    def add_message(
        self,
        row: StoredConversation,
        role: Literal["user", "assistant"],
        content: str,
        links: tuple[tuple[str, UUID], ...],
        now: datetime,
    ) -> StoredMessage:
        message = StoredMessage(uuid4(), role, content, links, now)
        row.messages.append(message)
        row.last_message_at = now
        return message

    def list(self, org_id: UUID, user_id: UUID) -> list[StoredConversation]:
        rows = [
            r for r in self._rows.values() if r.organization_id == org_id and r.user_id == user_id
        ]
        return sorted(rows, key=lambda r: r.last_message_at, reverse=True)
