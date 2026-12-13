"""Patterns shared by the scoring and follow-up rules (LLD 6.11.2 rules 6-7, 6.11.3 3, 6)."""

import re
from typing import Final

EMAIL: Final = re.compile(r"[^@\s<>()\[\]]+@[^@\s<>()\[\]]+\.[A-Za-z]{2,}")
# Nine or more digits, allowing spaces, dots, dashes and brackets between them (an ISO date
# has eight, so dates in reasons are not mistaken for phone numbers).
PHONE: Final = re.compile(r"(?:\+?\d[\s().-]?){8,}\d")
URL: Final = re.compile(r"(https?://|www\.)\S+", re.IGNORECASE)
MARKDOWN: Final = re.compile(
    r"(!?\[[^\]]*\]\([^)]*\))|(\*\*[^*]+\*\*)|(^\s{0,3}#{1,6}\s)|(`)|(^\s*[-*]\s)",
    re.MULTILINE,
)


def contact_details_in(text: str) -> bool:
    return bool(EMAIL.search(text) or PHONE.search(text))


def markup_in(text: str) -> bool:
    """Plain text only: no ``<``, no markdown, no URL (AI-C10)."""
    return "<" in text or bool(URL.search(text) or MARKDOWN.search(text))
