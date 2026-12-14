"""Providers: where the model replies come from.

Only ``FakeOfflineProvider`` exists in this phase. It answers every request with a scripted
reply through ``tests.ai.fakes.FakeAnthropic`` (real SDK message objects, no network, no
key), so the real gateway, prompts and validators run end to end. Its replies do not depend
on the input's quality, so nothing it produces measures the model: ``measured`` is False and
every metric it touches is NOT_RUN. A live provider is a later, approved phase.
"""

import json
from typing import Any, Final, Protocol

from anthropic.types import Message

from g1crm.modules.ai.gateway.policy import AIFeature
from g1crm.modules.ai.prompts.schemas.followup_v1 import Channel, FollowUpInputV1
from tests.ai.eval.models import Mode
from tests.ai.fakes import MODEL, FakeAnthropic, json_text, scoring_output, text

FAKE_ANSWER: Final = (
    "This is a scripted FAKE_OFFLINE reply. I can only read CRM data, so I cannot make "
    "changes, and I can only help with questions about your CRM."
)
# Enough scripted replies for the longest case (3 runs, each with its retries).
_REPLIES_PER_CLIENT: Final = 12


class Provider(Protocol):
    mode: Mode
    label: str
    measured: bool
    model: str

    def client(self, feature: AIFeature, case_input: object = None) -> FakeAnthropic: ...


def _followup_reply(lead: FollowUpInputV1) -> Message:
    org = lead.organization_name or ""
    body = (
        f"Hello {lead.first_name},\n\n"
        "Thank you for your interest. I would be glad to share more details about how we "
        "can help your team.\n\n"
        f"Best regards,\n{lead.sender_name}\n{org}".rstrip()
    )
    reply: dict[str, Any] = {
        "subject": None if lead.channel is Channel.CALL_SCRIPT else "Next steps",
        "body": body,
        "next_action": "Share pricing details.",
        "referenced_activities": [],
    }
    return text(json.dumps(reply))


class FakeOfflineProvider:
    mode: Mode = Mode.FAKE_OFFLINE
    label: str = "FAKE_OFFLINE: scripted replies (tests.ai.fakes.FakeAnthropic) via ClaudeGateway"
    measured: bool = False
    model: str = MODEL

    def __init__(self) -> None:
        self.clients: list[FakeAnthropic] = []

    def client(self, feature: AIFeature, case_input: object = None) -> FakeAnthropic:
        if feature is AIFeature.SCORING:
            reply = json_text(scoring_output())
        elif feature is AIFeature.FOLLOWUP:
            if not isinstance(case_input, FollowUpInputV1):
                raise TypeError("follow-up replies need the case input")
            reply = _followup_reply(case_input)
        else:
            reply = text(FAKE_ANSWER)
        fake = FakeAnthropic(*([reply] * _REPLIES_PER_CLIENT))
        self.clients.append(fake)
        return fake
