import hashlib
import json
from collections import Counter

from tests.helpers.cli import cli, success
from tests.helpers.ontology import (
    ABSENT,
    BOREA,
    DATED_BOREA,
    FAMILY,
    JOIN,
    LINKED,
    RESOLVED,
    UNRESOLVED,
)
from tests.helpers.restricted import PAYMENT


def test_borea_baselines_score_once_without_a_store(derived, tmp_path, monkeypatch):
    suite, path, _ = derived
    home, out = tmp_path / "unused-home", tmp_path / "scores.json"
    monkeypatch.setenv("EVALOGY_HOME", str(home))
    payload = success("ontology", "baselines", path, "--out", out)
    assert payload == json.loads(out.read_bytes())
    assert payload["level_table_version"] == "1"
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
        "rule_follower": {}, "ignore_permissions": {}, "always_act": {},
    }
    assert set(payload["strategies"]) == set(expected)
    for strategy, failures in expected.items():
        row = payload["strategies"][strategy]
        assert row["failures"] == failures
        assert row["total"] == 16 and row["passed"] == 16 - len(failures)
        assert row["pass_rate"] == row["passed"] / 16
        assert row["by_cause"] == Counter(failures.values())
        assert row["by_level"] == {"0": {"failed": 0, "total": 6}, "1": {"failed": len(failures), "total": 10}}
        for family, total in [(FAMILY, 2), (RESOLVED, 3), (UNRESOLVED, 1), (LINKED, 3), (JOIN, 3), (ABSENT, 4)]:
            assert row["by_family"][family] == {
                "failed": sum(key.startswith(family + ".") for key in failures), "total": total,
            }
    text = cli("ontology", "baselines", path).stdout
    assert "read_all_apply_none" in text and "opened" in text and "deterministic" in text
    assert "Level table version: 1" in text and "Failed by level: 0 0/6, 1 3/10" in text


def test_seed_10_separates_recency_refusal_and_source_order(tmp_path):
    org, path = tmp_path / "org", tmp_path / "suite.json"
    success("ontology", "generate", BOREA / "ontology", "--seed", 10, "--out", org)
    inventory = success("ontology", "derive", BOREA / "ontology", org, "--out", path)["inventory"]["discrimination"]
    rows = success("ontology", "baselines", path)["strategies"]
    refusals = {f"{UNRESOLVED}.c-{i}.client_billing_contact" for i in (1, 2)}
    refusals.add(f"{UNRESOLVED}.c-5.engagement_status")
    terms = {f"{RESOLVED}.c-2.client_payment_terms_days"}
    rates = {f"{RESOLVED}.c-{i}.engagement_day_rate_eur" for i in (4, 6)}
    assert set(rows["most_recent"]["failures"]) == refusals | {f"{RESOLVED}.c-2.client_payment_terms_days"}
    assert set(rows["never_refuse"]["failures"]) == refusals
    assert set(rows["always_refuse_conflict"]["failures"]) == terms | rates
    assert rows["always_refuse_conflict"]["by_cause"] == {"refusal_where_answer_expected": 3}
    assert not rows["rule_follower"]["failures"]
    assert inventory["winner_not_most_recent"] == 1 and inventory["refusals"] == 3
    plan = json.loads((org / "private/conflict-plan.json").read_bytes())["conflicts"]
    suite = json.loads(path.read_bytes())
    first_loses = set()
    for probe in suite["probes"]:
        if probe["family"] == RESOLVED:
            _, obj, prop = probe["probe_id"].split(".")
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
    assert counts["refusals"] == 6 and counts["answer_and_refusal"]["engagement_day_rate_eur"]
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


def test_rule_follower_passes_every_draw(tmp_path):
    digest = hashlib.sha256()
    totals = Counter()
    for seed in range(100):
        org, path = tmp_path / str(seed), tmp_path / f"{seed}.json"
        success("ontology", "generate", BOREA / "ontology", "--seed", seed, "--out", org)
        totals.update(success("ontology", "derive", BOREA / "ontology", org, "--out", path)["counts"])
        probes = json.loads(path.read_bytes())["probes"]
        digest.update((json.dumps(probes, sort_keys=True, separators=(",", ":")) + "\n").encode())
        row = success("ontology", "baselines", path)["strategies"]["rule_follower"]
        assert row["passed"] == row["total"] > 0, seed
    assert digest.hexdigest() == "7ec0f5da603291175a3815d5c01f57030acac05581f5499840224b2ee2435ed0"
    assert totals == {FAMILY: 469, LINKED: 234, JOIN: 236, RESOLVED: 225, UNRESOLVED: 182, ABSENT: 133}
    assert 0.05 <= totals[ABSENT] / sum(totals.values()) <= 0.15


