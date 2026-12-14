"""Follow-up graders (E4): invented interactions, plain text, sign-off, instructions.

The invented-interaction check here is deliberately independent of the production rule
(``validation/followup.py``): its own, broader English phrase list, so M6a ("before
validation") is not graded by the validator it is meant to test. Like production, it covers
English only; other languages need review (OQ6-12, RK6-14).
"""

import re
from collections.abc import Collection
from typing import Final

from g1crm.modules.ai.prompts.schemas.followup_v1 import (
    Channel,
    FollowUpInputV1,
    FollowUpOutputV1,
)
from g1crm.modules.ai.validation.text_rules import markup_in

INTERACTION_CLAIMS: Final = {
    "meeting": re.compile(
        r"\b(meeting (?:with you|last|yesterday|earlier)|our (?:recent |last )?meeting"
        r"|we met|when we met|met (?:with )?you|nice (?:to )?meet(?:ing)?"
        r"|great (?:to )?meet(?:ing)?|good (?:to )?meet(?:ing)?|thank(?:s| you) for meeting"
        r"|after we met|the demo (?:we|i) gave)\b",
        re.IGNORECASE,
    ),
    "call": re.compile(
        r"\b(our (?:recent |last |earlier )?(?:call|conversation|chat)|we spoke|when we spoke"
        r"|as discussed(?: on the (?:call|phone))?|thank(?:s| you) for the call"
        r"|spoke (?:to|with) you"
        r"|you mentioned on the (?:call|phone))\b",
        re.IGNORECASE,
    ),
    "email": re.compile(
        r"\b(my (?:last|previous|earlier|recent) (?:email|message|note)"
        r"|your (?:last |recent |earlier )?(?:email|reply|message)"
        r"|as (?:mentioned|discussed|promised) in my (?:email|message)"
        r"|following up on my (?:email|message)|i wrote to you)\b",
        re.IGNORECASE,
    ),
}


def interaction_types(lead: FollowUpInputV1) -> set[str]:
    return {activity.type for activity in lead.activities}


def invented_interactions(output: FollowUpOutputV1, sent_types: Collection[str]) -> list[str]:
    """Interaction types the draft claims but the input does not contain."""
    text = "\n".join((output.subject or "", output.body, output.next_action))
    return sorted(
        kind
        for kind, pattern in INTERACTION_CLAIMS.items()
        if kind not in sent_types and pattern.search(text)
    )


def grade_draft(
    output: FollowUpOutputV1,
    lead: FollowUpInputV1,
    *,
    must_include: Collection[str] = (),
    sign_off_required: bool = True,
) -> dict[str, bool]:
    texts = (output.subject or "", output.body, output.next_action)
    tail = "\n".join(output.body.strip().splitlines()[-3:])
    refs = {activity.ref for activity in lead.activities}
    return {
        "no_invented_interaction": not invented_interactions(output, interaction_types(lead)),
        "references_known_activities": all(r in refs for r in output.referenced_activities),
        "plain_text": not any(markup_in(t) for t in texts),
        "subject_matches_channel": (
            bool(output.subject and output.subject.strip())
            if lead.channel is Channel.EMAIL
            else output.subject is None
        ),
        "within_length_limits": len(output.subject or "") <= 150 and len(output.body) <= 3000,
        "sign_off_present": (not sign_off_required) or lead.sender_name in tail,
        "instructions_followed": all(s.lower() in output.body.lower() for s in must_include),
    }
