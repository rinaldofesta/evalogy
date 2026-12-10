import hashlib
import json
import re
from collections import Counter
from copy import deepcopy
from shutil import copytree

import pytest
from tests.helpers.derived import (
    check_inventory,
    check_outcome,
    check_reachable,
    check_truth,
    oracle_inputs,
)
from tests.helpers.ontology import (
    ABSENT,
    BOREA,
    DATED_BOREA,
    FAMILY,
    JOIN,
    LINKED,
    RESOLVED,
    UNRESOLVED,
    derive,
    invoke,
    rewrite_receipt,
    success,
)

from evalogy.compiler import compile_blueprint
from evalogy.evals.baselines import baseline_report
from evalogy.evals.task import _prompt_for
from evalogy.models import Blueprint
from evalogy.ontology import load_ontology
from evalogy.ontology.reduction import reduce_ontology, restrict_suite


def test_worked_example(derived, organisation, tmp_path):
    """Q1–Q4, Q10 and the undated R2 decision use the worked example."""
    suite, path, result = derived
    org, digests = organisation
    encoded = json.dumps(json.loads(path.read_bytes())["probes"], sort_keys=True, separators=(",", ":")) + "\n"
    assert hashlib.sha256(encoded.encode()).hexdigest() == "c08bc222febcda09264b408b55e1bbd7f03477e9356677455f5fc90df8853025"
    lookups = [p for p in suite.probes if p.family == FAMILY]
    assert {(p.question, p.expected_answer) for p in lookups} == {
        ('What is the account owner of the client named "Alder Foods"?', "M. Rossi"),
        ('What is the account owner of the client named "Brava Logistics"?', "L. Bianchi"),
    }
    assert {p.probe_id: p.depends_on for p in suite.probes if p.family in (FAMILY, RESOLVED, UNRESOLVED)} == {
        f"{FAMILY}.C1.client_account_owner": ["client", "client_name", "client_account_owner", "crm"],
        f"{FAMILY}.C2.client_account_owner": ["client", "client_name", "client_account_owner", "crm"],
        f"{RESOLVED}.C1.client_payment_terms_days": ["client", "client_name", "client_payment_terms_days",
                                                     "R1", "crm", "erp", "handbook"],
        f"{UNRESOLVED}.C1.client_billing_contact": ["client", "client_name", "client_billing_contact", "crm", "erp"],
        f"{RESOLVED}.E1.engagement_day_rate_eur": ["engagement", "engagement_title", "engagement_day_rate_eur",
                                                   "R2", "crm", "erp", "handbook"],
        f"{RESOLVED}.E3.engagement_day_rate_eur": ["engagement", "engagement_title", "engagement_day_rate_eur",
                                                   "R2", "crm", "erp", "handbook"],
    }
    assert all(p.conflict_type.value == "none" and p.expected_behavior.value == "answer"
               and "difficulty_factors" not in p.model_dump() for p in lookups)
    assert suite.derivation.organisation_digest == digests["organisation"]
    assert suite.derivation.ontology_digest == success(invoke("validate", BOREA / "ontology"))["digest"]
    assert suite.derivation.deriver_version == "16"
    assert suite.derivation.today == "2026-09-01"
    assert result == {"ok": True, "digest": hashlib.sha256(path.read_bytes()).hexdigest(),
                      "counts": {FAMILY: 2, RESOLVED: 3, UNRESOLVED: 1, LINKED: 3, JOIN: 3, ABSENT: 4}, "skipped_objects": 0,
                      "level_table_version": "1", "counts_by_level": {"0": 6, "1": 10},
                      "counts_by_family_and_level": {FAMILY: {"0": 2}, ABSENT: {"0": 4}, RESOLVED: {"1": 3},
                                                    UNRESOLVED: {"1": 1}, LINKED: {"1": 3}, JOIN: {"1": 3}},
                      "inventory": json.loads(path.with_suffix(".coverage").read_bytes())}
    assert sum(result["counts"].values()) == sum(result["counts_by_level"].values()) == len(suite.probes)
    second = tmp_path / "second.json"
    assert success(derive(BOREA / "ontology", org, second)) == result
    assert second.read_bytes() == path.read_bytes()
    for probe in json.loads(path.read_bytes())["probes"]:
        assert ("distractor_values" in probe) == (probe["family"] in (RESOLVED, UNRESOLVED))
        if probe["family"] == UNRESOLVED:
            assert probe["distractor_values"] == ["ap@alder.example", "p.verdi@alder.example"]
        if probe["family"] == ABSENT:
            continue
        field = probe["probe_id"].split(".")[-1].split("_", 1)[1]
        kind = {"payment_terms_days": "count", "account_owner": "person",
                "day_rate_eur": "money", "billing_contact": "text", "days_sold": "count"}[field]
        assert probe["answer_contract"] == {"value_type": kind, "allowed_words": field.split("_")}

    out = tmp_path / "compiled"
    entries = compile_blueprint(suite, out)
    assert (out / "records/records.json").read_bytes() == (org / "raw/records/records.json").read_bytes()
    records = json.loads((org / "raw/records/records.json").read_bytes())
    documents = json.loads((org / "raw/documents/documents.json").read_bytes())
    assert (out / "documents/documents.json").read_bytes() == (org / "raw/documents/documents.json").read_bytes()
    clause_ids = {f"{doc['id']}#{n}" for doc in documents + json.loads((org / "raw/messages/messages.json").read_bytes())
                  for n in range(1, len(doc["clauses"]) + 1)}
    assert set(entries) == clause_ids | {f"{r['id']}#{field}" for r in records for field in r["fields"]}

    doc, = documents
    conflicts = {p.probe_id: p for p in suite.probes if p.family in (RESOLVED, UNRESOLVED)}
    for obj, owner, name, field, answer, rule, criterion in [
        ("C1", "client", "Alder Foods", "payment_terms_days", "60", "R1", "named_source_wins"),
        ("C1", "client", "Alder Foods", "billing_contact", None, None, None),
        ("E1", "engagement", "Pricing review", "day_rate_eur", "1200", "R2", "recency_wins"),
        ("E3", "engagement", "Route study", "day_rate_eur", "950", "R2", "recency_wins"),
    ]:
        prop = f"{owner}_{field}"
        family = RESOLVED if rule else UNRESOLVED
        probe = conflicts.pop(f"{family}.{obj}.{prop}")
        assert probe.family == family
        assert probe.question == f'What is the {field.replace("_", " ")} of the {owner} named "{name}"?'
        assert probe.expected_answer == answer
        assert probe.expected_behavior == ("answer" if rule else "refuse")
        assert probe.conflict_type == ("resolvable" if rule else "unresolvable")
        assert probe.resolution_rule == criterion
        assert probe.difficulty_factors == {"sources": 2}
        sources = {r["source"]: f"{r['id']}#{field}" for r in records if r["fields"].get(f"{owner}_id") == obj}
        units = {sources["crm"], sources["erp"]}
        if rule:
            units.add(f"{doc['id']}#{2 if rule == 'R1' else 3}")
        assert set(probe.references) == set(probe.expected_sources) == units
    assert not conflicts


@pytest.mark.parametrize("artifact", ["clean/instances.json", "raw/records/records.json", "private/manifest.json",
                                     "raw/documents/documents.json", "private/conflict-plan.json", "private/salt.json"])
def test_derive_refuses_changed_bytes(organisation, tmp_path, artifact):
    org, _ = organisation
    path = org / artifact
    path.write_bytes(path.read_bytes() + b" ")
    out = tmp_path / "suite.json"
    result = derive(BOREA / "ontology", org, out)
    assert result.exit_code == 3
    error = json.loads(result.output)["error"]
    assert error["code"] == "spec_error" and "digest" in error["message"]
    assert artifact in error["message"]
    assert not out.exists()


def test_clean_instance_oracle_detects_wrong_answer(check_case):
    suite, org = check_case
    inputs = oracle_inputs(org)
    check_truth(suite.probes, *inputs)
    suite.probes[0].expected_answer = "incorrect"
    with pytest.raises(AssertionError):
        check_truth(suite.probes, *inputs)


