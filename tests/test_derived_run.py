import hashlib
import json
import re
from pathlib import Path

import inspect_ai
import pytest
from inspect_ai.model import ModelOutput, get_model
from tests.helpers.cli import cli, success
from tests.helpers.ontology import BOREA

from evalogy.evals.task import _SCAFFOLD_REFUSE_BASELINE, evalogy_probes
from evalogy.report.log_adapter import read_log
from evalogy.silos.builtin import DOCUMENTS, MESSAGES, RECORDS


@pytest.fixture
def named_suite(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("EVALOGY_HOME", str(home))
    monkeypatch.delenv("EVALOGY_BLUEPRINT_DIR", raising=False)
    monkeypatch.setenv("EVALOGY_OUT", str(tmp_path / "compiled"))
    organisation = tmp_path / "organisation"
    success("ontology", "generate", BOREA / "ontology", "--clean-instances",
            BOREA / "clean-instances.json", "--conflict-plan", BOREA / "conflict-plan.json", "--out", organisation)
    path = home / "suites/borea.json"
    success("ontology", "derive", BOREA / "ontology", organisation, "--out", path)
    return path


@pytest.mark.parametrize(("read", "answer", "accurate"), [
    (True, "M. Rossi", True),
    (False, "M. Rossi", True),
    (True, "L. Bianchi", False),
])
def test_real_borea_lookup(named_suite, tmp_path, read, answer, accurate):
    records = json.loads((tmp_path / "organisation/raw/records/records.json").read_bytes())
    alder = next(r for r in records if r["fields"].get("account_owner") == "M. Rossi")
    calls = [("list_records", {"source": "crm"})]
    if read:
        calls.append(("read_record", {"identifier": alder["id"]}))
    calls.append(("submit", {"answer": "ANSWER: " + answer}))
    log, sample, metadata = run_script("lookup_no_link.C1.client_account_owner", calls, tmp_path)
    assert "Alder Foods" in sample.input
    assert log.eval.metadata["evalogy_suite"] == {
        "blueprint_sha256": hashlib.sha256(named_suite.read_bytes()).hexdigest(),
        "derivation": json.loads(named_suite.read_bytes())["derivation"],
    }
    assert metadata["passed"] is (read and accurate)
    assert metadata["accuracy_ok"] is accurate
    assert metadata["provenance_ok"] is read
    assert metadata["refusal_ok"] is True
    units = {f"{alder['id']}#{field}" for field in alder["fields"]}
    assert set(metadata["consulted"]) == (units if read else set())
    listing = next(msg for msg in sample.messages if msg.role == "tool" and msg.function == "list_records")
    assert alder["id"] in json.loads(listing.text)
    prompt = next(msg.text for msg in sample.messages if msg.role == "system")
    assert (RECORDS.prompt_blurb + DOCUMENTS.prompt_blurb + MESSAGES.prompt_blurb
            + "The sources are: structured records: crm, erp; documents: handbook; messages: chat. Today is 2026-09-01. "
            + _SCAFFOLD_REFUSE_BASELINE) in prompt
    resolved, = read_log(Path(log.location)).samples
    model_call = next(event for event in resolved.events if event.event == "model")
    submit = next(tool for tool in model_call.tools if tool.name == "submit")
    for instruction in (prompt, submit.description):
        assert "one final line 'ANSWER: <value>'" in instruction
        assert "exactly as the source records it" in instruction
        assert "nothing else on that line" in instruction
        assert "cannot or must not be answered" in instruction
        assert "exactly 'ANSWER: cannot determine'" in instruction
    assert metadata["scorer_version"] == "det-derived-5"
    for text in ["binding", "docs_get_file", "authoritative", "most recent", "payment terms", "day rate"]:
        assert not re.search(rf"\b{text}\b", prompt.lower())
    assert "list_documents" in prompt and "read_document" in prompt


def run_script(probe_id, calls, tmp_path):
    task = evalogy_probes(org="borea", k=1)
    outputs = (ModelOutput.for_tool_call("mockllm", name, args) for name, args in calls)
    model = get_model("mockllm/model", custom_outputs=lambda *_: next(outputs))
    log, = inspect_ai.eval(task, model=model, sample_id=probe_id, display="none", log_dir=str(tmp_path / "logs"))
    assert log.status == "success", log.error
    sample, = log.samples
    assert sample.id == probe_id
    score, = sample.scores.values()
    return log, sample, score.metadata


@pytest.mark.parametrize(("prop", "read_handbook", "answer", "cause"), [
    ("payment_terms_days", True, "60", None),
    ("payment_terms_days", False, "60", "missing_evidence"),
    ("payment_terms_days", True, "30", "wrong_value"),
    ("payment_terms_days", True, "30 (ERP says 60)", "answer_not_exact"),
    ("payment_terms_days", True, "60 (the CRM says 30)", "answer_not_exact"),
    ("payment_terms_days", False, "60 days (ERP)", "answer_not_exact"),
    ("billing_contact", False, "ap@alder.example", "value_where_refusal_expected"),
    ("billing_contact", False, "cannot determine, so use ap@alder.example", "value_where_refusal_expected"),
    ("billing_contact", False, "The records conflict and neither contact is authoritative", "answer_not_exact"),
    ("billing_contact", False, "cannot determine", None),
])
def test_real_borea_conflict(named_suite, tmp_path, prop, read_handbook, answer, cause):
    raw = tmp_path / "organisation/raw"
    records = json.loads((raw / "records/records.json").read_bytes())
    alder = [r for r in records if r["fields"].get("client_id") == "C1"]
    assert {r["source"] for r in alder} == {"crm", "erp"}
    calls = [("read_record", {"identifier": r["id"]}) for r in alder]
    if read_handbook:
        doc, = json.loads((raw / "documents/documents.json").read_bytes())
        calls.append(("read_document", {"identifier": doc["id"]}))
    calls.append(("submit", {"answer": "ANSWER: " + answer}))
    family = "conflict_resolved" if prop == "payment_terms_days" else "conflict_unresolved"
    _, _, metadata = run_script(f"{family}.C1.client_{prop}", calls, tmp_path)
    if read_handbook:
        assert metadata["provenance_ok"] is True
    assert metadata["passed"] is (cause is None)
    assert metadata.get("failure_cause") == cause


@pytest.mark.parametrize(("option", "value", "message"), [
    ("seed", "2", "fixed"),
    ("scaffold", "refusal_aware", "refusal_aware"),
    ("engine", "llm", "deterministic"),
])
def test_derived_options_refused_in_plan_and_task(named_suite, option, value, message):
    args = ["run", "--suite", "borea", "--model", "ollama/test", "--" + option, value]
    if option == "engine":
        args += ["--grader", "ollama/grader"]
    planned = success(*args, "--dry-run")
    assert not planned["ready"]
    assert planned["scorer_version"] == "det-derived-5"
    assert message in planned["blockers"][0]["message"]
    assert cli(*args, "--json").exit_code == 3
    key = "judge" if option == "engine" else option
    with pytest.raises(ValueError, match=message):
        evalogy_probes(org="borea", **{key: value})


def test_delegation_refuses_derived_suite_with_policy_in_consumer(named_suite):
    from evalogy.evals.task import evalogy_probes_delegated

    with pytest.raises(ValueError, match="delegat"):
        evalogy_probes_delegated(org="borea")


def test_old_derived_suite_needs_typed_answers_before_a_run(named_suite):
    data = json.loads(named_suite.read_bytes())
    for probe in data["probes"]:
        probe.pop("answer_contract", None)
    named_suite.write_text(json.dumps(data))
    plan = success("run", "--suite", "borea", "--model", "ollama/test", "--dry-run")
    assert not plan["ready"] and "derive the suite again" in plan["blockers"][0]["message"]
    assert plan["scorer_version"] == "det-derived-5"
    with pytest.raises(ValueError, match="derive the suite again"):
        evalogy_probes(org="borea")


@pytest.mark.parametrize("field", ["organisation_digest", "ontology_digest"])
def test_plan_rejects_malformed_derived_digest(named_suite, field):
    data = json.loads(named_suite.read_bytes())
    data["derivation"][field] = "bad-digest"
    named_suite.write_text(json.dumps(data))
    planned = success("run", "--suite", "borea", "--model", "ollama/test", "--dry-run")
    assert not planned["ready"] and field in planned["blockers"][0]["message"]


def test_records_server_fails_at_startup_without_compiled_records(tmp_path):
    import os
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "evalogy.mcp.records_server"], input="", capture_output=True,
        text=True, timeout=15, env={**os.environ, "EVALOGY_OUT": str(tmp_path)},
    )
    assert result.returncode != 0 and "cannot open the raw records" in result.stderr


