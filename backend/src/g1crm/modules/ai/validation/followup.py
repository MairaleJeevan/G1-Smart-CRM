"""Follow-up rules (LLD 6.11.3), including the invented-interaction check (D6-15)."""

import re
from collections.abc import Collection
from typing import Final

from g1crm.modules.ai.prompts.schemas.followup_v1 import Channel, FollowUpOutputV1
from g1crm.modules.ai.validation.text_rules import EMAIL, PHONE, markup_in

# English phrase lists per interaction type (rule 5). Other languages rely on
# referenced_activities and evaluation (OQ6-12, RK6-14).
CLAIMS: Final = {
    "meeting": re.compile(
        r"\b(our meeting|when we met|great to meet|nice meeting|good to meet|met (?:with )?you"
        r"|during (?:our|the) meeting|at our meeting|after our meeting|following our meeting"
        r"|thank you for (?:your time on|meeting)|thanks for meeting)\b",
        re.IGNORECASE,
    ),
    "call": re.compile(
        r"\b(our (?:recent |last )?call|as discussed on the call|following our call"
        r"|after our call|when we spoke|thanks for the call|thank you for the call"
        r"|on our call|during our call|we spoke)\b",
        re.IGNORECASE,
    ),
    "email": re.compile(
        r"\b(my (?:last|previous|earlier) email|your (?:last |recent )?email"
        r"|as (?:mentioned|discussed) in my email|following up on my email)\b",
        re.IGNORECASE,
    ),
}


def check_followup(
    output: FollowUpOutputV1,
    channel: Channel,
    sent_refs: Collection[str],
    sent_types: Collection[str],
    input_text: str,
) -> str | None:
    if channel is Channel.EMAIL and not (output.subject and output.subject.strip()):
        return "subject_missing"  # rule 1
    if channel is Channel.CALL_SCRIPT and output.subject is not None:
        return "subject_not_allowed"
    texts = [output.body, output.next_action, output.subject or ""]
    if any(markup_in(t) for t in texts):
        return "markup"  # rule 3
    if any(ref not in sent_refs for ref in output.referenced_activities):
        return "unknown_activity"  # rule 4
    body = "\n".join(texts)
    for kind, pattern in CLAIMS.items():  # rule 5
        if kind not in sent_types and pattern.search(body):
            return "invented_interaction"
    for pattern in (EMAIL, PHONE):  # rule 6
        if any(match.group(0) not in input_text for match in pattern.finditer(body)):
            return "contact_details"
    return None
