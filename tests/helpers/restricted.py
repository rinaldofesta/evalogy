import hashlib
import json
from pathlib import Path

from inspect_ai.log import EvalSample, write_eval_log
from inspect_ai.model import ModelOutput
from tests.helpers.cli import cli, success
from tests.helpers.eval_log import _eval_log
from tests.helpers.ontology import BOREA

from evalogy.api.receipts import suite_identity
from evalogy.compiler import build_artifacts
from evalogy.evals.baselines import public_reads, read_actions, strategy_attempt
from evalogy.evals.dataset import ProbeMeta, blueprint_to_dataset
from evalogy.evals.scoring import score_attempt
from evalogy.evals.task import _prompt_for
from evalogy.models import Blueprint
from evalogy.ontology.actions import ActionTargets
from evalogy.ontology.strategies import question_evidence
from evalogy.store import RunStore

ONTOLOGY = BOREA / "ontology"
PAYMENT = "conflict_resolved.C1.client_payment_terms_days"

SCOPE = ("This measures the loss of detection over the reference suite, not what a suite written "
         "from the reduced ontology by other means would detect.")

NON_ADDITIVITY = "Rows for different removals are not additive because one failed attempt can be lost by several removals."


def build_stored_run(tmp_path, home, agent="intermittent", seed=None, handwritten=False, old_causes=False,
                     missing_source_version=None, deriver_version=None, fixture=BOREA, noise=0, sealed=False):
    org = tmp_path / "organisation"
    args = ["--clean-instances", fixture / "clean-instances.json", "--conflict-plan", fixture / "conflict-plan.json"]
    success("ontology", "generate", fixture / "ontology", *(["--sealed"] if sealed else []), *(args if seed is None else ["--seed", seed]), "--noise", noise, "--out", org)
    suite_file = home / "suites/borea.json"
    success("ontology", "derive", fixture / "ontology", org, "--out", suite_file)
    suite = Blueprint.model_validate_json(suite_file.read_bytes())
    artifacts = build_artifacts(suite)
    actions = [ActionTargets.model_validate(row) for row in artifacts["plugins"].get("actions", [])]
    records, documents, posts, messages = public_reads(_prompt_for(suite, "baseline"), artifacts["plugins"])
    catalogue = read_actions(actions, messages)
    if agent == "no_document":
        messages = [item for call, reply in zip(messages[::2], messages[1::2], strict=True)
                    if call.tool_calls[0].function not in ("list_documents", "read_document") for item in (call, reply)]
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
    strategy = "rule_follower" if agent in ("no_document", "intermittent") else agent
    manifest = artifacts["manifest"]
    samples = []
    for sample in blueprint_to_dataset(suite):
        meta = ProbeMeta(**sample.metadata)
        evidence = question_evidence(sample.input, records, documents, posts=posts, catalogue=catalogue)
        submission, attempt = strategy_attempt(strategy, evidence, messages, actions)
        for epoch in (1, 2):
            answer = submission
            if agent == "intermittent" and sample.id == PAYMENT and epoch == 1:
                answer = "ANSWER: 30"
            score = score_attempt(messages=attempt, completion=answer, meta=meta, manifest=manifest)
            if old_causes:
                score.metadata.pop("failure_cause", None)
            samples.append(EvalSample(
                id=sample.id, input=sample.input, target=sample.target, epoch=epoch, metadata=sample.metadata,
                output=ModelOutput.from_content("scripted", answer), messages=attempt,
                scores={"deterministic_reliability_scorer": score},
            ))
    path = tmp_path / "scripted.eval"
    log = _eval_log(samples, judge="deterministic", epochs=2, grader=None, location=str(path))
    log.status = "success"
    log.eval.task_args["org"] = "borea"
    log.eval.metadata = {"evalogy_suite": suite_identity(suite).model_dump()}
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
