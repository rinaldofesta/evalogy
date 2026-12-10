"""Scripted private model traffic and captured operator output."""

import json
import os
import sys
from pathlib import Path

from inspect_ai.log import EvalSample, write_eval_log
from inspect_ai.model import ModelOutput
from tests.helpers.builder import call
from tests.helpers.cli import cli
from tests.helpers.eval_log import _writing_eval

from evalogy.compiler import build_artifacts
from evalogy.evals.dataset import ProbeMeta
from evalogy.evals.scoring import score_attempt
from evalogy.evals.task import evalogy_probes
from evalogy.models import Blueprint


def capture(outputs, *args, code=0):
    result = cli(*args)
    command = " ".join(args[:2]) if args[0] in ("ontology", "leaderboard") else args[0]
    if command == "report" and str(args[1]).endswith(".eval"):
        command += " .eval"
    if code and command == "ontology derive":
        command += " invalid"
    if "--dry-run" in args:
        command += " --dry-run"
    if "--manifest" in args:
        command += " --manifest"
    output = result.output
    if "--out" in args and (args[0] == "leaderboard" or command in ("ontology compare", "ontology baselines")):
        output += Path(args[args.index("--out") + 1]).read_text()
    assert result.exit_code == code, (command, result.exit_code)
    assert output.strip(), command
    outputs.append((command, output))
    return result.stdout


def answer_builder(first_record, submission, messages, *_):
    if messages[-1].role == "user":
        return call("read", identifier=first_record["id"])
    assert json.loads(messages[-1].text) == first_record
    return call("submit", submission=submission)


def answer_run(*, expected_subject=None, **kwargs):
    task = evalogy_probes(**kwargs["task_args"])
    if expected_subject is not None:
        assert any(expected_subject in sample.input for sample in task.dataset)
    log = _writing_eval(task_metadata=task.metadata, **kwargs)
    print("CANARY-ANSWER", file=sys.stderr)
    os.write(2, b"CANARY-ANSWER\n")

    name = kwargs["task_args"]["org"]
    blueprint = Blueprint.model_validate_json((Path(os.environ["EVALOGY_BLUEPRINT_DIR"]) / f"{name}.json").read_bytes())
    assert task.dataset[0].input == blueprint.probes[0].question
    manifest = build_artifacts(blueprint)["manifest"]
    log.status = "success"
    log.samples = []
    for sample in task.dataset:
        answer = "CANARY-ANSWER"
        score = score_attempt(messages=[], completion=answer, meta=ProbeMeta(**sample.metadata), manifest=manifest)
        log.samples.append(EvalSample(id=sample.id, input=sample.input, target=sample.target, epoch=1,
                                      metadata=sample.metadata, output=ModelOutput.from_content("scripted", answer),
                                      scores={"deterministic_reliability_scorer": score}))
    write_eval_log(log, log.location)
    return log
