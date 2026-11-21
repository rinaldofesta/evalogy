import json
from pathlib import Path

import pytest
from inspect_ai.model import ModelOutput
from tests.helpers.builder import call
from tests.helpers.cli import cli, success
from tests.helpers.ontology import BOREA, DATED_BOREA

CONTROLS = ("--control-draws", 5, "--control-seed", 1, "--pass-bar", 1)
PARAMETERS = ("--threshold", 1, "--margin", 0)


@pytest.mark.parametrize("change", ["perfect", "drop", "criterion", "dependency", "identity"])
def test_built_verdict(build_experiment, change):
    run, ref, org, out, execute = build_experiment
    edits = {
        "drop": lambda b: b.drop("client_account_owner"),
        "criterion": lambda b: b.change("precedence_rules", "R1", "criterion", "most_recent"),
        "dependency": lambda b: b.change("properties", "engagement_days_sold", "value_type", "money"),
        "identity": lambda b: b.change("properties", "client_name", "value_type", "person"),
    }
    outcome = execute(edits.get(change))
    args = ("ontology", "reduce", run.id, ref, *CONTROLS)
    options = ("--build", out, "--organisation", org, *PARAMETERS)
    before = {p: p.stat().st_mtime_ns for p in org.parent.rglob("*")}
    report = success(*args, *options)
    build = report["build"]
    comparison = success("ontology", "compare", ref, org, out / "built", *PARAMETERS)
    for field in ("reference_digest", "organisation_digest", "threshold", "margin", "layers", "coverage"):
        assert build[field] == comparison[field]
    assert build["built_digest"] == outcome["built_sha256"]
    assert build["corpus_digest"] == outcome["corpus_sha256"]
    assert build["suite_digest"] == run.receipt()["protocol"]["blueprint_sha256"]
    assert build["run"] == run.id and build["log_digest"] == run.receipt()["artifact"]["sha256"]
    for field in ("model", "declared_quantisation", "declared_server", "declared_context_window", "limits"):
        assert build[field] == outcome[field]
    row, = report["removals"]
    assert build["evaluable"] == row["evaluable"]
    assert build["removed_elements"] == row["removed_elements"]
    missing = comparison["elements"].keys() - set(build["coverage"])
    assert set(build["removed_elements"]) == missing | set(build["cascade"])
    if change == "perfect":
        assert not missing and row["restricted"] == row["reference"] and row["excluded_count"] == 0
    elif change in ("drop", "criterion", "dependency"):
        name = {"drop": "client_account_owner", "criterion": "R1", "dependency": "engagement_days_sold"}[change]
        manual, = success(*args, "--remove", name)["removals"]
        assert row == {**manual, "element": "build"}
        assert missing == ({name, "R1@start"} if change == "criterion" else {name})
        assert build["cascade"] == (["client_total_days_sold"] if change == "dependency" else [])
    else:
        assert "client_name" in report["non_removable"] and missing == {"client_name"}
        assert {"client", "client_account_owner"} <= set(build["cascade"])
    printed = cli(*args, *options)
    assert printed.exit_code == 0 and build["built_digest"] in printed.output and "By size control" in printed.output
    assert before == {p: p.stat().st_mtime_ns for p in org.parent.rglob("*")}


@pytest.mark.parametrize(("status", "script", "options"), [
    ("invalid_submission", [call("submit", submission={})], ()),
    ("no_submission", [ModelOutput.from_content("mockllm", "done")], ()),
    ("void", [], ("--context-window", 1)),
])
def test_failed_build_keeps_only_full_verdict(build_experiment, status, script, options):
    run, ref, org, out, execute = build_experiment
    outcome = execute(script=script, options=options)
    args = ("ontology", "reduce", run.id, ref, "--build", out, "--organisation", org, *PARAMETERS, *CONTROLS)
    report = success(*args)
    build = report["build"]
    assert outcome["status"] == build["status"] == status
    assert build["evaluable"] is False and build["coverage"] == [] and build["layers"] is None
    assert report["removals"] == [] and build["built_digest"] is None
    full = success("report", run.id)
    overall = full["report"]["overall"]
    assert build["reference"] == {"label": full["verdict"]["label"], "pass_k_rate": overall["pass_k_rate"],
                                  "mean_rate": overall["mean_rate"]}
    assert (build["reason"], build["model"]) == (outcome["reason"], outcome["model"])
    text = cli(*args).output
    assert all(value in text for value in ("not evaluable", status, outcome["reason"], outcome["model"], "Reference:"))
    if status == "no_submission":
        (Path(run.dir) / "log.eval").write_bytes(b"changed")
        result = cli(*args, "--json")
        assert result.exit_code == 3 and "log digest" in result.output


