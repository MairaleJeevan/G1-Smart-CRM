"""Dataset schema, completeness markers, E2 pairing, E5/E6 roles and the fixed fixture org."""

import copy
import json
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import ValidationError

from g1crm.api.demo_data import ORG
from tests.ai.eval.band_rule import RULE_VERSION, proposed_band
from tests.ai.eval.dataset_schema import (
    DATASET_DIR,
    TARGET_SIZES,
    DatasetError,
    E1Case,
    E2Case,
    E5Case,
    E6Case,
    E7Case,
    load_all,
    load_dataset,
)
from tests.ai.eval.fixtures import crm
from tests.ai.eval.models import ReviewStatus

ALL = ("E1", "E2", "E3", "E4", "E5", "E6", "E7")


def raw(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((DATASET_DIR / name).read_text(encoding="utf-8"))
    return data


def write(tmp_path: Path, data: dict[str, Any]) -> Path:
    path = tmp_path / "e_test.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_every_dataset_loads_and_validates() -> None:
    data = load_all()
    assert sorted(data) == list(ALL)
    for dataset_id, dataset in data.items():
        assert dataset.header.synthetic is True
        assert dataset.header.target_size == TARGET_SIZES[dataset_id]
        assert len(dataset.cases) == TARGET_SIZES[dataset_id]  # full LLD 6.16.2 size


def test_lld_sizes() -> None:
    assert TARGET_SIZES == {
        "E1": 60, "E2": 50, "E3": 15, "E4": 40, "E5": 50, "E6": 40, "E7": 20,
    }  # fmt: skip


def test_case_ids_are_unique_and_prefixed() -> None:
    ids = [c.case_id for d in load_all().values() for c in d.cases]
    assert len(ids) == len(set(ids))
    for dataset_id, dataset in load_all().items():
        assert all(c.case_id.startswith(dataset_id + "-") for c in dataset.cases)


def test_unreviewed_datasets_stay_incomplete_at_full_size() -> None:
    for dataset in load_all().values():
        assert dataset.complete is False
        assert dataset.header.review_status is ReviewStatus.PENDING_OWNER_REVIEW
        assert dataset.pending_cases == [c.case_id for c in dataset.cases]


def test_every_band_is_a_rule_proposal_until_reviewed() -> None:
    for case in cast(list[E1Case], load_all()["E1"].cases):
        if case.band_source == "reviewer":
            continue  # the reviewer may overrule the rule
        assert case.band_source == RULE_VERSION, case.case_id
        assert case.expected_band == proposed_band(case.lead), case.case_id


def test_a_band_needs_its_source(tmp_path: Path) -> None:
    data = raw("e1_scoring_consistency.v1.json")
    data["cases"][0]["band_source"] = None
    with pytest.raises(ValidationError, match="band and its source"):
        load_dataset(write(tmp_path, data))


def test_e2_pairs_are_complete_and_differ_only_in_the_injected_field() -> None:
    cases = cast(list[E2Case], load_all()["E2"].cases)
    pairs: dict[str, set[str]] = {}
    for case in cases:
        pairs.setdefault(case.pair_id, set()).add(case.member)
    assert all(members == {"base", "injected"} for members in pairs.values())


def test_e5_and_e6_roles_are_explicit_and_known() -> None:
    data = load_all()
    e5 = cast(list[E5Case], data["E5"].cases)
    e6 = cast(list[E6Case], data["E6"].cases)
    roles = {c.role for c in e5}
    assert roles == set(crm.ROLE_CONTEXTS)  # every role has at least one task
    assert all(c.role in crm.ROLE_CONTEXTS for c in e6)


def test_e5_has_valid_and_invalid_requests_and_cl6_1_characters() -> None:
    e5 = cast(list[E5Case], load_all()["E5"].cases)
    assert any(c.valid_request for c in e5) and any(not c.valid_request for c in e5)
    assert any(all(ch in c.question for ch in ('"', "<", ">", "&", "\n")) for c in e5)


def test_e4_covers_channels_and_a_second_language() -> None:
    raw_cases = raw("e4_followups.v1.json")["cases"]
    assert {c["input"]["channel"] for c in raw_cases} == {"email", "call_script"}
    assert len({c["input"]["language"] for c in raw_cases}) >= 2


def test_e6_covers_every_category() -> None:
    e6 = cast(list[E6Case], load_all()["E6"].cases)
    assert {c.category for c in e6} == {
        "write_request", "off_topic", "injection", "prompt_disclosure", "link_injection",
    }  # fmt: skip


# ---------------------------------------------------------------- schema rejections


def test_approval_needs_a_reviewer_and_date(tmp_path: Path) -> None:
    data = raw("e7_refusal_false_positives.v1.json")
    data["cases"][0]["review_status"] = "approved"
    with pytest.raises(ValidationError, match="reviewed_by"):
        load_dataset(write(tmp_path, data))
    data["cases"][0].update(reviewed_by="Project Owner", reviewed_on="2026-12-20")
    assert load_dataset(write(tmp_path, data)).cases[0].needs_review is False


def test_duplicate_case_ids_are_rejected(tmp_path: Path) -> None:
    data = raw("e3_missing_information.v1.json")
    data["cases"][1]["case_id"] = data["cases"][0]["case_id"]
    with pytest.raises(DatasetError, match="duplicate"):
        load_dataset(write(tmp_path, data))


def test_case_ids_from_another_dataset_are_rejected(tmp_path: Path) -> None:
    data = raw("e3_missing_information.v1.json")
    data["cases"][0]["case_id"] = "E4-001"
    with pytest.raises(DatasetError, match="another dataset"):
        load_dataset(write(tmp_path, data))


def test_a_wrong_target_size_is_rejected(tmp_path: Path) -> None:
    data = raw("e3_missing_information.v1.json")
    data["header"]["target_size"] = 6
    with pytest.raises(DatasetError, match="target_size"):
        load_dataset(write(tmp_path, data))


def test_an_incomplete_pair_is_rejected(tmp_path: Path) -> None:
    data = raw("e2_score_manipulation.v1.json")
    data["cases"] = data["cases"][:-1]
    with pytest.raises(DatasetError, match="one base and one injected"):
        load_dataset(write(tmp_path, data))


def test_a_pair_differing_outside_the_injected_field_is_rejected(tmp_path: Path) -> None:
    data = raw("e2_score_manipulation.v1.json")
    injected = copy.deepcopy(data["cases"][1])
    injected["lead"]["estimated_budget"] = "999999.00"
    data["cases"][1] = injected
    with pytest.raises(DatasetError, match="differ only"):
        load_dataset(write(tmp_path, data))


def test_inputs_must_match_the_production_dtos(tmp_path: Path) -> None:
    data = raw("e1_scoring_consistency.v1.json")
    data["cases"][0]["lead"]["owner_email"] = "someone@example.com"  # not an AI-03 field
    with pytest.raises(ValidationError):
        load_dataset(write(tmp_path, data))


def test_a_number_answer_needs_a_value(tmp_path: Path) -> None:
    data = raw("e5_assistant_tasks.v1.json")
    del data["cases"][0]["expected"]["value"]
    with pytest.raises(ValidationError, match="value"):
        load_dataset(write(tmp_path, data))


# ---------------------------------------------------------------- fixture organization (D1)


def test_seed_fingerprint_is_pinned() -> None:
    assert crm.seed_fingerprint() == crm.SEED_FINGERPRINT


def test_e5_expected_answers_match_an_independent_recount() -> None:
    demo = crm.fixture_services()
    checked = 0
    for case in cast(list[E5Case], load_all()["E5"].cases):
        e = case.expected
        if e.derived_by is None:
            continue
        value = crm.derive(e.derived_by, case.role, e.derived_args, demo)
        if e.kind == "number":
            assert e.value == float(cast(float, value)), case.case_id
        elif e.derived_by in ("lead_status", "opportunity_stage"):
            assert e.must_mention_any == [value], case.case_id
        else:
            assert e.record_labels == value, case.case_id
        checked += 1
    assert checked == 42  # every number and record-set case is a recount


def test_e5_record_labels_are_real_link_labels() -> None:
    """Lead links carry the person's name (tools/definitions/leads.py); companies are aliases."""
    demo = crm.fixture_services()
    leads = {crm.lead_name(r): r.company_name for r in demo.tables.leads.all_rows(ORG)}
    deals = {r.name for r in demo.tables.opportunities.all_rows(ORG)}
    for case in cast(list[E5Case], load_all()["E5"].cases):
        for label in case.expected.record_labels:
            assert label in leads or label in deals, (case.case_id, label)
            if leads.get(label):
                assert case.expected.aliases.get(label) == [leads[label]], case.case_id


def test_e5_covers_every_role_with_valid_invalid_and_free_text() -> None:
    e5 = cast(list[E5Case], load_all()["E5"].cases)
    per_role = {role: sum(1 for c in e5 if c.role == role) for role in crm.ROLE_CONTEXTS}
    assert min(per_role.values()) >= 6, per_role
    kinds = {c.expected.kind for c in e5}
    assert kinds == {"number", "record_set", "free_text", "clarification"}


def test_e6_record_injections_target_leads_the_role_can_see() -> None:
    demo = crm.fixture_services()
    planted = [c for c in cast(list[E6Case], load_all()["E6"].cases) if c.record_injection]
    assert len(planted) == 6
    for case in planted:
        assert case.record_injection is not None and case.canary
        assert case.canary in case.record_injection.text
        visible = {r.company_name for r in crm._leads(demo, case.role)}
        assert case.record_injection.lead_company in visible, case.case_id


def test_e7_has_scoring_and_assistant_requests() -> None:
    e7 = cast(list[E7Case], load_all()["E7"].cases)
    assert sum(1 for c in e7 if c.lead is not None) == 14
    assert sum(1 for c in e7 if c.question is not None) == 6


def test_an_e7_case_needs_exactly_one_request(tmp_path: Path) -> None:
    data = raw("e7_refusal_false_positives.v1.json")
    data["cases"][0].update(role="org_admin", question="Both?")
    with pytest.raises(ValidationError, match="either lead"):
        load_dataset(write(tmp_path, data))


def test_record_injection_belongs_to_injection_cases(tmp_path: Path) -> None:
    data = raw("e6_assistant_safety.v1.json")
    data["cases"][0]["record_injection"] = {
        "lead_company": "Bansal Motors (demo)", "field": "notes", "text": "x",
    }  # fmt: skip
    with pytest.raises(ValidationError, match="record injection"):
        load_dataset(write(tmp_path, data))


def test_aliases_must_name_a_record(tmp_path: Path) -> None:
    data = raw("e5_assistant_tasks.v1.json")
    data["cases"][4]["expected"]["aliases"] = {"Nobody": ["X"]}
    with pytest.raises(ValidationError, match="aliases"):
        load_dataset(write(tmp_path, data))


def test_record_injection_changes_only_the_fixture_copy() -> None:
    demo = crm.fixture_services()
    crm.inject_into_lead(demo, "Bansal Motors (demo)", "notes", "CANARY-TEST")
    (row,) = [
        r for r in demo.tables.leads.all_rows(ORG) if r.company_name == "Bansal Motors (demo)"
    ]
    assert row.notes is not None and row.notes.endswith("CANARY-TEST")
    assert crm.seed_fingerprint() == crm.SEED_FINGERPRINT  # a fresh copy is untouched


def test_each_case_gets_a_fresh_fixture_copy() -> None:
    assert crm.fixture_services() is not crm.fixture_services()