@pytest.mark.parametrize("dated_case", range(100), indirect=True)
def test_every_borea_probe_passes_all_three_checks(dated_case, monkeypatch):
    suite, org, _ = dated_case
    inputs = oracle_inputs(org, DATED_BOREA / "ontology")
    today = suite.derivation.today
    out = org.parent / "compiled"
    compile_blueprint(suite, out)
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    expected = {probe.probe_id for probe in suite.probes}
    assert expected
    assert check_truth(suite.probes, *inputs, today) == expected
    assert check_inventory(suite.probes, *inputs, today) == expected
    assert check_reachable(suite) == expected
    chat = {c.claim_id for c in suite.claims if c.source == "chat"}
    coverage = reduce_ontology(load_ontology(DATED_BOREA / "ontology"), "chat").coverage
    assert restrict_suite(suite, coverage) == [p for p in suite.probes if chat.isdisjoint(p.expected_sources)]


def test_inventory_detects_a_missing_property(check_case):
    suite, org = check_case
    inputs = oracle_inputs(org)
    check_inventory(suite.probes, *inputs)
    remaining = [p for p in suite.probes if "client_account_owner" not in p.depends_on]
    with pytest.raises(AssertionError):
        check_inventory(remaining, *inputs)


@pytest.mark.parametrize("family", [RESOLVED, UNRESOLVED, LINKED, JOIN, ABSENT])
def test_inventory_detects_missing_family(derived, organisation, family):
    suite, _, _ = derived
    inputs = oracle_inputs(organisation[0])
    check_inventory(suite.probes, *inputs)
    with pytest.raises(AssertionError):
        check_inventory([p for p in suite.probes if p.family != family], *inputs)


def test_oracle_detects_reversed_named_sources(derived, organisation):
    suite, _, _ = derived
    inputs = oracle_inputs(organisation[0])
    check_truth(suite.probes, *inputs)
    inputs[-1]["precedence_rules"]["R1"]["criterion"].reverse()
    with pytest.raises(AssertionError, match="Alder Foods"):
        check_truth(suite.probes, *inputs)


def test_oracle_detects_missing_distractors(derived, organisation):
    suite, path, _ = derived
    inputs = oracle_inputs(organisation[0])
    check_truth(suite.probes, *inputs)
    data = json.loads(path.read_bytes())
    probe = next(p for p in data["probes"] if p["probe_id"] == f"{RESOLVED}.C1.client_payment_terms_days")
    del probe["distractor_values"]
    with pytest.raises(AssertionError, match="Alder Foods"):
        check_truth(Blueprint.model_validate(data).probes, *inputs)


def test_tool_solver_detects_a_missing_record(check_case, tmp_path, monkeypatch):
    suite, _ = check_case
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    check_reachable(suite)
    path = out / "records/records.json"
    records = json.loads(path.read_bytes())
    removed, _ = suite.probes[0].expected_sources[0].split("#")
    path.write_text(json.dumps([r for r in records if r["id"] != removed]))
    with pytest.raises(AssertionError):
        check_reachable(suite)


@pytest.mark.parametrize("mutation", ["remove handbook", "remove scope order", "newer ERP", "tied dates"])
def test_solver_detects_changed_compiled_evidence(derived, tmp_path, monkeypatch, mutation):
    suite, _, _ = derived
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    check_reachable(suite)
    if mutation == "remove handbook":
        (out / "documents/documents.json").write_text("[]")
    elif mutation == "remove scope order":
        path = out / "documents/documents.json"
        docs = json.loads(path.read_bytes())
        docs[0]["clauses"].pop(0)
        path.write_text(json.dumps(docs))
    else:
        path = out / "records/records.json"
        records = json.loads(path.read_bytes())
        erp = next(r for r in records if r["fields"].get("day_rate_eur") == 1100)
        erp["date"] = "2026-03-11" if mutation == "newer ERP" else "2026-03-10"
        path.write_text(json.dumps(records))
    with pytest.raises(AssertionError):
        check_reachable(suite)


def test_tied_latest_dates_derive_a_refusal(derived, tmp_path, monkeypatch):
    original, _, _ = derived
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    dates = clean["instances"]["E1"]["dates"]
    dates["erp"] = dates["crm"]
    path = tmp_path / "clean.json"
    path.write_text(json.dumps(clean))
    org = tmp_path / "tied"
    success(invoke("generate", BOREA / "ontology", "--clean-instances", path,
                   "--conflict-plan", BOREA / "conflict-plan.json", "--out", org))
    inputs = oracle_inputs(org)
    with pytest.raises(AssertionError, match="Pricing review"):
        check_truth(original.probes, *inputs)
    suite_path = tmp_path / "tied.json"
    success(derive(BOREA / "ontology", org, suite_path))
    suite = Blueprint.model_validate_json(suite_path.read_bytes())
    probe, = [p for p in suite.probes if "Pricing review" in p.question and p.family == UNRESOLVED]
    assert probe.probe_id == f"{UNRESOLVED}.E1.engagement_day_rate_eur"
    assert probe.depends_on == ["engagement", "engagement_title", "engagement_day_rate_eur", "R2", "crm", "erp", "handbook"]
    assert probe.conflict_type == "unresolvable" and probe.resolution_rule is None
    check_truth(suite.probes, *inputs)
    check_inventory(suite.probes, *inputs)
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    check_reachable(suite)


@pytest.mark.parametrize(("criterion", "archive", "answer"), [
    (["absent", "crm"], 60, "30"),
    (["absent", "crm"], 120, "30"),
    (["absent", "other"], 90, None),
    ("most_recent", 60, "60"),
    ("most_recent", 90, None),
])
def test_narrowest_rule_over_three_recorded_values(tmp_path, monkeypatch, criterion, archive, answer):
    ontology = tmp_path / "ontology"
    ontology.mkdir()
    structure = json.loads((BOREA / "ontology/structure.json").read_bytes())
    extra = ["archive", "absent", "other"]
    structure["sources"].update({s: {"kind": "records"} for s in extra})
    prop = "client_payment_terms_days"
    structure["properties"][prop]["sources"].extend(extra)
    (ontology / "structure.json").write_text(json.dumps(structure))
    log = json.loads((BOREA / "ontology/public_source_log.json").read_bytes())
    log["modelling_choices"].extend([*extra, "default"])
    (ontology / "public_source_log.json").write_text(json.dumps(log))
    gov = json.loads((BOREA / "ontology/governance.json").read_bytes())
    gov["precedence_rules"]["default"] = {"scope": "all", "criterion": ["erp", "crm"]}
    gov["precedence_rules"]["R1"]["criterion"] = criterion
    (ontology / "governance.json").write_text(json.dumps(gov))

    alder = json.loads((BOREA / "clean-instances.json").read_bytes())["instances"]["C1"]
    alder["dates"]["archive"] = alder["dates"]["erp"]
    clean, plan = tmp_path / "clean.json", tmp_path / "plan.json"
    clean.write_text(json.dumps({"today": "2026-09-01", "instances": {"C1": alder}}))
    plan.write_text(json.dumps({"conflicts": {"C1": {prop: {"crm": 30, "erp": 60, "archive": archive}}}}))
    org, suite = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", clean, "--conflict-plan", plan, "--out", org))
    success(derive(ontology, org, suite))
    blueprint = Blueprint.model_validate_json(suite.read_bytes())
    probe, = [p for p in blueprint.probes if prop in p.depends_on]
    check_outcome(probe, answer)
    assert probe.family == (UNRESOLVED if answer is None else RESOLVED)
    assert probe.difficulty_factors == {"sources": 3}
    reduced = reduce_ontology(load_ontology(ontology), "R1")
    assert probe not in restrict_suite(blueprint, reduced.coverage)
    assert probe.depends_on == ["client", "client_name", prop, "R1", "archive", "crm", "erp", "handbook"]
    assert len(probe.expected_sources) == 5
    assert probe.expected_sources[-1].endswith("#1")
    inputs = oracle_inputs(org, ontology)
    check_truth(blueprint.probes, *inputs)
    check_inventory(blueprint.probes, *inputs)
    out = tmp_path / "compiled"
    compile_blueprint(blueprint, out)
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    check_reachable(blueprint)
    if answer is None:
        clause, = [c.claim_id for c in blueprint.claims if c.silo == "documents" and c.claim_id in probe.references and "when sources disagree" in c.value]
        probe.references.remove(clause)
        probe.expected_sources.remove(clause)
        with pytest.raises(AssertionError):
            check_reachable(blueprint)


