"""Lead status lifecycle (FRD 6.2, LEAD-06, LEAD-10, LEAD-14): every pair."""

import itertools

import pytest

from g1crm.modules.leads.domain.status import STATUS_CHANGES, LeadStatus, check_status_change
from g1crm.shared.errors import InvalidTransition, RecordReadOnly, ValidationFailed

S = LeadStatus
FRD_6_2 = {
    S.NEW: {S.CONTACTED, S.UNQUALIFIED, S.LOST},
    S.CONTACTED: {S.QUALIFIED, S.UNQUALIFIED, S.LOST},
    S.QUALIFIED: {S.CONTACTED, S.UNQUALIFIED, S.LOST},  # Converted: through conversion only
    S.UNQUALIFIED: {S.CONTACTED},
    S.LOST: {S.CONTACTED},
    S.CONVERTED: set(),
}


def test_the_table_is_frd_6_2() -> None:
    assert {k: set(v) for k, v in STATUS_CHANGES.items()} == FRD_6_2


@pytest.mark.parametrize(("current", "target"), list(itertools.product(S, S)))
def test_every_pair(current: LeadStatus, target: LeadStatus) -> None:
    reason = "Budget cut" if target is S.LOST else None
    if current is S.CONVERTED:
        with pytest.raises(RecordReadOnly):
            check_status_change(current, target, reason)
    elif target in FRD_6_2[current]:
        check_status_change(current, target, reason)
    else:
        with pytest.raises(InvalidTransition):
            check_status_change(current, target, reason)


def test_lost_needs_a_reason() -> None:
    with pytest.raises(ValidationFailed) as raised:
        check_status_change(S.NEW, S.LOST, None)
    assert raised.value.details[0].code == "lost_reason_required"
    assert raised.value.details[0].field == "body.lost_reason"


def test_converted_is_never_reached_by_a_status_change() -> None:
    with pytest.raises(InvalidTransition):
        check_status_change(S.QUALIFIED, S.CONVERTED, None)
