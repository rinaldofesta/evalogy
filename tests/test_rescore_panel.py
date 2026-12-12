"""The post-hoc re-scoring reads each stored run as the report does."""

from __future__ import annotations

from pathlib import Path

import pytest
from inspect_ai.log import EvalSampleLimit, read_eval_log, write_eval_log
from inspect_ai.model import ModelOutput
from scripts.rescore_panel import rescore, run_meta

from evalogy.compiler import compile_blueprint
from evalogy.evals.scoring import DERIVED_SCORER_VERSION
from evalogy.models import Blueprint


def _stored_log(record) -> Path:
    return next(Path(record.dir).glob("*.eval"))


def test_an_attempt_the_clock_stopped_before_it_answered_is_rescored_as_stopped_not_failed(stored_run, tmp_path):
    record, _, suite_file = stored_run()
    path = _stored_log(record)
    log = read_eval_log(str(path))
    stalled = log.samples[0]
    stalled.output = ModelOutput.from_content("scripted", "")
    stalled.limit = EvalSampleLimit(type="time", limit=1800)
    write_eval_log(log, str(path))
    manifest = compile_blueprint(Blueprint.model_validate_json(suite_file.read_bytes()), tmp_path / "compiled")

    report, _ = rescore(record.id, manifest, DERIVED_SCORER_VERSION)

    failures = next(p["failures"] for p in report["probes"] if p["probe_id"] == str(stalled.id))
    assert {"epoch": stalled.epoch, "failure_cause": "stopped_by_clock"} in failures


def test_the_suite_digest_is_read_from_each_run_log(stored_run):
    record, _, _ = stored_run()
    path = _stored_log(record)
    log = read_eval_log(str(path))
    log.eval.metadata["evalogy_suite"]["blueprint_sha256"] = "another-suite"
    write_eval_log(log, str(path))

    assert run_meta(record.id, {"probes": []})["blueprint_sha256"] == "another-suite"


def _manifest(suite_file, tmp_path):
    return compile_blueprint(Blueprint.model_validate_json(suite_file.read_bytes()), tmp_path / "compiled")


def test_a_run_with_a_missing_attempt_is_not_rescored(stored_run, tmp_path):
    record, _, suite_file = stored_run()
    path = _stored_log(record)
    log = read_eval_log(str(path))
    log.samples = log.samples[1:]
    write_eval_log(log, str(path))

    with pytest.raises(SystemExit, match="missing outcome"):
        rescore(record.id, _manifest(suite_file, tmp_path), DERIVED_SCORER_VERSION)


def test_a_run_scored_by_another_scorer_than_the_panel_is_not_rescored(stored_run, tmp_path):
    record, _, suite_file = stored_run()

    with pytest.raises(SystemExit, match="scored by"):
        rescore(record.id, _manifest(suite_file, tmp_path), "det-derived-1")