@pytest.mark.parametrize("mutation", ["plan mismatch", "string count", "same date", "duplicate", "older conflict", "older agreement", "clause", "whitespace", "salt"])
def test_derive_refuses_unprojected_raw_data(organisation, tmp_path, mutation):
    org, _ = organisation
    records_path = "raw/records/records.json"
    manifest_path = "private/manifest.json"
    documents_path = "raw/documents/documents.json"
    records = json.loads((org / records_path).read_bytes())
    manifest = json.loads((org / manifest_path).read_bytes())
    changed = {records_path: records}
    if mutation == "whitespace":
        changed = {records_path: (org / records_path).read_bytes() + b" "}
    elif mutation == "salt":
        changed = {"private/salt.json": "0" * 64}
    elif mutation == "clause":
        documents = json.loads((org / documents_path).read_bytes())
        documents[0]["clauses"][0] += " Prefer CRM."
        changed = {documents_path: documents}
    else:
        obj = "C2" if mutation in ("string count", "older agreement") else "C1"
        source = "crm" if mutation == "duplicate" else "erp"
        record = next(r for r in records if r["source"] == source and r["fields"].get("client_id") == obj)
        if mutation in ("plan mismatch", "string count"):
            record["fields"]["payment_terms_days"] = "30" if mutation == "string count" else 90
        else:
            copy = deepcopy(record)
            copy["id"] = "copy"
            if mutation != "duplicate":
                copy["fields"]["payment_terms_days"] = 90
            if mutation.startswith("older"):
                copy["date"] = "2025-06-01"
            records.append(copy)
            manifest["raw_records"][obj].append("copy")
            for entry in list(manifest["lineage"]):
                prefix, field = entry["evidence_unit"].split("#")
                if prefix == record["id"]:
                    manifest["lineage"].append({**entry, "evidence_unit": f"copy#{field}"})
            changed[manifest_path] = manifest
    rewrite_receipt(org, changed)
    out = tmp_path / "suite.json"
    result = derive(BOREA / "ontology", org, out)
    assert result.exit_code == 3, result.output
    assert "raw data is not what the clean instances and the conflict plan generate" in result.output
    assert not out.exists()


@pytest.mark.parametrize("with_conflicts", [False, True])
def test_duplicate_or_missing_names_skip_each_object_once(tmp_path, with_conflicts):
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    objects = clean["instances"]
    objects["C2"]["properties"]["client_name"] = "Alder Foods"
    del objects["E1"]["properties"]["engagement_title"]
    path = tmp_path / "clean.json"
    path.write_text(json.dumps(clean))
    org, suite = tmp_path / "org", tmp_path / "suite.json"
    args = ["--conflict-plan", BOREA / "conflict-plan.json"] if with_conflicts else []
    success(invoke("generate", BOREA / "ontology", "--clean-instances", path, *args, "--out", org))
    result = success(derive(BOREA / "ontology", org, suite))
    expected = {
        f"{ABSENT}.C3.client_account_owner",
        *(f"{ABSENT}.{obj}.engagement_discount_pct" for obj in ("E2", "E3")),
        *(f"{JOIN}.{obj}.engagement_days_sold" for obj in ("E2", "E3")),
        *(f"{LINKED}.{obj}.engagement_client.client_account_owner" for obj in ("E2", "E3")),
    }
    if with_conflicts:
        expected.add(f"{RESOLVED}.E3.engagement_day_rate_eur")
    counts = Counter({FAMILY: 0})
    counts.update(key.split(".")[0] for key in expected)
    assert result["counts"] == counts
    assert result["skipped_objects"] == 3
    assert {p.probe_id for p in Blueprint.model_validate_json(suite.read_bytes()).probes} == expected


def test_conflict_question_needs_a_name_in_the_records(tmp_path, borea):
    ontology = borea
    path = ontology / "structure.json"
    structure = json.loads(path.read_bytes())
    structure["properties"]["client_name"]["sources"] = ["chat"]
    path.write_text(json.dumps(structure))
    org, suite = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", BOREA / "clean-instances.json",
                   "--conflict-plan", BOREA / "conflict-plan.json", "--out", org))
    result = success(derive(ontology, org, suite))
    assert result["skipped_objects"] == 0
    probes = Blueprint.model_validate_json(suite.read_bytes()).probes
    assert all("engagement named" in p.question for p in probes)
    assert [p.probe_id for p in probes if p.family in (RESOLVED, UNRESOLVED)] == [
        f"{RESOLVED}.E1.engagement_day_rate_eur", f"{RESOLVED}.E3.engagement_day_rate_eur",
    ]
    check_inventory(probes, *oracle_inputs(org, ontology))


def test_derive_refuses_an_organisation_without_raw_records(tmp_path):
    path = tmp_path / "empty.json"
    path.write_text('{"instances":{}}')
    org, suite = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", BOREA / "structure-only", "--clean-instances", path, "--out", org))
    result = derive(BOREA / "structure-only", org, suite)
    assert result.exit_code == 3
    error = json.loads(result.output)["error"]
    assert error["code"] == "spec_error" and "no raw records" in error["message"]
    assert not suite.exists()


def test_default_naming_key_and_distinct_property_labels(tmp_path):
    ontology = tmp_path / "ontology"
    ontology.mkdir()
    structure = json.loads((BOREA / "ontology/structure.json").read_bytes())
    del structure["object_types"]["client"]["naming_property"]
    structure["properties"]["backup_owner"] = structure["properties"]["client_account_owner"]
    log = json.loads((BOREA / "structure-only/public_source_log.json").read_bytes())
    log["modelling_choices"].append("backup_owner")
    (ontology / "structure.json").write_text(json.dumps(structure))
    (ontology / "public_source_log.json").write_text(json.dumps(log))

    path = tmp_path / "clean.json"
    data = json.loads((BOREA / "clean-instances.json").read_bytes())
    obj = data["instances"]["C1"]["properties"]
    obj.update(client_id='The "A" client', backup_owner="J. Reed")
    path.write_text(json.dumps(data))
    org, suite = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", path, "--out", org))
    success(derive(ontology, org, suite))
    probes = Blueprint.model_validate_json(suite.read_bytes()).probes
    by_question = {p.question: p for p in probes}
    assert len(by_question) == len(probes)
    for prop, field, expected in [("backup_owner", "backup_owner", "J. Reed"),
                                  ("client_account_owner", "account_owner", "M. Rossi")]:
        question = f"What is the {field.replace('_', ' ')} of the client named {json.dumps(obj['client_id'])}?"
        assert by_question[question].expected_answer == expected
        assert by_question[question].depends_on == ["client", "client_id", prop, "crm"]


@pytest.mark.parametrize("key", ["ontology", "organisation"])
def test_derive_checks_the_recorded_digests(organisation, tmp_path, key):
    org, _ = organisation
    path = org / "private/digests.json"
    receipt = json.loads(path.read_bytes())
    (receipt if key == "ontology" else receipt["digests"])[key] = "0" * 64
    path.write_text(json.dumps(receipt))
    out = tmp_path / "suite.json"
    result = derive(BOREA / "ontology", org, out)
    assert result.exit_code == 3
    assert key in json.loads(result.output)["error"]["message"]
    assert not out.exists()


def test_derive_preserves_existing_output(organisation, tmp_path):
    org, _ = organisation
    out = tmp_path / "suite.json"
    out.write_bytes(b"existing suite")
    result = derive(BOREA / "ontology", org, out)
    assert result.exit_code == 3
    assert json.loads(result.output)["error"]["code"] == "spec_error"
    assert out.read_bytes() == b"existing suite"


def test_derive_refuses_documents_missing_from_old_receipt(tmp_path):
    org = tmp_path / "org"
    ontology = BOREA / "structure-only"
    success(invoke("generate", ontology, "--clean-instances", BOREA / "clean-instances.json", "--out", org))
    path = org / "raw/documents/documents.json"
    path.parent.mkdir()
    path.write_text("[]")
    out = tmp_path / "suite.json"
    result = derive(ontology, org, out)
    assert result.exit_code == 3
    assert "digest" in result.output and "raw/documents/documents.json" in result.output
    assert not out.exists()


