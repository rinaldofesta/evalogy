import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path
from shutil import copytree

import pytest
from typer.testing import CliRunner

from tessera.cli import app
from tessera.compiler import compile_blueprint
from tessera.mcp.documents_server import list_documents, read_document
from tessera.mcp.records_server import list_records, read_record
from tessera.models import Blueprint

BOREA = Path(__file__).parent / "fixtures" / "borea"
FAMILY = "lookup_no_link"
RESOLVED = "conflict_resolved"
UNRESOLVED = "conflict_unresolved"


def invoke(*args):
    return CliRunner().invoke(app, ["ontology", *map(str, args), "--json"])


def success(result):
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


@pytest.fixture
def organisation(tmp_path):
    out = tmp_path / "organisation"
    result = success(invoke("generate", BOREA / "ontology", "--clean-instances", BOREA / "clean-instances.json",
                            "--conflict-plan", BOREA / "conflict-plan.json", "--out", out))
    return out, result["digests"]


def derive(ontology, organisation, suite):
    return invoke("derive", ontology, organisation, "--out", suite)


@pytest.fixture
def derived(organisation, tmp_path):
    org, digests = organisation
    path = tmp_path / "suite.json"
    result = success(derive(BOREA / "ontology", org, path))
    return Blueprint.model_validate_json(path.read_bytes()), path, result