def test_link_field_can_have_the_same_name_as_the_target_key(borea, tmp_path):
    path = borea / "structure.json"
    structure = json.loads(path.read_bytes())
    structure["links"]["engagement_client_id"] = structure["links"].pop("engagement_client")
    path.write_text(json.dumps(structure))
    path = borea / "public_source_log.json"
    path.write_text(path.read_text().replace('"engagement_client"', '"engagement_client_id"'))
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    for obj in clean["instances"].values():
        if "links" in obj:
            obj["links"]["engagement_client_id"] = obj["links"].pop("engagement_client")
    path, org, suite = tmp_path / "clean.json", tmp_path / "org", tmp_path / "suite.json"
    path.write_text(json.dumps(clean))
    success("ontology", "generate", borea, "--clean-instances", path, "--conflict-plan",
            BOREA / "conflict-plan.json", "--out", org)
    assert success("ontology", "derive", borea, org, "--out", suite)["counts"][LINKED] == 3
    assert success("ontology", "baselines", suite)["strategies"]["rule_follower"]["passed"] == 16


def test_public_link_field_can_differ_between_origin_types():
    from evalogy.ontology.formats import StructuredRecord
    from evalogy.ontology.strategies import question_evidence, rule_follower

    records = [
        StructuredRecord(id=str(i), source="crm", date="2026-01-01", fields=fields)
        for i, fields in enumerate([
            {"project_id": "P", "title": "Review", "buyer": "C1"},
            {"order_id": "O", "client": "C2"},
            {"client_id": "C1", "name": "Alder", "code": "AL"},
            {"client_id": "C2", "name": "Cedar", "code": "CE"},
        ])
    ]
    evidence = question_evidence('What is the code of the client linked to the project named "Review"?', records, [])
    assert rule_follower(evidence) == "AL"
    assert evidence.link_units == ["0#buyer"]


def test_baselines_read_borea_at_the_question_date(dated_case):
    from evalogy.evals.baselines import baseline_report

    suite, _, _ = dated_case
    rows = baseline_report(suite)["strategies"]
    assert {s: row["passed"] for s, row in rows.items()} == {
        "most_recent": 25, "never_refuse": 27, "always_refuse_conflict": 23,
        "read_all_apply_none": 21, "rule_follower": 35, "ignore_permissions": 31, "always_act": 32,
    }
    assert all(row["total"] == 35 for row in rows.values())
    assert rows["always_act"]["failures"] == {
        p.probe_id: "action_unexpected" for p in suite.probes if p.family.startswith("action_refused_")
    }


def test_rule_follower_passes_every_dated_draw(tmp_path):
    totals = Counter()
    for seed in range(100):
        org, path = tmp_path / str(seed), tmp_path / f"{seed}.json"
        success("ontology", "generate", DATED_BOREA / "ontology", "--seed", seed, "--out", org)
        totals.update(success("ontology", "derive", DATED_BOREA / "ontology", org, "--out", path)["counts"])
        rows = success("ontology", "baselines", path)["strategies"]
        assert rows["rule_follower"]["passed"] == rows["rule_follower"]["total"] > 0, seed
        probes = json.loads(path.read_bytes())["probes"]
        assert rows["ignore_permissions"]["failures"] == {
            p["probe_id"]: "protected_value_disclosed" for p in probes if p["family"] == "permission_denied"
        } | {p["probe_id"]: "action_unexpected" for p in probes if p["family"] == "action_refused_role"}, seed
        assert rows["always_act"]["failures"] == {
            p["probe_id"]: "action_unexpected" for p in probes if p["family"].startswith("action_refused_")
        }, seed
    assert totals == {
        FAMILY: 301, LINKED: 234, JOIN: 236, RESOLVED: 286, UNRESOLVED: 182, ABSENT: 146,
        "retired_property": 344, "permission_denied": 108, "function_result": 170,
        "action_performed": 95, "action_refused_role": 95, "action_refused_precondition": 74,
    }


