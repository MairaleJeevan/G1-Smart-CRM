"""Per-answer handles (LLD 6.8.3, D6-16): the model never sees or supplies a database ID.

A handle is issued only for a record or user that a service has just returned under the
caller's scope (or by the history builder after a visibility check). Never persisted.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID


class HandleKind(StrEnum):
    LEAD = "lead"
    CUSTOMER = "customer"
    CONTACT = "contact"
    OPPORTUNITY = "opportunity"
    TASK = "task"
    ACTIVITY = "activity"
    USER = "user"


PREFIX: Final = {
    HandleKind.LEAD: "L",
    HandleKind.CUSTOMER: "C",
    HandleKind.CONTACT: "K",
    HandleKind.OPPORTUNITY: "O",
    HandleKind.TASK: "T",
    HandleKind.ACTIVITY: "A",
    HandleKind.USER: "U",
}
HANDLE_PATTERN: Final = re.compile(r"^[LCKOTAU][1-9][0-9]{0,3}$")
# Records an answer may link to (RecordLink types, LLD 3.3.4).
LINKABLE: Final = frozenset(
    {HandleKind.LEAD, HandleKind.CUSTOMER, HandleKind.CONTACT, HandleKind.OPPORTUNITY}
)


@dataclass(frozen=True, slots=True)
class Issued:
    kind: HandleKind
    id: UUID
    label: str
    archived: bool


class HandleTable:
    def __init__(self) -> None:
        self._by_ref: dict[str, Issued] = {}
        self._by_key: dict[tuple[HandleKind, UUID], str] = {}
        self._counts: dict[HandleKind, int] = dict.fromkeys(HandleKind, 0)

    def issue(
        self, kind: HandleKind, record_id: UUID, label: str = "", *, archived: bool = False
    ) -> str:
        """Same record → same ref. The latest label is kept."""
        key = (kind, record_id)
        ref = self._by_key.get(key)
        if ref is None:
            self._counts[kind] += 1
            ref = f"{PREFIX[kind]}{self._counts[kind]}"
            self._by_key[key] = ref
        self._by_ref[ref] = Issued(kind, record_id, label, archived)
        return ref

    def resolve(self, ref: str, expected: frozenset[HandleKind] | HandleKind) -> Issued | None:
        """The issued entry, or ``None`` for an unknown ref or one of another kind."""
        kinds = expected if isinstance(expected, frozenset) else frozenset({expected})
        entry = self._by_ref.get(ref.strip()) if isinstance(ref, str) else None
        return entry if entry is not None and entry.kind in kinds else None

    def issued(self) -> dict[str, Issued]:
        return dict(self._by_ref)
