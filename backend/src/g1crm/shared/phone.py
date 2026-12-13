"""Phone normalization to E.164 (FRD §3.5, D6; used by duplicate checks, LEAD-07).

The number is stored as entered (``phone_raw``) and as a derived E.164 copy. A number
without a country code uses the organization's default country. Only the country calling
codes the product needs are listed; an unknown country yields ``None`` (no E.164 copy, so
the number takes part in no duplicate match).
"""

import re
from typing import Final

_CALLING_CODES: Final = {"IN": "91", "US": "1", "GB": "44", "AE": "971", "SG": "65", "AU": "61"}
_E164: Final = re.compile(r"^\+[1-9]\d{6,14}$")


def to_e164(raw: str, default_country: str) -> str | None:
    """``"+91 98765 43210"`` and ``"098765 43210"`` (country IN) both give ``+919876543210``."""
    text = raw.strip()
    digits = re.sub(r"\D", "", text)
    if not digits:
        return None
    if text.startswith("+"):
        candidate = f"+{digits}"
    elif digits.startswith("00"):
        candidate = f"+{digits[2:]}"
    else:
        code = _CALLING_CODES.get(default_country.upper())
        if code is None:
            return None
        candidate = f"+{code}{digits.lstrip('0')}"
    return candidate if _E164.match(candidate) else None
