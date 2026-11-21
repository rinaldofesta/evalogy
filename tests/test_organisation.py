import hashlib
import json
import os
import subprocess
import sys

import pytest
from tests.helpers.ontology import BOREA
from typer.testing import CliRunner

from tessera.cli import app

CLEAN = BOREA / "clean-instances.json"
PLAN = BOREA / "conflict-plan.json"
EXPECTED_DIGESTS = {
    "clean/instances.json": "729545df461511439456297519e0b1e7dc7beb50f967902f39e21e72e36c5b51",
    "raw/records/records.json": "36a53296d57f7946e8344e867e79c52fdfddf7726f53d26a6ff7eda61ed23cf4",
    "private/manifest.json": "b58edee5e3143b6c4b39a591c8b2b8fbb2449582aef2275ef649d8620aed2696",
    "raw/documents/documents.json": "1af5779d42f49f5f88f5460b94b35106289b6a188b9e88462f2f046736b38a1a",
    "private/conflict-plan.json": "a20ee7e7a28d367777b4729874310799a01bbbc08b735060adb353c1c657ff7f",
    "private/salt.json": "93f31a26cb7a026b794183002d9060fc62754edffd264d4c45cd42b0fc17b107",
    "organisation": "1b5fbca3906ed91167e4909eee2bb9f2cc452491189f02c57347974ac72d63cd",
}


def generate(out, *options, ontology=BOREA / "ontology"):
    return CliRunner().invoke(app, ["ontology", "generate", str(ontology), "--out", str(out), *options, "--json"])


def read(path):
    return json.loads(path.read_bytes())


def write_ontology(directory, structure, log=None):
    directory.mkdir()
    (directory / "structure.json").write_text(json.dumps(structure))
    if log is None:
        log = read(BOREA / "structure-only/public_source_log.json")
    (directory / "public_source_log.json").write_text(json.dumps(log))
    return directory


def test_seed_requires_evidence_for_each_records_source(tmp_path):
    structure = read(BOREA / "ontology/structure.json")
    structure["sources"]["ledger"] = {"kind": "records"}
    log = read(BOREA / "structure-only/public_source_log.json")
    log["modelling_choices"].append("ledger")
    ontology = write_ontology(tmp_path / "ontology", structure, log)
    out = tmp_path / "out"
    result = generate(out, "--seed", "22", ontology=ontology)
    assert result.exit_code == 3, result.output
    assert "ledger" in json.loads(result.output)["error"]["message"]
    assert not out.exists()


