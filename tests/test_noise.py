import json
from datetime import date, timedelta

import pytest
from tests.helpers.derived import (
    check_absence_records,
    check_inventory,
    check_reachable,
    check_truth,
    oracle_inputs,
)
from tests.helpers.noise import borea_inputs, check_raw_noise
from tests.helpers.ontology import (
    DATED_BOREA,
    generate,
    read,
    rewrite_receipt,
    success,
    write_ontology,
)
from tests.helpers.restricted import report
from tests.helpers.sufficient import required_failures

from evalogy.compiler import compile_blueprint
from evalogy.evals.baselines import baseline_report, record_call
from evalogy.evals.dataset import ProbeMeta, blueprint_to_dataset
from evalogy.evals.scoring import score_attempt
from evalogy.ontology import load_ontology
from evalogy.ontology.derive import derive_with_inventory
from evalogy.ontology.formats import StructuredRecord, canonical_bytes
from evalogy.ontology.reduction import reduce_ontology, restrict_suite
from evalogy.ontology.strategies import question_evidence, rule_follower, strategy_submission


def test_level_one_numeric_suffixes_use_only_field_unit_words(tmp_path):
    units = ("days", "hours", "months", "years", "eur", "usd", "gbp", "pct", "percent")
    values = {f"payment_terms_{unit}": 60 for unit in units}
    values.update(payment_terms=60, total=1200)
    properties = {field: {"owner": "order", "value_type": "count", "sources": ["ledger"]} for field in values}
    properties["order_id"] = {"owner": "order", "value_type": "text", "sources": ["ledger"]}
    ontology = write_ontology(tmp_path / "ontology", {
        "sources": {"ledger": {"kind": "records"}}, "object_types": {"order": {"key_property": "order_id"}},
        "properties": properties, "links": {},
    }, {"public_sources": {}, "modelling_choices": ["order", "ledger", *properties]})
    clean = tmp_path / "clean.json"
    clean.write_text(json.dumps({"today": "2026-01-01", "instances": {
        key: {"object_type": "order", "properties": {"order_id": key, **values}, "dates": {"ledger": "2026-01-01"}}
        for key in (f"O{i}" for i in range(24))
    }}))
    out = tmp_path / "org"
    success(generate(out, "--clean-instances", clean, "--noise", 1, ontology=ontology))
    rows = read(out / "raw/records/records.json")
    for unit in units:
        assert {r["fields"][f"payment_terms_{unit}"] for r in rows} == {60, f"60 {unit}"}
    assert {r["fields"]["payment_terms"] for r in rows} == {60}
    assert {r["fields"]["total"] for r in rows} == {1200, "1,200"}


