"""The confirmatory analysis on invented runs, before any real one exists."""

from __future__ import annotations

import hashlib
import json
import random
import sys
from itertools import product
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import confirmatory_analysis as ca  # noqa: E402

FAMILIES = ["lookup_no_link"] * 80 + ["permission_denied"] * 12 + ["action_refused_role"] * 8


def _world(rates, *, orgs=12, models=("m1",), seed=1, arms=("none", "ontology"), cause="wrong_value"):
    """rates[model][arm] is a function family -> probability that a question passes every attempt."""
    rng = random.Random(seed)
    questions = [f"{f}.X{i}.p" for i, f in enumerate(FAMILIES)]
    study = {"k": 3, "seed": 0, "scorer_version": "s", "minimum_organisations": 10, "models": {},
             "organisations": {f"o{j:02}": {"suite": f"suite{j}", "blueprint_sha256": f"d{j}", "questions": 100,
                                            "probe_ids": questions} for j in range(orgs)}}
    reports, meta = {}, {}
    for model in models:
        runs = study["models"][model] = {"model": f"p/{model}", "runs": {}}
        for j, org in enumerate(study["organisations"]):
            runs["runs"][org] = {}
            for arm in arms:
                run = f"{model}-{org}-{arm}"
                runs["runs"][org][arm] = run
                reports[run] = {"probes": [{"probe_id": q, "failures": [] if rng.random() < rates[model][arm](ca.family_of(q))
                                            else [{"epoch": 1, "failure_cause": cause}]} for q in questions]}
                meta[run] = {"status": "completed", "condition": arm, "k": 3, "suite": f"suite{j}", "model": f"p/{model}", "seed": 0,
                             "scorer_version": "s", "blueprint_sha256": f"d{j}", "probe_ids": set(questions),
                             "reference_ontology": arm != "none", "message_limit_share": 0.0}
    return study, reports, meta


def flat(rate):
    return lambda family: rate


def by_family(rules, other):
    return lambda family: rules if family in ca.RULE_REFUSALS else other


def test_sign_flip_matches_a_direct_enumeration():
    net, sizes = [5, -2, 7, 1, 3], [100, 90, 110, 95, 120]
    direct = sum(abs(sum(s * n for s, n in zip(signs, net, strict=True))) >= abs(sum(net)) for signs in product((1, -1), repeat=5)) / 32
    assert ca.sign_flip(net, sizes)["p"] == direct
    assert ca.sign_flip([1] * 12, [100] * 12)["p"] == 2 / 4096


def test_the_interval_holds_the_estimate_and_swapping_the_arms_mirrors_it():
    net, sizes = [9, 4, 12, 7, -1, 8, 6, 10, 3, 11], [100, 120, 95, 140, 130, 150, 110, 160, 125, 105]
    row, mirrored = ca.sign_flip(net, sizes), ca.sign_flip([-n for n in net], sizes)
    assert row["ci_low"] < row["difference"] < row["ci_high"]
    assert mirrored["p"] == row["p"]
    assert mirrored["ci_low"] == pytest.approx(-row["ci_high"], abs=1e-6)
    assert (row["p"] < 0.05) == (row["ci_low"] > 0)


def test_a_large_effect_is_relevant_and_an_absent_one_is_not():
    study, reports, meta = _world({"m1": {"none": flat(0.6), "ontology": flat(0.8)}, "m2": {"none": flat(0.97), "ontology": flat(0.97)}},
                                  models=("m1", "m2"))
    result = ca.analyse(study, reports, meta)
    assert result["primary"]["m1"]["verdict"] == "relevant_benefit"
    assert result["primary"]["m2"]["verdict"] == "no_relevant_benefit"
    assert result["primary"]["m1"]["robust_to_stops"] and "m2" not in result["outside_rule_refusals"]


def test_harm_is_named():
    study, reports, meta = _world({"m1": {"none": flat(0.8), "ontology": flat(0.6)}})
    assert ca.analyse(study, reports, meta)["primary"]["m1"]["verdict"] == "harm"


def test_a_benefit_only_on_rule_refusals_does_not_survive_the_first_secondary_question():
    study, reports, meta = _world({"m1": {"none": by_family(0.0, 0.98), "ontology": by_family(1.0, 0.98)}})
    result = ca.analyse(study, reports, meta)
    assert result["primary"]["m1"]["verdict"] == "relevant_benefit"
    assert result["outside_rule_refusals"]["m1"]["primary"]["questions"] == 12 * 80
    assert result["outside_rule_refusals"]["m1"]["verdict"] == "no_relevant_benefit"


def test_the_ontology_is_compared_with_the_same_rules_as_text():
    rates = {"m1": {"none": flat(0.6), "ontology": flat(0.9), "text": flat(0.9)}}
    study, reports, meta = _world(rates, arms=("none", "ontology", "text"))
    result = ca.analyse(study, reports, meta)["ontology_against_text"]["m1"]
    assert result["verdict"] in {"no_relevant_benefit", "inconclusive"} and abs(result["primary"]["difference"]) < 0.05


