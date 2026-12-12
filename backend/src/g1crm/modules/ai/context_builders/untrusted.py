"""Encoder for text sent to Claude as data (LLD Section 6.10.2; D6-11, D6-41, D6-42).

Every CRM string that reaches a prompt, from a context builder or a tool result, passes
through ``encode_data_block``. The user's own text (the assistant question, the follow-up
extra instructions) passes through ``encode_user_element``. Nothing is concatenated into a
prompt as raw text.

Encoding (``encode_data_block``, in the order of LLD 6.10.2)
-----------------------------------------------------------
1. ``payload.model_dump(mode="json")``: the DTO's fields only, in declaration order.
2. C0 control characters other than ``\\n`` and ``\\t`` are removed from every string value.
3. ``json.dumps`` with ``ensure_ascii=False`` and compact separators, keys not sorted.
4. ``<``, ``>`` and ``&`` in the JSON text are replaced by the JSON escapes ``\\u003c``,
   ``\\u003e`` and ``\\u0026``. They can occur only inside JSON strings, so the text is
   still valid JSON with the same decoded value, and it contains no character that could
   open or close a tag.
5. The JSON text is wrapped in one element whose ``kind`` attribute is a ``DataBlockKind``
   constant.

Security never depends on the model obeying the wrapper (LLD 6.10.1, AIP6): the escaping
only guarantees that data cannot fake or close it. Handle markers such as ``[[L1]]`` in data
are left unchanged; they are inert, because only the model's answer text is parsed for them
(LLD 6.10.1).

User text (``encode_user_element``)
-----------------------------------
The text gets the same treatment as a data string (steps 2 to 4): it is encoded as one JSON
string literal, so it is quoted and escaped exactly like a value inside a data block, and
placed in its own ``<question>`` or ``<extra_instructions>`` element (LLD 6.10.2,
clarification CL6-1). No other element name is accepted; the permitted names are defined
once, by the ``UserElement`` literal.

Refusals (LLD 6.10.2, clarification CL6-2)
------------------------------------------
Both functions raise ``ValueError`` instead of returning a document that is not valid:

- **NaN and infinity** (positive or negative) anywhere in the data: they are not JSON, and
  Pydantic's JSON mode passes them through. Message: "data contains a number that is not
  valid JSON".
- **A lone surrogate** (U+D800 to U+DFFF not part of a pair) in any string: it cannot be
  encoded as UTF-8, so the request could not be sent. Message: "data contains text that is
  not valid Unicode".

The messages are fixed and never contain the input (AIP12). The error is raised outside the
handler of the original exception, so neither ``__cause__`` nor ``__context__`` keeps the
original exception, whose attributes would hold the input text.
"""

import json
from enum import StrEnum
from typing import Final, Literal, get_args

from pydantic import BaseModel

__all__ = ["DataBlockKind", "encode_data_block", "encode_user_element"]


class DataBlockKind(StrEnum):
    """Value of the ``kind`` attribute of a data block (D6-41)."""

    SCORING_INPUT = "scoring_input"
    FOLLOWUP_INPUT = "followup_input"
    TOOL_RESULT = "tool_result"


# Elements that may hold the user's own text (D6-42). The only definition of the names.
type UserElement = Literal["question", "extra_instructions"]
_USER_ELEMENTS: Final[frozenset[str]] = frozenset(get_args(UserElement.__value__))

# JSON value as produced by ``model_dump(mode="json")`` and accepted by ``json.dumps``.
type _JsonValue = str | int | float | bool | list[_JsonValue] | dict[str, _JsonValue] | None

# C0 control characters (U+0000 to U+001F) except tab (U+0009) and line feed (U+000A).
_C0_REMOVAL: Final[dict[int, None]] = {
    code: None for code in range(0x20) if code not in (0x09, 0x0A)
}
_TAG_CHARACTER_ESCAPES: Final[dict[int, str]] = str.maketrans(
    {"<": "\\u003c", ">": "\\u003e", "&": "\\u0026"}
)


def encode_data_block(payload: BaseModel, *, kind: DataBlockKind) -> str:
    """Encode a DTO as one ``<crm_data kind="...">`` element (LLD 6.10.2)."""
    if not isinstance(payload, BaseModel):
        raise TypeError("payload must be a Pydantic model")
    if not isinstance(kind, DataBlockKind):
        raise TypeError("kind must be a DataBlockKind")
    value: _JsonValue = payload.model_dump(mode="json")
    json_text = _encode_json(_remove_control_characters(value))
    return f'<crm_data kind="{kind.value}">{json_text}</crm_data>'


def encode_user_element(text: str, *, element: UserElement) -> str:
    """Encode the user's own text as one JSON string in its own element (D6-42)."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not isinstance(element, str) or element not in _USER_ELEMENTS:
        raise ValueError("element must be 'question' or 'extra_instructions'")
    json_text = _encode_json(_remove_control_characters(text))
    return f"<{element}>{json_text}</{element}>"


def _remove_control_characters(value: _JsonValue) -> _JsonValue:
    """Remove C0 control characters other than ``\\n`` and ``\\t`` from string values."""
    if isinstance(value, str):
        return value.translate(_C0_REMOVAL)
    if isinstance(value, list):
        return [_remove_control_characters(item) for item in value]
    if isinstance(value, dict):
        return {key: _remove_control_characters(item) for key, item in value.items()}
    return value


def _encode_json(value: _JsonValue) -> str:
    """Compact JSON text with the tag characters escaped; see "Refusals" above."""
    # Each refusal is raised after its ``except`` block has ended, so the new error carries no
    # ``__context__``: the original exception (which holds the input) is not kept.
    json_text: str | None
    try:
        json_text = json.dumps(
            value,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=False,
            allow_nan=False,
        )
    except ValueError:
        json_text = None
    if json_text is None:
        raise ValueError("data contains a number that is not valid JSON")

    try:
        json_text.encode("utf-8")
    except UnicodeEncodeError:
        is_valid_unicode = False
    else:
        is_valid_unicode = True
    if not is_valid_unicode:
        raise ValueError("data contains text that is not valid Unicode")

    return json_text.translate(_TAG_CHARACTER_ESCAPES)