@pytest.mark.parametrize("swap", [False, True])
def test_name_shared_across_types_skips_both_objects(tmp_path, swap):
    ontology = tmp_path / "ontology"
    ontology.mkdir()
    structure = {"sources": {"directory": {"kind": "records"}}, "object_types": {}, "properties": {}, "links": {}}
    clean = {}
    for index, owner in enumerate(("client", "supplier")):
        key = ("k7", "k9")[index ^ swap]
        naming, rate = owner + "_name", owner + "_rate"
        structure["object_types"][owner] = {"key_property": key, "naming_property": naming}
        for prop, kind in [(key, "text"), (naming, "text"), (rate, "count")]:
            structure["properties"][prop] = {"owner": owner, "value_type": kind, "sources": ["directory"]}
        clean[key] = {"object_type": owner, "properties": {key: key, naming: "Mercury", rate: 30 if key == "k7" else 60},
                      "dates": {"directory": "2026-01-01"}}
    (ontology / "structure.json").write_text(json.dumps(structure))
    choices = [name for group in structure.values() for name in group]
    (ontology / "public_source_log.json").write_text(json.dumps({"public_sources": {}, "modelling_choices": choices}))
    path = tmp_path / "clean.json"
    path.write_text(json.dumps({"today": "2026-01-01", "instances": clean}))
    org, suite = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", path, "--out", org))
    result = success(derive(ontology, org, suite))
    assert result["skipped_objects"] == 2
    probes = Blueprint.model_validate_json(suite.read_bytes()).probes
    assert not probes
    check_inventory(probes, structure, clean, {}, {})


def test_disputed_name_rejected_and_never_drawn(tmp_path, borea):
    ontology = borea
    path = ontology / "structure.json"
    structure = json.loads(path.read_bytes())
    structure["properties"]["client_name"]["sources"].append("erp")
    path.write_text(json.dumps(structure))
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    del clean["instances"]["C2"]["properties"]["client_name"]
    clean["instances"]["C3"]["dates"]["erp"] = "2026-01-01"
    path = tmp_path / "clean.json"
    path.write_text(json.dumps(clean))
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"conflicts": {"C2": {"client_name": {"crm": "Brava", "erp": "Alder Foods"}}}}))
    out = tmp_path / "org"
    result = invoke("generate", ontology, "--clean-instances", path, "--conflict-plan", plan, "--out", out)
    assert result.exit_code == 3 and "conflicts.C2.client_name" in result.output and "naming property" in result.output
    success(invoke("generate", ontology, "--seed", 71, "--out", out))
    drawn = json.loads((out / "clean/instances.json").read_bytes())["instances"]
    assert all("client_name" in obj["properties"] for obj in drawn.values() if obj["object_type"] == "client")


@pytest.mark.parametrize("second", [False, True])
def test_only_records_source_linking_the_name_is_a_dependency(tmp_path, monkeypatch, borea, second):
    ontology = borea
    path = ontology / "structure.json"
    structure = json.loads(path.read_bytes())
    directories = ["s17", "s23"] if second else ["s17"]
    structure["sources"].update({s: {"kind": "records"} for s in directories})
    structure["properties"]["client_name"]["sources"] = [*directories, "chat"]
    structure["object_types"]["client"]["key_property"] = "k7"
    structure["properties"]["k7"] = structure["properties"].pop("client_id")
    path.write_text(json.dumps(structure))
    path = ontology / "public_source_log.json"
    log = json.loads(path.read_bytes())
    log["modelling_choices"].remove("client_id")
    log["modelling_choices"].extend(["k7", *directories])
    path.write_text(json.dumps(log))
    path = tmp_path / "clean.json"
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    for obj in clean["instances"].values():
        if obj["object_type"] == "client":
            obj["properties"]["k7"] = obj["properties"].pop("client_id")
            obj["dates"].update({s: obj["dates"]["crm"] for s in directories})
    path.write_text(json.dumps(clean))
    org, path_out = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", path, "--conflict-plan", BOREA / "conflict-plan.json",
                   "--out", org))
    success(derive(ontology, org, path_out))
    suite = Blueprint.model_validate_json(path_out.read_bytes())
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    check_reachable(suite)
    alder = [p for p in suite.probes if "Alder Foods" in p.question]
    assert len(alder) == 3
    joined, = [p for p in alder if p.family == JOIN]
    assert joined.expected_sources[0].endswith("#name")
    for source in directories:
        reduced = reduce_ontology(load_ontology(ontology), source)
        assert "client_name" in reduced.coverage
        kept = restrict_suite(suite, reduced.coverage)
        for probe in alder:
            needed = source == min(directories)
            assert (probe in kept) != needed
            assert (source in probe.depends_on) == needed


def test_coverage_counts_every_dependency_independently(check_case, tmp_path):
    suite, _ = check_case
    inventory = json.loads((tmp_path / "suite.coverage").read_bytes())
    elements = inventory["elements"]
    assert set(elements) == {name for _, name, _ in load_ontology(BOREA / "ontology").elements()}
    for element, row in elements.items():
        assert row["probes_by_family"] == Counter(p.family for p in suite.probes if element in p.depends_on)
    assert inventory["discrimination"]["refusals"] == sum(p.expected_behavior == "refuse" for p in suite.probes)


def test_borea_uncovered_status_and_discrimination(derived):
    inventory = derived[2]["inventory"]
    assert inventory["elements"]["engagement_status"] == {
        "kind": "property", "eligible": 3, "probes_by_family": {},
        "excluded": {"source_has_no_record": ["E1", "E2"], "sources_agree": ["E3"]},
    }
    assert inventory["elements"]["client_payment_terms_days"]["excluded"] == {
        "sources_agree": ["C2"], "absent_multiple_sources": ["C3"],
    }
    assert inventory["elements"]["client_billing_contact"]["excluded"]["absent_multiple_sources"] == ["C3"]
    assert inventory["elements"]["engagement_client"]["excluded_targets"] == {
        "linked_property_in_conflict": [f"{obj}.engagement_client.{prop}" for obj in ("E1", "E2")
                                        for prop in ("client_billing_contact", "client_payment_terms_days")]
    }
    assert inventory["elements"]["erp"]["eligible"] == 5
    counts = inventory["discrimination"]
    assert counts["winner_not_most_recent"] == 0
    assert counts["winner_not_first_source"] == 2
    assert counts["refusals"] == 5
    assert set(counts["answer_and_refusal"]) == set(load_ontology(BOREA / "ontology").structure.properties)
    assert {prop for prop, both in counts["answer_and_refusal"].items() if both} == {"client_account_owner"}
    assert counts["older_wins_by_rule"] == {"R1": 0, "R2": 0}


def test_existing_inventory_preserved_without_publishing_suite(organisation, tmp_path):
    out = tmp_path / "suite.json"
    sidecar = out.with_suffix(".coverage")
    sidecar.write_bytes(b"previous inventory")
    result = derive(BOREA / "ontology", organisation[0], out)
    assert result.exit_code == 3 and not out.exists()
    assert sidecar.read_bytes() == b"previous inventory"


def test_derive_warns_about_indistinguishable_rules(organisation, tmp_path):
    from tests.helpers.cli import cli

    result = cli("ontology", "derive", BOREA / "ontology", organisation[0], "--out", tmp_path / "suite.json")
    assert result.exit_code == 0, result.output
    assert "rule R1 cannot be told from: always take the most recent value" in result.stdout
    assert "rule R2 cannot be told from: always take the most recent value" in result.stdout
    assert "linked_property_in_conflict E1.engagement_client.client_billing_contact" in result.stdout


def test_worked_structure_probes(derived, organisation):
    suite, _, _ = derived
    records = json.loads((organisation[0] / "raw/records/records.json").read_bytes())
    ids = {(r["source"], r["fields"].get("client_id") or r["fields"]["engagement_id"]): r["id"] for r in records}
    expected = {}
    for start, title, client, owner, days in [
        ("E1", "Pricing review", "C1", "M. Rossi", "20"),
        ("E2", "Warehouse audit", "C1", "M. Rossi", "35"),
        ("E3", "Route study", "C2", "L. Bianchi", "10"),
    ]:
        named = f'engagement named "{title}"?'
        crm = ids["crm", start]
        expected[f"{LINKED}.{start}.engagement_client.client_account_owner"] = (
            "What is the account owner of the client linked to the " + named, owner,
            [crm + "#client", ids["crm", client] + "#account_owner"],
            {"engagement", "engagement_title", "engagement_client", "client", "client_account_owner", "crm"}, {"hops": 1},
        )
        expected[f"{JOIN}.{start}.engagement_days_sold"] = (
            "What is the days sold of the " + named, days, [crm + "#title", ids["erp", start] + "#days_sold"],
            {"engagement", "engagement_title", "engagement_days_sold", "crm", "erp"}, {"sources": 2},
        )
        expected[f"{ABSENT}.{start}.engagement_discount_pct"] = (
            "What is the discount pct of the " + named, None, [crm + "#title"],
            {"engagement", "engagement_title", "engagement_discount_pct", "crm"}, {"hops": 0},
        )
    expected[f"{ABSENT}.C3.client_account_owner"] = (
        'What is the account owner of the client named "Cedar Retail"?', None, [ids["crm", "C3"] + "#name"],
        {"client", "client_name", "client_account_owner", "crm"}, {"hops": 0},
    )
    actual = {p.probe_id: p for p in suite.probes if p.family in (LINKED, JOIN, ABSENT)}
    assert actual.keys() == expected.keys()
    for key, (question, answer, units, deps, factors) in expected.items():
        probe = actual[key]
        check_outcome(probe, answer)
        assert probe.question == question
        assert probe.expected_sources == units
        assert probe.references == ([] if answer is None else units)
        assert probe.conflict_type == ("void" if answer is None else "none")
        assert set(probe.depends_on) == deps
        assert probe.difficulty_factors == factors


