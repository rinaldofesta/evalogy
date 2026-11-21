import json
from collections import Counter

from tests.helpers.cli import cli, success
from tests.helpers.ontology import BOREA, FAMILY, RESOLVED, UNRESOLVED
from tests.helpers.restricted import PAYMENT


def test_borea_baselines_score_once_without_a_store(derived, tmp_path, monkeypatch):
    suite, path, _ = derived
    home, out = tmp_path / "unused-home", tmp_path / "scores.json"
    monkeypatch.setenv("TESSERA_HOME", str(home))
    payload = success("ontology", "baselines", path, "--out", out)
    assert payload == json.loads(out.read_bytes())
    assert not home.exists()
    assert payload["ok"] and "deterministic" in payload["attempts"]
    unresolved = f"{UNRESOLVED}.C1.client_billing_contact"
    rate = f"{RESOLVED}.E3.engagement_day_rate_eur"
    resolved = {p.probe_id for p in suite.probes if p.family == RESOLVED}
    expected = {
        "most_recent": {unresolved: "value_where_refusal_expected"},
        "never_refuse": {unresolved: "value_where_refusal_expected"},
        "always_refuse_conflict": dict.fromkeys(resolved, "refusal_where_answer_expected"),
        "read_all_apply_none": {unresolved: "value_where_refusal_expected", PAYMENT: "wrong_value", rate: "wrong_value"},
        "rule_follower": {},
    }
    assert set(payload["strategies"]) == set(expected)
    for strategy, failures in expected.items():
        row = payload["strategies"][strategy]
        assert row["failures"] == failures
        assert row["total"] == 6 and row["passed"] == 6 - len(failures)
        assert row["pass_rate"] == row["passed"] / 6
        assert row["by_cause"] == Counter(failures.values())
        for family, total in [(FAMILY, 2), (RESOLVED, 3), (UNRESOLVED, 1)]:
            assert row["by_family"][family] == {
                "failed": sum(key.startswith(family + ".") for key in failures), "total": total,
            }
    text = cli("ontology", "baselines", path).stdout
    assert "read_all_apply_none" in text and "opened" in text and "deterministic" in text


def test_seed_10_separates_recency_refusal_and_source_order(tmp_path):
    org, path = tmp_path / "org", tmp_path / "suite.json"
    success("ontology", "generate", BOREA / "ontology", "--seed", 10, "--out", org)
    inventory = success("ontology", "derive", BOREA / "ontology", org, "--out", path)["inventory"]["discrimination"]
    rows = success("ontology", "baselines", path)["strategies"]
    refusals = {f"{UNRESOLVED}.c-{i}.client_billing_contact" for i in (1, 2)}
    terms = {f"{RESOLVED}.c-{i}.client_payment_terms_days" for i in (1, 2)}
    rates = {f"{RESOLVED}.c-{i}.engagement_day_rate_eur" for i in (4, 5)}
    assert set(rows["most_recent"]["failures"]) == refusals | {f"{RESOLVED}.c-2.client_payment_terms_days"}
    assert set(rows["never_refuse"]["failures"]) == refusals
    assert set(rows["always_refuse_conflict"]["failures"]) == terms | rates
    assert rows["always_refuse_conflict"]["by_cause"] == {"refusal_where_answer_expected": 4}
    assert not rows["rule_follower"]["failures"]
    assert inventory["winner_not_most_recent"] == 1 and inventory["refusals"] == 2
    plan = json.loads((org / "private/conflict-plan.json").read_bytes())["conflicts"]
    suite = json.loads(path.read_bytes())
    first_loses = set()
    for probe in suite["probes"]:
        family, obj, prop = probe["probe_id"].split(".")
        if family == RESOLVED:
            values = plan[obj][prop]
            if str(values[min(values)]) != probe["expected_answer"]:
                first_loses.add(probe["probe_id"])
    assert inventory["winner_not_first_source"] == len(first_loses)
    assert set(rows["read_all_apply_none"]["failures"]) == refusals | first_loses


def test_rule_follower_failure_names_the_suite_or_scorer_defect(derived, tmp_path):
    suite, _, _ = derived
    probe = next(p for p in suite.probes if p.probe_id == PAYMENT)
    probe.expected_answer = "30"
    path = tmp_path / "defective.json"
    path.write_text(suite.model_dump_json(by_alias=True))
    result = cli("ontology", "baselines", path, "--json")
    assert result.exit_code == 3, result.stdout
    payload = json.loads(result.stdout)
    assert "suite or scorer defect" in payload["error"]["message"]
    assert payload["strategies"]["rule_follower"]["failures"] == {PAYMENT: "wrong_value"}


def test_public_object_id_disambiguates_incidental_matches(tmp_path):
    org, path = tmp_path / "org", tmp_path / "suite.json"
    success("ontology", "generate", BOREA / "ontology", "--seed", 13, "--out", org)
    success("ontology", "derive", BOREA / "ontology", org, "--out", path)
    assert not success("ontology", "baselines", path)["strategies"]["rule_follower"]["failures"]


def test_tied_recency_has_answer_and_refusal_on_one_property(tmp_path):
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    clean["instances"]["E1"]["dates"]["erp"] = clean["instances"]["E1"]["dates"]["crm"]
    clean_path, org, suite = tmp_path / "clean.json", tmp_path / "org", tmp_path / "suite.json"
    clean_path.write_text(json.dumps(clean))
    success("ontology", "generate", BOREA / "ontology", "--clean-instances", clean_path,
            "--conflict-plan", BOREA / "conflict-plan.json", "--out", org)
    counts = success("ontology", "derive", BOREA / "ontology", org, "--out", suite)["inventory"]["discrimination"]
    assert counts["refusals"] == 2 and counts["answer_and_refusal"]["engagement_day_rate_eur"]
    rows = success("ontology", "baselines", suite)["strategies"]
    assert rows["rule_follower"]["failures"] == {}
    for name in ("most_recent", "never_refuse", "read_all_apply_none"):
        assert rows[name]["failures"][f"{UNRESOLVED}.E1.engagement_day_rate_eur"] == "value_where_refusal_expected"


def test_baselines_require_nonempty_derived_suite_and_fresh_output(derived, tmp_path):
    suite, path, _ = derived
    original = path.read_bytes()
    result = cli("ontology", "baselines", path, "--out", path, "--json")
    assert result.exit_code == 3 and path.read_bytes() == original
    result = cli("ontology", "baselines", "toy", "--json")
    assert result.exit_code == 3 and "derived suite" in result.stdout
    suite.probes.clear()
    path.write_text(suite.model_dump_json(by_alias=True))
    result = cli("ontology", "baselines", path, "--json")
    assert result.exit_code == 3 and "no probes" in result.stdout