@pytest.mark.parametrize(("seed", "history"), [
    *((seed, False) for seed in [None, *range(100)]), *((seed, True) for seed in range(100)),
])
def test_noise_preserves_every_probe(tmp_path, monkeypatch, seed, history, record_property):
    directory = DATED_BOREA / "ontology"
    ontology = load_ontology(directory)
    args = borea_inputs(seed)
    if history:
        args.append("--with-history")
    reference = tmp_path / "0"
    pins = success(generate(reference, *args, ontology=directory))["digests"]
    base, skipped, inventory = derive_with_inventory(ontology, reference)
    expected = {p.probe_id for p in base.probes}
    if history:
        current = {p.probe_id: p for p in base.probes if not p.as_of}
        assert any(p.as_of and (other := current.get(p.probe_id.rsplit(".", 1)[0]))
                   and p.expected_answer and other.expected_answer and p.expected_answer != other.expected_answer
                   for p in base.probes)
    base_scores = baseline_report(base)["strategies"]
    record_property("baseline0", json.dumps({s: r["passed"] for s, r in base_scores.items()}))
    record_property("total", len(expected))
    previous = read(reference / "raw/records/records.json")
    base_inputs = oracle_inputs(reference, directory)
    check_absence_records(base.probes, *base_inputs[:2], previous, base.derivation.today)
    base_out = tmp_path / "compiled-0"
    compile_blueprint(base, base_out)
    monkeypatch.setenv("EVALOGY_OUT", str(base_out))
    assert not (failures := required_failures(base)), failures
    if history:
        assert check_truth(base.probes, *base_inputs, base.derivation.today) == expected
        assert check_inventory(base.probes, *base_inputs, base.derivation.today) == expected
        assert check_reachable(base) == expected
        assert base_scores["rule_follower"]["passed"] == len(expected)
    chat_removed = reduce_ontology(ontology, "chat").coverage
    for level in (1, 2, 3):
        org = tmp_path / str(level)
        digests = success(generate(org, *args, "--noise", level, ontology=directory))["digests"]
        for path in ("clean/instances.json", "private/conflict-plan.json", "private/salt.json", "raw/today.json",
                     "raw/documents/documents.json", "raw/messages/messages.json"):
            assert digests.get(path) == pins.get(path)
        rows = read(org / "raw/records/records.json")
        if level > 1:
            assert rows[:len(previous)] == previous
        previous = rows
        suite, omitted, coverage = derive_with_inventory(ontology, org)
        assert (omitted, coverage) == (skipped, inventory)
        assert suite.derivation.noise == level
        for before, after in zip(base.probes, suite.probes, strict=True):
            assert before.model_dump(exclude={"distractor_values"}) == after.model_dump(exclude={"distractor_values"})
            assert set(before.distractor_values or []) <= set(after.distractor_values or [])
        inputs = oracle_inputs(org, directory)
        check_absence_records(suite.probes, *inputs[:2], rows, suite.derivation.today)
        assert check_inventory(suite.probes, *inputs, suite.derivation.today) == expected
        out = tmp_path / f"compiled-{level}"
        manifest = compile_blueprint(suite, out)
        stale, counts = check_raw_noise(org, reference, inputs, level, manifest)
        record_property(f"counts{level}", json.dumps(counts))
        probe_dates = {probe.as_of for probe in suite.probes}
        assert all(day not in probe_dates for values in stale.values() for day, _ in values)
        assert check_truth(suite.probes, *inputs, suite.derivation.today, stale=stale) == expected
        monkeypatch.setenv("EVALOGY_OUT", str(out))
        assert check_reachable(suite) == expected
        chat = {c.claim_id for c in suite.claims if c.source == "chat"}
        assert restrict_suite(suite, chat_removed) == [p for p in suite.probes if chat.isdisjoint(p.expected_sources)]
        scores = baseline_report(suite)
        assert scores["ok"], scores["strategies"]["rule_follower"]
        assert scores["strategies"] == base_scores
        record_property(f"baseline{level}", json.dumps({s: r["passed"] for s, r in scores["strategies"].items()}))


@pytest.mark.parametrize("seed", [None, 0])
def test_copy_only_transcript(tmp_path, seed):
    directory = DATED_BOREA / "ontology"
    args = borea_inputs(seed)
    success(generate(tmp_path, *args, "--noise", 2, ontology=directory))
    suite, _, _ = derive_with_inventory(load_ontology(directory), tmp_path)
    manifest = compile_blueprint(suite, tmp_path / "compiled")
    records = read(tmp_path / "raw/records/records.json")
    messages = []
    original_units = set()
    copies = []
    for row in records:
        if any(manifest[f"{row['id']}#{f}"].get("duplicate_of") for f in row["fields"]):
            copies.append(StructuredRecord.model_validate(row))
            original_units.update(manifest[f"{row['id']}#{f}"]["duplicate_of"] for f in row["fields"])
            record_call(messages, "read_record", {"identifier": row["id"]}, canonical_bytes(row).decode())
    assert messages
    passed = []
    for sample in blueprint_to_dataset(suite):
        meta = ProbeMeta.model_validate(sample.metadata)
        if meta.family == "lookup_no_link" and set(meta.expected_sources) <= original_units:
            evidence = question_evidence(sample.input, copies, [])
            answer = strategy_submission("rule_follower", evidence)
            grade = score_attempt(messages=messages, completion=answer, meta=meta, manifest=manifest)
            assert grade.metadata["passed"], (sample.id, answer, grade.metadata)
            passed.append(sample.id)
    assert passed


