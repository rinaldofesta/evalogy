import hashlib
import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tessera.cli import app
from tessera.compiler import compile_blueprint
from tessera.mcp.records_server import list_records, read_record
from tessera.models import Blueprint

BOREA = Path(__file__).parent / "fixtures" / "borea"
FAMILY = "lookup_no_link"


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
    """Q1 is a lookup with no link. Q2–Q14 need links, conflicts, dates, permissions, absence, functions or actions."""
    suite, path, result = derived
    org, digests = organisation
    assert {(p.question, p.expected_answer) for p in suite.probes} == {
        ('What is the account owner of the client named "Alder Foods"?', "M. Rossi"),
        ('What is the account owner of the client named "Brava Logistics"?', "L. Bianchi"),
    }
    assert all(p.family == FAMILY and p.depends_on == ["client", "client_name", "client_account_owner"]
               and p.conflict_type.value == "none" and p.expected_behavior.value == "answer" for p in suite.probes)
    assert suite.derivation.organisation_digest == digests["organisation"]
    assert suite.derivation.ontology_digest == success(invoke("validate", BOREA / "ontology"))["digest"]
    assert suite.derivation.deriver_version
    assert result == {"ok": True, "digest": hashlib.sha256(path.read_bytes()).hexdigest(),
                      "counts": {FAMILY: 2}, "skipped_objects": 0}
    second = tmp_path / "second.json"
    assert success(derive(BOREA / "ontology", org, second)) == result
    assert second.read_bytes() == path.read_bytes()

    out = tmp_path / "compiled"
    entries = compile_blueprint(suite, out)
    assert (out / "records/records.json").read_bytes() == (org / "raw/records/records.json").read_bytes()
    records = json.loads((org / "raw/records/records.json").read_bytes())
    documents = json.loads((org / "raw/documents/documents.json").read_bytes())
    assert (out / "documents/documents.json").read_bytes() == (org / "raw/documents/documents.json").read_bytes()
    clause_ids = {f"{doc['id']}#{n}" for doc in documents for n in range(1, len(doc["clauses"]) + 1)}
    assert set(entries) == clause_ids | {f"{r['id']}#{field}" for r in records for field in r["fields"]}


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


def check_truth(probes, structure, instances):
    for probe in probes:
        owner, name, label = question_parts(probe.question)
        naming = structure["object_types"][owner]["naming_property"]
        obj, = [obj["properties"] for obj in instances.values()
                if obj["object_type"] == owner and obj["properties"].get(naming) == name]
        prop, = [p for p in obj if p.removeprefix(owner + "_").replace("_", " ") == label]
        assert probe.expected_answer == str(obj[prop]), probe.question


def check_inventory(probes, structure, instances):
    required = set()
    for prop, declaration in structure["properties"].items():
        owner = declaration["owner"]
        obj_type = structure["object_types"][owner]
        naming = obj_type["naming_property"]
        if prop in (naming, obj_type["key_property"]) or len(declaration["sources"]) != 1:
            continue
        source, = declaration["sources"]
        if source not in structure["properties"][naming]["sources"] or structure["sources"][source]["kind"] != "records":
            continue
        rows = [obj["properties"] for obj in instances.values() if obj["object_type"] == owner]
        for row in rows:
            if prop in row and naming in row and sum(r.get(naming) == row[naming] for r in rows) == 1:
                required.add((owner, row[naming], prop.removeprefix(owner + "_").replace("_", " ")))
    observed = [question_parts(p.question) for p in probes]
    assert len(observed) == len(set(observed))
    assert set(observed) == required


def check_reachable(probes):
    records = [json.loads(read_record(identifier)) for source in ("crm", "erp")
               for identifier in json.loads(list_records(source))]
    for probe in probes:
        owner, name, label = question_parts(probe.question)
        naming_field = {"client": "name", "engagement": "title"}[owner]
        field = label.replace(" ", "_")
        matches = [(r["id"] + "#" + field, str(r["fields"][field])) for r in records
                   if owner + "_id" in r["fields"] and r["fields"].get(naming_field) == name and field in r["fields"]]
        assert len(matches) == 1, probe.question
        (unit, value), = matches
        assert probe.references == probe.expected_sources == [unit]
        assert probe.expected_answer == value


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
    structure = json.loads((BOREA / "ontology/structure.json").read_bytes())
    instances = json.loads((org / "clean/instances.json").read_bytes())["instances"]
    check_truth(suite.probes, structure, instances)
    suite.probes[0].expected_answer = "incorrect"
    with pytest.raises(AssertionError):
        check_truth(suite.probes, structure, instances)


def test_inventory_detects_a_missing_property(check_case):
    suite, org = check_case
    structure = json.loads((BOREA / "ontology/structure.json").read_bytes())
    instances = json.loads((org / "clean/instances.json").read_bytes())["instances"]
    check_inventory(suite.probes, structure, instances)
    remaining = [p for p in suite.probes if "client_account_owner" not in p.depends_on]
    with pytest.raises(AssertionError):
        check_inventory(remaining, structure, instances)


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


def test_duplicate_or_missing_names_skip_each_object_once(tmp_path):
    clean = json.loads((BOREA / "clean-instances.json").read_bytes())
    objects = clean["instances"]
    objects["C2"]["properties"]["client_name"] = "Alder Foods"
    del objects["E1"]["properties"]["engagement_title"]
    path = tmp_path / "clean.json"
    path.write_text(json.dumps(clean))
    org, suite = tmp_path / "org", tmp_path / "suite.json"
    success(invoke("generate", BOREA / "ontology", "--clean-instances", path, "--out", org))
    result = success(derive(BOREA / "ontology", org, suite))
    assert result["counts"] == {FAMILY: 0}
    assert result["skipped_objects"] == 3
    assert not Blueprint.model_validate_json(suite.read_bytes()).probes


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
