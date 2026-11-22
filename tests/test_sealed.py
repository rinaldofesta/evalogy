import hashlib
import hmac
import json
import os
import re
import shlex
import shutil
import tempfile
from collections import defaultdict
from functools import partial
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from inspect_ai.model import get_model
from tests.helpers.builder import PerfectBuilder, call, submission
from tests.helpers.cli import cli, success
from tests.helpers.ontology import BOREA, DATED_BOREA, read
from tests.helpers.sealed import answer_builder, answer_run, capture
from typer.testing import CliRunner

from evalogy.api.app import create_app
from evalogy.cli import report_alias
from evalogy.factory.commit import verify
from evalogy.ontology import load_ontology
from evalogy.ontology.build_corpus import load_corpus
from evalogy.ontology.built import load_built
from evalogy.report.leaderboard import extract_rows
from evalogy.store import RunStore

REFERENCE = DATED_BOREA / "ontology"
INPUTS = ["--clean-instances", DATED_BOREA / "clean-instances.json", "--conflict-plan", DATED_BOREA / "conflict-plan.json"]


def test_historical_meridian_commitment():
    holdout = Path(__file__).resolve().parents[1] / "logs/scaffold/holdout"
    published = read(holdout / "COMMITMENT.json")
    reveal = read(holdout / "REVEAL.json")
    verified = verify(published["commitment_sha256"], reveal["seed"], reveal["salt"], published["factory_version"])
    assert verified


@pytest.mark.parametrize("field", [
    "ontology_digest", "conflict_plan_digest", "noise", "seed", "clean_instances_digest", "salt",
    "generator_version", "deriver_version", "scorer_version", "level_table_version", "level_table_digest",
    "nonce", "with_history",
])
def test_each_protocol_input_is_committed(tmp_path, field):
    protocol = tmp_path / "protocol"
    args = INPUTS if field == "clean_instances_digest" else ["--seed", "17"]
    result = cli("ontology", "commit", REFERENCE, *args, "--out", protocol)
    assert result.exit_code == 0
    digest = result.stdout.strip()
    assert len(bytes.fromhex(digest)) == 32
    assert protocol.stat().st_mode & 0o077 == 0
    success("ontology", "verify-commitment", digest, protocol)
    data = read(protocol)
    data[field] = {"noise": 1, "seed": 9, "with_history": True}.get(field, "ab" * 32)
    protocol.write_text(json.dumps(data))
    rejected = cli("ontology", "verify-commitment", digest, protocol, "--json")
    assert rejected.exit_code == 3
    assert data["nonce"] not in rejected.output and data["salt"] not in rejected.output


def test_reveal_verifies_bytes_and_nonce(tmp_path):
    org, protocol = tmp_path / "org", tmp_path / "protocol"
    args = [REFERENCE, *INPUTS, "--noise", "2"]
    digest = success("ontology", "commit", *args, "--out", protocol)["digest"]
    success("ontology", "generate", *args, "--sealed", "--protocol", protocol, "--out", org)
    success("ontology", "verify-commitment", digest, protocol, org)
    extra = org / "unexpected"
    extra.touch()
    assert cli("ontology", "verify-commitment", digest, protocol, org).exit_code == 3
    extra.unlink()
    wrong = tmp_path / "wrong"
    wrong.write_text(json.dumps({**read(protocol), "nonce": "00" * 32}))
    assert cli("ontology", "unseal", org, "--protocol", wrong).exit_code == 3
    before = tmp_path / "before.json"
    success("ontology", "derive", REFERENCE, org, "--out", before)
    assert read(before)["derivation"]["sealed"]
    success("ontology", "unseal", org, "--protocol", protocol)
    after = tmp_path / "after.json"
    result = success("ontology", "derive", REFERENCE, org, "--out", after)
    assert "inventory" in result and "sealed" not in read(after)["derivation"]
    assert success("ontology", "baselines", before)["sealed"]