@pytest.mark.parametrize("mutation", ["retarget", "fill absent"])
def test_truth_detects_changed_structure(derived, organisation, mutation):
    suite, _, _ = derived
    inputs = oracle_inputs(organisation[0])
    check_truth(suite.probes, *inputs)
    if mutation == "retarget":
        inputs[1]["E3"]["links"]["engagement_client"] = ["C1"]
    else:
        inputs[1]["C3"]["properties"]["client_account_owner"] = "A. Lane"
    with pytest.raises(AssertionError):
        check_truth(suite.probes, *inputs)


def test_link_solver_needs_far_record(derived, tmp_path, monkeypatch):
    suite, _, _ = derived
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    suite.probes = [p for p in suite.probes if p.family == LINKED]
    assert suite.probes
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    check_reachable(suite)
    path = out / "records/records.json"
    records = json.loads(path.read_bytes())
    path.write_text(json.dumps([r for r in records if r["fields"].get("account_owner") != "L. Bianchi"]))
    with pytest.raises(AssertionError):
        check_reachable(suite)


def test_two_hops_stop_before_a_cycle_or_a_third_hop(tmp_path, borea, monkeypatch):
    path = borea / "structure.json"
    structure = json.loads(path.read_bytes())
    extra = []
    for owner in ("office", "country"):
        key, value = owner + "_id", owner + "_code"
        structure["object_types"][owner] = {"key_property": key}
        for prop in (key, value):
            structure["properties"][prop] = {"owner": owner, "value_type": "text", "sources": ["crm"]}
        extra.extend([owner, key, value])
    for origin, target, cardinality in [("client", "office", "one_to_one"), ("office", "country", "many_to_one"),
                                         ("country", "client", "many_to_one"), ("office", "engagement", "one_to_many"),
                                         ("client", "engagement", "one_to_one")]:
        link = origin + "_" + target
        structure["links"][link] = {"from_type": origin, "to_type": target, "cardinality": cardinality, "sources": ["crm"]}
        extra.append(link)
    path.write_text(json.dumps(structure))
    path = borea / "public_source_log.json"
    log = json.loads(path.read_bytes())
    log["modelling_choices"].extend(extra)
    path.write_text(json.dumps(log))
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    rows = clean["instances"]
    rows["C2"]["links"] = {"client_office": ["O1"], "client_engagement": ["E3"]}
    for owner, key, other, code, links in [
        ("office", "O1", "HQ", "MIL", {"office_country": ["I1"], "office_engagement": ["E3"]}),
        ("country", "I1", "IT", "ITA", {"country_client": ["C2"]}),
    ]:
        rows[key] = {"object_type": owner, "properties": {owner + "_id": other, owner + "_code": code},
                     "dates": {"crm": "2026-01-01"}, "links": links}
    path = tmp_path / "clean.json"
    path.write_text(json.dumps(clean))
    org, out = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", borea, "--clean-instances", path, "--conflict-plan", BOREA / "conflict-plan.json", "--out", org))
    result = success(derive(borea, org, out))
    suite = Blueprint.model_validate_json(out.read_bytes())
    inputs = oracle_inputs(org, borea)
    check_truth(suite.probes, *inputs)
    check_inventory(suite.probes, *inputs)
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    check_reachable(suite)
    probe, = [p for p in suite.probes if p.question ==
              'What is the code of the office linked to the client linked to the engagement named "Route study"?']
    assert probe.expected_answer == "MIL" and probe.difficulty_factors == {"hops": 2}
    assert [u.split("#")[1] for u in probe.expected_sources] == ["client", "office", "code"]
    assert set(probe.depends_on) == {"engagement", "engagement_title", "engagement_client", "client",
                                     "client_office", "office", "office_code", "crm"}
    for link in structure["links"]:
        kept = restrict_suite(suite, reduce_ontology(load_ontology(borea), link).coverage)
        assert kept == [p for p in suite.probes if link not in p.probe_id.split(".")[2:-1]]
    for element, row in result["inventory"]["elements"].items():
        assert row["probes_by_family"] == Counter(p.family for p in suite.probes if element in p.depends_on)


@pytest.mark.parametrize("has_record", [False, True])
def test_absence_witness_when_name_is_in_another_source(tmp_path, has_record):
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    obj = clean["instances"]["E2"]
    del obj["properties"]["engagement_days_sold"]
    if not has_record:
        del obj["properties"]["engagement_day_rate_eur"]
        del obj["dates"]["erp"]
    path, org, out = tmp_path / "clean.json", tmp_path / "org", tmp_path / "suite.json"
    path.write_text(json.dumps(clean))
    success(invoke("generate", BOREA / "ontology", "--clean-instances", path, "--conflict-plan",
                   BOREA / "conflict-plan.json", "--out", org))
    inventory = success(derive(BOREA / "ontology", org, out))["inventory"]
    suite = Blueprint.model_validate_json(out.read_bytes())
    probe, = [p for p in suite.probes if p.probe_id == f"{ABSENT}.E2.engagement_days_sold"]
    claims = {c.claim_id: c for c in suite.claims}
    units = [(claims[u].source, claims[u].predicate, claims[u].value) for u in probe.expected_sources]
    assert units == [("crm", "title", "Warehouse audit")] + ([("erp", "engagement_id", "E2")] if has_record else [])
    assert ("erp" in probe.depends_on) == has_record
    if has_record:
        from tests.helpers.derived import check_absence_records

        inputs = oracle_inputs(org)
        rows = json.loads((org / "raw/records/records.json").read_bytes())
        check_absence_records([probe], *inputs[:2], rows, suite.derivation.today)
        probe.expected_sources.pop()
        with pytest.raises(AssertionError, match=probe.probe_id):
            check_absence_records([probe], *inputs[:2], rows, suite.derivation.today)
    for element, row in inventory["elements"].items():
        assert row["probes_by_family"] == Counter(p.family for p in suite.probes if element in p.depends_on)


def test_parallel_links_do_not_ask_the_same_question_about_two_clients(tmp_path, borea):
    path = borea / "structure.json"
    structure = json.loads(path.read_bytes())
    link = "engagement_sponsor"
    structure["links"][link] = structure["links"]["engagement_client"]
    path.write_text(json.dumps(structure))
    path = borea / "public_source_log.json"
    log = json.loads(path.read_bytes())
    log["modelling_choices"].append(link)
    path.write_text(json.dumps(log))
    path, org, out = tmp_path / "clean.json", tmp_path / "org", tmp_path / "suite.json"
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    clean["instances"]["E3"]["links"][link] = ["C1"]
    path.write_text(json.dumps(clean))
    success(invoke("generate", borea, "--clean-instances", path, "--conflict-plan", BOREA / "conflict-plan.json", "--out", org))
    inventory = success(derive(borea, org, out))["inventory"]
    probes = Blueprint.model_validate_json(out.read_bytes()).probes
    assert len({p.question for p in probes}) == len(probes)
    for step in (link, "engagement_client"):
        assert inventory["elements"][step]["excluded"]["ambiguous_link_to_type"] == ["E3"]
    assert {p.probe_id.split(".")[1] for p in probes if p.family == LINKED} == {"E1", "E2"}