def test_worked_example_records(tmp_path):
    result = generate(tmp_path, "--clean-instances", str(CLEAN), "--conflict-plan", str(PLAN))
    assert result.exit_code == 0, result.output
    records = read(tmp_path / "raw/records/records.json")
    observed = {(r["source"], r["fields"].get("client_id", r["fields"].get("engagement_id"))):
                (r["date"], r["fields"]) for r in records}

    clients = [
        ("C1", "Alder Foods", "M. Rossi", 30, "p.verdi@alder.example", "2026-01-10"),
        ("C2", "Brava Logistics", "L. Bianchi", 30, "finance@brava.example", "2026-01-12"),
    ]
    expected = {}
    for key, name, owner, terms, contact, crm_date in clients:
        shared = dict(client_id=key, payment_terms_days=terms, billing_contact=contact)
        expected["crm", key] = crm_date, dict(shared, name=name, account_owner=owner)
        expected["erp", key] = "2026-01-15", shared
    expected["crm", "C3"] = "2026-02-02", dict(client_id="C3", name="Cedar Retail")
    engagements = [
        ("E1", "Pricing review", "C1", "delivered", 1200, 20, "2026-03-10", "2026-02-01"),
        ("E2", "Warehouse audit", "C1", "in_progress", 1000, 35, "2026-02-20", "2026-02-20"),
        ("E3", "Route study", "C2", "delivered", 900, 10, "2026-01-20", "2026-03-05"),
    ]
    for key, title, client, status, rate, days, crm_date, erp_date in engagements:
        shared = dict(engagement_id=key, day_rate_eur=rate)
        expected["crm", key] = crm_date, dict(shared, title=title, client=client, status=status)
        expected["erp", key] = erp_date, dict(shared, days_sold=days)
    expected["erp", "C1"][1].update(payment_terms_days=60, billing_contact="ap@alder.example")
    expected["erp", "E1"][1]["day_rate_eur"] = 1100
    expected["erp", "E3"][1]["day_rate_eur"] = 950
    assert read(tmp_path / "private/conflict-plan.json") == read(PLAN)
    assert len(records) == len(expected) == len({r["id"] for r in records}) == 11
    assert observed == expected
    document, = read(tmp_path / "raw/documents/documents.json")
    assert document == {
        "id": document["id"], "source": "handbook", "date": "2026-01-10",
        "clauses": [
            "A rule about one property applies before a rule about every property of an object type, "
            "which applies before a rule about every property. When no rule applies to a property, no source decides.",
            "For the payment terms days of a client, when sources disagree, take the value of the first of these "
            "sources that records one, in this order: erp, crm. A source that is not in this list never decides.",
            "For the day rate eur of an engagement, when sources disagree, the most recently recorded value holds. "
            "If the latest date is shared by sources with different values, no value holds.",
        ],
    }
    assert document["id"] not in {r["id"] for r in records}
    lineage = read(tmp_path / "private/manifest.json")["lineage"]
    for n, rule in enumerate(["R1", "R2"], 2):
        assert {"element": rule, "evidence_unit": f"{document['id']}#{n}"} in lineage
    assert all("discount_pct" not in r["fields"] for r in records)
    assert {"handbook", "chat"}.isdisjoint(r["source"] for r in records)


@pytest.mark.parametrize(("instance", "change", "reason"), [
    ("C1", {"object_type": "ghost"}, "ghost"),
    ("C1", {"properties": {"client_id": "C2"}}, "duplicate key"),
    ("C1", {"properties": {"client_id": "C1", "ghost": 1}}, "ghost"),
    ("C3", {"properties": {"client_id": "C3", "client_name": ""}}, "C3.client_name"),
    ("C3", {"properties": {"client_id": "C3", "client_account_owner": ""}}, "C3.client_account_owner"),
    ("C1", {"properties": {"client_id": "C1", "client_payment_terms_days": True}}, "client_payment_terms_days"),
    ("C1", {"properties": {"client_id": "C1", "client_payment_terms_days": 1.5}}, "client_payment_terms_days"),
    ("E1", {"properties": {"engagement_id": "E1", "engagement_discount_pct": 101}}, "engagement_discount_pct"),
    ("E1", {"properties": {"engagement_id": "E1", "engagement_status": "closed"}}, "engagement_status"),
    ("C1", {"properties": {"engagement_id": "E1"}}, "client_id"),
    ("E1", {"links": {"engagement_client": ["missing"]}}, "missing"),
    ("E1", {"links": {"engagement_client": ["E2"]}}, "engagement_client"),
    ("E1", {"links": {"engagement_client": ["C1", "C2"]}}, "engagement_client"),
    ("E1", {"dates": {"crm": "2026-02-31"}}, "dates"),
    ("E1", {"dates": {"handbook": "2026-02-01"}}, "handbook"),
    ("E1", {"dates": {"crm": "2026-02-01"}}, "erp"),
])
def test_invalid_clean_instances_leave_no_output(tmp_path, instance, change, reason):
    data = read(CLEAN)
    data["instances"][instance].update(change)
    path = tmp_path / "instances.json"
    path.write_text(json.dumps(data))
    out = tmp_path / "out"
    result = generate(out, "--clean-instances", str(path))
    assert result.exit_code == 3, result.output
    error = json.loads(result.output)["error"]
    assert set(error) == {"code", "message", "fix"}
    assert error["code"] == "spec_error"
    assert reason in error["message"]
    assert not out.exists()


