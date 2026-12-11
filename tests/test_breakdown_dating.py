"""The breakdown reports dated and undated questions as separate strata within each family and level."""

from __future__ import annotations

from evalogy.organisations import breakdown


def _probe(probe_id, question, family="lookup_no_link", factors=None):
    return {"probe_id": probe_id, "question": question, "conflict_type": "none", "expected_behavior": "answer",
            "expected_answer": "x", "family": family, "difficulty_factors": factors or {}}


def _result(probe_id, passed):
    return {"probe_id": probe_id, "pass_k": passed, "mean_pass": 1.0 if passed else 0.0, "failures": []}


SUITE = {"probes": [
    _probe("a", "As of 2024-03-01, what was the owner of the team named \"x\"?"),
    _probe("b", "Asked by a manager: As of 2024-03-01, what was the owner of the team named \"x\"?"),
    _probe("c", "What is the owner of the team named \"x\"?"),
    _probe("d", "What is the owner of the team named \"y\"?"),
    _probe("e", "What is the owner of the team named \"z\"?", family="permission_denied"),
]}
REPORT = {"probes": [_result("a", True), _result("b", False), _result("c", True), _result("d", True), _result("e", False)]}


def test_a_family_splits_into_dated_and_undated_strata():
    row = next(r for r in breakdown(REPORT, SUITE)["families"] if r["key"] == "lookup_no_link")
    assert row["questions"] == 4
    assert row["dated"] == {"questions": 2, "pass_k_rate": 0.5}
    assert row["undated"] == {"questions": 2, "pass_k_rate": 1.0}


def test_a_level_splits_the_same_way():
    level = breakdown(REPORT, SUITE)["levels"][0]
    assert level["key"] == "0"
    assert level["dated"]["questions"] == 2 and level["undated"]["questions"] == 3


def test_a_stratum_without_probes_is_absent():
    row = next(r for r in breakdown(REPORT, SUITE)["families"] if r["key"] == "permission_denied")
    assert row["dated"] is None
    assert row["undated"] == {"questions": 1, "pass_k_rate": 0.0}


def test_the_existing_fields_do_not_change():
    row = next(r for r in breakdown(REPORT, SUITE)["families"] if r["key"] == "lookup_no_link")
    assert row["pass_k_rate"] == 0.75 and row["questions"] == 4