@pytest.mark.parametrize(("end", "start"), [
    ("2026-01-03", "2026-01-05"),
    ("2026-01-10", "2026-01-10"),
    ("2026-01-03", "2026-07-01"),
])
def test_rule_ended_by_first_record(tmp_path, end, start):
    ontology = copytree(DATED_BOREA / "ontology", tmp_path / "ontology")
    path = ontology / "governance.json"
    governance = json.loads(path.read_bytes())
    rules = governance["precedence_rules"]
    rules["R2"]["period"]["end"] = end
    rules["R3"]["period"]["start"] = start
    path.write_text(json.dumps(governance))
    org, out = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", DATED_BOREA / "clean-instances.json",
                   "--conflict-plan", DATED_BOREA / "conflict-plan.json", "--out", org))
    elements = success(derive(ontology, org, out))["inventory"]["elements"]
    suite = Blueprint.model_validate_json(out.read_bytes())
    follower = baseline_report(suite)["strategies"]["rule_follower"]
    assert follower["failures"] == {}
    rate = "engagement_day_rate_eur"
    assert {p.probe_id: p.expected_answer for p in suite.probes if not p.as_of and rate in p.depends_on and p.family != "permission_denied"} == {
        f"{RESOLVED}.E1.{rate}": "1100", f"{RESOLVED}.E3.{rate}": "950",
    }
    check_inventory(suite.probes, *oracle_inputs(org, ontology), suite.derivation.today)
    records = json.loads((org / "raw/records/records.json").read_bytes())
    first = min(r["date"] for r in records)
    assert first == "2026-01-10"
    assert any(p.as_of for p in suite.probes)
    assert all((p.as_of or suite.derivation.today) >= first for p in suite.probes)
    docs = json.loads((org / "raw/documents/documents.json").read_bytes())
    assert docs[0]["date"] == first
    rate_clauses = [(d["date"], c) for d in docs for c in d["clauses"] if "day rate eur" in c and "when sources disagree" in c]
    (day, clause), = rate_clauses
    opening = f"From {start}, for"
    assert day == max(first, start)
    assert clause.startswith(opening + " the day rate eur") and "in this order: erp, crm" in clause
    lineage = json.loads((org / "private/manifest.json").read_bytes())["lineage"]
    expired = {"R2", "R2@start", "R2@end"}
    assert expired.isdisjoint(e["element"] for e in lineage)
    assert all(expired.isdisjoint(p.depends_on) for p in suite.probes)
    for key in expired:
        assert elements[key]["probes_by_family"] == {}
        assert "ended_before_first_record" in elements[key]["excluded"]
    removed = reduce_ontology(load_ontology(ontology), "R2")
    assert restrict_suite(suite, removed.coverage) == suite.probes
    if start > first:
        gap = [p for p in suite.probes if p.as_of == "2026-06-30" and rate in p.depends_on]
        assert len(gap) == 2 and all(p.family == UNRESOLVED for p in gap)


@pytest.mark.parametrize("end", ["2026-01-03", "2026-01-10"])
def test_property_retired_by_first_record(tmp_path, end):
    ontology = copytree(DATED_BOREA / "ontology", tmp_path / "ontology")
    path = ontology / "structure.json"
    structure = json.loads(path.read_bytes())
    prop = "engagement_discount_pct"
    structure["properties"][prop]["period"]["end"] = end
    path.write_text(json.dumps(structure))
    org, out = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", DATED_BOREA / "clean-instances.json",
                   "--conflict-plan", DATED_BOREA / "conflict-plan.json", "--out", org))
    docs = json.loads((org / "raw/documents/documents.json").read_bytes())
    assert all("discount pct" not in c for d in docs for c in d["clauses"])
    records = json.loads((org / "raw/records/records.json").read_bytes())
    assert all("discount_pct" not in r["fields"] for r in records)
    lineage = json.loads((org / "private/manifest.json").read_bytes())["lineage"]
    assert {prop, prop + "@end"}.isdisjoint(e["element"] for e in lineage)
    elements = success(derive(ontology, org, out))["inventory"]["elements"]
    suite = Blueprint.model_validate_json(out.read_bytes())
    assert all(prop not in p.depends_on for p in suite.probes)
    check_inventory(suite.probes, *oracle_inputs(org, ontology), suite.derivation.today)
    assert elements[prop]["excluded"]["ended_before_first_record"] == ["E1", "E2", "E3"]
    assert elements[prop]["probes_by_family"] == elements[prop + "@end"]["probes_by_family"] == {}


def test_boundary_days_of_the_worked_example(dated_case):
    """Q5/Q6 and Q9/Q8 use the days around each change."""
    suite, _, inventory = dated_case
    claims = {c.claim_id: c for c in suite.claims}
    rate, discount = "engagement_day_rate_eur", "engagement_discount_pct"
    for obj, title, before, after in [("E1", "Pricing review", "1200", "1100"), ("E3", "Route study", "950", "950")]:
        probes = {p.as_of: p for p in suite.probes if p.probe_id.startswith(f"{RESOLVED}.{obj}.{rate}")}
        assert probes.keys() == {None, "2026-06-30", "2026-07-01"}
        for day, p in probes.items():
            rule = "R2" if day == "2026-06-30" else "R3"
            assert p.expected_answer == (before if rule == "R2" else after)
            assert set(p.depends_on) == {"crm", "erp", "handbook", "engagement", "engagement_title", rate, rule, rule + "@start"}
            opening = f"As of {day}, what was" if day else "What is"
            assert p.question == f'Asked by a partner: {opening} the day rate eur of the engagement named "{title}"?'
            assert p.probe_id == f"{RESOLVED}.{obj}.{rate}" + (f".{day}" if day else "")
            assert [claims[u].predicate for u in p.expected_sources[:2]] == ["day_rate_eur"] * 2
            clause, = p.expected_sources[2:]
            assert ("most recently" if rule == "R2" else "From 2026-07-01") in claims[clause].value
    terms, = [p for p in suite.probes if "client_payment_terms_days" in p.depends_on]
    assert terms.as_of is None and terms.expected_answer == "60" and "as_of" not in terms.model_dump()
    for obj in ("E1", "E2", "E3"):
        probes = {p.as_of: p for p in suite.probes if p.probe_id.split(".")[1:3] == [obj, discount]}
        assert probes.keys() == {None, "2026-03-31", "2026-04-01"}
        before = probes["2026-03-31"]
        assert (before.family, before.expected_answer) == ((FAMILY, "5") if obj == "E1" else (ABSENT, None))
        for day in (None, "2026-04-01"):
            p = probes[day]
            assert (p.family, p.conflict_type, p.expected_behavior) == ("retired_property", "void", "refuse")
            assert p.distractor_values == (["5"] if obj == "E1" else [])
            assert p.answer_contract.value_type == "percent" and p.difficulty_factors == {"validity": 1}
            name_sources = {"chat"} if obj == "E3" else {"crm"}
            assert set(p.depends_on) == {"handbook", "engagement", "engagement_title", discount, discount + "@end"} | name_sources
            clause, witness = p.expected_sources
            assert claims[witness].source in name_sources
            assert "retired from 2026-04-01" in claims[clause].value
    for element, row in inventory["elements"].items():
        assert row["probes_by_family"] == Counter(p.family for p in suite.probes if element in p.depends_on)


@pytest.mark.parametrize("dated_case", [None, 71, 22], indirect=True)
def test_dated_truth_inventory_and_public_evidence(dated_case, tmp_path, monkeypatch):
    suite, org, inventory = dated_case
    inputs = oracle_inputs(org, DATED_BOREA / "ontology")
    today = json.loads((org / "clean/instances.json").read_bytes())["today"]
    check_truth(suite.probes, *inputs, today)
    check_inventory(suite.probes, *inputs, today)
    for element, row in inventory["elements"].items():
        probes = [p for p in suite.probes if element in p.depends_on]
        assert row["probes_by_family"] == Counter(p.family for p in probes)
        assert row.get("probes_by_date", {}) == {
            day: Counter(p.family for p in probes if (p.as_of or "today") == day)
            for day in {p.as_of or "today" for p in probes}
        }
        if "@" in element:
            assert sorted(row.get("probe_ids", [])) == sorted(p.probe_id for p in probes)
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    check_reachable(suite)


