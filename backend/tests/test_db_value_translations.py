"""Translations between domain values and database value sets (LLD 2.3.9, 2.3.10). Offline."""

import pytest

from g1crm.modules.ai.gateway.policy import AIFeature
from g1crm.modules.ai.repository.models import AILogFeature
from g1crm.modules.ai.repository.values import FEATURE_TO_DB, feature_from_db, feature_to_db
from g1crm.modules.audit.domain.entries import AuditAction
from g1crm.modules.audit.repository.models import AuditActionCode, AuditRecordType
from g1crm.modules.audit.repository.values import (
    ACTION_TO_DB,
    RECORD_TYPE_TO_DB,
    UnmappedAuditValue,
    action_from_db,
    action_to_db,
    record_type_from_db,
    record_type_to_db,
)
from g1crm.shared.records import RecordType


@pytest.mark.parametrize("action", list(AuditAction))
def test_every_audit_action_round_trips(action: AuditAction) -> None:
    code = action_to_db(action)

    assert code in {c.value for c in AuditActionCode}
    assert action_from_db(code) is action


def test_audit_action_map_is_total_and_one_to_one() -> None:
    assert set(ACTION_TO_DB) == set(AuditAction)
    assert len(set(ACTION_TO_DB.values())) == len(AuditAction)


@pytest.mark.parametrize("code", sorted(set(AuditActionCode) - set(ACTION_TO_DB.values()), key=str))
def test_database_codes_without_a_domain_action_are_refused(code: AuditActionCode) -> None:
    with pytest.raises(UnmappedAuditValue):
        action_from_db(code.value)


def test_unknown_audit_values_are_refused() -> None:
    with pytest.raises(UnmappedAuditValue):
        action_from_db("dropped")
    with pytest.raises(UnmappedAuditValue):
        record_type_from_db("import")  # a database value with no shared RecordType yet


@pytest.mark.parametrize("record_type", list(RecordType))
def test_every_record_type_round_trips(record_type: RecordType) -> None:
    value = record_type_to_db(record_type)

    assert value in {t.value for t in AuditRecordType}
    assert record_type_from_db(value) is record_type
    assert set(RECORD_TYPE_TO_DB) == set(RecordType)


@pytest.mark.parametrize("feature", list(AIFeature))
def test_every_ai_feature_round_trips(feature: AIFeature) -> None:
    assert feature_from_db(feature_to_db(feature)) is feature


def test_ai_feature_map_is_one_to_one_over_both_sets() -> None:
    assert set(FEATURE_TO_DB) == set(AIFeature)
    assert set(FEATURE_TO_DB.values()) == set(AILogFeature)
    assert feature_to_db(AIFeature.SCORING) == "lead_scoring"
