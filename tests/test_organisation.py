import hashlib
import json
import os
import subprocess
import sys
from datetime import date, timedelta

import pytest
from tests.helpers.ontology import (
    BOREA,
    DATED_BOREA,
    derive,
    generate,
    read,
    rewrite_receipt,
    write_ontology,
)

CLEAN = BOREA / "clean-instances.json"
PLAN = BOREA / "conflict-plan.json"
RECORD_ONLY_DIGESTS = {
    "raw/today.json": "0caa6f52e3ffc61a89261bf50903d25c9bcd822a9f0e61fd7cc17e1435e5393f",
    "clean/instances.json": "7de6a2e1fbc258048b8312ad5b84189d29e9d60fe80ebd6623129987cf27cc4d",
    "raw/records/records.json": "27119aca2a52042297a2ba7ea309d1b9e0a0284699cc04d7c14020bcdd43f815",
    "private/manifest.json": "1e8c449588d8ad8958cf6e90d53d8853b05ec01f6ed1332db8bbce31780cde2b",
    "raw/documents/documents.json": "1af5779d42f49f5f88f5460b94b35106289b6a188b9e88462f2f046736b38a1a",
    "private/conflict-plan.json": "a20ee7e7a28d367777b4729874310799a01bbbc08b735060adb353c1c657ff7f",
    "private/salt.json": "93f31a26cb7a026b794183002d9060fc62754edffd264d4c45cd42b0fc17b107",
    "organisation": "53cae21d955e8a20453be3901c77ca8867963299dbf4e3a41f2d20e2775a2bec",
}
EXPECTED_DIGESTS = {
    "raw/records/records.json": "8cd2c98ba70046b606239270f11b9b5278d24b82ac94641b1ed3aca736eba96a",
    "raw/today.json": "0caa6f52e3ffc61a89261bf50903d25c9bcd822a9f0e61fd7cc17e1435e5393f",
    "raw/documents/documents.json": "91191cfbcdf49ee6b2957a02ddb58419e179a93588df0cfb45ea46517894e37e",
    "raw/messages/messages.json": "bd13d397cb5314fbf6e22aa2b656235ddacac08c34cee15deaee0293cd1edc41",
    "clean/instances.json": "eac111c9ef43be97ebb6211f31766e197aa90f67195291345ee2919b2eda11bb",
    "private/salt.json": "e556760e0359157707e3df91034fd8638f9c12aedf774045dcc7ca266f336153",
    "private/manifest.json": "49fa82795c6770d069358daff0362b68332f0ed530ed4ab15d211859b88aa704",
    "private/conflict-plan.json": "014faf5d92bc70b00302caa573f6c68ab522ad9dbf5f886f5bf9f02899274985",
    "organisation": "d5ae98adc478d29fdb09e96bf434d7e3f4a1ef78483c96ce88ce3f8b5ee48d6f"
}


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
    result = generate(tmp_path, "--clean-instances", str(DATED_BOREA / "clean-instances.json"),
                      "--conflict-plan", str(DATED_BOREA / "conflict-plan.json"), ontology=DATED_BOREA / "ontology")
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
    expected["crm", "E1"][1]["discount_pct"] = 5
    assert observed == expected
    document, retired, revision = read(tmp_path / "raw/documents/documents.json")
    assert document == {
        "id": document["id"], "source": "handbook", "date": "2026-01-10",
        "clauses": [
            "A rule about one property applies before a rule about every property of an object type, "
            "which applies before a rule about every property. When no rule applies to a property, no source decides.",
            "From 2026-01-01, for the payment terms days of a client, when sources disagree, take the value of the first of these "
            "sources that records one, in this order: erp, crm. A source that is not in this list never decides.",
            "From 2026-01-01, for the day rate eur of an engagement, when sources disagree, the most recently recorded value holds. "
            "If the latest date is shared by sources with different values, no value holds.",
            "A partner may be told every property.",
            "A consultant may be told every property except: the day rate eur of an engagement.",
            'The action "close engagement" may be performed on an engagement only when its status is delivered.',
            'The action "close engagement" may be performed only by: partner.',
        ],
    }
    assert document["id"] not in {r["id"] for r in records}
    lineage = read(tmp_path / "private/manifest.json")["lineage"]
    for n, rule in enumerate(["R1", "R2", "P1", "P2"], 2):
        assert {"element": rule, "evidence_unit": f"{document['id']}#{n}"} in lineage
    for n, elements in [(6, {"close_engagement", "handbook"}), (7, {"close_engagement", "P1", "handbook"})]:
        assert {e["element"] for e in lineage if e["evidence_unit"] == f"{document['id']}#{n}"} == elements
    assert (retired["source"], retired["date"], retired["clauses"]) == ("handbook", "2026-04-01", [
        "The discount pct of an engagement is retired from 2026-04-01. It is no longer recorded."
    ])
    assert (revision["source"], revision["date"], revision["clauses"]) == ("handbook", "2026-07-01", [
        "From 2026-07-01, for the day rate eur of an engagement, when sources disagree, take the value of the "
        "first of these sources that records one, in this order: erp, crm. A source that is not in this list "
        "never decides. This replaces the earlier rule for the day rate eur of an engagement."
    ])
    for doc, elements in [(retired, ["engagement_discount_pct@end", "handbook"]),
                          (revision, ["R2@end", "R3@start", "R3", "handbook"])]:
        assert {e["element"] for e in lineage if e["evidence_unit"] == f"{doc['id']}#1"} == set(elements)
    assert read(tmp_path / "clean/instances.json")["today"] == "2026-09-01"
    assert read(tmp_path / "raw/today.json") == {"today": "2026-09-01"}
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
            [sys.executable, "-m", "evalogy.cli", "ontology", "generate", str(input_path),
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
    latest = max(date.fromisoformat(r["date"]) for r in json.loads(seeded["raw/records/records.json"]))
    assert json.loads(seeded["raw/today.json"]) == {"today": (latest + timedelta(days=1)).isoformat()}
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
    messages = read(tmp_path / "raw/messages/messages.json")
    for row in messages:
        obj_id, = [i for i, ids in manifest["raw_records"].items() if row["id"] in ids]
        obj = clean[obj_id]
        status = conflicts.get(obj_id, {}).get("engagement_status", {}).get("chat", obj["properties"].get("engagement_status"))
        assert row["date"] == obj["dates"]["chat"]
        assert row["clauses"] == [f'The status of the engagement named "{obj["properties"]["engagement_title"]}" is {status}.']
        expected.update((row["id"] + "#1", name, obj_id) for name in ("chat", "engagement_status"))
    document, = read(tmp_path / "raw/documents/documents.json")
    expected.add((f"{document['id']}#1", "handbook", None))
    for n, rule in enumerate(["R1", "R2"], 2):
        for element in ("handbook", rule):
            expected.add((f"{document['id']}#{n}", element, None))
    entries = [(e["evidence_unit"], e["element"], e.get("clean_record")) for e in manifest["lineage"]]
    assert len(entries) == len(expected)
    assert set(entries) == expected
    assert {e for _, e, _ in expected} == (
        structure["object_types"].keys() | structure["properties"].keys() | structure["links"].keys() | {"chat", "crm", "erp", "handbook", "R1", "R2"}
    )
    assert set(manifest["raw_records"]) == clean.keys()
    assert sorted(i for ids in manifest["raw_records"].values() for i in ids) == sorted(r["id"] for r in records + messages)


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
    result = generate(out, "--seed", "0", ontology=ontology)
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
    ("C3", "client_account_owner", {"crm": "B"}, "two records or messages sources"),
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
    assert clean.pop("today") == "2026-11-08"
    properties = clean["instances"]["c-2"]["properties"]
    assert properties["client_account_owner"] == "H. Lane"
    original = (json.dumps(clean, sort_keys=True, separators=(",", ":")) + "\n").encode()
    assert hashlib.sha256(original).hexdigest() == "7a33c99408d73ffb9deb9ad45ce427154ae2979dde14cb37d5ed88aa12ea0651"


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
    inputs = [(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
              for data in ({"instances": read(CLEAN)["instances"]}, read(PLAN))]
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
    assert accepted == 44


def test_reporting_discrimination_preserves_draw(tmp_path):
    path = tmp_path / "seed10"
    args = ("--seed", "10")
    reported = generate(path, *args)
    required = generate(tmp_path / "same", *args, "--require-discriminating")
    assert reported.exit_code == required.exit_code == 0
    assert json.loads(reported.stdout) == json.loads(required.stdout)
    result = generate(tmp_path / "authored", "--clean-instances", str(CLEAN), "--conflict-plan", str(PLAN))
    assert json.loads(result.stdout)["non_discriminating_rules"] == ["R1"]


@pytest.mark.parametrize("today", [None, "2026-03-09", "20260310"])
def test_clean_instances_require_a_calendar_today_at_least_as_late_as_each_record(tmp_path, today):
    clean = read(CLEAN)
    if today is None:
        del clean["today"]
    else:
        clean["today"] = today
    path = tmp_path / "clean.json"
    path.write_text(json.dumps(clean))
    result = generate(tmp_path / "org", "--clean-instances", str(path))
    assert result.exit_code == 3 and "today" in result.output
    assert not (tmp_path / "org").exists()


def test_public_today_is_verified_during_regeneration(organisation, tmp_path):
    org, _ = organisation
    rewrite_receipt(org, {"raw/today.json": {"today": "2026-09-02"}})
    result = derive(BOREA / "ontology", org, tmp_path / "suite.json")
    assert result.exit_code == 3 and "raw data is not what" in result.output


def test_dated_organisation_publishes_suite_and_inventory(tmp_path):
    org, out = tmp_path / "org", tmp_path / "suite.json"
    result = generate(org, "--clean-instances", str(DATED_BOREA / "clean-instances.json"),
                      "--conflict-plan", str(PLAN), ontology=DATED_BOREA / "ontology")
    assert result.exit_code == 0, result.output
    result = derive(DATED_BOREA / "ontology", org, out)
    assert result.exit_code == 0, result.output
    assert read(out)["probes"] and read(out.with_suffix(".coverage"))["elements"]


@pytest.mark.parametrize(("group", "name"), [("object_types", "client"), ("sources", "crm")])
def test_generation_refuses_unsupported_periods(borea, tmp_path, group, name):
    path = borea / "structure.json"
    data = read(path)
    data[group][name]["period"] = {"end": "2027-01-01"}
    path.write_text(json.dumps(data))
    if group == "object_types":
        path = borea / "governance.json"
        governance = read(path)
        governance["precedence_rules"]["R1"]["period"] = {"end": "2027-01-01"}
        path.write_text(json.dumps(governance))
    out = tmp_path / "org"
    result = generate(out, "--seed", "71", ontology=borea)
    assert result.exit_code == 3 and "not supported yet" in result.output and name in result.output
    assert not out.exists()


def test_fields_and_links_follow_their_own_record_day(borea, tmp_path):
    path = borea / "structure.json"
    data = read(path)
    period = {"start": "2026-02-20", "end": "2026-03-10"}
    data["properties"]["engagement_day_rate_eur"]["period"] = period
    data["links"]["engagement_client"]["period"] = period
    path.write_text(json.dumps(data))
    path = borea / "governance.json"
    governance = read(path)
    governance["precedence_rules"]["R2"]["period"] = period
    path.write_text(json.dumps(governance))
    org = tmp_path / "org"
    result = generate(org, "--clean-instances", str(CLEAN), "--conflict-plan", str(PLAN), ontology=borea)
    assert result.exit_code == 0, result.output
    records = read(org / "raw/records/records.json")
    for r in records:
        fields = r["fields"]
        if key := fields.get("engagement_id"):
            assert ("day_rate_eur" in fields) == (key == "E2" or (key, r["source"]) == ("E3", "erp"))
            assert ("client" in fields) == ((key, r["source"]) == ("E2", "crm"))
    docs = read(org / "raw/documents/documents.json")
    assert docs == sorted(docs, key=lambda doc: (doc["date"], doc["id"]))
    endings = {doc["clauses"][0]: doc for doc in docs if doc["date"] == period["end"]}
    lineage = read(org / "private/manifest.json")["lineage"]
    for element, clause in [
        ("R2@end", "From 2026-03-10, the rule for the day rate eur of an engagement no longer applies."),
        ("engagement_client@end", "The client of an engagement is retired from 2026-03-10. It is no longer recorded."),
        ("engagement_day_rate_eur@end", "The day rate eur of an engagement is retired from 2026-03-10. It is no longer recorded."),
    ]:
        assert {"element": element, "evidence_unit": endings[clause]["id"] + "#1"} in lineage


def test_cannot_publish_an_announcement_after_today(tmp_path):
    data = read(DATED_BOREA / "clean-instances.json")
    data["today"] = "2026-06-30"
    path = tmp_path / "clean.json"
    path.write_text(json.dumps(data))
    out = tmp_path / "org"
    result = generate(out, "--clean-instances", str(path), ontology=DATED_BOREA / "ontology")
    assert result.exit_code == 3 and "after today" in result.output
    assert not out.exists()


def test_replacement_before_first_record_is_the_only_initial_rule_for_its_scope(borea, tmp_path):
    path = borea / "governance.json"
    governance = read(path)
    rules = governance["precedence_rules"]
    rules["R2"]["period"] = {"end": "2026-01-05"}
    rules["revision"] = {**rules["R2"], "period": {"start": "2026-01-05"}}
    path.write_text(json.dumps(governance))
    log_path = borea / "public_source_log.json"
    log = read(log_path)
    log["modelling_choices"].append("revision")
    log_path.write_text(json.dumps(log))
    org = tmp_path / "org"
    result = generate(org, "--clean-instances", str(CLEAN), ontology=borea)
    assert result.exit_code == 0, result.output
    policy, = read(org / "raw/documents/documents.json")
    assert policy["date"] == "2026-01-10"
    assert len(policy["clauses"]) == 3
    assert policy["clauses"][2].startswith("From 2026-01-05, for the day rate eur of an engagement, ")
    assert "replaces" not in policy["clauses"][2]
    unit = policy["id"] + "#3"
    lineage = read(org / "private/manifest.json")["lineage"]
    assert {e["element"] for e in lineage if e["evidence_unit"] == unit} == {
        "revision", "revision@start", "handbook",
    }


def test_generation_with_a_dated_source_explains_the_limit_before_checking_the_seed(borea, tmp_path):
    path = borea / "structure.json"
    structure = read(path)
    structure["sources"]["erp"]["period"] = {"start": "2026-01-10"}
    path.write_text(json.dumps(structure))
    result = generate(tmp_path / "org", "--seed", "71", "--require-discriminating", ontology=borea)
    assert result.exit_code == 3 and "sources.erp.period" in result.output and "not supported yet" in result.output


def test_generation_validates_the_current_record_dates(tmp_path):
    from evalogy.ontology import load_ontology
    from evalogy.ontology.generate import write_organisation
    from evalogy.ontology.instances import load_clean_instances

    ontology = load_ontology(BOREA / "ontology")
    clean = load_clean_instances(CLEAN, ontology.structure)
    clean.instances["E1"].dates["crm"] = date(2026, 9, 2)
    with pytest.raises(ValueError, match=r"instances.E1.dates.crm.*after today"):
        write_organisation(tmp_path / "org", ontology, clean)
    assert not (tmp_path / "org").exists()


def test_undated_input_requires_today_only_with_periods(tmp_path):
    clean = tmp_path / "clean.json"
    clean.write_text('{"instances":{}}')
    org = tmp_path / "org"
    result = generate(org, "--clean-instances", str(clean), ontology=BOREA / "structure-only")
    assert result.exit_code == 0, result.output
    assert read(org / "clean/instances.json")["today"] == "2026-01-01"
    assert read(org / "raw/today.json") == {"today": "2026-01-01"}
    result = generate(tmp_path / "dated", "--clean-instances", str(clean), ontology=DATED_BOREA / "ontology")
    assert result.exit_code == 3 and "today is required" in result.output
    assert not (tmp_path / "dated").exists()


@pytest.mark.parametrize(("group", "name"), [("roles", "consultant"), ("permissions", "P2")])
def test_generation_refuses_role_and_permission_periods(tmp_path, group, name):
    from shutil import copytree

    from evalogy.ontology import load_ontology

    ontology = copytree(DATED_BOREA / "ontology", tmp_path / "ontology")
    path = ontology / "governance.json"
    governance = read(path)
    governance[group][name]["period"] = {"start": "2025-01-01"}
    path.write_text(json.dumps(governance))
    load_ontology(ontology)
    org = tmp_path / "org"
    result = generate(org, "--seed", 1, ontology=ontology)
    assert result.exit_code == 3
    assert f"governance.json: {group}.{name}.period" in result.output and "not supported yet" in result.output
    assert not org.exists()


def test_plan_rejects_conflicting_binding_marks_on_the_same_record(tmp_path):
    plan = read(PLAN)
    plan["conflicts"]["C1"]["client_billing_contact"]["erp"] = {"binding": "ap@alder.example"}
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    result = generate(tmp_path / "org", "--clean-instances", CLEAN, "--conflict-plan", path)
    assert result.exit_code == 3
    assert "conflicts.C1." in result.output and ".erp" in result.output and "disagree on binding" in result.output


@pytest.mark.parametrize("in_plan", [False, True])
def test_refusal_phrase_cannot_be_a_recorded_text_value(tmp_path, in_plan):
    clean, plan = read(CLEAN), read(PLAN)
    value = '  "CaNNot   Determine."  '
    if in_plan:
        plan["conflicts"]["C1"]["client_billing_contact"]["erp"] = value
        location = "conflicts.C1.client_billing_contact.erp"
    else:
        clean["instances"]["C1"]["properties"]["client_name"] = value
        location = "C1.client_name"
    c, p = tmp_path / "clean.json", tmp_path / "plan.json"
    c.write_text(json.dumps(clean))
    p.write_text(json.dumps(plan))
    result = generate(tmp_path / "org", "--clean-instances", c, "--conflict-plan", p)
    assert result.exit_code == 3 and location in result.output and "cannot determine" in result.output


@pytest.mark.parametrize(("fixture", "digest"), [
    (BOREA, "b9420977002a15c96221e9aa64c9db63e81bb03b0873b76fa601e60d3bb607fe"),
    (DATED_BOREA, "08b93a8f1e38cbe4cdc8ce6a5af89821b72435be649ad611588c0ff2bf08eeb5"),
])
@pytest.mark.parametrize("options", [[], ["--noise", 0]])
def test_authored_borea_preserves_organisation_bytes(fixture, digest, tmp_path, options):
    result = generate(tmp_path / "org", *options, "--clean-instances", fixture / "clean-instances.json",
                      "--conflict-plan", fixture / "conflict-plan.json", ontology=fixture / "ontology")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["digests"]["organisation"] == digest


def test_seeded_omissions_remove_planned_conflicts_from_every_source(tmp_path):
    result = generate(tmp_path, "--seed", 4)
    assert result.exit_code == 0, result.output
    clean = read(tmp_path / "clean/instances.json")["instances"]
    conflicts = read(tmp_path / "private/conflict-plan.json")["conflicts"]
    records = read(tmp_path / "raw/records/records.json")
    for obj, prop in [("c-2", "client_billing_contact"), ("c-6", "engagement_status")]:
        owner = clean[obj]["object_type"]
        key = owner + "_id"
        assert prop not in clean[obj]["properties"] and prop not in conflicts.get(obj, {})
        rows = [r for r in records if r["fields"].get(key) == clean[obj]["properties"][key]]
        assert {r["source"] for r in rows} == {"crm", "erp"}
        assert all(prop.removeprefix(owner + "_") not in r["fields"] for r in rows)


def test_omitting_the_last_field_in_a_source_drops_its_record_and_date(tmp_path):
    sources = {"alpha": {"kind": "records"}, "beta": {"kind": "records"}}
    props = {
        "asset_id": {"owner": "asset", "value_type": {"one_of": ["A"]}, "sources": ["alpha"]},
        "price": {"owner": "asset", "value_type": "count", "sources": ["beta"]},
    }
    structure = {"sources": sources, "properties": props, "object_types": {"asset": {"key_property": "asset_id"}},
                 "links": {}}
    ontology = write_ontology(tmp_path / "ontology", structure,
                              {"public_sources": {}, "modelling_choices": ["asset", *sources, *props]})
    org = tmp_path / "org"
    result = generate(org, "--seed", 17, ontology=ontology)
    assert result.exit_code == 0, result.output
    clean = read(org / "clean/instances.json")
    assert clean["instances"]["c-1"]["properties"] == {"asset_id": "A"}
    row, = read(org / "raw/records/records.json")
    assert row["source"] == "alpha" and clean["instances"]["c-1"]["dates"] == {"alpha": row["date"]}
    assert date.fromisoformat(clean["today"]) == date.fromisoformat(row["date"]) + timedelta(days=1)


def test_seed_without_messages_keeps_all_artifact_digests(borea, tmp_path):
    structure = read(borea / "structure.json")
    del structure["sources"]["chat"]
    structure["properties"]["engagement_status"]["sources"].remove("chat")
    log = read(borea / "public_source_log.json")
    log["modelling_choices"].remove("chat")
    (borea / "structure.json").write_text(json.dumps(structure))
    (borea / "public_source_log.json").write_text(json.dumps(log))
    result = generate(tmp_path / "records-only", "--seed", 71, ontology=borea)
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["digests"] == RECORD_ONLY_DIGESTS