def test_one_organisation_cannot_carry_the_effect():
    study, reports, meta = _world({"m1": {"none": flat(1.0), "ontology": flat(1.0)}})
    for probe in reports["m1-o00-none"]["probes"]:
        probe["failures"] = [{"epoch": 1, "failure_cause": "wrong_value"}]
    row = ca.analyse(study, reports, meta)["primary"]["m1"]
    assert row["primary"]["difference"] > 0.05 and row["mcnemar_p_pooled"] < 1e-20
    assert row["primary"]["p"] == 1.0 and row["verdict"] == "inconclusive"


def test_stopped_attempts_can_only_weaken_a_verdict():
    study, reports, meta = _world({"m1": {"none": flat(0.9), "ontology": flat(0.99)}}, cause="stopped_by_clock")
    row = ca.analyse(study, reports, meta)["primary"]["m1"]
    assert row["verdict"] == "relevant_benefit" and row["favour_a"]["verdict"] != "relevant_benefit"
    assert row["robust_to_stops"] is False


def test_sensitivity_analyses_forgive_only_the_named_cause():
    study, reports, meta = _world({"m1": {"none": flat(0.7), "ontology": flat(0.9)}}, cause="answer_not_exact")
    described = ca.analyse(study, reports, meta)["described_not_tested"]["m1"]
    assert described["format_errors_forgiven"]["difference"] == 0
    assert described["without_evidence_requirement"]["difference"] > 0.1


@pytest.mark.parametrize(("field", "value", "reason"), [
    ("scorer_version", "old", "scored by old"), ("status", "void", "is void"), ("blueprint_sha256", "x", "another suite digest"),
    ("reference_ontology", False, "did not use the reference ontology"), ("k", 1, "k=1"), ("probe_ids", {"one"}, "asked 1 questions"),
])
def test_a_run_that_does_not_match_leaves_with_its_organisation(field, value, reason):
    study, reports, meta = _world({"m1": {"none": flat(0.6), "ontology": flat(0.8)}})
    meta["m1-o03-ontology"][field] = value
    result = ca.analyse(study, reports, meta)
    assert reason in result["excluded"]["m1"]["o03"]
    assert result["primary"]["m1"]["primary"]["organisations"] == 11


def test_a_text_run_is_checked_like_the_others():
    study, reports, meta = _world({"m1": dict.fromkeys(("none", "ontology", "text"), flat(0.8))}, arms=("none", "ontology", "text"))
    meta["m1-o01-text"]["k"] = 1
    meta["m1-o02-text"]["condition"] = "scaffold"
    meta["m1-o04-text"]["reference_ontology"] = False
    excluded = ca.analyse(study, reports, meta)["excluded"]["m1"]
    assert excluded == {"o01": "text run has k=1", "o02": "text run has condition scaffold",
                        "o04": "text run did not use the reference ontology"}


def test_a_model_with_too_few_organisations_is_not_evaluated():
    study, reports, meta = _world({"m1": {"none": flat(0.6), "ontology": flat(0.8)}})
    for j in range(3):
        del study["models"]["m1"]["runs"][f"o{j:02}"]
    result = ca.analyse(study, reports, meta)
    assert result["not_evaluable"] == ["m1"] and result["primary"] == {}


def test_the_command_reads_stored_suites_and_stops_on_a_changed_one(tmp_path, monkeypatch, capsys):
    study, reports, meta = _world({"m1": {"none": flat(0.6), "ontology": flat(0.8)}})
    monkeypatch.setenv("EVALOGY_HOME", str(tmp_path))
    suites = ca.paths.suites_dir()
    suites.mkdir(parents=True, exist_ok=True)
    for expected in study["organisations"].values():
        data = json.dumps({"suite": expected["suite"], "probes": [{"probe_id": q} for q in expected.pop("probe_ids")]}).encode()
        (suites / f"{expected['suite']}.json").write_bytes(data)
        expected["blueprint_sha256"] = hashlib.sha256(data).hexdigest()
        for run in meta.values():
            if run["suite"] == expected["suite"]:
                run["blueprint_sha256"] = expected["blueprint_sha256"]
    monkeypatch.setattr(ca, "_run_meta", lambda run: (meta[run], reports[run]))
    (tmp_path / "study.json").write_text(json.dumps(study))
    monkeypatch.setattr(sys, "argv", ["confirmatory_analysis.py", str(tmp_path / "study.json")])
    ca.main()
    assert json.loads(capsys.readouterr().out)["primary"]["m1"]["verdict"] == "relevant_benefit"
    (suites / "suite0.json").write_text('{"probes": []}')
    with pytest.raises(SystemExit, match="digest differs"):
        ca.main()