def test_reduce_replays_noised_run(stored_run):
    run, _, _ = stored_run(noise=3)
    assert report(run.id, "R1")["R1"]["detections_lost"]["failed_attempts"] == 1


@pytest.mark.parametrize("mutation", ["rejected form", "newer stale record", "unrelated link"])
def test_rejects_resigned_noise_mutation(tmp_path, monkeypatch, mutation):
    directory = DATED_BOREA / "ontology"
    path = "raw/records/records.json"
    seed = 1
    success(generate(tmp_path, "--seed", seed, "--noise", 3, ontology=directory))
    ontology = load_ontology(directory)
    suite, _, _ = derive_with_inventory(ontology, tmp_path)
    manifest = compile_blueprint(suite, tmp_path / "compiled")
    reference = tmp_path / "reference"
    success(generate(reference, "--seed", seed, ontology=directory))
    rows = read(tmp_path / path)
    if mutation == "rejected form":
        next(r for r in rows if "days_sold" in r["fields"])["fields"]["days_sold"] = "three cats"
    elif mutation == "newer stale record":
        row, original = next((a, b) for a in rows for b in rows if a["source"] == b["source"] and a["date"] < b["date"]
                             and a["fields"].get("client_id") == b["fields"].get("client_id")
                             and "account_owner" in a["fields"] and a["fields"]["account_owner"] != b["fields"].get("account_owner"))
        row["date"] = (date.fromisoformat(original["date"]) + timedelta(days=1)).isoformat()
        assert row["date"] <= suite.derivation.today
        compiled = tmp_path / "compiled"
        (compiled / "records/records.json").write_bytes(canonical_bytes(rows))
        monkeypatch.setenv("EVALOGY_OUT", str(compiled))
        with pytest.raises(AssertionError):
            check_reachable(suite)
    else:
        real = read(tmp_path / "clean/instances.json")["instances"].values()
        keys = {v for obj in real for k, v in obj["properties"].items() if k.endswith("_id")}
        row = next(r for r in rows if r["fields"].get("engagement_id") is not None and r["fields"]["engagement_id"] not in keys)
        row["fields"]["client"] = next(obj["properties"]["client_id"] for obj in real if obj["object_type"] == "client")
    rewrite_receipt(tmp_path, {path: rows})
    with pytest.raises(AssertionError):
        check_raw_noise(tmp_path, reference, oracle_inputs(tmp_path, directory), 3, manifest)
    with pytest.raises(ValueError, match="raw data"):
        derive_with_inventory(load_ontology(directory), tmp_path)


@pytest.mark.parametrize("level", ["-1", "4", "off"])
def test_invalid_noise_leaves_no_output(tmp_path, level):
    org = tmp_path / "organisation"
    result = generate(org, "--seed", 0, "--noise", level)
    assert result.exit_code == 3 and "--noise" in json.loads(result.output)["error"]["message"]
    assert not org.exists()


def test_stale_competitors_receive_their_failure_cause(tmp_path):
    from evalogy.evals.exact_answers import answer_cause

    directory = DATED_BOREA / "ontology"
    ontology = load_ontology(directory)
    for level in (0, 2):
        org = tmp_path / str(level)
        success(generate(org, "--seed", 0, "--noise", level, ontology=directory))
    base, _, _ = derive_with_inventory(ontology, tmp_path / "0")
    suite, _, _ = derive_with_inventory(ontology, tmp_path / "2")
    checked = set()
    for probe, original in zip(suite.probes, base.probes, strict=True):
        for value in set(probe.distractor_values or []) - set(original.distractor_values or []):
            cause = answer_cause(value, probe.expected_answer, probe.answer_contract, probe.distractor_values)
            assert cause == ("wrong_value" if probe.expected_answer is not None else "value_where_refusal_expected")
            checked.add(cause)
    assert checked


def test_invalid_copy_cannot_credit_unrelated_evidence(tmp_path):
    from evalogy.compiler import build_artifacts

    directory = DATED_BOREA / "ontology"
    success(generate(tmp_path, "--seed", 0, "--noise", 2, ontology=directory))
    suite, _, _ = derive_with_inventory(load_ontology(directory), tmp_path)
    copy = next(c for c in suite.claims if c.duplicate_of)
    copy.duplicate_of = next(c.claim_id for c in suite.claims if c.silo == "documents")
    with pytest.raises(ValueError, match="duplicate"):
        build_artifacts(suite)