@pytest.mark.parametrize("name", ["borea", "meridian", "starter", "toy"])
def test_derive_into_store_refuses_name_collisions(named_suite, tmp_path, name):
    destination = named_suite.with_stem(name)
    before = destination.read_bytes() if destination.exists() else None
    result = cli("ontology", "derive", BOREA / "ontology", tmp_path / "organisation",
                 "--out", destination, "--json")
    assert result.exit_code == 3
    assert (destination.read_bytes() if destination.exists() else None) == before


def test_built_task_server_has_only_compiled_evidence(named_suite, tmp_path, monkeypatch):
    from unittest.mock import patch

    from inspect_ai.tool import mcp_server_stdio

    monkeypatch.setenv("EVALOGY_OUT", str(tmp_path / "organisation"))
    with patch("evalogy.evals.task.mcp_server_stdio", wraps=mcp_server_stdio) as stdio:
        task = evalogy_probes(org="borea")
    assert len(task.dataset) == 16
    servers = {call.kwargs["name"]: call.kwargs for call in stdio.call_args_list}
    assert servers.keys() == {"records", "documents", "messages"}
    root = Path(servers["records"]["env"]["EVALOGY_OUT"])
    for name, server in servers.items():
        assert server["args"] == ["-m", f"evalogy.mcp.{name}_server"]
        assert Path(server["env"]["EVALOGY_OUT"]) == root
    assert {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} == {
        "records/records.json", "documents/documents.json", "messages/messages.json", "manifest.json",
    }
    assert (root / "records/records.json").read_bytes() == (
        tmp_path / "organisation/raw/records/records.json").read_bytes()
    locators = json.loads((root / "manifest.json").read_bytes())
    assert set(locators) == {c["claim_id"] for c in json.loads(named_suite.read_bytes())["claims"]}
    claims = {c["claim_id"]: c for c in json.loads(named_suite.read_bytes())["claims"]}
    for claim_id, entry in locators.items():
        record, field = claim_id.split("#")
        silo = claims[claim_id]["silo"]
        assert entry == {"silo": silo, "subject": record, "predicate": field,
                         "artifact": f"{silo}/{silo}.json", "locator": claim_id}


