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


def test_noninferiority_needs_a_real_gap_and_a_one_sided_test_against_the_margin():
    n = 100
    large_none = {f"q{i}": i < 60 for i in range(n)}
    small_none = {f"q{i}": i < 30 for i in range(n)}
    small_onto = {f"q{i}": i < 60 for i in range(n)}
    result = noninferior(small_onto, large_none, small_none)
    assert result["gap_without_help"] == pytest.approx(0.30) and result["eligible"]
    assert result["difference"] == 0 and result["one_sided_lower"] > -0.07
    # The one-sided bound and the one-sided p agree on the margin.
    assert result["p_noninferiority"] < 0.05
    close = noninferior(small_onto, large_none, {f"q{i}": i < 50 for i in range(n)})
    assert not close["eligible"]


def test_noninferiority_is_judged_at_the_extremes_least_favourable_to_the_claim():
    n = 100
    large_none = {f"q{i}": (None if i < 10 else i < 60) for i in range(n)}
    small_none = {f"q{i}": i < 30 for i in range(n)}
    small_onto = {f"q{i}": (None if 60 <= i < 70 else i < 60) for i in range(n)}
    result = noninferior(small_onto, large_none, small_none)
    # Undecided questions pass the large model (60) and fail the small one (60): no difference.
    assert result["difference"] == 0
    # The gap uses the opposite fill, the one that narrows it: 50 against 30.
    assert result["gap_without_help"] == pytest.approx(0.20)


def _meta(n: int = 40, **overrides) -> dict:
    return {"status": "completed", "condition": None, "k": 3, "suite": "ps", "scorer_version": "det-derived-5",
            "model": "m", "seed": 0, "blueprint_sha256": "digest", "probe_ids": {f"q{i}" for i in range(n)},
            "reference_ontology": True, "message_limit_share": 0.0, **overrides}


def _panel(runs: dict, reference: str = "large", n: int = 40) -> dict:
    return {"suite": "ps", "k": 3, "seed": 0, "scorer_version": "det-derived-5", "blueprint_sha256": "digest",
            "probe_ids": [f"q{i}" for i in range(n)], "reference": reference,
            "runs": {name: {"model": name, **ids} for name, ids in runs.items()}}


def _metas(runs: dict, n: int = 40, **overrides) -> dict:
    return {run_id: _meta(n, condition=arm, model=name, **overrides)
            for name, ids in runs.items() for arm, run_id in ids.items()}


def test_the_full_analysis_reports_holm_relevance_and_both_bounds():
    good = {f"q{i}": "p" for i in range(40)}
    bad = {f"q{i}": "f" for i in range(40)}
    reports = {"s-none": _report(bad), "s-onto": _report(good), "l-none": _report(good), "l-onto": _report(good)}
    runs = {"small": {"none": "s-none", "ontology": "s-onto"}, "large": {"none": "l-none", "ontology": "l-onto"}}
    result = analyse(_panel(runs), reports, _metas(runs))
    small = result["per_model"]["small"]
    assert small["primary"]["difference"] == 1.0 and small["relevant_benefit"] and small["robust_to_stops"]
    assert result["per_model"]["large"]["primary"]["p_holm"] == 1.0
    assert result["noninferiority"]["small"]["noninferior"] and result["excluded"] == {}


def test_a_benefit_that_drops_under_the_threshold_at_an_extreme_is_not_robust():
    n = 299
    # 15 questions gained with the ontology, one of them undecided without it: 5.02 points, or 4.68.
    none = {f"q{i}": ("s" if i == 0 else "f" if i < 15 else "p" if i < 150 else "f") for i in range(n)}
    onto = {f"q{i}": ("p" if i < 150 else "f") for i in range(n)}
    reports = {"a": _report(none), "b": _report(onto)}
    runs = {"m": {"none": "a", "ontology": "b"}}
    result = analyse(_panel(runs, reference="absent", n=n), reports, _metas(runs, n=n))["per_model"]["m"]
    assert result["primary"]["difference"] == pytest.approx(15 / 299)
    assert result["favour_a"]["difference"] == pytest.approx(14 / 299) and 14 / 299 < 0.05
    assert result["relevant_benefit"] and not result["robust_to_stops"]


