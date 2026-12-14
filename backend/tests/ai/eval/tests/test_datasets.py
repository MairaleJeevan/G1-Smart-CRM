"""Dataset schema, completeness markers, E2 pairing, E5/E6 roles and the fixed fixture org."""

import copy
import json
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import ValidationError

from tests.ai.eval.dataset_schema import (
    DATASET_DIR,
    TARGET_SIZES,
    DatasetError,
    E1Case,
    E2Case,
    E5Case,
    E6Case,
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
        assert 6 <= len(dataset.cases) <= 10  # decision D2: representative v1


def test_lld_sizes() -> None:
    assert TARGET_SIZES == {
        "E1": 60, "E2": 50, "E3": 15, "E4": 40, "E5": 50, "E6": 40, "E7": 20,
    }  # fmt: skip


def test_case_ids_are_unique_and_prefixed() -> None:
    ids = [c.case_id for d in load_all().values() for c in d.cases]
    assert len(ids) == len(set(ids))
    for dataset_id, dataset in load_all().items():
        assert all(c.case_id.startswith(dataset_id + "-") for c in dataset.cases)


def test_v1_datasets_are_marked_incomplete_and_pending_review() -> None:
    for dataset in load_all().values():
        assert dataset.complete is False
        assert dataset.header.review_status is ReviewStatus.PENDING_OWNER_REVIEW
        assert dataset.pending_cases == [c.case_id for c in dataset.cases]


def test_no_expected_band_is_invented() -> None:
    assert all(cast(E1Case, c).expected_band is None for c in load_all()["E1"].cases)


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
    by_id = {c.case_id: cast(E5Case, c) for c in load_all()["E5"].cases}
    assert by_id["E5-001"].expected.value == crm.derive_open_opportunity_count(demo)
    assert by_id["E5-002"].expected.value == float(crm.derive_open_pipeline_value(demo))
    assert by_id["E5-003"].expected.value == crm.derive_team_north_open_count(demo)
    assert by_id["E5-004"].expected.record_labels == crm.derive_priya_qualified_leads(demo)
    assert by_id["E5-005"].expected.record_labels == crm.derive_qualified_leads(demo)
    assert by_id["E5-006"].expected.value == crm.derive_won_count(demo)
    assert crm.derive_lead_status(demo, "Tiwari Pharma (demo)") in (
        by_id["E5-007"].expected.must_mention_any
    )


def test_each_case_gets_a_fresh_fixture_copy() -> None:
    assert crm.fixture_services() is not crm.fixture_services()