def test_seed_replays_from_file_and_across_processes(tmp_path):
    ontology = tmp_path / "ontology"
    ontology.mkdir()
    for path in (BOREA / "ontology").iterdir():
        data = read(path)
        for mapping in data.values():
            if isinstance(mapping, dict):
                pairs = list(mapping.items())
                mapping.clear()
                mapping.update(reversed(pairs))
        (ontology / path.name).write_text(json.dumps(data))
    outputs = []
    for n, (input_path, options) in enumerate([
        (BOREA / "ontology", ["--seed", "71"]),
        (ontology, ["--seed", "71"]),
        (ontology, ["--clean-instances", str(tmp_path / "0/clean/instances.json"),
                    "--conflict-plan", str(tmp_path / "0/private/conflict-plan.json")]),
    ]):
        out = tmp_path / str(n)
        result = subprocess.run(
            [sys.executable, "-m", "tessera.cli", "ontology", "generate", str(input_path),
             "--out", str(out), *options, "--json"],
            capture_output=True, text=True, env=dict(os.environ, PYTHONHASHSEED=str(n)), timeout=30,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        files = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*.json")}
        digests = json.loads(result.stdout)["digests"]
        receipt = json.loads(files.pop("private/digests.json"))
        assert receipt == {"ontology": "1249a5c4cd5bbbb73afc43f4b792d6faa095b8851152b0a301dc03e6e7af4617", "digests": digests}
        assert {name: hashlib.sha256(data).hexdigest() for name, data in files.items()} == {
            name: digest for name, digest in digests.items() if name != "organisation"
        }
        outputs.append((files, digests))
    assert outputs[0] == outputs[1]
    seeded, authored = outputs[0][0], outputs[2][0]
    assert seeded.keys() == authored.keys()
    assert seeded["private/salt.json"] != authored["private/salt.json"]
    seed_ids = json.loads(seeded["private/manifest.json"])["raw_records"]
    file_ids = json.loads(authored["private/manifest.json"])["raw_records"]
    mapping = {old: new for obj in seed_ids for old, new in zip(seed_ids[obj], file_ids[obj], strict=True)}
    docs = "raw/documents/documents.json"
    mapping[json.loads(seeded[docs])[0]["id"]] = json.loads(authored[docs])[0]["id"]
    assert set(mapping).isdisjoint(mapping.values())
    for name in seeded.keys() - {"private/salt.json"}:
        data = seeded[name]
        for old, new in mapping.items():
            data = data.replace(old.encode(), new.encode())
        assert data == authored[name], name
    assert outputs[0][1] == EXPECTED_DIGESTS


@pytest.mark.parametrize("seed", range(5))
def test_seeded_lineage_covers_every_record_field_and_structure_element(tmp_path, seed):
    result = generate(tmp_path, "--seed", str(seed))
    assert result.exit_code == 0, result.output
    records = read(tmp_path / "raw/records/records.json")
    clean = read(tmp_path / "clean/instances.json")["instances"]
    assert len(clean) == 6
    manifest = read(tmp_path / "private/manifest.json")
    structure = read(BOREA / "ontology/structure.json")
    conflicts = read(tmp_path / "private/conflict-plan.json")["conflicts"]
    expected = set()
    for record in records:
        fields = record["fields"]
        owner = "client" if "client_id" in fields else "engagement"
        key = owner + "_id"
        obj_id, = [i for i, obj in clean.items() if obj["properties"].get(key) == fields[key]]
        obj = clean[obj_id]
        assert record["id"] in manifest["raw_records"][obj_id]
        assert record["date"] == obj["dates"][record["source"]]
        for field, value in fields.items():
            element = key if field == key else owner + "_" + field
            if element in structure["links"]:
                target, = obj["links"][element]
                assert value == clean[target]["properties"]["client_id"]
            elif element in conflicts.get(obj_id, {}):
                assert element not in obj["properties"]
                assert value == conflicts[obj_id][element][record["source"]]
            else:
                assert value == obj["properties"][element]
            unit = record["id"] + "#" + field
            expected.add((unit, element, obj_id))
            if field == key:
                expected.update([(unit, owner, obj_id), (unit, record["source"], obj_id)])
    document, = read(tmp_path / "raw/documents/documents.json")
    expected.add((f"{document['id']}#1", "handbook", None))
    for n, rule in enumerate(["R1", "R2"], 2):
        for element in ("handbook", rule):
            expected.add((f"{document['id']}#{n}", element, None))
    entries = [(e["evidence_unit"], e["element"], e.get("clean_record")) for e in manifest["lineage"]]
    assert len(entries) == len(expected)
    assert set(entries) == expected
    assert {e for _, e, _ in expected} == (
        structure["object_types"].keys() | structure["properties"].keys() | structure["links"].keys() | {"crm", "erp", "handbook", "R1", "R2"}
    )
    assert set(manifest["raw_records"]) == clean.keys()
    assert sorted(i for ids in manifest["raw_records"].values() for i in ids) == sorted(r["id"] for r in records)


@pytest.mark.parametrize("cardinality", ["one_to_one", "one_to_many", "many_to_one", "many_to_many"])
def test_link_cardinality_and_enum_keys(tmp_path, cardinality):
    data = read(BOREA / "ontology/structure.json")
    data["links"]["engagement_client"]["cardinality"] = cardinality
    data["properties"]["engagement_id"]["value_type"] = {"one_of": ["A", "B"]}
    ontology = write_ontology(tmp_path / "ontology", data)
    out = tmp_path / "out"
    result = generate(out, "--seed", "73", ontology=ontology)
    assert result.exit_code == 0, result.output
    objects = read(out / "clean/instances.json")["instances"]
    engagements = [obj for obj in objects.values() if obj["object_type"] == "engagement"]
    assert {obj["properties"]["engagement_id"] for obj in engagements} == {"A", "B"}
    lengths, targets = [], []
    records = read(out / "raw/records/records.json")
    for obj in engagements:
        linked = obj["links"]["engagement_client"]
        lengths.append(len(linked))
        targets.extend(linked)
        record, = [r for r in records if r["source"] == "crm"
                   and r["fields"].get("engagement_id") == obj["properties"]["engagement_id"]]
        assert {v for k, v in record["fields"].items() if k == "client" or k.startswith("client-")} == {
            objects[t]["properties"]["client_id"] for t in linked
        }
    if cardinality.startswith("one_to_"):
        assert len(targets) == len(set(targets))
    if cardinality.endswith("_to_many"):
        assert max(lengths) > 1
    else:
        assert max(lengths) == 1


@pytest.mark.parametrize("kind", ["nonempty", "file", "symlink", "dangling"])
def test_refuses_occupied_or_linked_output(tmp_path, kind):
    out = tmp_path / "out"
    target = tmp_path / "target"
    if kind == "nonempty":
        out.mkdir()
        (out / ".keep").touch()
    elif kind == "file":
        out.write_text("keep")
    else:
        if kind == "symlink":
            target.mkdir()
        out.symlink_to(target)
    result = generate(out, "--seed", "0")
    assert result.exit_code == 3, result.output
    assert json.loads(result.output)["error"]["code"] == "spec_error"
    if kind == "nonempty":
        assert list(out.iterdir()) == [out / ".keep"]
    elif kind == "file":
        assert out.read_text() == "keep"
    else:
        assert out.is_symlink()
        assert not target.exists() or not list(target.iterdir())


@pytest.mark.parametrize("options", [[], ["--seed", "1", "--clean-instances", str(CLEAN)], ["--seed", "oops"]])
def test_generate_requires_one_valid_input(tmp_path, options):
    result = generate(tmp_path, *options)
    assert result.exit_code == 3
    assert json.loads(result.output)["error"]["code"] == "spec_error"
    assert not list(tmp_path.iterdir())


def test_draws_person_names_and_distinct_person_keys(tmp_path):
    data = read(BOREA / "ontology/structure.json")
    data["properties"]["client_id"]["value_type"] = "person"
    ontology = write_ontology(tmp_path / "ontology", data)
    out = tmp_path / "out"
    result = generate(out, "--seed", "33", ontology=ontology)
    assert result.exit_code == 0, result.output
    clients = [obj["properties"] for obj in read(out / "clean/instances.json")["instances"].values()
               if obj["object_type"] == "client"]
    assert len({p["client_id"] for p in clients}) == 3
    for person in [p[name] for p in clients for name in ("client_id", "client_account_owner")]:
        assert person.strip() and not any(c.isdigit() for c in person)


@pytest.mark.parametrize(("instance", "prop", "values", "reason"), [
    ("ghost", "client_payment_terms_days", {"crm": 1, "erp": 2}, "unknown instance"),
    ("C1", "ghost", {"crm": 1, "erp": 2}, "unknown property"),
    ("C1", "client_payment_terms_days", {"ghost": 1, "erp": 2}, "unknown source"),
    ("C1", "client_payment_terms_days", {"chat": 1, "erp": 2}, "does not record"),
    ("C1", "client_payment_terms_days", {"crm": 1}, "missing"),
    ("C1", "client_payment_terms_days", {"crm": "1", "erp": 2}, "value does not match"),
    ("C1", "client_payment_terms_days", {"crm": 1, "erp": 1}, "all equal"),
    ("C2", "client_payment_terms_days", {"crm": 1, "erp": 2}, "clean instance"),
    ("C3", "client_account_owner", {"crm": "B"}, "two records sources"),
    ("C3", "client_payment_terms_days", {"crm": 1, "erp": 2}, "recording date"),
])
def test_invalid_conflict_plan_leaves_no_output(tmp_path, instance, prop, values, reason):
    path = tmp_path / "plan.json"
    path.write_text(json.dumps({"conflicts": {instance: {prop: values}}}))
    out = tmp_path / "out"
    result = generate(out, "--clean-instances", str(CLEAN), "--conflict-plan", str(path))
    assert result.exit_code == 3, result.output
    message = json.loads(result.output)["error"]["message"]
    assert instance in message and reason in message
    assert not out.exists()


def test_seeded_clean_and_conflicts_are_independent_of_governance(tmp_path):
    outputs = [tmp_path / "governed", tmp_path / "structure"]
    for out, ontology in zip(outputs, ["ontology", "structure-only"], strict=True):
        result = generate(out, "--seed", "71", ontology=BOREA / ontology)
        assert result.exit_code == 0, result.output
    for name in ("clean/instances.json", "private/conflict-plan.json", "raw/records/records.json"):
        assert (outputs[0] / name).read_bytes() == (outputs[1] / name).read_bytes()
    clean = read(outputs[0] / "clean/instances.json")
    conflicts = read(outputs[0] / "private/conflict-plan.json")["conflicts"]
    assert conflicts
    for identifier, properties in conflicts.items():
        for prop, values in properties.items():
            clean["instances"][identifier]["properties"][prop] = values[min(values)]
    original = (json.dumps(clean, sort_keys=True, separators=(",", ":")) + "\n").encode()
    assert hashlib.sha256(original).hexdigest() == "fb3a67427af8bc51ac2bd7e2dc38697a8857c0506f19c807d62a86c79c417ff1"


def test_object_type_and_all_scope_clauses(tmp_path):
    structure = read(BOREA / "ontology/structure.json")
    structure["sources"]["ledger"] = {"kind": "records"}
    log = read(BOREA / "ontology/public_source_log.json")
    log["modelling_choices"].append("ledger")
    ontology = write_ontology(tmp_path / "ontology", structure, log)
    governance = read(BOREA / "ontology/governance.json")
    governance["precedence_rules"]["R1"] = {"scope": {"object_type": "client"}, "criterion": ["erp", "ledger", "crm"]}
    governance["precedence_rules"]["R2"]["scope"] = "all"
    (ontology / "governance.json").write_text(json.dumps(governance))
    out = tmp_path / "out"
    result = generate(out, "--clean-instances", str(CLEAN), ontology=ontology)
    assert result.exit_code == 0, result.output
    doc, = read(out / "raw/documents/documents.json")
    assert len(doc["clauses"]) == 3
    assert doc["clauses"][1:] == [
        "For every property of a client, when sources disagree, take the value of the first of these sources "
        "that records one, in this order: erp, ledger, crm. A source that is not in this list never decides.",
        "For every property, when sources disagree, the most recently recorded value holds. "
        "If the latest date is shared by sources with different values, no value holds.",
    ]


def test_governance_document_requires_a_record_date(tmp_path):
    clean = tmp_path / "clean.json"
    clean.write_text('{"instances":{}}')
    out = tmp_path / "out"
    result = generate(out, "--clean-instances", str(clean))
    assert result.exit_code == 3 and "no raw records" in result.output
    assert not out.exists()


def test_private_salt_prevents_id_recovery_from_public_keys(organisation):
    org, digests = organisation
    records = read(org / "raw/records/records.json")
    salt = read(org / "private/salt.json")
    for record in records:
        key = record["fields"].get("client_id", record["fields"].get("engagement_id"))
        guess = json.dumps([record["source"], key], separators=(",", ":")) + "\n"
        assert hashlib.sha256(guess.encode()).hexdigest() != record["id"]
        salted = json.dumps([salt, record["source"], key], separators=(",", ":")) + "\n"
        assert record["id"] == hashlib.sha256(salted.encode()).hexdigest()
    document, = read(org / "raw/documents/documents.json")
    assert document["id"] != hashlib.sha256(b'["governance","handbook","precedence_rules"]\n').hexdigest()
    salted = json.dumps([salt, "governance", "handbook", "precedence_rules"], separators=(",", ":")) + "\n"
    assert document["id"] == hashlib.sha256(salted.encode()).hexdigest()
    inputs = [(json.dumps(read(path), sort_keys=True, separators=(",", ":")) + "\n").encode() for path in (CLEAN, PLAN)]
    assert salt == hashlib.sha256(b"".join(inputs)).hexdigest()
    assert digests["private/salt.json"] == hashlib.sha256((org / "private/salt.json").read_bytes()).hexdigest()
    assert all(salt.encode() not in path.read_bytes() for path in (org / "raw").rglob("*.json"))


def test_borea_discriminating_seed_count(tmp_path):
    accepted = 0
    for seed in range(100):
        out = tmp_path / str(seed)
        result = generate(out, "--seed", str(seed), "--require-discriminating")
        payload = json.loads(result.stdout)
        if result.exit_code == 3:
            assert payload["error"]["code"] == "spec_error" and "R1" in payload["error"]["message"]
            assert not out.exists()
        else:
            assert result.exit_code == 0 and payload["non_discriminating_rules"] == []
            accepted += 1
    assert accepted == 49


def test_reporting_discrimination_preserves_draw(tmp_path):
    path = tmp_path / "seed10"
    args = ("--seed", "10")
    reported = generate(path, *args)
    required = generate(tmp_path / "same", *args, "--require-discriminating")
    assert reported.exit_code == required.exit_code == 0
    assert json.loads(reported.stdout) == json.loads(required.stdout)
    result = generate(tmp_path / "authored", "--clean-instances", str(CLEAN), "--conflict-plan", str(PLAN))
    assert json.loads(result.stdout)["non_discriminating_rules"] == ["R1"]
