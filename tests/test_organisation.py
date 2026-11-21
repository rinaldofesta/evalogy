import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tessera.cli import app

BOREA = Path(__file__).parent / "fixtures" / "borea"
CLEAN = BOREA / "clean-instances.json"
EXPECTED_DIGESTS = {
    "clean/instances.json": "fb3a67427af8bc51ac2bd7e2dc38697a8857c0506f19c807d62a86c79c417ff1",
    "raw/records/records.json": "9d924c3b2718fc3c4ab3c55c21f20529dc62f0933a7dc188731f8613062bdccd",
    "private/manifest.json": "da7effa7ebdf0fbec4ac3be2b9bebf42228def83306d9871e8b6e6bfd169d8dd",
    "organisation": "e61579ee0f46d6a5f4522a3dfee68f956223e27ff947ddb792bd61c1ab7fe04b",
}


def generate(out, *options, ontology=BOREA / "ontology"):
    return CliRunner().invoke(app, ["ontology", "generate", str(ontology), "--out", str(out), *options, "--json"])


def read(path):
    return json.loads(path.read_bytes())


def write_ontology(directory, structure, log=None):
    directory.mkdir()
    (directory / "structure.json").write_text(json.dumps(structure))
    if log is None:
        log = read(BOREA / "ontology/public_source_log.json")
    (directory / "public_source_log.json").write_text(json.dumps(log))
    return directory


def test_seed_requires_evidence_for_each_records_source(tmp_path):
    structure = read(BOREA / "ontology/structure.json")
    structure["sources"]["ledger"] = {"kind": "records"}
    log = read(BOREA / "ontology/public_source_log.json")
    log["modelling_choices"].append("ledger")
    ontology = write_ontology(tmp_path / "ontology", structure, log)
    out = tmp_path / "out"
    result = generate(out, "--seed", "22", ontology=ontology)
    assert result.exit_code == 3, result.output
    assert "ledger" in json.loads(result.output)["error"]["message"]
    assert not out.exists()


def test_worked_example_records(tmp_path):
    result = generate(tmp_path, "--clean-instances", str(CLEAN))
    assert result.exit_code == 0, result.output
    records = read(tmp_path / "raw/records/records.json")
    observed = {(r["source"], r["fields"].get("client_id", r["fields"].get("engagement_id"))):
                (r["date"], r["fields"]) for r in records}

    # The worked ERP rows give C1 60 days and ap@alder.example and give E1/E3 rates of 1100/950.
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
    assert len(records) == len(expected) == len({r["id"] for r in records}) == 11
    assert observed == expected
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
        (ontology, ["--clean-instances", str(tmp_path / "0/clean/instances.json")]),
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
        assert receipt == {"ontology": "2a9f78c850cb2c9f25153cd280b3ad803623e2e632bf54ebc5811af94aed1d59", "digests": digests}
        assert {name: hashlib.sha256(data).hexdigest() for name, data in files.items()} == {
            name: digest for name, digest in digests.items() if name != "organisation"
        }
        outputs.append((files, digests))
    assert outputs[0] == outputs[1] == outputs[2]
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
            else:
                assert value == obj["properties"][element]
            unit = record["id"] + "#" + field
            expected.add((unit, element, obj_id))
            if field == key:
                expected.update([(unit, owner, obj_id), (unit, record["source"], obj_id)])
    entries = [(e["evidence_unit"], e["element"], e["clean_record"]) for e in manifest["lineage"]]
    assert len(entries) == len(expected)
    assert set(entries) == expected
    assert {e for _, e, _ in expected} == (
        structure["object_types"].keys() | structure["properties"].keys() | structure["links"].keys() | {"crm", "erp"}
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