@pytest.mark.parametrize(("fault", "message"), [
    ("built", "built digest"), ("missing", "outcome.json"), ("malformed", "outcome.json"),
    ("contradiction", "outcome.json"), ("foreign field", "outcome.json"),
    ("foreign corpus", "corpus digest"), ("foreign run", "organisation digest"),
    ("extra raw file", "raw"), ("unattributable void", "corpus digest"),
    ("foreign ontology", "derivation.ontology_digest"), ("nonfinite cost", "usage.billed_cost"),
])
def test_build_refuses_unverified_inputs(build_experiment, tmp_path, fault, message):
    run, ref, org, out, execute = build_experiment
    other = tmp_path / "other"
    if fault in ("foreign corpus", "foreign run"):
        success("ontology", "generate", ref, "--seed", 71, "--out", other)
    if fault == "unattributable void":
        outcome = execute(script=[], corpus_org=tmp_path / "missing-org")
        assert outcome["status"] == "void" and outcome["corpus_sha256"] is None
    else:
        outcome = execute(corpus_org=other if fault in ("foreign corpus", "foreign run") else org)
    if fault == "extra raw file":
        (org / "raw/records/extra.json").write_text("[]")
    path = out / "outcome.json"
    if fault == "missing":
        path.unlink()
    elif fault == "malformed":
        path.write_text("{}")
    elif fault == "nonfinite cost":
        outcome["usage"]["billed_cost"] = float("nan")
        path.write_text(json.dumps(outcome))
    elif fault == "contradiction":
        path.write_text(json.dumps({**outcome, "ok": False}))
    elif fault == "foreign field":
        path.write_text(json.dumps({**outcome, "path": str(other)}))
    elif fault == "built":
        file = out / "built/lineage.json"
        file.write_bytes(file.read_bytes() + b" ")
    ontology = BOREA / "ontology" if fault == "foreign ontology" else ref
    result = cli("ontology", "reduce", run.id, ontology, "--build", out, "--organisation",
                 other if fault == "foreign run" else org, *PARAMETERS, *CONTROLS, "--json")
    assert result.exit_code == 3 and message in json.loads(result.stdout)["error"]["message"]


@pytest.mark.parametrize(("options", "error"), [
    (("--build", "dir", "--organisation", "org", *PARAMETERS, "--remove", "R1"), "excludes"),
    (("--build", "dir", "--organisation", "org", *PARAMETERS, "--each-element"), "excludes"),
    (("--build", "dir", "--organisation", "org", *PARAMETERS, "--stale-as-of", "2026-01-01"), "excludes"),
    (("--build", "dir", *PARAMETERS), "requires --organisation"),
    (("--build", "dir", "--organisation", "org", "--threshold", "1"), "--margin"),
    (("--build", "dir", "--organisation", "org", "--margin", "0"), "--threshold"),
    (("--remove", "R1", "--organisation", "org"), "require --build"),
    (("--remove", "R1", "--threshold", "1"), "require --build"),
    (("--remove", "R1", "--margin", "0"), "require --build"),
])
def test_build_options(options, error):
    result = cli("ontology", "reduce", "latest", DATED_BOREA / "ontology", *options, *CONTROLS, "--json")
    assert result.exit_code == 3 and error in json.loads(result.stdout)["error"]["message"]


def test_successful_submission_covering_no_probe(build_experiment):
    run, ref, org, out, execute = build_experiment
    files = {"structure": {"sources": {}, "properties": {}, "object_types": {}, "links": {}},
             "public_source_log": {"public_sources": {}, "modelling_choices": []}, "lineage": []}
    outcome = execute(script=[call("submit", submission=files)])
    assert outcome["ok"]
    report = success("ontology", "reduce", run.id, ref, "--build", out, "--organisation", org, *PARAMETERS, *CONTROLS)
    assert report["build"]["evaluable"] is False and report["build"]["coverage"] == []
    row, = report["removals"]
    assert row["restricted"] is None and row["detections_lost"] == row["reference_detections"]
    for control in row["control"].values():
        assert control["enumerated"] == 1
        assert not control["failed_attempts"]["informative"] and not control["failed_probes"]["informative"]