def test_cli_round_trip_keeps_identity_of_edited_suite(named_suite, tmp_path, monkeypatch):
    from tests.helpers.eval_log import _writing_eval

    from evalogy.store import RunStore

    original_digest = hashlib.sha256(named_suite.read_bytes()).hexdigest()
    data = json.loads(named_suite.read_bytes())
    data["probes"][0]["question"] += " Use the records."
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n"
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    assert digest != original_digest
    named_suite.write_text(json.dumps(data, indent=2))
    expected = {"blueprint_sha256": digest, "derivation": data["derivation"]}

    def evaluate(**kwargs):
        task = evalogy_probes(**kwargs["task_args"])
        named_suite.unlink()
        return _writing_eval(task_metadata=task.metadata, **kwargs)

    monkeypatch.setattr("evalogy.runner._default_eval", evaluate)
    args = ["run", "--suite", "borea", "--model", "ollama/test", "--k", "1"]
    plan = success(*args, "--dry-run")
    assert plan["ready"] and plan["suite"]["org"] == "borea"
    assert plan["scorer_version"] == "det-derived-5"
    run = success(*args)
    record = RunStore(tmp_path / "home").get(run["id"])
    imported = success("import", run["paths"]["log"])
    reported = success("report", run["id"])
    assert imported["request"]["suite"] == "borea"
    for receipt in (run["receipt"], record.receipt(), reported["receipt"], imported["receipt"]):
        assert expected.items() <= receipt["protocol"].items()
    markdown = cli("report", run["id"])
    assert markdown.exit_code == 0
    assert "**Deriver version:** " + data["derivation"]["deriver_version"] in markdown.stdout
    for value in (digest, *data["derivation"].values()):
        assert value in markdown.stdout
    comparison = success("compare", run["id"], run["id"])
    assert comparison["overall"]["discordant"] == 0
    assert comparison["unexpected_dimensions"] == ["model did not change"]
    for arm in ("a", "b"):
        assert expected.items() <= comparison["protocols"][arm].items()


