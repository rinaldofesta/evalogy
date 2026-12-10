import asyncio
import hashlib
import json
import re

import pytest
from inspect_ai.model import ModelOutput, ModelUsage
from tests.helpers.builder import build_command, call, submission
from tests.helpers.ontology import invoke, read, success


@pytest.mark.parametrize("comparison_case", [(None, 2)], indirect=True)
def test_build_and_compare(comparison_case, tmp_path, monkeypatch):
    ref, org, _, prepared = comparison_case
    files = submission(ref, org, prepared)
    records = read(org / "raw/records/records.json")
    groups = {}
    for row in records:
        groups.setdefault(json.dumps({k: v for k, v in row.items() if k != "id"}, sort_keys=True), []).append(row["id"])
    rep, alias = next(sorted(ids)[:2] for ids in groups.values() if len(ids) > 1)
    listed = {}
    prompts = []

    def script(messages, tools, *_):
        assert {t.name for t in tools} == {"list", "read", "submit"}
        if not prompts:
            prompts.append(messages[0].text)
            return call("list", silo="records", offset=0)
        last = json.loads(messages[-1].text)
        if "items" in last:
            for item in last["items"]:
                listed.setdefault(item["id"], []).extend(item["copies"])
            if last["next"] is not None:
                return call("list", silo="records", offset=last["next"])
            assert rep in listed and alias not in listed and alias in listed[rep]
            return call("read", identifier=alias)
        assert last == next(r for r in records if r["id"] == alias)
        return call("submit", submission=files)

    result = build_command(monkeypatch, tmp_path, org, script)
    assert result["status"] == "built", result
    assert result["usage"]["total_tokens"] == 12 * result["attempts"]
    assert result["usage"]["billed_cost"] == pytest.approx(.01 * result["attempts"])
    assert result["prompt_sha256"] == hashlib.sha256(prompts[0].encode()).hexdigest()
    words = set(re.findall(r"[A-Za-z0-9_-]+", prompts[0].lower()))
    reference = read(ref / "public_source_log.json")["modelling_choices"]
    assert not words.intersection(name.lower() for name in reference)
    compared = success(invoke("compare", ref, org, tmp_path / "output/built", "--threshold", 1, "--margin", 0))
    assert set(compared["coverage"]) == compared["elements"].keys()
    assert not compared["unknown_units"]


@pytest.mark.parametrize(("fault", "reason"), [
    ("missing", "structure"), ("unknown unit", "entry 0.evidence_unit"),
    ("bytes", "byte limit"), ("elements", "element limit"), ("depth", "depth limit"),
    ("entries", "entry limit"), ("path", "unsafe identifier"), ("document path", "unexpected"),
])
def test_invalid_build(comparison_case, tmp_path, monkeypatch, fault, reason):
    ref, org, _, prepared = comparison_case
    files = submission(ref, org, prepared)
    if fault == "missing":
        del files["structure"]
    elif fault == "unknown unit":
        files["lineage"][0]["evidence_unit"] = "absent#clause"
    elif fault == "bytes":
        files["structure"]["extra"] = "x" * 2_097_152
    elif fault == "entries":
        files["lineage"] = [files["lineage"][0]] * 16_385
    elif fault == "elements":
        files["structure"]["sources"].update({f"s{i}": {"kind": "records"} for i in range(129)})
    elif fault == "depth":
        value = []
        for _ in range(32):
            value = [value]
        files["structure"]["extra"] = value
    elif fault == "path":
        files["structure"]["sources"]["../../outside"] = {"kind": "messages"}
    else:
        files["../../outside"] = {}
    result = build_command(monkeypatch, tmp_path, org, [call("submit", submission=files)])
    assert result["status"] == "invalid_submission" and reason in result["reason"]
    assert result["attempts"] == 1 and result["usage"]["total_tokens"] == 12


@pytest.mark.parametrize(("mode", "status"), [
    ("no submission", "no_submission"), ("transport", "transport_error"),
    ("message", "limit_reached"), ("token", "limit_reached"), ("time", "limit_reached"),
    ("context", "void"), ("model_length", "void"), ("max_tokens", "void"),
])
def test_build_stops(comparison_case, tmp_path, monkeypatch, mode, status):
    _, org, _, _ = comparison_case
    options = {"message": ["--message-limit", "4"], "token": ["--token-limit", "20"],
               "time": ["--time-limit", "1"], "context": ["--context-window", "100"]}.get(mode, [])

    async def script(*_):
        if mode == "transport":
            raise ConnectionError("disconnected")
        if mode == "time":
            await asyncio.sleep(10)
        if mode == "context":
            pytest.fail("context preflight called the model")
        if mode in ("token", "message"):
            return call("list", silo="records", offset=0)
        return ModelOutput.from_content("mockllm", "done", stop_reason=mode if mode != "no submission" else "stop")

    result = build_command(monkeypatch, tmp_path, org, script, *options)
    assert result["status"] == status, result
    if status == "limit_reached":
        assert mode in result["reason"].lower()
    if mode == "token":
        assert result["usage"]["total_tokens"] == 24


def test_build_dry_run(comparison_case, monkeypatch, tmp_path):
    _, org, _, _ = comparison_case
    plan = build_command(monkeypatch, tmp_path, org, lambda *_: pytest.fail("model called"), "--dry-run")
    assert plan["ready"] and plan["model"] == "mockllm/model"
    assert plan["corpus_counts"]["records"] == len(read(org / "raw/records/records.json"))
    assert len(plan["prompt_sha256"]) == len(plan["corpus_sha256"]) == 64


