"""Model-facing schemas (LLD 6.6). No field names an organization, user or record ID."""

from pydantic import ConfigDict

MODEL_FACING = ConfigDict(frozen=True, extra="forbid", strict=True)
