"""Deal totals in an assistant answer: which deals a figure covers, and where it came from.

A model can filter by owner without being asked, then present the result as the company's
total (live trial, 2026-12-16: "0 open deals" when the organization had nine). So:

- the deal tools return a ``DealScope``: what the user can see, in words, and the open-deal
  totals of that scope and of the user's own deals, counted by the CRM service;
- ``ground_deals`` puts the same facts in front of an answer about deal totals, and drops the
  model's text when it contradicts them: a figure no tool returned, a total of the wrong
  scope, or partial data called an organization total.

Pure text rules (contract C12). They decide wording only: what a user can see is decided by
the CRM services. The question and claim patterns are English; for another language the scope
of partial data is still stated whenever a deal tool ran.
"""

import re
from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Final, Literal

from pydantic import BaseModel

type Covers = Literal["organization", "team", "own", "user", "none"]


class OpenDealTotal(BaseModel):
    covers: Covers
    label: str
    open_deals: int
    open_value: str  # a decimal string in the organization's currency


class DealScope(BaseModel):
    """Part of every deal tool's result. The model reads it too."""

    user_can_see: Covers  # never "user"
    statement: str
    open_deal_totals: list[OpenDealTotal] = []


_NOT_A_TOTAL: Final = "so these are not organization totals."
STATEMENTS: Final[dict[str, str]] = {
    "organization": "You can see all deals in the organization.",
    "team": f"You can see your team's deals only, {_NOT_A_TOTAL}",
    "own": f"You can see only your own deals, {_NOT_A_TOTAL}",
    "none": "Your role cannot see any deals, so no deal totals are available.",
}
LABELS: Final[dict[str, str]] = {
    "organization": "All deals in the organization",
    "team": "Your team's deals",
    "own": "Your own deals",
    "none": "Deals you can see",
}
NOT_SHOWN: Final = (
    "The AI's answer contained deal figures that do not match the CRM data, so it is not shown."
)
ASK_AGAIN: Final = "Please ask again, or check the Deals page."

# ---------------------------------------------------------------- the question

_ABOUT_DEALS: Final = re.compile(r"\b(?:deals?|opportunit(?:y|ies)|pipeline)\b", re.IGNORECASE)
_TOTAL_WORD: Final = re.compile(
    r"\b(?:how many|how much|number of|count|totals?|values?|worth|sum)\b", re.IGNORECASE
)
_PERSONAL: Final = re.compile(
    r"\bmy\b(?!\s+(?:whole\s+|entire\s+)?(?:team|company|organi[sz]ation|business|colleagues?))"
    r"|\b(?:mine|myself)\b|\b(?:do|did|have|am)\s+i\b|\bi\s+(?:have|own|manage)\b"
    r"|\b(?:assigned to|owned by)\s+me\b",
    re.IGNORECASE,
)


def asks_for_deal_totals(question: str) -> bool:
    return bool(_ABOUT_DEALS.search(question) and _TOTAL_WORD.search(question))


def asks_for_own_deals(question: str) -> bool:
    return bool(_PERSONAL.search(question))


_OPEN_DEALS: Final = re.compile(
    r"\b(?:open|active)\s+(?:deals?|opportunit(?:y|ies))\b|\bpipeline\b", re.IGNORECASE
)
# Every word such a question may contain. A name, date, stage or any other word may be a
# condition that the totals do not answer, so one unknown word is enough to say no.
_PLAIN_WORDS: Final = frozenset(
    """a all also am and are can company company's could count current currently deal deals do
    does entire every give have how i i'm in is it its many me mine much my now number of open
    active opportunities opportunity organisation organisation's organization organization's
    our overall own pipeline please right show sum tell that the their them there these they
    to together total totals us value values we we've what what's whole with worth you""".split()
)