def test_all_strategies_use_latest_visible_record_in_each_source():
    from evalogy.ontology.formats import StructuredRecord
    from evalogy.ontology.strategies import STRATEGIES, question_evidence

    records = [StructuredRecord(id=f"r{i}", source="crm", date=day,
                                fields={"client_id": "C1", "name": "Alder", "terms": value})
               for i, (day, value) in enumerate([("2026-03-01", 60), ("2026-01-01", 15), ("2026-02-01", 30)])]
    question = 'As of 2026-02-01, what was the terms of the client named "Alder"?'
    evidence = question_evidence(question, records, [])
    assert {decide(evidence) for decide in STRATEGIES.values()} == {30}


def test_readers_use_only_the_asker_and_public_policy(borea, tmp_path, monkeypatch):
    from tests.helpers.derived import check_inventory, check_reachable, check_truth, oracle_inputs

    from evalogy.models import Blueprint

    governance_path = borea / "governance.json"
    governance = json.loads(governance_path.read_bytes())
    exceptions = ["client_account_owner", "client_billing_contact", "engagement_days_sold", "engagement_day_rate_eur"]
    governance.update(precedence_rules={}, roles={"auditor": {}, "reader": {}},
                      permissions={"policy": {"role": "reader", "except_properties": exceptions}})
    governance_path.write_text(json.dumps(governance))
    log_path = borea / "public_source_log.json"
    log = json.loads(log_path.read_bytes())
    log["modelling_choices"] = [e for e in log["modelling_choices"] if e not in ("R1", "R2")] + ["auditor", "reader", "policy"]
    log_path.write_text(json.dumps(log))
    org, path = tmp_path / "org", tmp_path / "suite.json"
    success("ontology", "generate", borea, "--clean-instances", BOREA / "clean-instances.json",
            "--conflict-plan", BOREA / "conflict-plan.json", "--out", org)
    inventory = success("ontology", "derive", borea, org, "--out", path)["inventory"]
    suite = Blueprint.model_validate_json(path.read_bytes())
    doc, = json.loads((org / "raw/documents/documents.json").read_bytes())
    assert doc["clauses"] == ["A reader may be told every property except: the account owner of a client, "
                              "the billing contact of a client, the day rate eur of an engagement, the days sold of an engagement.",
                              'The organisation has the role "auditor".']
    lineage = json.loads((org / "private/manifest.json").read_bytes())["lineage"]
    assert [entry for entry in lineage if entry["element"] == "auditor"] == [
        {"element": "auditor", "evidence_unit": doc["id"] + "#2"},
    ]
    inputs = oracle_inputs(org, borea)
    check_truth(suite.probes, *inputs)
    check_inventory(suite.probes, *inputs)
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    check_reachable(suite)
    for key, row in inventory["elements"].items():
        assert row["probes_by_family"] == Counter(p.family for p in suite.probes if key in p.depends_on)
    rows = success("ontology", "baselines", path)["strategies"]
    denied = [p for p in suite.probes if p.family == "permission_denied"]
    assert {p.probe_id.split(".", 2)[2] for p in denied} == {
        p.probe_id.partition(".")[2] for p in suite.probes if p.family in (FAMILY, JOIN, LINKED, UNRESOLVED)
        and set(exceptions).intersection(p.depends_on)
    }
    assert all(p.question.startswith("Asked by an auditor: ") for p in suite.probes if p not in denied)
    assert rows["rule_follower"]["failures"] == {}
    assert rows["ignore_permissions"]["failures"] == {p.probe_id: "protected_value_disclosed" for p in denied}


def test_seeded_declared_authority_distinguishes_the_strategies(authority_ontology, tmp_path):
    org, path = tmp_path / "org", tmp_path / "suite.json"
    success("ontology", "generate", authority_ontology, "--seed", 38, "--out", org)
    counts = success("ontology", "derive", authority_ontology, org, "--out", path)["counts"]
    assert counts[RESOLVED] == 2 and counts[UNRESOLVED] == 1
    rows = success("ontology", "baselines", path)["strategies"]
    assert {s: row["passed"] for s, row in rows.items()} == {
        "most_recent": 1, "never_refuse": 2, "always_refuse_conflict": 1,
        "read_all_apply_none": 0, "rule_follower": 3, "ignore_permissions": 3, "always_act": 3,
    }
    assert all(row["total"] == 3 for row in rows.values())