def test_unrelated_engagement_does_not_enter_reverse_count(function_case, monkeypatch, tmp_path):
    function = {"owner": "client", "value_type": "count",
                "expression": {"op": "count", "link": "engagement_client", "direction": "reverse"}}
    _, _, directory, _ = function_case({"engagements": function})
    org = tmp_path / "seeded"
    success(generate(org, "--seed", 1, "--noise", 3, ontology=directory))
    suite, _, _ = derive_with_inventory(load_ontology(directory), org)
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    assert check_reachable(suite) == {p.probe_id for p in suite.probes}
    rows = [StructuredRecord.model_validate(r) for r in read(org / "raw/records/records.json")]
    probe = next(p for p in suite.probes if p.family == "function_result")
    instances = read(org / "clean/instances.json")["instances"]
    engagements = {obj["properties"]["engagement_id"] for obj in instances.values() if obj["object_type"] == "engagement"}
    unrelated = next(r for r in rows if "engagement_id" in r.fields and r.fields["engagement_id"] not in engagements)
    unrelated.fields["client"] = instances[probe.probe_id.split(".")[1]]["properties"]["client_id"]
    assert rule_follower(question_evidence(probe.question, rows, [])) == str(int(probe.expected_answer) + 1)


def test_unrelated_record_in_declared_source_without_clean_rows(tmp_path):
    directory = DATED_BOREA / "structure-only"
    clean = tmp_path / "clean.json"
    clean.write_text(json.dumps({"instances": {"C": {"object_type": "client", "properties": {"client_id": "C", "client_name": "Alder"},
                                                     "dates": {"crm": "2026-01-01"}}}, "today": "2026-01-01"}))
    org = tmp_path / "org"
    success(generate(org, "--clean-instances", clean, "--noise", 3, ontology=directory))
    extra = [r for r in read(org / "raw/records/records.json") if r["fields"].get("client_id") != "C"]
    assert sorted(r["source"] for r in extra) == ["crm", "erp"]


def test_noise_metadata_must_regenerate_byte_for_byte(tmp_path):
    directory = DATED_BOREA / "ontology"
    success(generate(tmp_path, "--seed", 0, "--noise", 1, ontology=directory))
    path = "private/noise.json"
    rewrite_receipt(tmp_path, {path: (tmp_path / path).read_bytes() + b" "})
    with pytest.raises(ValueError, match="noise"):
        derive_with_inventory(load_ontology(directory), tmp_path)


def test_public_reader_preserves_literal_numeric_looking_text():
    records = [StructuredRecord(id=s, source=s, date=date(2026, 1, 1), fields={"client_id": "C", "name": "Alder", "days": value})
               for s, value in (("crm", "1,200"), ("erp", "1200 days"))]
    evidence = question_evidence('What is the days of the client named "Alder"?', records, [])
    assert rule_follower(evidence) is None


def test_numeric_action_precondition_uses_public_type(action_inputs, tmp_path, monkeypatch):
    from evalogy.ontology.generate import write_organisation
    from evalogy.ontology.noise import Noise
    from evalogy.ontology.structure import Ontology

    data, clean, plan = action_inputs
    data["behaviour"]["actions"]["close_engagement"]["precondition"] = {"property": "engagement_days_sold", "values": [10]}
    ontology = Ontology.model_validate(data)
    write_organisation(tmp_path, ontology, clean, plan, salt=f"{1:064x}", noise=Noise(level=3))
    suite, _, _ = derive_with_inventory(ontology, tmp_path)
    operands = [c.value for c in suite.claims if c.silo == "records" and c.predicate == "days_sold" and not c.duplicate_of]
    assert any(isinstance(v, int) for v in operands)
    assert any(isinstance(v, str) for v in operands)
    compile_blueprint(suite, tmp_path / "compiled")
    monkeypatch.setenv("EVALOGY_OUT", str(tmp_path / "compiled"))
    assert not (failures := required_failures(suite)), failures
    assert baseline_report(suite)["ok"]