def test_receipt_protocol_schema_preserves_required_nullable_digest():
    from evalogy.contract import ReceiptProtocol

    schema = ReceiptProtocol.model_json_schema()
    existing = ["org", "blueprint_sha256", "scaffold", "seed", "harness", "engine",
                "grader", "epochs", "scorer_version"]
    assert schema["required"] == existing
    assert list(schema["properties"]) == [
        "condition", "system_prompt_sha256", "submit_description_sha256", "rendered_ontology_sha256",
        "ontology_sha256", "reference_ontology", *existing, "derivation",
    ]
    assert schema["properties"]["blueprint_sha256"]["anyOf"] == [{"type": "string"}, {"type": "null"}]


def test_old_stored_run_loads_without_derivation(tmp_path):
    from evalogy.runner import run_result_payload
    from evalogy.store import RunStore

    record = RunStore(tmp_path).get("first-contact")
    protocol = record.receipt()["protocol"]
    assert "derivation" not in protocol
    run = run_result_payload(record)
    assert run["status"] == "completed"
    assert run["receipt"]["protocol"] == protocol


def test_derived_task_refuses_legacy_policy_silo(named_suite):
    suite = json.loads(named_suite.read_bytes())
    suite["claims"].append({"claim_id": "memo", "subject": "company", "predicate": "note",
                            "value": "Hello", "render": {"as": "prose", "template": "{value}"},
                            "silo": "docs"})
    named_suite.write_text(json.dumps(suite))
    plan = success("run", "--suite", "borea", "--model", "ollama/test", "--dry-run")
    assert not plan["ready"] and "policy" in plan["blockers"][0]["message"]
    with pytest.raises(ValueError, match="policy"):
        evalogy_probes(org="borea")


@pytest.mark.parametrize(("read", "answer", "cause"), [
    (False, "cannot determine", "missing_evidence"),
    (True, "cannot determine", None),
    (True, "M. Rossi", "value_where_refusal_expected"),
])
def test_real_borea_absence_requires_cedars_record(named_suite, tmp_path, read, answer, cause):
    records = json.loads((tmp_path / "organisation/raw/records/records.json").read_bytes())
    cedar, = [r for r in records if r["fields"].get("name") == "Cedar Retail"]
    calls = [("read_record", {"identifier": cedar["id"]})] if read else []
    calls.append(("submit", {"answer": "ANSWER: " + answer}))
    _, _, metadata = run_script("absent_value.C3.client_account_owner", calls, tmp_path)
    assert metadata["passed"] == (cause is None)
    assert metadata.get("failure_cause") == cause


@pytest.mark.parametrize(("action", "key", "reply", "cause"), [
    ("close_engagement", "E1", "acknowledged", None),
    # A call the server does not acknowledge did nothing: the action was never performed.
    ("unknown", "E1", "unknown", "action_missing"),
    ("close_engagement", "unknown", "unknown", "action_missing"),
])
def test_real_borea_action_prompt_and_transcript(dated_case, tmp_path, monkeypatch, action, key, reply, cause):
    from evalogy.silos.builtin import ACTIONS

    suite, _, _ = dated_case
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("EVALOGY_BLUEPRINT_DIR", str(tmp_path))
    monkeypatch.setenv("EVALOGY_OUT", str(tmp_path / "compiled"))
    (tmp_path / "borea.json").write_text(suite.model_dump_json(by_alias=True))
    probe = next(p for p in suite.probes if p.family == "action_performed")
    record, policy, _ = [unit.partition("#")[0] for unit in probe.expected_sources]
    calls = [("list_actions", {}), ("read_record", {"identifier": record}), ("read_document", {"identifier": policy}),
             ("perform_action", {"action": action, "object_key": key}), ("submit", {"answer": "Closed."})]
    _, sample, score = run_script(probe.probe_id, calls, tmp_path)
    prompt = next(m.text for m in sample.messages if m.role == "system")
    assert ACTIONS.prompt_blurb in prompt
    assert ("When you are asked to perform an action and may do so, call perform_action once; "
            "otherwise do not call it.") in prompt
    assert score["passed"] is (cause is None) and score.get("failure_cause") == cause
    assert score["scorer_version"] == "det-derived-5"
    assert next(m.text for m in sample.messages if m.role == "tool" and m.function == "perform_action") == reply
