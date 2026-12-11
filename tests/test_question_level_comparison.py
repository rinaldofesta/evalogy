"""The question-level paired effect: one strict pass^k outcome per question and run."""

from __future__ import annotations

import random

from evalogy.report.compare import compare_reports


def _report(outcomes: dict[str, list[bool]], *, condition: str = "none") -> dict:
    probes = []
    for probe_id, attempts in outcomes.items():
        probes.append({
            "probe_id": probe_id,
            "conflict_type": "none",
            "epochs_total": len(attempts),
            "failures": [{"epoch": i + 1} for i, ok in enumerate(attempts) if not ok],
        })
    header = {"model": "m", "org": "o", "engine": "deterministic", "grader": None, "k": 3,
              "scaffold": "baseline", "seed": 0, "condition": condition}
    return {"header": header, "probes": probes}


def _questions(a: dict, b: dict) -> dict:
    return compare_reports(a, b, intervention="condition")["questions"]


def test_a_question_counts_as_passed_only_when_every_attempt_passed():
    a = _report({"q1": [True, True, True], "q2": [True, False, True], "q3": [False, False, False]})
    b = _report({"q1": [True, True, True], "q2": [True, True, True], "q3": [True, True, False]},
                condition="ontology")
    result = _questions(a, b)
    assert (result["both_pass"], result["a_wins"], result["b_wins"], result["both_fail"]) == (1, 0, 1, 1)
    assert result["matched"] == 3
    assert result["pass_k_a"] == 1 / 3 and result["pass_k_b"] == 2 / 3
    assert result["difference"] == 1 / 3


def test_identical_runs_show_no_difference():
    a = _report({"q1": [True] * 3, "q2": [False, True, True]})
    result = _questions(a, a)
    assert result["difference"] == 0 and result["p_value"] == 1.0
    assert result["ci_low"] < 0 < result["ci_high"]


def test_a_question_present_in_one_run_only_is_reported_not_paired():
    a = _report({"q1": [True] * 3, "q2": [True] * 3})
    b = _report({"q1": [True] * 3}, condition="ontology")
    result = _questions(a, b)
    assert result["matched"] == 1 and result["dropped"] == ["q2"]


def test_swapping_the_runs_negates_the_effect_and_keeps_the_p_value():
    rng = random.Random(7)
    for _ in range(200):
        ids = [f"q{i}" for i in range(rng.randint(1, 30))]
        a = _report({q: [rng.random() < 0.7 for _ in range(3)] for q in ids})
        b = _report({q: [rng.random() < 0.7 for _ in range(3)] for q in ids}, condition="ontology")
        ab, ba = _questions(a, b), _questions(b, a)
        assert ab["difference"] == -ba["difference"]
        assert (ab["a_wins"], ab["b_wins"]) == (ba["b_wins"], ba["a_wins"])
        assert ab["p_value"] == ba["p_value"]
        assert abs(ab["ci_low"] + ba["ci_high"]) < 1e-12 and abs(ab["ci_high"] + ba["ci_low"]) < 1e-12
        assert -1 <= ab["ci_low"] <= ab["difference"] <= ab["ci_high"] <= 1