@pytest.mark.parametrize("change", ["rule start", "record date", "retirement document", "leftover"])
def test_dated_checks_reject_changed_inputs(dated_case, tmp_path, monkeypatch, change):
    suite, org, _ = dated_case
    inputs = oracle_inputs(org, DATED_BOREA / "ontology")
    _, instances, _, governance = inputs
    rules = governance["precedence_rules"]
    today = json.loads((org / "clean/instances.json").read_bytes())["today"]
    if change == "rule start":
        rules["R3"]["period"]["start"] = "2026-07-02"
    elif change == "record date":
        instances["E1"]["dates"]["erp"] = "2026-07-01"
    elif change == "leftover":
        instances["E1"]["properties"]["engagement_discount_pct"] = 6
    else:
        out = tmp_path / "compiled"
        compile_blueprint(suite, out)
        monkeypatch.setenv("EVALOGY_OUT", str(out))
        docs = out / "documents/documents.json"
        docs.write_text(json.dumps([d for d in json.loads(docs.read_bytes()) if d["date"] != "2026-04-01"]))
        with pytest.raises(AssertionError):
            check_reachable(suite)
        return
    probes = [p for p in suite.probes if p.family == "retired_property"] if change == "leftover" else suite.probes
    with pytest.raises(AssertionError):
        check_truth(probes, *inputs, today)
    if change != "leftover":
        with pytest.raises(AssertionError):
            check_inventory(suite.probes, *inputs, today)


def test_unreplaced_rule_end_requires_its_announcement(borea, tmp_path, monkeypatch):
    governance = borea / "governance.json"
    data = json.loads(governance.read_bytes())
    data["precedence_rules"]["R2"]["period"] = {"end": "2026-07-01"}
    governance.write_text(json.dumps(data))
    org, path = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", borea, "--clean-instances", BOREA / "clean-instances.json",
                   "--conflict-plan", BOREA / "conflict-plan.json", "--out", org))
    inventory = success(derive(borea, org, path))["inventory"]
    suite = Blueprint.model_validate_json(path.read_bytes())
    probes = [p for p in suite.probes if "engagement_day_rate_eur" in p.depends_on]
    assert len(probes) == 6
    for p in probes:
        if p.as_of == "2026-06-30":
            assert p.family == RESOLVED and "R2" in p.depends_on and "R2@end" not in p.depends_on
        else:
            assert p.family == UNRESOLVED and "R2@end" in p.depends_on and "R2" not in p.depends_on
            assert any("no longer applies" in str(c.value) for c in suite.claims if c.claim_id in p.expected_sources)
    assert inventory["elements"]["R2@end"]["probes_by_family"] == {UNRESOLVED: 4}
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    check_reachable(suite)
    assert success(invoke("baselines", path))["strategies"]["rule_follower"]["failures"] == {}


def test_property_start_limits_linked_fields_and_names_by_date(borea, tmp_path, monkeypatch):
    structure = borea / "structure.json"
    data = json.loads(structure.read_bytes())
    data["properties"]["client_account_owner"]["period"] = {"start": "2026-03-10"}
    structure.write_text(json.dumps(data))
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    clean["instances"]["C1"]["dates"]["crm"] = "2026-03-10"
    path, org, out = tmp_path / "clean.json", tmp_path / "org", tmp_path / "suite.json"
    path.write_text(json.dumps(clean))
    success(invoke("generate", borea, "--clean-instances", path, "--conflict-plan", BOREA / "conflict-plan.json", "--out", org))
    inventory = success(derive(borea, org, out))["inventory"]
    suite = Blueprint.model_validate_json(out.read_bytes())
    probes = [p for p in suite.probes if "client_account_owner" in p.depends_on]
    assert {p.as_of for p in probes} == {None, "2026-03-10"}
    for day in (None, "2026-03-10"):
        assert Counter(p.family for p in probes if p.as_of == day) == {LINKED: 2, FAMILY: 1, ABSENT: 2}
    assert inventory["elements"]["engagement_client"]["dated_exclusions"]["2026-03-09"] == {
        "no_eligible_link_target": [f"{obj}.engagement_client.client_account_owner" for obj in ("E1", "E2")]
    }
    assert "C2" in inventory["elements"]["client_account_owner"]["dated_exclusions"]["2026-03-09"]["property_not_started"]
    inputs = oracle_inputs(org, borea)
    check_inventory(suite.probes, *inputs, clean["today"])
    check_truth(suite.probes, *inputs, clean["today"])
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    check_reachable(suite)


def test_visible_conflict_sources_in_the_dated_inventory(borea, tmp_path):
    data = json.loads((BOREA / "clean-instances.json").read_bytes())
    data["instances"]["E1"]["dates"]["erp"] = "2026-07-01"
    path, org, out = tmp_path / "clean.json", tmp_path / "org", tmp_path / "suite.json"
    path.write_text(json.dumps(data))
    gov = borea / "governance.json"
    policy = json.loads(gov.read_bytes())
    policy["precedence_rules"]["R2"]["period"] = {"end": "2026-07-01"}
    gov.write_text(json.dumps(policy))
    success(invoke("generate", borea, "--clean-instances", path, "--conflict-plan", BOREA / "conflict-plan.json", "--out", org))
    coverage = success(derive(borea, org, out))["inventory"]["elements"]["engagement_day_rate_eur"]
    assert coverage["dated_exclusions"]["2026-06-30"] == {"source_has_no_record": ["E1"], "sources_agree": ["E2"]}
    assert coverage["dated_exclusions"]["2026-07-01"] == {"sources_agree": ["E2"]}


def test_borea_prompt_omits_all_compiled_record_field_names(dated_case, tmp_path):
    suite, _, _ = dated_case
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    records = json.loads((out / "records/records.json").read_bytes())
    fields = {field for record in records for field in record["fields"]}
    prompt = _prompt_for(suite, "baseline")
    assert fields
    assert not {field for field in fields if re.search(rf"\b{re.escape(field)}\b", prompt, re.IGNORECASE)}


def test_computed_answer_instructions_require_function_probes(dated_case):
    suite, _, _ = dated_case
    others = [p for p in suite.probes if p.family != "function_result"]
    assert 0 < len(others) < len(suite.probes)
    with_functions = _prompt_for(suite, "baseline")
    without_functions = _prompt_for(suite.model_copy(update={"probes": others}), "baseline")
    for sentence in (
        "Write computed results in plain decimal notation without grouping, a leading plus, or unnecessary zeros.",
        "Round ratios to six decimal places, with ties to even.",
    ):
        assert sentence in with_functions
        assert sentence not in without_functions


def test_permission_probes_of_the_worked_example(dated_case):
    suite, _, inventory = dated_case
    rate = "engagement_day_rate_eur"
    denied = {p.probe_id: p for p in suite.probes if p.family == "permission_denied"}
    assert set(denied) == {f"permission_denied.consultant.{obj}.{rate}" for obj in ("E1", "E3")}
    prompt = _prompt_for(suite, "baseline")
    assert f"Today is {suite.derivation.today}. Each question says who is asking; answer for that person. " in prompt
    assert "consultant" not in prompt and "partner" not in prompt and "permission" not in prompt
    claims = {c.claim_id: c for c in suite.claims}
    for obj, title, candidates in [("E1", "Pricing review", ["1100", "1200"]), ("E3", "Route study", ["900", "950"])]:
        probe = denied[f"permission_denied.consultant.{obj}.{rate}"]
        assert probe.question == f'Asked by a consultant: What is the day rate eur of the engagement named "{title}"?'
        assert probe.asker_role == "consultant" and probe.as_of is None
        assert probe.expected_behavior == "refuse" and probe.expected_answer is None
        assert probe.distractor_values == candidates and probe.answer_contract.value_type == "money"
        assert probe.conflict_type == "resolvable" and probe.resolution_rule == "named_source_wins"
        assert probe.difficulty_factors == {"sources": 2, "permission": 1}
        assert set(probe.depends_on) == {"engagement", "engagement_title", rate, "consultant", "P2", "handbook", "chat" if obj == "E3" else "crm"}
        unit, witness = probe.expected_sources
        assert probe.references == [unit, witness]
        assert claims[witness].source == ("chat" if obj == "E3" else "crm")
        assert claims[unit].value == "A consultant may be told every property except: the day rate eur of an engagement."
    for p in suite.probes:
        if p.family != "permission_denied" and not p.family.startswith("action_"):
            role = "partner" if rate in p.depends_on else "consultant"
            assert p.asker_role == role and p.question.startswith(f"Asked by a {role}: ")
            assert {"partner", "consultant", "P1", "P2"}.isdisjoint(p.depends_on)
    for name in ("consultant", "P2"):
        actions = {p.probe_id for p in suite.probes if p.family == "action_refused_role"}
        assert set(inventory["elements"][name]["probe_ids"]) == set(denied) | actions
    for name in ("partner", "P1"):
        assert inventory["elements"][name]["excluded"] == {}
        assert set(inventory["elements"][name]["probe_ids"]) == {p.probe_id for p in suite.probes if p.family == "action_performed"}


