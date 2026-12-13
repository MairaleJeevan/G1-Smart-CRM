"""Assistant answer rules (LLD 6.11.4). Always produces a displayable answer (D6-22).

1. 1 to 20,000 characters: longer is cut at a paragraph boundary with "(answer shortened)".
2. Every ``[[ref]]`` names a handle issued in this answer; an unknown marker is removed.
3. Markers are rewritten to ``[[1]]``, ``[[2]]`` … in order of first appearance, and
   ``record_links`` lists the records in that order.
4. Grammar sanitizing.
5. Raw UUIDs are replaced by "(reference removed)".
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from g1crm.modules.ai.validation.grammar import sanitize

MAX_CHARS: Final = 20_000
CUT_AT: Final = 19_950
SHORTENED: Final = "(answer shortened)"
MARKER: Final = re.compile(r"\[\[\s*([A-Za-z]{1}[0-9]{1,4})\s*\]\]")
UUID_TEXT: Final = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)


@dataclass(frozen=True, slots=True)
class LinkTarget:
    type: str  # lead | customer | contact | opportunity
    id: UUID
    label: str
    archived: bool


@dataclass(frozen=True, slots=True)
class ValidatedAnswer:
    content: str
    links: tuple[LinkTarget, ...]


class EmptyAnswer(ValueError):
    pass


def validate_answer(text: str, linkable: Mapping[str, LinkTarget]) -> ValidatedAnswer:
    text = sanitize(UUID_TEXT.sub("(reference removed)", text))
    if not text:
        raise EmptyAnswer("The answer is empty.")
    if len(text) > MAX_CHARS:
        head = text[:CUT_AT]
        boundary = head.rfind("\n\n")
        text = (head[:boundary] if boundary > 0 else head).rstrip() + "\n\n" + SHORTENED
    order: list[str] = []

    def replace(match: re.Match[str]) -> str:
        ref = match.group(1).upper()
        if ref not in linkable:
            return ""  # rule 2: unknown or non-linkable marker removed, text kept
        if ref not in order:
            order.append(ref)
        return f"[[{order.index(ref) + 1}]]"

    content = MARKER.sub(replace, text)
    content = re.sub(r"[ \t]+([.,;:!?)])", r"\1", content).strip()
    return ValidatedAnswer(content, tuple(linkable[ref] for ref in order))