@pytest.mark.parametrize(("override", "reason"), [
    ({"status": "void"}, "is void"), ({"scorer_version": "det-derived-4"}, "scored by det-derived-4"),
    ({"k": 1}, "k=1"), ({"suite": "professional-services-pilot"}, "professional-services-pilot"),
    ({"model": "other"}, "model other"), ({"seed": 7}, "seed 7"), ({"blueprint_sha256": "x"}, "suite digest"),
    ({"probe_ids": {f"q{i}" for i in range(39)} | {"q99"}}, "not the panel's"),
    ({"reference_ontology": False}, "reference ontology"),
])
def test_a_model_whose_runs_do_not_match_the_panel_is_excluded_and_the_rest_go_on(override, reason):
    good = {f"q{i}": "p" for i in range(40)}
    reports = {r: _report(good) for r in ("s-none", "s-onto", "l-none", "l-onto")}
    runs = {"small": {"none": "s-none", "ontology": "s-onto"}, "large": {"none": "l-none", "ontology": "l-onto"}}
    meta = _metas(runs)
    meta["s-onto"].update(override)
    result = analyse(_panel(runs), reports, meta)
    assert reason in result["excluded"]["small"] and "small" not in result["per_model"]
    assert "large" in result["per_model"]


def test_swapped_arms_are_caught():
    good = {f"q{i}": "p" for i in range(40)}
    reports = {r: _report(good) for r in ("a", "b")}
    runs = {"m": {"none": "a", "ontology": "b"}}
    meta = {"a": _meta(condition="ontology"), "b": _meta(condition="none")}
    assert "condition ontology" in analyse(_panel(runs, "absent"), reports, meta)["excluded"]["m"]


def test_a_run_bound_by_the_message_budget_is_flagged():
    good = {f"q{i}": "p" for i in range(40)}
    reports = {r: _report(good) for r in ("a", "b")}
    runs = {"m": {"none": "a", "ontology": "b"}}
    meta = _metas(runs)
    meta["b"]["message_limit_share"] = 0.02
    assert analyse(_panel(runs, "absent"), reports, meta)["per_model"]["m"]["budget_bound"]


def test_two_runs_on_different_questions_are_never_paired():
    with pytest.raises(ValueError, match="same questions"):
        paired({"q1": True, "q2": True}, {"q1": True, "q3": False}, False, False)


def test_the_non_inferiority_budget_flag_looks_only_at_the_runs_of_the_pair():
    good = {f"q{i}": "p" for i in range(40)}
    reports = {r: _report(good) for r in ("s-none", "s-onto", "l-none", "l-onto")}
    runs = {"small": {"none": "s-none", "ontology": "s-onto"}, "large": {"none": "l-none", "ontology": "l-onto"}}
    meta = _metas(runs)
    meta["l-onto"]["message_limit_share"] = 0.02
    assert not analyse(_panel(runs), reports, meta)["noninferiority"]["small"]["budget_bound"]
    meta["l-none"]["message_limit_share"] = 0.02
    assert analyse(_panel(runs), reports, meta)["noninferiority"]["small"]["budget_bound"]


def test_the_stored_suite_must_be_the_preregistered_one(tmp_path, monkeypatch):
    import hashlib
    import json

    from scripts import panel_analysis

    suites = tmp_path / "suites"
    suites.mkdir()
    data = json.dumps({"probes": [{"probe_id": f"q{i}"} for i in range(298)]}).encode()
    (suites / "ps.json").write_bytes(data)
    monkeypatch.setattr(panel_analysis.paths, "suites_dir", lambda: suites)
    panel = tmp_path / "panel.json"
    for digest, message in (("other", "digest differs"), (hashlib.sha256(data).hexdigest(), "298 questions, not 299")):
        panel.write_text(json.dumps({"suite": "ps", "blueprint_sha256": digest, "questions": 299, "runs": {}}))
        monkeypatch.setattr("sys.argv", ["panel_analysis.py", str(panel)])
        with pytest.raises(SystemExit, match=message):
            panel_analysis.main()