def asks_only_for_open_deal_totals(question: str) -> bool:
    """Whether the open-deal totals alone answer the question: "How many open deals are there
    and what is their value?", but not "... in the Proposal stage" or "... this month"."""
    words = re.findall(r"[^\W_]+(?:'[^\W_]+)*", _plain(question).lower())
    return (
        asks_for_deal_totals(question)
        and bool(_OPEN_DEALS.search(question))
        and all(word in _PLAIN_WORDS for word in words)
    )


# ---------------------------------------------------------------- the claims in an answer

_NUMBER: Final = r"\d[\d,]*(?:\.\d+)?"
_NUMBERS: Final = re.compile(_NUMBER)
_DEALS: Final = r"(?:deals?|opportunit(?:y|ies))\b"
_WORDS: Final = {
    word: Decimal(n)
    for n, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve".split()
    )
} | {"no": Decimal(0)}
# "9 open deals", "nine active opportunities", "no open deals", "open deals: 9"
_COUNTS: Final = (
    re.compile(rf"(?<![\d.,])({_NUMBER})\s+(?:[a-z-]+\s+){{0,2}}{_DEALS}", re.IGNORECASE),
    re.compile(rf"\b({'|'.join(_WORDS)})\s+(?:open|active)\s+{_DEALS}", re.IGNORECASE),
    re.compile(
        rf"\b(?:open|active)\s+{_DEALS}\s*(?:is|are|:|=|-)\s*({_NUMBER})(?![\d.,]*\s*%)",
        re.IGNORECASE,
    ),
)
_SCALES: Final = {
    "k": Decimal(10) ** 3,
    "thousand": Decimal(10) ** 3,
    "lakh": Decimal(10) ** 5,
    "lakhs": Decimal(10) ** 5,
    "m": Decimal(10) ** 6,
    "mn": Decimal(10) ** 6,
    "million": Decimal(10) ** 6,
    "cr": Decimal(10) ** 7,
    "crore": Decimal(10) ** 7,
    "crores": Decimal(10) ** 7,
    "bn": Decimal(10) ** 9,
    "billion": Decimal(10) ** 9,
}
_SCALE: Final = "|".join(sorted(_SCALES, key=len, reverse=True))
# Sentence-like pieces: a claim and its scope are read together.
_PIECES: Final = re.compile(r"(?<=[.!?])\s+|\n+")
_ORGANIZATION: Final = re.compile(
    r"\b(?:organi[sz]ation|company)(?:'s|[- ]wide|\s+(?:total|has))"
    r"|\b(?:in|across|for)\s+(?:the|your|our)\s+(?:whole\s+|entire\s+)?(?:organi[sz]ation|company)\b",
    re.IGNORECASE,
)
_LIMITED: Final = re.compile(
    r"\b(?:not|only|cannot|can't|isn't|aren't|don't|doesn't|unable|limited)\b", re.IGNORECASE
)


