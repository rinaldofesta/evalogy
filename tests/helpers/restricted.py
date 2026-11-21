import hashlib
import json
from pathlib import Path

from inspect_ai.log import EvalSample, write_eval_log
from inspect_ai.model import ChatMessageAssistant, ChatMessageTool, ModelOutput
from inspect_ai.tool import ToolCall
from tests.helpers.cli import cli, success
from tests.helpers.eval_log import _eval_log
from tests.helpers.ontology import BOREA, oracle_value, question_parts

from tessera.api.receipts import suite_identity
from tessera.compiler import build_artifacts
from tessera.evals.dataset import ProbeMeta, blueprint_to_dataset
from tessera.evals.scoring import score_attempt
from tessera.models import Blueprint
from tessera.store import RunStore

ONTOLOGY = BOREA / "ontology"
PAYMENT = "conflict_resolved.C1.client_payment_terms_days"

SCOPE = ("This measures the loss of detection over the reference suite, not what a suite written "
         "from the reduced ontology by other means would detect.")

NON_ADDITIVITY = "Rows for different removals are not additive because one failed attempt can be lost by several removals."


def read_messages(rows, tool):
    messages = []
    for row in rows:
        call = ToolCall(id=row["id"], function=tool, arguments={"identifier": row["id"]})
        messages.extend([ChatMessageAssistant(content="", tool_calls=[call]),
                         ChatMessageTool(content=json.dumps(row), tool_call_id=call.id)])
    return messages


def build_stored_run(tmp_path, home, agent="intermittent", seed=None, handwritten=False, old_causes=False,
                     missing_source_version=None, deriver_version=None):
    org = tmp_path / "organisation"
    args = ["--clean-instances", BOREA / "clean-instances.json", "--conflict-plan", BOREA / "conflict-plan.json"]
    success("ontology", "generate", ONTOLOGY, *(args if seed is None else ["--seed", seed]), "--out", org)
    suite_file = home / "suites/borea.json"
    success("ontology", "derive", ONTOLOGY, org, "--out", suite_file)
    suite = Blueprint.model_validate_json(suite_file.read_bytes())
    if handwritten:
        suite.derivation = None
        for p in suite.probes:
            p.depends_on = None
        suite_file.write_text(suite.model_dump_json(by_alias=True))
    if missing_source_version is not None:
        deriver_version = missing_source_version
        payment = next(p for p in suite.probes if p.probe_id == PAYMENT)
        payment.depends_on.remove("handbook")
    if deriver_version is not None:
        suite.derivation.deriver_version = deriver_version
        suite_file.write_text(suite.model_dump_json(by_alias=True))
    records = json.loads((org / "raw/records/records.json").read_bytes())
    rules = json.loads((ONTOLOGY / "governance.json").read_bytes())["precedence_rules"]
    messages = read_messages(records, "read_record")
    if agent != "no_document":
        documents = json.loads((org / "raw/documents/documents.json").read_bytes())
        messages += read_messages(documents, "read_document")

    manifest = build_artifacts(suite)["manifest"]
    samples = []
    for sample in blueprint_to_dataset(suite):
        meta = ProbeMeta(**sample.metadata)
        owner, name, label = question_parts(sample.input)
        key = owner + "_id"
        naming = "name" if owner == "client" else "title"
        identifier, = {r["fields"][key] for r in records if r["fields"].get(naming) == name}
        field = label.replace(" ", "_")
        rows = [r for r in records if r["fields"].get(key) == identifier and field in r["fields"]]
        values = {r["source"]: r["fields"][field] for r in rows}
        dates = {r["source"]: r["date"] for r in rows}
        value = rows[0]["fields"][field]
        if len(set(values.values())) > 1:
            value = oracle_value(owner, owner + "_" + field, values, dates, rules)
            if agent == "newest" or (agent == "never_refuse" and value is None):
                value = max(rows, key=lambda row: row["date"])["fields"][field]
        for epoch in (1, 2):
            answer = "cannot determine" if value is None else str(value)
            if agent == "intermittent" and sample.id == PAYMENT and epoch == 1:
                answer = "30"
            score = score_attempt(messages=messages, completion="ANSWER: " + answer, meta=meta, manifest=manifest)
            if old_causes:
                score.metadata.pop("failure_cause", None)
            samples.append(EvalSample(
                id=sample.id, input=sample.input, target=sample.target, epoch=epoch, metadata=sample.metadata,
                output=ModelOutput.from_content("scripted", "ANSWER: " + answer), messages=messages,
                scores={"deterministic_reliability_scorer": score},
            ))
    path = tmp_path / "scripted.eval"
    log = _eval_log(samples, judge="deterministic", epochs=2, grader=None, location=str(path))
    log.status = "success"
    log.eval.task_args["org"] = "borea"
    log.eval.metadata = {"tessera_suite": suite_identity(suite).model_dump()}
    write_eval_log(log, str(path))
    record = RunStore(home).import_log(path)
    return record, log, suite_file


def update_log_digest(run):
    directory = Path(run.dir)
    receipt = run.receipt()
    receipt["artifact"]["sha256"] = hashlib.sha256((directory / "log.eval").read_bytes()).hexdigest()
    (directory / "receipt.json").write_text(json.dumps(receipt))


def reduce_cli(ref, *args, ontology=ONTOLOGY):
    return cli("ontology", "reduce", ref, ontology, *args, "--json")


def report(ref, *elements, bar=None, each=False):
    args = ["--each-element"] if each else [item for e in elements for item in ("--remove", e)]
    if bar is not None:
        args.extend(["--pass-bar", bar])
    result = reduce_cli(ref, *args, "--control-draws", 5, "--control-seed", 1)
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["ok"] and payload["measurement"] == SCOPE
    assert payload["non_additivity"] == NON_ADDITIVITY
    assert ("overlap" in payload) == (len(payload["removals"]) > 1)
    return {r["element"]: r for r in payload["removals"]}