@pytest.mark.parametrize("entry", ["organisation", "private", "clean"])
def test_build_refuses_answer_key(comparison_case, tmp_path, monkeypatch, entry):
    _, org, _, _ = comparison_case
    raw = org if entry == "organisation" else org / "raw"
    if raw != org:
        (raw / entry).mkdir()
    result = build_command(monkeypatch, tmp_path, org, lambda *_: pytest.fail("model called"), raw=raw)
    assert result["attempts"] == 0 and "raw" in result["reason"]


@pytest.mark.parametrize(("retry", "status", "attempts"), [
    ("exhaust", "transport_error", 3), ("recover", "limit_reached", 3), ("backoff", "limit_reached", 1),
])
def test_transport_retries_share_budget(comparison_case, tmp_path, monkeypatch, retry, status, attempts):
    from inspect_ai.model import ModelAPI

    _, org, _, _ = comparison_case
    seen = []
    monkeypatch.setattr(ModelAPI, "should_retry", lambda self, exc: isinstance(exc, ConnectionError))

    def script(messages, *_):
        seen.append([m.text for m in messages])
        if retry != "recover" or len(seen) == 2:
            raise ConnectionError("unavailable")
        return call("list", silo="records")

    options = ["--time-limit", "1"] if retry == "backoff" else ["--token-limit", "20"]
    result = build_command(monkeypatch, tmp_path, org, script, *options)
    assert result["status"] == status and result["attempts"] == len(seen) == attempts
    if retry == "recover":
        assert result["usage"]["total_tokens"] == 24 and seen[1] == seen[2]
    elif retry == "exhaust":
        assert seen[0] == seen[1] == seen[2]


def test_build_preserves_output(comparison_case, monkeypatch, tmp_path):
    _, org, _, _ = comparison_case
    out = tmp_path / "output"
    out.mkdir()
    build_command(monkeypatch, tmp_path, org, lambda *_: ModelOutput.from_content("mockllm", "done"))
    receipt = out / "outcome.json"
    previous = receipt.read_bytes(), receipt.stat().st_ino
    for destination in (out, tmp_path / "linked"):
        if destination != out:
            destination.symlink_to(out)
        result = invoke("build", org / "raw", "--out", destination, "--model", "mockllm/model")
        assert result.exit_code == 3 and "empty" in json.loads(result.output)["error"]["message"]
    assert (receipt.read_bytes(), receipt.stat().st_ino) == previous


@pytest.mark.parametrize("attack", ["linked silo", "linked file", "private in silo", "duplicate key", "raw bytes"])
def test_build_checks_raw_before_model(comparison_case, tmp_path, monkeypatch, attack):
    _, org, _, _ = comparison_case
    raw = org / "raw"
    path = raw / "records/records.json"
    if attack == "linked silo":
        (raw / "records").rename(tmp_path / "records")
        (raw / "records").symlink_to(tmp_path / "records")
    elif attack == "linked file":
        path.unlink()
        path.symlink_to(org / "private/manifest.json")
    elif attack == "private in silo":
        (path.parent / "private").mkdir()
    elif attack == "duplicate key":
        (raw / "today.json").write_text('{"today":"2021-01-01","today":"2020-01-01"}')
    else:
        path.write_bytes(b" " * 2_097_152 + b"[]")
    result = build_command(monkeypatch, tmp_path, org, lambda *_: pytest.fail("model called"))
    assert result["status"] == "void" and result["attempts"] == 0


def test_build_cannot_continue_without_metering(comparison_case, tmp_path, monkeypatch):
    _, org, _, _ = comparison_case
    unmetered = ModelOutput.for_tool_call("mockllm", "read", {"identifier": "missing"})
    unmetered.usage = ModelUsage(input_tokens=0, output_tokens=0, total_tokens=0)
    result = build_command(monkeypatch, tmp_path, org, lambda *_: unmetered)
    assert result["status"] == "transport_error" and "token usage" in result["reason"]
    assert result["attempts"] == 1 and result["usage"]["billed_cost"] is None


def test_exact_token_budget_stops_before_next_request(comparison_case, tmp_path, monkeypatch):
    _, org, _, _ = comparison_case
    result = build_command(monkeypatch, tmp_path, org, [call("list", silo="records")], "--token-limit", "12")
    assert result["status"] == "limit_reached" and result["attempts"] == 1


def test_listing_pages_and_raw_byte_digest(comparison_case, tmp_path, monkeypatch):
    _, org, _, _ = comparison_case
    raw = org / "raw"
    path = raw / "records/records.json"
    rows = read(path)
    rows.extend({**rows[0], "id": f"copy{i:03}"} for i in range(80))
    path.write_text(json.dumps(rows, indent=2))
    ids = {row["id"] for row in rows}
    seen = set()
    offsets = []

    def script(messages, *_):
        if not offsets:
            offsets.append(0)
            return call("list", silo="records")
        page = json.loads(messages[-1].text)
        seen.update(item["id"] for item in page["items"])
        seen.update(alias for item in page["items"] for alias in item["copies"])
        assert len(messages[-1].text.encode()) <= 8192
        if page["next"] is None:
            return ModelOutput.from_content("mockllm", "done")
        assert 0 < page["next"] - offsets[-1] <= 32
        offsets.append(page["next"])
        return call("list", silo="records", offset=page["next"])

    outcome = build_command(monkeypatch, tmp_path, org, script)
    assert outcome["status"] == "no_submission" and len(offsets) >= 3 and seen == ids
    digests = {p.relative_to(raw).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
               for p in raw.rglob("*.json")}
    digest_map = json.dumps(digests, separators=(",", ":"), sort_keys=True) + "\n"
    assert outcome["corpus_sha256"] == hashlib.sha256(digest_map.encode()).hexdigest()
