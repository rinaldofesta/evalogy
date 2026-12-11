"""The preregistered panel analysis, checked against tables computed by hand."""

from __future__ import annotations

import pytest
from scripts.panel_analysis import (
    analyse,
    holm,
    noninferior,
    object_of,
    object_sign_test,
    outcomes,
    paired,
)


def _report(results: dict[str, str]) -> dict:
    """'p' passed every attempt, 'f' failed one, 's' one attempt stopped by the clock."""
    probes = []
    for probe_id, mark in results.items():
        failures = {"p": [], "f": [{"epoch": 1, "failure_cause": "wrong_value"}],
                    "s": [{"epoch": 2, "failure_cause": "stopped_by_clock"}]}[mark]
        probes.append({"probe_id": probe_id, "failures": failures})
    return {"probes": probes}


def test_a_stopped_attempt_leaves_the_question_undecided_unless_another_attempt_failed():
    report = _report({"a.C1.x": "p", "a.C2.x": "f", "a.C3.x": "s"})
    report["probes"].append({"probe_id": "a.C4.x", "failures": [
        {"epoch": 1, "failure_cause": "stopped_by_clock"}, {"epoch": 2, "failure_cause": "wrong_value"}]})
    assert outcomes(report) == {"a.C1.x": True, "a.C2.x": False, "a.C3.x": None, "a.C4.x": False}


def test_the_paired_table_matches_a_hand_count():
    none = outcomes(_report({"q1": "p", "q2": "f", "q3": "f", "q4": "p", "q5": "f"}))
    onto = outcomes(_report({"q1": "p", "q2": "p", "q3": "p", "q4": "f", "q5": "f"}))
    result = paired(none, onto, False, False)
    assert (result["a_only"], result["b_only"], result["n"]) == (1, 2, 5)
    assert result["pass_a"] == 0.4 and result["pass_b"] == 0.6 and result["difference"] == pytest.approx(0.2)
    assert result["p"] == 1.0 and result["discordant"] == ["q2", "q3", "q4"]


def test_undecided_questions_are_bounded_with_opposite_extremes_per_arm():
    none = outcomes(_report({"q1": "s", "q2": "f"}))
    onto = outcomes(_report({"q1": "f", "q2": "s"}))
    assert paired(none, onto, False, True)["difference"] == 0.5
    assert paired(none, onto, True, False)["difference"] == -0.5


def test_holm_adjusts_in_order_and_stays_monotone():
    assert holm({"a": 0.01, "b": 0.04, "c": 0.03}) == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})


def test_questions_are_grouped_by_the_object_they_ask_about():
    assert object_of("action_performed.delivery_lead.T4.approve_time") == "T4"
    assert object_of("lookup_no_link.C1.client_account_lead") == "C1"
    none = {"a.C1.x": False, "b.C1.y": False, "a.C2.x": True}
    onto = {"a.C1.x": True, "b.C1.y": True, "a.C2.x": False}
    assert object_sign_test(none, onto) == {"objects_for_b": 1, "objects_for_a": 1, "objects_tied": 0, "p": 1.0}


def test_noninferiority_needs_a_real_gap_and_a_bound_above_the_margin():
    n = 100
    large_none = {f"q{i}": i < 60 for i in range(n)}
    small_none = {f"q{i}": i < 30 for i in range(n)}
    small_onto = {f"q{i}": i < 60 for i in range(n)}
    result = noninferior(small_onto, large_none, small_none)
    assert result["gap_without_help"] == pytest.approx(0.30) and result["eligible"]
    assert result["difference"] == 0 and result["one_sided_lower"] > -0.07 and result["noninferior"]
    close = noninferior(small_onto, large_none, {f"q{i}": i < 50 for i in range(n)})
    assert not close["eligible"] and not close["noninferior"]


def test_the_full_analysis_reports_holm_relevance_and_both_bounds():
    good = {f"q{i}": "p" for i in range(40)}
    bad = {f"q{i}": "f" for i in range(40)}
    reports = {"s-none": _report(bad), "s-onto": _report(good), "l-none": _report(good), "l-onto": _report(good)}
    panel = {"reference": "large", "runs": {"small": {"none": "s-none", "ontology": "s-onto"},
                                            "large": {"none": "l-none", "ontology": "l-onto"}}}
    result = analyse(panel, reports)
    small = result["per_model"]["small"]
    assert small["primary"]["difference"] == 1.0 and small["relevant_benefit"] and small["holds_both_ways"]
    assert result["per_model"]["large"]["p_holm"] == 1.0
    assert result["noninferiority"]["small"]["noninferior"]
