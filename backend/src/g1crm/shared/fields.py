"""Request field types shared by the CRM modules (LLD 3.3.3; FRD §3).

- Text: surrounding white space is removed; an empty optional field becomes ``null``; NUL
  and other control characters are rejected, except line feed and tab in multi-line text.
- Money: a decimal ``>= 0`` with at most 12 digits before and 2 after the point. Accepted as
  a JSON string (the LLD form) or number; always returned as a string such as ``"12500.00"``.
- ``PatchInput``: a field left out is unchanged; ``null`` clears it, which is refused for a
  required field (LLD 3.3.3 "PATCH semantics").
"""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, ClassVar, Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    model_validator,
)

_CONTROL: Final = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_CONTROL_SINGLE_LINE: Final = re.compile(r"[\x00-\x1f\x7f]")
EMAIL_PATTERN: Final = r"^[^@\s]+@[^@\s]+$"


def _blank_to_none(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _single_line(value: str | None) -> str | None:
    if value is not None and _CONTROL_SINGLE_LINE.search(value):
        raise ValueError("Control characters are not allowed.")
    return value


def _multi_line(value: str | None) -> str | None:
    if value is not None and _CONTROL.search(value):
        raise ValueError("Control characters are not allowed.")
    return value


def _required_text(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


_Required = (BeforeValidator(_required_text), AfterValidator(_single_line))
_Optional = (BeforeValidator(_blank_to_none), AfterValidator(_single_line))
_OptionalMulti = (BeforeValidator(_blank_to_none), AfterValidator(_multi_line))

# Required single-line text.
Name = Annotated[str, *_Required, Field(min_length=1, max_length=60)]
Text40 = Annotated[str, *_Required, Field(min_length=1, max_length=40)]
TeamName = Annotated[str, *_Required, Field(min_length=2, max_length=60)]
PersonName = Annotated[str, *_Required, Field(min_length=2, max_length=100)]
RequiredEmail = Annotated[
    str, *_Required, Field(min_length=1, max_length=254, pattern=EMAIL_PATTERN)
]
RequiredPhone = Annotated[str, *_Required, Field(min_length=7, max_length=20)]
CountryCode = Annotated[str, *_Required, Field(pattern=r"^[A-Z]{2}$")]
CurrencyCode = Annotated[str, *_Required, Field(pattern=r"^[A-Z]{3}$")]
Text120 = Annotated[str, *_Required, Field(min_length=1, max_length=120)]
Text200 = Annotated[str, *_Required, Field(min_length=1, max_length=200)]
# Optional single-line text (empty becomes null).
OptionalText60 = Annotated[Annotated[str, Field(min_length=1, max_length=60)] | None, *_Optional]
OptionalText100 = Annotated[Annotated[str, Field(min_length=1, max_length=100)] | None, *_Optional]
OptionalText120 = Annotated[Annotated[str, Field(min_length=1, max_length=120)] | None, *_Optional]
OptionalText300 = Annotated[Annotated[str, Field(min_length=1, max_length=300)] | None, *_Optional]
OptionalText500 = Annotated[Annotated[str, Field(min_length=1, max_length=500)] | None, *_Optional]
OptionalEmail = Annotated[
    Annotated[str, Field(min_length=1, max_length=254, pattern=EMAIL_PATTERN)] | None, *_Optional
]
OptionalPhone = Annotated[Annotated[str, Field(min_length=7, max_length=20)] | None, *_Optional]


def _time_zone(value: str) -> str:
    """An IANA time zone name (LLD 2.3.1: validated by the application)."""
    try:
        ZoneInfo(value)
    except (ValueError, OSError, ZoneInfoNotFoundError) as error:
        raise ValueError("Unknown time zone.") from error
    return value


TimeZoneName = Annotated[
    str, *_Required, Field(min_length=1, max_length=64), AfterValidator(_time_zone)
]
OptionalWebsite = Annotated[
    Annotated[str, Field(min_length=1, max_length=2048, pattern=r"^https?://\S+$")] | None,
    *_Optional,
]
# Optional multi-line text (line feed and tab allowed).
OptionalText2000 = Annotated[
    Annotated[str, Field(min_length=1, max_length=2000)] | None, *_OptionalMulti
]
Notes = Annotated[Annotated[str, Field(min_length=1, max_length=5000)] | None, *_OptionalMulti]
OptionalText10000 = Annotated[
    Annotated[str, Field(min_length=1, max_length=10000)] | None, *_OptionalMulti
]


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


Money = Annotated[
    Decimal,
    Field(ge=0, max_digits=14, decimal_places=2),
    AfterValidator(_money),
    PlainSerializer(lambda v: f"{v:.2f}", return_type=str, when_used="json"),
]


class Input(BaseModel):
    """A request body: frozen, unknown fields refused (LLD 3.2 A2)."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=False)


class PatchInput(Input):
    """``PATCH``: ``required_fields`` may be left out but never sent as ``null``."""

    required_fields: ClassVar[tuple[str, ...]] = ()
    expected_updated_at: datetime

    @model_validator(mode="after")
    def _required_not_null(self) -> "PatchInput":
        for name in self.required_fields:
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be cleared.")
        return self

    def changes(self) -> dict[str, Any]:
        """The fields the client sent, except ``expected_updated_at``."""
        return {
            name: getattr(self, name)
            for name in self.model_fields_set
            if name != "expected_updated_at"
        }


class View(BaseModel):
    model_config = ConfigDict(frozen=True)
