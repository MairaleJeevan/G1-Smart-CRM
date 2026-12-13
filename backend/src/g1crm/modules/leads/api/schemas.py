"""HTTP response envelopes (LLD 3.3.2). Shared by every module: see ``g1crm.shared.envelopes``."""

from g1crm.shared.envelopes import DataEnvelope, PagedEnvelope, PageMeta, Warning

__all__ = ["DataEnvelope", "PageMeta", "PagedEnvelope", "Warning"]
