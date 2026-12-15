"""Translation between the audit domain values and the database value sets (LLD 2.3.9).

The domain (``audit.domain.entries``, ``shared.records``) names actions in the past tense
(``created``); the database stores the LLD 2.3.9 codes (``create``). Every domain value maps
to exactly one database value. The reverse map covers only codes the domain can produce;
other codes (``erase``, ``import``, ...) belong to features that do not exist yet and are
refused rather than guessed.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from g1crm.modules.audit.domain.entries import AuditAction
from g1crm.modules.audit.repository.models import AuditActionCode, AuditRecordType
from g1crm.shared.records import RecordType

ACTION_TO_DB: Final[Mapping[AuditAction, AuditActionCode]] = MappingProxyType(
    {
        AuditAction.CREATED: AuditActionCode.CREATE,
        AuditAction.UPDATED: AuditActionCode.UPDATE,
        AuditAction.STATUS_CHANGED: AuditActionCode.STATUS_CHANGE,
        AuditAction.STAGE_CHANGED: AuditActionCode.STAGE_CHANGE,
        AuditAction.ASSIGNED: AuditActionCode.ASSIGN,
        AuditAction.CONVERTED: AuditActionCode.CONVERT,
        AuditAction.ARCHIVED: AuditActionCode.ARCHIVE,
        AuditAction.RESTORED: AuditActionCode.RESTORE,
        AuditAction.DELETED: AuditActionCode.DELETE,
        AuditAction.SETTINGS_CHANGED: AuditActionCode.SETTINGS_CHANGE,
    }
)
ACTION_FROM_DB: Final[Mapping[AuditActionCode, AuditAction]] = MappingProxyType(
    {code: action for action, code in ACTION_TO_DB.items()}
)

RECORD_TYPE_TO_DB: Final[Mapping[RecordType, AuditRecordType]] = MappingProxyType(
    {record_type: AuditRecordType(record_type.value) for record_type in RecordType}
)
RECORD_TYPE_FROM_DB: Final[Mapping[AuditRecordType, RecordType]] = MappingProxyType(
    {db: domain for domain, db in RECORD_TYPE_TO_DB.items()}
)


class UnmappedAuditValue(ValueError):
    """A database value with no domain counterpart yet (a programming error, never input)."""


def action_to_db(action: AuditAction) -> str:
    return ACTION_TO_DB[action].value


def action_from_db(code: str) -> AuditAction:
    try:
        return ACTION_FROM_DB[AuditActionCode(code)]
    except (KeyError, ValueError) as error:
        raise UnmappedAuditValue(f"audit action {code!r} has no domain value") from error


def record_type_to_db(record_type: RecordType) -> str:
    return RECORD_TYPE_TO_DB[record_type].value


def record_type_from_db(value: str) -> RecordType:
    try:
        return RECORD_TYPE_FROM_DB[AuditRecordType(value)]
    except (KeyError, ValueError) as error:
        raise UnmappedAuditValue(f"audit record type {value!r} has no domain value") from error