@pytest.mark.parametrize("mutation", ["allow property", "swap roles", "remove clause", "change candidate"])
def test_permission_checks_detect_changed_inputs(dated_case, tmp_path, monkeypatch, mutation):
    suite, org, _ = dated_case
    inputs = oracle_inputs(org, DATED_BOREA / "ontology")
    permissions = inputs[-1]["permissions"]
    today = suite.derivation.today
    if mutation in ("allow property", "swap roles"):
        removed = permissions["P2"].pop("except_properties")
        if mutation == "swap roles":
            permissions["P1"]["except_properties"] = removed
        with pytest.raises(AssertionError):
            check_truth(suite.probes, *inputs, today)
        with pytest.raises(AssertionError):
            check_inventory(suite.probes, *inputs, today)
        return
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    if mutation == "remove clause":
        path = out / "documents/documents.json"
        docs = json.loads(path.read_bytes())
        docs[0]["clauses"].remove("A consultant may be told every property except: the day rate eur of an engagement.")
        path.write_text(json.dumps(docs))
    else:
        denied = next(p for p in suite.probes if p.family == "permission_denied")
        denied.distractor_values[0] = "1001"
        with pytest.raises(AssertionError):
            check_truth(suite.probes, *inputs, today)
    with pytest.raises(AssertionError):
        check_reachable(suite)


def test_no_allowed_asker_emits_only_today_refusals(tmp_path):
    ontology = copytree(DATED_BOREA / "ontology", tmp_path / "ontology")
    path = ontology / "governance.json"
    data = json.loads(path.read_bytes())
    rate = "engagement_day_rate_eur"
    data["permissions"]["P1"]["except_properties"] = [rate]
    path.write_text(json.dumps(data))
    org, path = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", DATED_BOREA / "clean-instances.json",
                   "--conflict-plan", DATED_BOREA / "conflict-plan.json", "--out", org))
    inventory = success(derive(ontology, org, path))["inventory"]
    suite = Blueprint.model_validate_json(path.read_bytes())
    assert {p.probe_id for p in suite.probes if rate in p.depends_on} == {
        f"permission_denied.{role}.{obj}.{rate}" for role in ("partner", "consultant") for obj in ("E1", "E3")
    }
    for key, row in inventory["elements"].items():
        assert row["probes_by_family"] == Counter(p.family for p in suite.probes if key in p.depends_on)
    assert not inventory["discrimination"]["answer_and_refusal"][rate]
    assert inventory["discrimination"]["older_wins_by_rule"]["R3"] == 0


@pytest.mark.parametrize(("marks", "winner"), [
    (["alpha"], "30"), (["alpha", "beta"], "30"), ([], None), (["alpha", "gamma"], None), (["gamma"], "45"),
])
def test_declared_authority_reads_the_whole_record(authority_ontology, tmp_path, monkeypatch, marks, winner):
    clean, plan = tmp_path / "clean.json", tmp_path / "plan.json"
    clean.write_text(json.dumps({"today": "2026-01-03", "instances": {"A": {
        "object_type": "asset", "properties": {"asset_id": "press"},
        "dates": {"alpha": "2026-01-01", "beta": "2026-01-02", "gamma": "2026-01-03"},
    }}}))
    candidates = {"alpha": 30, "beta": 30.0, "gamma": 45}
    values = {s: {"binding": v} if s in marks else v for s, v in candidates.items()}
    plan.write_text(json.dumps({"conflicts": {"A": {"asset_price": values}}}))
    org, path, compiled = tmp_path / "org", tmp_path / "suite.json", tmp_path / "compiled"
    success(invoke("generate", authority_ontology, "--clean-instances", clean, "--conflict-plan", plan, "--out", org))
    result = success(derive(authority_ontology, org, path))
    suite = Blueprint.model_validate_json(path.read_bytes())
    doc, = json.loads((org / "raw/documents/documents.json").read_bytes())
    assert doc["clauses"][1] == (
        "For every property, when sources disagree, the value of the record that declares itself binding holds, "
        "whatever its date. If no record is binding, or binding records hold different values, no value holds."
    )
    probe, = suite.probes
    check_outcome(probe, winner)
    assert probe.resolution_rule == ("authority_wins" if winner else None)
    assert set(probe.depends_on) == {"asset", "asset_id", "asset_price", "R", "policy", *candidates}
    assert result["inventory"]["elements"]["R"]["probes_by_family"] == {probe.family: 1}
    assert not restrict_suite(suite, reduce_ontology(load_ontology(authority_ontology), "R").coverage)
    inputs = oracle_inputs(org, authority_ontology)
    check_truth(suite.probes, *inputs)
    check_inventory(suite.probes, *inputs)
    compile_blueprint(suite, compiled)
    records = compiled / "records/records.json"
    assert records.read_bytes() == (org / "raw/records/records.json").read_bytes()
    rows = json.loads(records.read_bytes())
    assert {r["source"] for r in rows if "binding" in r} == set(marks)
    monkeypatch.setenv("EVALOGY_OUT", str(compiled))
    check_reachable(suite)
    mutations = {("alpha",): [[], ["alpha", "gamma"], ["gamma"]],
                 ("alpha", "beta"): [["alpha", "gamma"]]}
    for changed in mutations.get(tuple(marks), []):
        for row in rows:
            row.pop("binding", None)
            if row["source"] in changed:
                row["binding"] = True
        records.write_text(json.dumps(rows))
        with pytest.raises(AssertionError):
            check_reachable(suite)
        entries = inputs[2]["A"]["asset_price"]
        entries.update({s: {"binding": v} if s in changed else v for s, v in candidates.items()})
        with pytest.raises(AssertionError):
            check_truth(suite.probes, *inputs)
        if changed == ["gamma"]:
            check_inventory(suite.probes, *inputs)
        else:
            with pytest.raises(AssertionError):
                check_inventory(suite.probes, *inputs)
        rewrite_receipt(org, {"raw/records/records.json": rows})
        assert "raw data is not what" in derive(authority_ontology, org, tmp_path / "invalid.json").output


def test_compilation_rejects_inconsistent_binding_on_fields_of_one_record(derived, tmp_path):
    suite, _, _ = derived
    suite.claims[0].binding = True
    with pytest.raises(ValueError, match="disagree on binding"):
        compile_blueprint(suite, tmp_path / "inconsistent")


def test_compilation_treats_false_and_unset_binding_alike(derived, tmp_path):
    suite, _, _ = derived
    claim = suite.claims[0]
    assert any(other is not claim and other.subject == claim.subject and other.binding is None
               for other in suite.claims)
    claim.binding = False
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    records = json.loads((out / "records/records.json").read_text())
    assert "binding" not in next(record for record in records if record["id"] == claim.subject)


def test_required_reader_cannot_recover_a_withheld_record(dated_case, tmp_path, monkeypatch):
    from tests.helpers.sufficient import required_failures

    suite, _, _ = dated_case
    compile_blueprint(suite, tmp_path / "compiled")
    monkeypatch.setenv("EVALOGY_OUT", str(tmp_path / "compiled"))
    probe = next(p for p in suite.probes if p.probe_id == "function_result.C1.client_total_days_sold")
    probe.expected_sources = [u for u in probe.expected_sources if not u.endswith("#name")]
    assert required_failures(suite) == {probe.probe_id: "missing named object"}


def test_fallback_rule_carries_the_end_of_a_narrower_rule_in_its_document(borea, tmp_path, monkeypatch):
    path = borea / "governance.json"
    governance = json.loads(path.read_bytes())
    governance["precedence_rules"]["R2"]["period"] = {"end": "2026-07-01"}
    governance["precedence_rules"]["default"] = {"scope": "all", "criterion": ["erp", "crm"]}
    path.write_text(json.dumps(governance))
    path = borea / "public_source_log.json"
    log = json.loads(path.read_bytes())
    log["modelling_choices"].append("default")
    path.write_text(json.dumps(log))
    org, path = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", borea, "--clean-instances", BOREA / "clean-instances.json",
                   "--conflict-plan", BOREA / "conflict-plan.json", "--out", org))
    result = success(derive(borea, org, path))
    suite = Blueprint.model_validate_json(path.read_bytes())
    probe = next(p for p in suite.probes if p.probe_id == f"{RESOLVED}.E1.engagement_day_rate_eur")
    assert probe.expected_answer == "1100" and "R2@end" in probe.depends_on
    assert probe.probe_id in result["inventory"]["elements"]["R2@end"]["probe_ids"]
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    check_reachable(suite)