@pytest.mark.parametrize(("sealed", "seeded"), [(True, False), (False, False), (True, True)])
def test_organisation_output_boundaries(tmp_path, monkeypatch, sealed, seeded):
    home = tmp_path / "home"
    monkeypatch.setenv("EVALOGY_HOME", str(home))
    monkeypatch.setenv("EVALOGY_BLUEPRINT_DIR", str(home / "suites"))
    for variable in ("XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(variable, str(tmp_path / variable))
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    org = tmp_path / "org"
    build = tmp_path / "build"
    name = "CANARY-SUITE"
    suite = home / "suites" / (name + ".json")
    outputs = []

    invoke = partial(capture, outputs)
    options = ["--sealed"] if sealed else []
    invoke("ontology", "generate", REFERENCE, *(["--seed", 17] if seeded else INPUTS), *options, "--out", org)
    invoke("ontology", "derive", REFERENCE, org, "--out", suite)
    rows = read(org / "raw/records/records.json")
    canaries = [name, "CANARY-FIELD", "CANARY-ROW", "Alder Foods", "M. Rossi", "client_account_owner", "lookup_no_link.C1", "CANARY-ANSWER",
                *(r["id"] for r in rows)]
    for artifact in ("documents/documents.json", "messages/messages.json"):
        canaries.extend(row["id"] for row in read(org / "raw" / artifact))
    canaries.extend([read(suite)["probes"][0]["question"], read(org / "raw/documents/documents.json")[0]["clauses"][0]])
    prepared = org / "submission"
    PerfectBuilder(REFERENCE, org).write(prepared)
    submission = {p.stem: read(p) for p in prepared.iterdir()}
    model = get_model("mockllm/model", custom_outputs=partial(answer_builder, rows[0], submission))
    monkeypatch.setattr("evalogy.ontology.build.get_model", lambda _: model)
    build_args = ["ontology", "build", org / "raw", "--model", "mockllm/model", "--out", build]
    dry = invoke(*build_args, "--dry-run")
    built = json.loads(invoke(*build_args, "--json"))
    if sealed:
        plain_built = read(build / "outcome.json")["built_sha256"]
        key = bytes.fromhex(read(org / "private/protocol.json")["nonce"])
        assert built["built_sha256"] == hmac.digest(key, bytes.fromhex(plain_built), "sha256").hex()
        assert built["corpus_sha256"] in dry
    for flags in ([], ["--json"]):
        invoke("validate", suite, *flags)
        invoke("ontology", "compare", REFERENCE, org, build / "built", "--threshold", "1", "--margin", "0",
               "--out", tmp_path / f"comparison{len(flags)}", *flags)
        invoke("ontology", "baselines", suite, "--out", tmp_path / f"baselines{len(flags)}", *flags)

    monkeypatch.setattr("evalogy.runner._default_eval", partial(answer_run, expected_subject=None if seeded else "Alder Foods"))
    args = ["run", "--model", "ollama/test", "--suite", name, "--k", "1"]
    invoke(*args, "--dry-run")
    invoke(*args, "--dry-run", "--json")
    invoke(*args, "--json")
    run_dir, = (home / "runs").iterdir()
    run_id = run_dir.name
    assert read(run_dir / "receipt.json")["protocol"]["derivation"].get("sealed", False) == sealed
    for flags in ([], ["--json"]):
        invoke("report", run_id, *flags)
        invoke("report", run_dir / "log.eval", *flags)
        invoke("history", *flags)
        invoke("compare", run_id, run_id, *flags)
        invoke("ontology", "reduce", run_id, REFERENCE, "--remove", "client_account_owner",
               "--control-draws", "2", "--control-seed", "1", *flags)
    invoke("archive", run_id, "--json")
    invoke("import", run_dir / "log.eval", "--json")
    for command in ("extract", "render"):
        invoke("leaderboard", command, run_dir / "log.eval", "--label", "CANARY-ROW", "--out", tmp_path / command)
    async def leave_queued(job):
        job.close()

    api = TestClient(create_app(home=home, blueprint_dir=suite.parent, schedule=leave_queued))
    for response in (api.get("/api/runs"), api.get(f"/api/runs/{run_id}"),
                     api.get(f"/api/runs/{run_id}/events"), api.get(f"/api/blueprints/{name}"),
                     api.post("/api/comparisons", json={"a": run_id, "b": run_id})):
        outputs.append((response.request.url.path, response.text))
        collection = response.request.url.path == "/api/runs"
        assert response.status_code == (403 if sealed and not collection else 200)
    spec = {"suite": name, "model": "ollama/test"}
    blueprint = read(suite)
    for response in (api.post("/api/runs/dry-run", json=spec),
                     api.post("/api/blueprints/preview", json=blueprint),
                     api.post("/api/blueprints/validate", json=blueprint),
                     api.post(f"/api/runs/{run_id}/archive", json={"archived": False}),
                     api.post("/api/runs/import", files={"file": ("run.eval", (run_dir / "log.eval").read_bytes())})):
        assert response.status_code == (403 if sealed else 200)
        outputs.append((response.request.url.path, response.text))
    bad_suite = {**blueprint, "probes": [{**blueprint["probes"][0], "expected_sources": ["CANARY-FIELD"]}]}
    response = api.post("/api/blueprints/validate", json=bad_suite)
    outputs.append(("/api/blueprints/validate", response.text))
    broken = tmp_path / "invalid.json"
    broken.write_text(json.dumps(bad_suite))
    invoke("validate", broken, "--json", code=3)
    launched = api.post("/api/runs", json=spec)
    assert launched.status_code == (403 if sealed else 200)
    outputs.append(("POST /api/runs", launched.text))
    if sealed:
        assert not any(row["id"] == run_id for row in api.get("/api/runs?include_archived=true").json())
    for endpoint in ("/api/catalog", "/api/blueprints"):
        outputs.append((endpoint, api.get(endpoint).text))
    exported_report = tmp_path / "export.md"
    alias = CliRunner().invoke(report_alias, [run_id, "-o", str(exported_report)])
    assert alias.exit_code == 0
    outputs.append(("report alias", alias.output + exported_report.read_text()))
    manifest = tmp_path / "manifest.json"
    log_path = run_dir / "log.eval"
    row = {**extract_rows([read(run_dir / "report.json")])[0], "label": "CANARY-ROW", "model": "CANARY-MISMATCH",
           "log": {"path": log_path.relative_to(tmp_path).as_posix(), "sha256": hashlib.sha256(log_path.read_bytes()).hexdigest()}}
    manifest.write_text(json.dumps({"rows": [row]}))
    invoke("leaderboard", "verify", "--manifest", manifest, code=2)
    invoke("leaderboard", "render", "--manifest", manifest)
    state = read(run_dir / "run.json")
    (run_dir / "run.json").write_text(json.dumps({**state, "status": "failed", "error": "CANARY-ANSWER"}))
    event = api.get(f"/api/runs/{run_id}/events").text
    assert ("CANARY-ANSWER" in event) != sealed
    outputs.append((f"/api/runs/{run_id}/events", event))
    bad_reference = prepared / "invalid-reference"
    shutil.copytree(REFERENCE, bad_reference)
    (bad_reference / "structure.json").write_text('{"CANARY-FIELD":1,"CANARY-FIELD":2}')
    invoke("ontology", "derive", bad_reference, org, "--out", tmp_path / "bad", "--json", code=3)
    for target in (org / "raw/records/records.json", org / "private/digests.json"):
        old = target.read_bytes()
        target.write_bytes(b'{"CANARY-ANSWER":1,"CANARY-ANSWER":2}')
        invoke("ontology", "derive", REFERENCE, org, "--out", tmp_path / "bad", "--json", code=3)
        target.write_bytes(old)
    if sealed:
        before = read(org / "private/protocol.json")
        for value in (before["nonce"], before["salt"]):
            assert all(value not in output for _, output in outputs)
        for root in (org, build, home / "runs"):
            for file in root.rglob("*"):
                if file.is_file() and not file.is_relative_to(prepared):
                    assert file.stat().st_mode & 0o077 == 0, file.name
        assert all(p.stat().st_mode & 0o077 == 0 for p in (suite, suite.with_suffix(".coverage")))
    exported = [p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and
                p not in (broken, manifest, suite, suite.with_suffix(".coverage")) and
                not any(p.is_relative_to(root) for root in (org, build, home / "runs"))]
    observed = ("\n".join(output for _, output in outputs)).encode() + b"".join(exported)
    plain = {hashlib.sha256(p.read_bytes()).hexdigest() for root in (org, build, home / "runs")
             for p in root.rglob("*") if p.is_file()}
    plain.update(read(org / "private/digests.json")["digests"].values())
    plain.update((load_corpus(org / "raw").digest, load_built(build / "built").digest,
                  hashlib.sha256(suite.read_bytes()).hexdigest(),
                  read(run_dir / "receipt.json")["protocol"]["blueprint_sha256"]))
    if seeded:
        for seed in range(50):
            fixture = tmp_path / f"public-{seed}"
            public = success("ontology", "generate", REFERENCE, "--seed", seed, "--out", fixture)
            plain.update(public["digests"].values())
    if sealed:
        assert all(digest.encode() not in observed for digest in plain)
        for path, output in outputs:
            assert plain.isdisjoint(re.findall(r"[0-9a-f]{64}", output)), path
        assert all(b"CANARY-ANSWER" not in (run_dir / name).read_bytes() for name in ("report.md", "report.json"))
    else:
        by_path = defaultdict(str)
        for path, output in outputs:
            by_path[path] += output
        controls = [*canaries, *plain, run_id, "mockllm/model"]
        for path, output in by_path.items():
            witnesses = controls + ([read(suite)["probes"][0]["family"]] if path == "ontology baselines" else [])
            assert any(value in output for value in witnesses), path
    for value in canaries:
        forms = (value.encode(), json.dumps(value)[1:-1].encode())
        assert any(form in observed for form in forms) != sealed


def test_sealed_reduction_on_complete_attempts(stored_run):
    run, _, _ = stored_run("most_recent", sealed=True)
    result = success("ontology", "reduce", run.id, BOREA / "ontology", "--remove", "R1",
                     "--control-draws", 3, "--control-seed", 1)
    assert result["sealed"] and result["removals"][0]["excluded_count"] > 0
    assert "lookup_" not in json.dumps(result)


def test_stored_paths_remain_sealed_if_log_is_replaced(stored_run):
    run, _, _ = stored_run("rule_follower", sealed=True)
    path = run.dir / "log.eval"
    public = create_app().state.runs.get("first-contact")
    path.write_bytes((public.dir / "log.eval").read_bytes())
    assert success("report", path)["sealed"]
    assert "Organisation is sealed." in cli("leaderboard", "render", path).stdout
    assert cli("import", path).exit_code == 3


def test_failed_run_is_private_before_a_receipt_exists(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("EVALOGY_HOME", str(home))
    org = tmp_path / "org"
    success("ontology", "generate", REFERENCE, "--seed", 17, "--out", org, "--sealed")
    success("ontology", "derive", REFERENCE, org, "--out", home / "suites/case.json")

    def fail(**kwargs):
        raise RuntimeError("CANARY-FAILURE")

    monkeypatch.setattr("evalogy.runner._default_eval", fail)
    result = cli("run", "--model", "ollama/test", "--suite", "case", "--json")
    assert result.exit_code == 4 and "CANARY-FAILURE" not in result.output
    directory, = (home / "runs").iterdir()
    assert "CANARY-FAILURE" not in (directory / "run.json").read_text()
    assert not (directory / "receipt.json").exists()
    success("ontology", "unseal", org, "--protocol", org / "private/protocol.json")
    assert success("report", directory.name) == {"ok": False, "sealed": True, "counts": {}}
    client = TestClient(create_app(home=home))
    for suffix in ("", "/events"):
        response = client.get(f"/api/runs/{directory.name}{suffix}")
        assert response.status_code == 403 and "CANARY-FAILURE" not in response.text


def test_cli_parser_errors_on_private_inputs(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("EVALOGY_HOME", str(home))
    org = tmp_path / "org"
    success("ontology", "generate", REFERENCE, "--seed", 17, "--sealed", "--out", org)
    success("ontology", "derive", REFERENCE, org, "--out", home / "suites/private.json")
    for args in (["run", "--suite", "private", "--model", "ollama/test", "--k", "CANARY-VALUE"],
                 ["ontology", "build", org / "raw", "--out", tmp_path / "build", "--model", "ollama/test",
                  "--token-limit", "CANARY-VALUE"],
                 ["ontology", "generate", REFERENCE, "--seed", 17, "--out", tmp_path / "other", "--sealed",
                  "--CANARY-VALUE"]):
        result = cli(*args, "--json")
        assert result.exit_code == 3 and "CANARY-VALUE" not in result.output
        assert json.loads(result.stdout)["error"]["code"] == "spec_error"


def test_detached_raw_directory_preserves_build_privacy(tmp_path):
    org = tmp_path / "org"
    success("ontology", "generate", REFERENCE, "--seed", 17, "--sealed", "--out", org)
    raw = org.joinpath("raw").rename(tmp_path / "detached")
    args = ["ontology", "build", raw, "--out", tmp_path / "build", "--model", "ollama/test"]
    assert success(*args, "--dry-run")["sealed"]
    records = raw / "records/records.json"
    data = read(records)
    data[0]["source"] = "CANARY invalid source"
    records.write_text(json.dumps(data))
    result = cli(*args, "--json")
    assert result.exit_code == 3 and "CANARY" not in result.output
    assert "CANARY" not in (tmp_path / "build/outcome.json").read_text()


@pytest.fixture
def seeded_org(tmp_path):
    org = tmp_path / "seeded"
    result = success("ontology", "generate", REFERENCE, "--seed", 17, "--out", org, "--sealed")
    return org, result


def test_sealed_seeded_output_uses_no_plain_digest(seeded_org, tmp_path):
    org, generated = seeded_org
    suite = tmp_path / "suite.json"
    derived = success("ontology", "derive", REFERENCE, org, "--out", suite)
    planned = success("ontology", "build", org / "raw", "--model", "ollama/test", "--out", tmp_path / "out", "--dry-run")
    plain = set(read(org / "private/digests.json")["digests"].values())
    plain.update(hashlib.sha256(p.read_bytes()).hexdigest() for p in tmp_path.rglob("*") if p.is_file())
    plain.update((load_corpus(org / "raw").digest, load_ontology(REFERENCE).digest()))
    plain_digest = read(org / "private/digests.json")["digests"]["organisation"]
    nonce = bytes.fromhex(read(org / "private/protocol.json")["nonce"])
    for published, internal in ((generated["organisation_digest"], plain_digest),
                                (derived["digest"], hashlib.sha256(suite.read_bytes()).hexdigest()),
                                (planned["corpus_sha256"], load_corpus(org / "raw").digest)):
        assert published == hmac.digest(nonce, bytes.fromhex(internal), "sha256").hex()
    for output in (generated, derived, planned):
        assert plain.isdisjoint(re.findall(r"[0-9a-f]{64}", json.dumps(output)))


@pytest.mark.parametrize("command", ["render", "extract"])
def test_leaderboard_checks_copied_header_before_samples(tmp_path, stored_run, command):
    run, _, _ = stored_run("rule_follower", sealed=True)
    copied = tmp_path / "copy.eval"
    with ZipFile(run.dir / "log.eval") as source, ZipFile(copied, "w") as target:
        for name in source.namelist():
            body = source.read(name)
            if name.startswith("samples/") and name.endswith(".json"):
                body = b'{"epoch":"CANARY-SAMPLE"}'
            target.writestr(name, body)
    result = cli("leaderboard", command, copied)
    assert result.exit_code == 0 and "Organisation is sealed." in result.stdout
    assert "CANARY-SAMPLE" not in result.output


def test_validate_relative_built_path(tmp_path, monkeypatch):
    built = tmp_path / "built"
    built.mkdir()
    (tmp_path / "outcome.json").write_text('{"sealed":true}')
    (built / "structure.json").write_text('{"CANARY":1,"CANARY":2}')
    monkeypatch.chdir(built)
    for extra in ([], ["--CANARY"]):
        result = cli("ontology", "validate", ".", *extra, "--json")
        assert result.exit_code == 3 and "CANARY" not in result.output


def test_copied_built_marker_guards_consumers(seeded_org, tmp_path, monkeypatch):
    org, _ = seeded_org
    files = submission(REFERENCE, org, tmp_path / "files")
    model = get_model("mockllm/model", custom_outputs=[call("submit", submission=files)])
    monkeypatch.setattr("evalogy.ontology.build.get_model", lambda _: model)
    out = tmp_path / "built-run"
    success("ontology", "build", org / "raw", "--model", "mockllm/model", "--out", out)
    copied = tmp_path / "copied"
    shutil.copytree(out / "built", copied)
    assert (copied / "sealed").is_file()
    assert load_built(copied).digest == read(out / "outcome.json")["built_sha256"]
    monkeypatch.chdir(copied)
    open_org = tmp_path / "open"
    home = tmp_path / "home"
    monkeypatch.setenv("EVALOGY_HOME", str(home))
    success("ontology", "generate", REFERENCE, "--seed", 17, "--out", open_org)
    success("ontology", "derive", REFERENCE, open_org, "--out", home / "suites/open.json")
    assert success("ontology", "compare", REFERENCE, open_org, ".", "--threshold", 1, "--margin", 0)["sealed"]
    assert success("ontology", "validate", ".")["sealed"]
    spec = {"suite": "open", "model": "ollama/test", "condition": "ontology", "ontology": "."}
    args = ["run", "--suite", "open", "--model", "ollama/test", "--condition", "ontology", "--ontology", ".", "--k", 1]
    assert success(*args, "--dry-run")["sealed"]
    monkeypatch.setattr("evalogy.runner._default_eval", answer_run)
    assert success(*args)["sealed"]
    run, = (home / "runs").iterdir()
    assert read(run / "run.json")["sealed"] and read(run / "receipt.json")["sealed"]
    detached_log = tmp_path / "detached.eval"
    shutil.copyfile(run / "log.eval", detached_log)
    assert success("report", detached_log)["sealed"]
    assert success("import", detached_log)["sealed"]
    api = TestClient(create_app(home=home))
    for endpoint in ("/api/runs/dry-run", "/api/runs"):
        assert api.post(endpoint, json=spec).status_code == 403
    (copied / "other").touch()
    with pytest.raises(ValueError, match="unexpected file"):
        load_built(copied)


def test_sealed_invalid_submission_reason(seeded_org, tmp_path, monkeypatch):
    org, _ = seeded_org
    model = get_model("mockllm/model", custom_outputs=[call("submit", submission={"CANARY": {}})])
    monkeypatch.setattr("evalogy.ontology.build.get_model", lambda _: model)
    out = tmp_path / "build"
    assert cli("ontology", "build", org / "raw", "--model", "mockllm/model", "--out", out).exit_code == 3
    outcome = read(out / "outcome.json")
    assert outcome["status"] == "invalid_submission" and "CANARY" not in outcome["reason"]


@pytest.mark.parametrize("sealed", [False, True])
def test_output_permissions_follow_seal(tmp_path, sealed):
    org = tmp_path / "org"
    suite = tmp_path / "suite.json"
    previous = os.umask(0o022)
    try:
        success("ontology", "generate", REFERENCE, "--seed", 17, "--out", org, *(["--sealed"] if sealed else []))
        success("ontology", "derive", REFERENCE, org, "--out", suite)
        run = RunStore(tmp_path).create({}, sealed=sealed)
    finally:
        os.umask(previous)
    modes = [(p.stat().st_mode & 0o777) for p in (suite, suite.with_suffix(".coverage"), org / "private/digests.json")]
    assert modes == [0o600 if sealed else 0o644] * 3
    assert run.dir.stat().st_mode & 0o777 == (0o700 if sealed else 0o755)


def test_unsealed_state_ignores_corrupt_receipt(tmp_path, monkeypatch):
    store = RunStore(tmp_path, examples=tmp_path / "examples")
    run = store.create({})
    receipt = run.dir / "receipt.json"
    receipt.write_bytes(b"?")
    original = Path.open

    def checked(path, *args, **kwargs):
        assert path != receipt
        return original(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", checked)
        assert store.get(run.id) == run and store.list() == [run]
    state = read(run.dir / "run.json")
    state.pop("sealed", None)
    (run.dir / "run.json").write_text(json.dumps(state))
    assert not store.get(run.id).sealed
    receipt.write_text('{"protocol":{"derivation":{"sealed":true}}}')
    assert store.get(run.id).sealed


@pytest.mark.parametrize("operation", ["verify", "import"])
def test_private_scratch_belongs_to_artifact(tmp_path, stored_run, monkeypatch, operation):
    run, _, _ = stored_run("rule_follower", sealed=True)
    org = tmp_path / "organisation"
    protocol = org / "private/protocol.json"
    directories = []
    original = tempfile.TemporaryDirectory

    def scratch(*args, **kwargs):
        scratch_dir = original(*args, **kwargs)
        assert Path(scratch_dir.name).stat().st_mode & 0o777 == 0o700
        directories.append(kwargs.get("dir"))
        return scratch_dir

    if operation == "verify":
        monkeypatch.setattr("evalogy.ontology.protocol.TemporaryDirectory", scratch)
        from evalogy.ontology.protocol import Protocol

        result = cli("ontology", "verify-commitment", Protocol.load(protocol).digest(), protocol, org)
        assert result.exit_code == 0
    else:
        monkeypatch.setattr("evalogy.store.tempfile.TemporaryDirectory", scratch)
        RunStore(tmp_path / "home").import_log(run.dir / "log.eval")
    assert directories and all(p is not None and Path(p).is_relative_to(tmp_path) for p in directories)


def test_documented_detached_generation_inputs_use_explicit_seal(tmp_path, seeded_org, monkeypatch):
    org, _ = seeded_org
    copies = tmp_path / "copies"
    copies.mkdir()
    shutil.copyfile(org / "clean/instances.json", copies / "instances.json")
    shutil.copyfile(org / "private/conflict-plan.json", copies / "conflict-plan.json")
    shutil.copytree(REFERENCE, tmp_path / "reference")
    monkeypatch.chdir(tmp_path)
    guide = Path(__file__).resolve().parents[1] / "docs/ontology-formats.md"
    commands = [shlex.split(line)[1:] for line in guide.read_text().splitlines()
                if line.startswith("evalogy ontology generate reference --clean-instances copies/")]
    assert len(commands) == 1
    assert success(*commands[0])["sealed"]
    args = ["ontology", "generate", "reference", "--clean-instances", "copies/instances.json",
            "--conflict-plan", "copies/conflict-plan.json", "--out", "open"]
    assert "sealed" not in success(*args)


def test_import_guards_marked_source_before_reading_header(tmp_path, monkeypatch):
    run = RunStore(tmp_path).create({}, sealed=True)
    log = run.dir / "log.eval"
    log.touch()

    def unreadable(*args, **kwargs):
        raise ValueError("CANARY-HEADER")

    monkeypatch.setattr("evalogy.report.log_adapter.read_eval_log", unreadable)
    result = cli("import", log, "--json")
    assert result.exit_code == 3 and "CANARY-HEADER" not in result.output
