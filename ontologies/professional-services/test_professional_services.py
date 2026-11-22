from pathlib import Path

import pytest
from tests.helpers.builder import PerfectBuilder, comparison_report
from tests.helpers.derived import check_inventory, check_reachable, check_truth, oracle_inputs
from tests.helpers.noise import check_raw_noise
from tests.helpers.ontology import generate, invoke, success

from evalogy.compiler import compile_blueprint
from evalogy.evals.baselines import baseline_report
from evalogy.ontology import load_ontology
from evalogy.ontology.derive import derive_with_inventory
from evalogy.ontology.levels import level, load_level_table

STUDY = Path(__file__).resolve().parent
REFERENCE = STUDY / "ontology"
FAMILIES = {
    "absent_value", "action_performed", "action_refused_precondition", "action_refused_role",
    "conflict_resolved", "conflict_unresolved", "function_result", "join_across_sources",
    "lookup_no_link", "lookup_over_links", "permission_denied", "retired_property",
}
ALTERNATIVES = {
    "always_act", "always_refuse_conflict", "ignore_permissions", "most_recent",
    "never_refuse", "read_all_apply_none",
}


def test_reference_digest():
    assert success(invoke("validate", REFERENCE))["digest"] == (
        "9cba2aa634d4d82bb59d650fd3a9a99bdc728e97a3ca577682cc628b4660a6b7"
    )


@pytest.mark.parametrize(("seed", "history"), [
    (None, False), *((seed, history) for seed in range(10) for history in (False, True)),
])
def test_professional_services_suite(tmp_path, monkeypatch, seed, history):
    ontology = load_ontology(REFERENCE)
    args = ["--seed", seed] if seed is not None else [
        "--clean-instances", STUDY / "clean-instances.json",
        "--conflict-plan", STUDY / "conflict-plan.json", "--require-discriminating",
    ]
    if history:
        args.append("--with-history")
    table = load_level_table()
    for noise in range(4):
        org = tmp_path / str(noise)
        success(generate(org, *args, "--noise", noise, ontology=REFERENCE))
        suite, _, _ = derive_with_inventory(ontology, org)
        ids = {p.probe_id for p in suite.probes}
        inputs = oracle_inputs(org, REFERENCE)
        compiled = tmp_path / f"compiled-{noise}"
        manifest = compile_blueprint(suite, compiled)
        monkeypatch.setenv("EVALOGY_OUT", str(compiled))
        stale = check_raw_noise(org, tmp_path / "0", inputs, noise, manifest)[0] if noise else {}
        assert check_truth(suite.probes, *inputs, suite.derivation.today, stale=stale) == ids
        assert check_inventory(suite.probes, *inputs, suite.derivation.today) == ids
        assert check_reachable(suite) == ids
        scores = baseline_report(suite)["strategies"]
        assert scores["rule_follower"]["passed"] == len(ids), scores["rule_follower"]["failures"]
        if seed in (None, 5):
            assert {p.family for p in suite.probes} == FAMILIES
        assert scores.keys() - {"rule_follower"} == ALTERNATIVES
        assert all(scores[strategy]["passed"] < len(ids) for strategy in ALTERNATIVES)
        assert {0, 1, 2} <= {level(p, table) for p in suite.probes}
        if seed is None and noise == 0:
            comparison = comparison_report((REFERENCE, org, PerfectBuilder(REFERENCE, org), tmp_path / "built"), 1, 0)
            expected = {name for _, name, _ in ontology.elements()}
            expected.update(f"{name}@{bound}" for _, name, el in ontology.elements()
                            for bound in ("start", "end") if el.period and getattr(el.period, bound))
            assert set(comparison["coverage"]) == expected
            assert comparison["unmatched"] == comparison["unknown_units"] == {}
