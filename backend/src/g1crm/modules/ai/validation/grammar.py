"""AI text grammar sanitizer (LLD 6.11.5, D6-22). Never drops user-visible words.

The grammar is a server-side contract: paragraphs, one level of ``- `` or ``1. `` lists,
``**bold**`` and ``[[n]]`` record references. Everything else is literal text, which the
renderer escapes; the server never produces HTML. The sanitizer only normalizes line ends
and removes control characters: a line outside the grammar is already a paragraph line.
"""

import re
from typing import Final

_CONTROL: Final = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_BLANK_RUN: Final = re.compile(r"\n{3,}")


def sanitize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL.sub("", text).replace("\t", " ")
    return _BLANK_RUN.sub("\n\n", text).strip()
