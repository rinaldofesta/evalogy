"""Re-score the stored panel runs with the current derived scorer and run the panel analysis on them.

    uv run python scripts/rescore_panel.py panel.json > rescored.json

Post-hoc analysis (docs/panel-preregistration.md, amendment 3). Every attempt is scored again from its
stored transcript; the output lists every attempt whose outcome changed, so a reader can check that only
the intended rule moved it. Stored runs and their reports are not modified.
"""

from __future__ import annotations

import collections
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from inspect_ai.log import read_eval_log

from evalogy import paths
from evalogy.compiler import compile_blueprint
from evalogy.evals.dataset import ProbeMeta
from evalogy.evals.scoring import DERIVED_SCORER_VERSION, provided_sources, score_attempt
from evalogy.models import Blueprint
from evalogy.report.log_adapter import failure_cause, incomplete_attempts, log_header

sys.path.insert(0, str(Path(__file__).parent))
from panel_analysis import analyse  # noqa: E402


def rescore(run_id: str, manifest: dict[str, dict], scorer: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Score every stored attempt again; only a complete log the panel's scorer graded is eligible."""
    log = read_eval_log(str(next((paths.runs_dir() / run_id).glob("*.eval"))))
    if problems := incomplete_attempts(log):
        raise SystemExit(f"{run_id}: {problems[0]}")
    if (stored_scorer := log_header(log).scorer_version) != scorer:
        raise SystemExit(f"{run_id}: scored by {stored_scorer}, the panel names {scorer}")
    metadata = log.eval.metadata or {}
    provided = provided_sources(manifest, metadata.get("evalogy_condition"))
    marker = metadata.get("evalogy_submit_marker")
    failures: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    changes = []
    for sample in log.samples or []:
        stored = next(iter(sample.scores.values())).metadata or {}
        meta = ProbeMeta.model_validate(sample.metadata)
        new = score_attempt(messages=sample.messages, completion=sample.output.completion, meta=meta,
                            manifest=manifest, provided=provided, marker=marker).metadata
        failures.setdefault(str(sample.id), [])
        if not new["passed"]:
            failures[str(sample.id)].append({"epoch": sample.epoch, "failure_cause": failure_cause(sample, new)})
        if (stored["passed"], stored.get("failure_cause")) != (new["passed"], new.get("failure_cause")):
            changes.append({"probe_id": str(sample.id), "epoch": sample.epoch, "family": meta.family,
                            "from": stored.get("failure_cause") or "passed", "to": new.get("failure_cause") or "passed"})
    probes = [{"probe_id": probe, "failures": failed} for probe, failed in sorted(failures.items())]
    return {"probes": probes}, changes


def run_meta(run_id: str, report: dict[str, Any]) -> dict[str, Any]:
    """What the analysis checks a run against, read from its record and its own log."""
    record = json.loads((paths.runs_dir() / run_id / "run.json").read_text())
    request = record["request"]
    log = read_eval_log(str(next((paths.runs_dir() / run_id).glob("*.eval"))))
    samples = log.samples or []
    return {
        "status": record["status"], "condition": request.get("condition"), "k": request["k"],
        "suite": request["suite"], "model": request["model"], "seed": request["seed"],
        "scorer_version": DERIVED_SCORER_VERSION, "blueprint_sha256": log_header(log).blueprint_sha256,
        "probe_ids": {p["probe_id"] for p in report["probes"]},
        "reference_ontology": bool(((log.eval.metadata or {}).get("evalogy_condition") or {}).get("reference_ontology")),
        "message_limit_share": sum(1 for s in samples if s.limit and s.limit.type == "message") / max(1, len(samples)),
    }


def main() -> None:
    panel = json.loads(Path(sys.argv[1]).read_text())
    data = (paths.suites_dir() / f"{panel['suite']}.json").read_bytes()
    if hashlib.sha256(data).hexdigest() != panel["blueprint_sha256"]:
        raise SystemExit("the stored suite is not the preregistered one (digest differs)")
    suite = Blueprint.model_validate_json(data)
    panel["probe_ids"] = [p.probe_id for p in suite.probes]
    with tempfile.TemporaryDirectory() as directory:
        manifest = compile_blueprint(suite, Path(directory))
    reports, meta, transitions = {}, {}, {}
    for model, ids in panel["runs"].items():
        for arm in ("none", "ontology"):
            run_id = ids[arm]
            reports[run_id], changes = rescore(run_id, manifest, panel["scorer_version"])
            transitions[f"{model}/{arm}"] = changes
            meta[run_id] = run_meta(run_id, reports[run_id])
    panel["scorer_version"] = DERIVED_SCORER_VERSION
    summary = {key: dict(collections.Counter((c["family"], c["from"], c["to"]) for c in changes).most_common())
               for key, changes in transitions.items()}
    result = analyse(panel, reports, meta)
    json.dump({"scorer_version": DERIVED_SCORER_VERSION, "analysis": result,
               "transitions": {k: {" ".join(map(str, key)): n for key, n in v.items()} for k, v in summary.items()},
               "changed_attempts": transitions}, sys.stdout, indent=2, sort_keys=True, default=sorted)


if __name__ == "__main__":
    main()