def _decimal(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def numbers_in(texts: Iterable[str]) -> frozenset[Decimal]:
    return frozenset(_decimal(n) for text in texts for n in _NUMBERS.findall(text))


def _plain(text: str) -> str:
    return re.sub(
        r"\[\[[^\]]*\]\]",
        " ",
        text.replace("**", "").replace("\N{RIGHT SINGLE QUOTATION MARK}", "'"),
    )


def deal_counts(text: str) -> list[Decimal]:
    found = [m.group(1).lower() for pattern in _COUNTS for m in pattern.finditer(text)]
    return [_WORDS[n] if n in _WORDS else _decimal(n) for n in found]


def _amounts(text: str, currency: str) -> list[tuple[Decimal, Decimal]]:
    """Money in the text as (value, tolerance): "6.58 million" stands for 6,575,000 to
    6,585,000, and an amount without decimals for any paise."""
    mark = rf"(?:{re.escape(currency)}|₹|rs\.?|\$)"
    pattern = re.compile(
        rf"(?<![a-z]){mark}\s*({_NUMBER})(?:\s*({_SCALE})\b)?"
        rf"|({_NUMBER})(?:\s*({_SCALE}))?\s*(?:{re.escape(currency)}|rupees)\b",
        re.IGNORECASE,
    )
    found = []
    for a, a_scale, b, b_scale in pattern.findall(text):
        number, scale = (a, a_scale) if a else (b, b_scale)
        unit = _SCALES[scale.lower()] if scale else Decimal(1)
        decimals = len(number.partition(".")[2])
        found.append((_decimal(number) * unit, unit / 2 / Decimal(10) ** decimals))
    return found


def _matches(amount: tuple[Decimal, Decimal], known: Iterable[Decimal]) -> bool:
    value, tolerance = amount
    return any(abs(value - k) <= tolerance for k in known)


def _states(
    total: OpenDealTotal, counts: Sequence[Decimal], amounts: Sequence[tuple[Decimal, Decimal]]
) -> bool:
    value = [Decimal(total.open_value)]
    return Decimal(total.open_deals) in counts or any(_matches(a, value) for a in amounts)


# ---------------------------------------------------------------- the rule


def _contradicts(
    text: str,
    question: str,
    scope: DealScope | None,
    totals: Sequence[OpenDealTotal],
    known: frozenset[Decimal],
    currency: str,
) -> bool:
    counts, amounts = deal_counts(text), _amounts(text, currency)
    if any(c not in known for c in counts) or any(not _matches(a, known) for a in amounts):
        return True  # no tool returned this figure: estimated, added up or invented
    claims = bool(counts or amounts)
    if scope is None:  # totals repeated from an earlier answer may be out of date
        return claims and asks_for_deal_totals(question)
    if scope.user_can_see != "organization":
        for piece in _PIECES.split(text):
            if (
                (deal_counts(piece) or _amounts(piece, currency))
                and _ORGANIZATION.search(piece)
                and not _LIMITED.search(piece)
            ):
                return True
    if not asks_for_deal_totals(question):
        return False
    if totals and asks_only_for_open_deal_totals(question):
        # A stage's count or one deal's value is a known figure, but not the total asked for.
        if counts and not any(Decimal(t.open_deals) in counts for t in totals):
            return True
        values = [Decimal(t.open_value) for t in totals]
        if amounts and not any(_matches(a, values) for a in amounts):
            return True
    own = next((t for t in totals if t.covers == "own"), None)
    visible = next((t for t in totals if t.covers == scope.user_can_see), None)
    if own is None or visible is None or own is visible:
        return False
    asked, other = (own, visible) if asks_for_own_deals(question) else (visible, own)
    return _states(other, counts, amounts) and not _states(asked, counts, amounts)


def ground_deals(
    text: str,
    *,
    question: str,
    scopes: Sequence[DealScope],
    sources: Iterable[str],
    currency: str,
) -> str:
    """The answer to show. ``scopes`` come from the deal tools that ran for this answer;
    ``sources`` are all texts a figure may be taken from (tool results, question, history)."""
    scope = scopes[-1] if scopes else None
    totals: list[OpenDealTotal] = []
    for total in (t for s in scopes for t in s.open_deal_totals):
        if total not in totals:
            totals.append(total)
    if asks_for_own_deals(question):
        totals.sort(key=lambda t: t.covers != "own")

    plain = _plain(text)
    rejected = _contradicts(plain, question, scope, totals, numbers_in(sources), currency)
    if scope is None:
        return f"{NOT_SHOWN} {ASK_AGAIN}" if rejected else text
    stated = bool(deal_counts(plain) or _amounts(plain, currency))
    about_totals = bool(totals) and (stated or asks_for_deal_totals(question))
    if scope.user_can_see == "organization" and not about_totals and not rejected:
        return text

    parts = [f"**Scope:** {scope.statement}"]
    if totals and (about_totals or rejected):
        parts.append(
            "\n".join(
                f"- {t.label}: **{t.open_deals}** open, {currency} {Decimal(t.open_value):,.2f}"
                for t in totals
            )
        )
    if not rejected:
        parts.append(text)
    else:
        parts.append(NOT_SHOWN if totals else f"{NOT_SHOWN} {ASK_AGAIN}")
    return "\n\n".join(parts)