def test_worked_example(derived, organisation, tmp_path):
    """Q1, Q3, Q4 and Q5's R2 content are covered; Q2, dated Q5, R3 in Q6 and Q7–Q14 come later."""
    suite, path, result = derived
    org, digests = organisation
    lookups = [p for p in suite.probes if p.family == FAMILY]
    assert {(p.question, p.expected_answer) for p in lookups} == {
        ('What is the account owner of the client named "Alder Foods"?', "M. Rossi"),
        ('What is the account owner of the client named "Brava Logistics"?', "L. Bianchi"),
    }
    assert all(p.family == FAMILY and p.depends_on == ["client", "client_name", "client_account_owner"]
               and p.conflict_type.value == "none" and p.expected_behavior.value == "answer"
               and "difficulty_factors" not in p.model_dump() for p in lookups)
    assert suite.derivation.organisation_digest == digests["organisation"]
    assert suite.derivation.ontology_digest == success(invoke("validate", BOREA / "ontology"))["digest"]
    assert suite.derivation.deriver_version == "2"
    assert result == {"ok": True, "digest": hashlib.sha256(path.read_bytes()).hexdigest(),
                      "counts": {FAMILY: 2, RESOLVED: 3, UNRESOLVED: 1}, "skipped_objects": 0}
    second = tmp_path / "second.json"
    assert success(derive(BOREA / "ontology", org, second)) == result
    assert second.read_bytes() == path.read_bytes()
    for probe in json.loads(path.read_bytes())["probes"]:
        assert ("distractor_values" in probe) == (probe["family"] == RESOLVED)

    out = tmp_path / "compiled"
    entries = compile_blueprint(suite, out)
    assert (out / "records/records.json").read_bytes() == (org / "raw/records/records.json").read_bytes()
    records = json.loads((org / "raw/records/records.json").read_bytes())
    documents = json.loads((org / "raw/documents/documents.json").read_bytes())
    assert (out / "documents/documents.json").read_bytes() == (org / "raw/documents/documents.json").read_bytes()
    clause_ids = {f"{doc['id']}#{n}" for doc in documents for n in range(1, len(doc["clauses"]) + 1)}
    assert set(entries) == clause_ids | {f"{r['id']}#{field}" for r in records for field in r["fields"]}

    doc, = documents
    conflicts = {p.probe_id: p for p in suite.probes if p.family != FAMILY}
    for obj, owner, naming, name, field, answer, rule, criterion in [
        ("C1", "client", "name", "Alder Foods", "payment_terms_days", "60", "R1", "named_source_wins"),
        ("C1", "client", "name", "Alder Foods", "billing_contact", None, None, None),
        ("E1", "engagement", "title", "Pricing review", "day_rate_eur", "1200", "R2", "recency_wins"),
        ("E3", "engagement", "title", "Route study", "day_rate_eur", "950", "R2", "recency_wins"),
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
        assert probe.depends_on == [owner, f"{owner}_{naming}", prop] + ([rule] if rule else [])
        sources = {r["source"]: f"{r['id']}#{field}" for r in records if r["fields"].get(f"{owner}_id") == obj}
        units = {sources["crm"], sources["erp"]}
        if rule:
            units.add(f"{doc['id']}#{1 if rule == 'R1' else 2}")
        assert set(probe.references) == set(probe.expected_sources) == units
    assert not conflicts


@pytest.mark.parametrize("artifact", ["clean/instances.json", "raw/records/records.json", "private/manifest.json",
                                     "raw/documents/documents.json", "private/conflict-plan.json"])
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


def question_parts(question):
    match = re.fullmatch(r'What is the (.+?) of the (.+?) named (".*")\?', question)
    assert match, question
    label, owner, name = match.groups()
    return owner, json.loads(name), label


def oracle_inputs(org, ontology=BOREA / "ontology"):
    structure = json.loads((ontology / "structure.json").read_bytes())
    rules = json.loads((ontology / "governance.json").read_bytes())["precedence_rules"]
    instances = json.loads((org / "clean/instances.json").read_bytes())["instances"]
    plan = json.loads((org / "private/conflict-plan.json").read_bytes())["conflicts"]
    return structure, instances, plan, rules


def oracle_value(owner, prop, values, dates, rules):
    for scope in ({"property": prop}, {"object_type": owner}, "all"):
        for rule in rules.values():
            if rule["scope"] != scope:
                continue
            criterion = rule["criterion"]
            if isinstance(criterion, list):
                return next((values[source] for source in criterion if source in values), None)
            newest = max(dates[source] for source in values)
            candidates = {value for source, value in values.items() if dates[source] == newest}
            return candidates.pop() if len(candidates) == 1 else None
    return None


def check_outcome(probe, value):
    assert probe.expected_answer == (None if value is None else str(value)), probe.question
    assert probe.expected_behavior == ("refuse" if value is None else "answer"), probe.question


def check_truth(probes, structure, instances, plan, rules):
    for probe in probes:
        owner, name, label = question_parts(probe.question)
        naming = structure["object_types"][owner]["naming_property"]
        (identifier, obj), = [(i, obj) for i, obj in instances.items()
                              if obj["object_type"] == owner and obj["properties"].get(naming) == name]
        prop, = [p for p, declaration in structure["properties"].items() if declaration["owner"] == owner
                 and p.removeprefix(owner + "_").replace("_", " ") == label]
        distractors = None
        if prop in obj["properties"]:
            value = obj["properties"][prop]
        else:
            values = plan[identifier][prop]
            value = oracle_value(owner, prop, values, obj["dates"], rules)
            if value is not None:
                distractors = sorted(set(map(str, values.values())) - {str(value)})
        check_outcome(probe, value)
        assert probe.distractor_values == distractors, probe.question


def check_inventory(probes, structure, instances, plan, rules):
    required = set()
    for prop, declaration in structure["properties"].items():
        owner = declaration["owner"]
        obj_type = structure["object_types"][owner]
        naming = obj_type["naming_property"]
        if prop in (naming, obj_type["key_property"]):
            continue
        rows = {i: obj for i, obj in instances.items() if obj["object_type"] == owner}
        for identifier, row in rows.items():
            name = row["properties"].get(naming)
            if name is None or sum(r["properties"].get(naming) == name for r in rows.values()) != 1:
                continue
            if prop in plan.get(identifier, {}):
                if naming != obj_type["key_property"] and not any(
                    structure["sources"][s]["kind"] == "records" for s in structure["properties"][naming]["sources"]
                ):
                    continue
                value = oracle_value(owner, prop, plan[identifier][prop], row["dates"], rules)
                family = UNRESOLVED if value is None else RESOLVED
            else:
                sources = declaration["sources"]
                if prop not in row["properties"] or len(sources) != 1 or structure["sources"][sources[0]]["kind"] != "records":
                    continue
                if naming != obj_type["key_property"] and sources[0] not in structure["properties"][naming]["sources"]:
                    continue
                family = FAMILY
            required.add((owner, name, prop.removeprefix(owner + "_").replace("_", " "), family))
    observed = [(*question_parts(p.question), p.family) for p in probes]
    assert len(observed) == len(set(observed))
    assert set(observed) == required


def read_precedence(clauses, owner, label, records, field):
    article = "an" if owner[0] in "aeiou" else "a"
    for scope in (f"the {label} of {article} {owner}", f"every property of {article} {owner}", "every property"):
        for unit, text in clauses.items():
            prefix = f"For {scope}, "
            if not text.startswith(prefix):
                continue
            criterion = text.removeprefix(prefix)
            if criterion == "the most recently recorded value holds.":
                day = max(r["date"] for r in records.values())
                values = {r["fields"][field] for r in records.values() if r["date"] == day}
                return (values.pop(), unit) if len(values) == 1 else (None, None)
            match = re.fullmatch(r"(.+) is authoritative over (.+)\.", criterion)
            assert match, criterion
            for source in [match[1], *match[2].split(", ")]:
                if source in records:
                    return records[source]["fields"][field], unit
            return None, None
    return None, None


def check_reachable(probes, record_sources=("crm", "erp")):
    records = [json.loads(read_record(identifier)) for source in record_sources
               for identifier in json.loads(list_records(source))]
    documents = [json.loads(read_document(identifier)) for identifier in json.loads(list_documents("handbook"))]
    clauses = {f"{doc['id']}#{n}": text for doc in documents for n, text in enumerate(doc["clauses"], 1)}
    for probe in probes:
        owner, name, label = question_parts(probe.question)
        naming_field = {"client": "name", "engagement": "title"}[owner]
        key = owner + "_id"
        field = label.replace(" ", "_")
        keys = {r["fields"][key] for r in records if key in r["fields"] and r["fields"].get(naming_field) == name}
        assert len(keys) == 1, probe.question
        rows = [r for r in records if r["fields"].get(key) in keys and field in r["fields"]]
        by_source = {r["source"]: r for r in sorted(rows, key=lambda r: r["date"])}
        units = {f"{r['id']}#{field}" for r in by_source.values()}
        values = {r["fields"][field] for r in by_source.values()}
        if len(values) == 1:
            row, = by_source.values()
            assert row["fields"].get(naming_field) == name
            value, = values
        else:
            assert len(values) >= 2, probe.question
            value, clause = read_precedence(clauses, owner, label, by_source, field)
            if clause is not None:
                units.add(clause)
        assert sorted(probe.references) == sorted(probe.expected_sources) == sorted(units)
        check_outcome(probe, value)


@pytest.fixture(params=["authored", 71, 22])
def check_case(request, tmp_path):
    org = tmp_path / "org"
    args = (["--clean-instances", BOREA / "clean-instances.json", "--conflict-plan", BOREA / "conflict-plan.json"]
            if request.param == "authored" else ["--seed", request.param])
    success(invoke("generate", BOREA / "ontology", *args, "--out", org))
    path = tmp_path / "suite.json"
    success(derive(BOREA / "ontology", org, path))
    return Blueprint.model_validate_json(path.read_bytes()), org


def test_clean_instance_oracle_detects_wrong_answer(check_case):
    suite, org = check_case
    inputs = oracle_inputs(org)
    check_truth(suite.probes, *inputs)
    suite.probes[0].expected_answer = "incorrect"
    with pytest.raises(AssertionError):
        check_truth(suite.probes, *inputs)


def test_inventory_detects_a_missing_property(check_case):
    suite, org = check_case
    inputs = oracle_inputs(org)
    check_inventory(suite.probes, *inputs)
    remaining = [p for p in suite.probes if "client_account_owner" not in p.depends_on]
    with pytest.raises(AssertionError):
        check_inventory(remaining, *inputs)


@pytest.mark.parametrize("family", [RESOLVED, UNRESOLVED])
def test_inventory_detects_missing_conflict_family(derived, organisation, family):
    suite, _, _ = derived
    inputs = oracle_inputs(organisation[0])
    check_inventory(suite.probes, *inputs)
    with pytest.raises(AssertionError):
        check_inventory([p for p in suite.probes if p.family != family], *inputs)


def test_oracle_detects_reversed_named_sources(derived, organisation):
    suite, _, _ = derived
    inputs = oracle_inputs(organisation[0])
    check_truth(suite.probes, *inputs)
    inputs[-1]["R1"]["criterion"].reverse()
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
    monkeypatch.setenv("TESSERA_OUT", str(out))
    check_reachable(suite.probes)
    path = out / "records/records.json"
    records = json.loads(path.read_bytes())
    removed, _ = suite.probes[0].expected_sources[0].split("#")
    path.write_text(json.dumps([r for r in records if r["id"] != removed]))
    with pytest.raises(AssertionError):
        check_reachable(suite.probes)


@pytest.mark.parametrize("mutation", ["remove handbook", "newer ERP", "tied dates"])
def test_solver_detects_changed_compiled_evidence(derived, tmp_path, monkeypatch, mutation):
    suite, _, _ = derived
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    monkeypatch.setenv("TESSERA_OUT", str(out))
    check_reachable(suite.probes)
    if mutation == "remove handbook":
        (out / "documents/documents.json").write_text("[]")
    else:
        path = out / "records/records.json"
        records = json.loads(path.read_bytes())
        erp = next(r for r in records if r["fields"].get("day_rate_eur") == 1100)
        erp["date"] = "2026-03-11" if mutation == "newer ERP" else "2026-03-10"
        path.write_text(json.dumps(records))
    with pytest.raises(AssertionError):
        check_reachable(suite.probes)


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
    probe, = [p for p in suite.probes if "Pricing review" in p.question]
    assert probe.probe_id == f"{UNRESOLVED}.E1.engagement_day_rate_eur"
    assert probe.depends_on == ["engagement", "engagement_title", "engagement_day_rate_eur", "R2"]
    assert probe.conflict_type == "unresolvable" and probe.resolution_rule is None
    check_truth(suite.probes, *inputs)
    check_inventory(suite.probes, *inputs)
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    monkeypatch.setenv("TESSERA_OUT", str(out))
    check_reachable(suite.probes)


@pytest.mark.parametrize(("criterion", "archive", "answer"), [
    (["absent", "crm"], 60, "30"),
    (["absent", "crm"], 120, "30"),
    (["absent", "other"], 60, None),
    ("most_recent", 60, "60"),
])
def test_narrowest_rule_over_three_recorded_values(tmp_path, monkeypatch, criterion, archive, answer):
    ontology = tmp_path / "ontology"
    ontology.mkdir()
    structure = json.loads((BOREA / "ontology/structure.json").read_bytes())
    extra = ["archive", "absent", "other"]
    structure["sources"].update({s: {"kind": "records"} for s in extra})
    prop = "client_payment_terms_days"
    structure["properties"][prop]["sources"].append("archive")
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
    clean.write_text(json.dumps({"instances": {"C1": alder}}))
    plan.write_text(json.dumps({"conflicts": {"C1": {prop: {"crm": 30, "erp": 60, "archive": archive}}}}))
    org, suite = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", clean, "--conflict-plan", plan, "--out", org))
    success(derive(ontology, org, suite))
    blueprint = Blueprint.model_validate_json(suite.read_bytes())
    probe, = [p for p in blueprint.probes if prop in p.depends_on]
    check_outcome(probe, answer)
    assert probe.family == (UNRESOLVED if answer is None else RESOLVED)
    assert probe.difficulty_factors == {"sources": 3}
    assert probe.depends_on == ["client", "client_name", prop] + ([] if answer is None else ["R1"])
    assert len(probe.expected_sources) == (3 if answer is None else 4)
    inputs = oracle_inputs(org, ontology)
    check_truth(blueprint.probes, *inputs)
    check_inventory(blueprint.probes, *inputs)
    out = tmp_path / "compiled"
    compile_blueprint(blueprint, out)
    monkeypatch.setenv("TESSERA_OUT", str(out))
    check_reachable(blueprint.probes, ("crm", "erp", *extra))


def test_older_record_in_one_source_cannot_supply_conflict_evidence(organisation, tmp_path, monkeypatch):
    org, _ = organisation
    records_path = "raw/records/records.json"
    manifest_path = "private/manifest.json"
    records = json.loads((org / records_path).read_bytes())
    manifest = json.loads((org / manifest_path).read_bytes())
    for obj in ("C1", "C2"):
        record = next(r for r in records if r["source"] == "erp" and r["fields"].get("client_id") == obj)
        older = deepcopy(record)
        older.update(id="older-" + obj, date="2025-06-01")
        older["fields"]["payment_terms_days"] = 45
        records.append(older)
        manifest["raw_records"][obj].append(older["id"])
        for entry in list(manifest["lineage"]):
            prefix, field = entry["evidence_unit"].split("#")
            if prefix == record["id"]:
                manifest["lineage"].append({**entry, "evidence_unit": f"{older['id']}#{field}"})
    receipt_path = org / "private/digests.json"
    receipt = json.loads(receipt_path.read_bytes())
    digests = receipt["digests"]
    del digests["organisation"]
    for path, data in [(records_path, records), (manifest_path, manifest)]:
        encoded = (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
        (org / path).write_bytes(encoded)
        digests[path] = hashlib.sha256(encoded).hexdigest()
    digests["organisation"] = hashlib.sha256(
        (json.dumps(digests, sort_keys=True, separators=(",", ":")) + "\n").encode()
    ).hexdigest()
    receipt_path.write_text(json.dumps(receipt))
    suite_path = tmp_path / "suite.json"
    success(derive(BOREA / "ontology", org, suite_path))
    suite = Blueprint.model_validate_json(suite_path.read_bytes())
    inputs = oracle_inputs(org)
    check_truth(suite.probes, *inputs)
    check_inventory(suite.probes, *inputs)
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    monkeypatch.setenv("TESSERA_OUT", str(out))
    check_reachable(suite.probes)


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
    assert result["counts"] == ({FAMILY: 0, RESOLVED: 1} if with_conflicts else {FAMILY: 0})
    assert result["skipped_objects"] == 3
    assert [p.probe_id for p in Blueprint.model_validate_json(suite.read_bytes()).probes] == (
        [f"{RESOLVED}.E3.engagement_day_rate_eur"] if with_conflicts else []
    )


def test_conflict_question_needs_a_name_in_the_records(tmp_path):
    ontology = tmp_path / "ontology"
    copytree(BOREA / "ontology", ontology)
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
    assert [p.probe_id for p in probes] == [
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


def test_default_naming_key_and_colliding_property_labels(tmp_path):
    ontology = tmp_path / "ontology"
    ontology.mkdir()
    structure = json.loads((BOREA / "ontology/structure.json").read_bytes())
    del structure["object_types"]["client"]["naming_property"]
    structure["properties"]["account_owner"] = structure["properties"]["client_account_owner"]
    log = json.loads((BOREA / "structure-only/public_source_log.json").read_bytes())
    log["modelling_choices"].append("account_owner")
    (ontology / "structure.json").write_text(json.dumps(structure))
    (ontology / "public_source_log.json").write_text(json.dumps(log))

    path = tmp_path / "clean.json"
    data = json.loads((BOREA / "clean-instances.json").read_bytes())
    obj = data["instances"]["C1"]["properties"]
    obj.update(client_id='The "A" client', account_owner="J. Reed")
    path.write_text(json.dumps(data))
    org, suite = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", ontology, "--clean-instances", path, "--out", org))
    success(derive(ontology, org, suite))
    probes = Blueprint.model_validate_json(suite.read_bytes()).probes
    by_question = {p.question: p for p in probes}
    assert len(by_question) == len(probes)
    for prop, expected in [("account_owner", "J. Reed"), ("client_account_owner", "M. Rossi")]:
        question = f"What is the {prop.replace('_', ' ')} of the client named {json.dumps(obj['client_id'])}?"
        assert by_question[question].expected_answer == expected
        assert by_question[question].depends_on == ["client", "client_id", prop]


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
