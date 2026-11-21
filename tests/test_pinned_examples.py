"""Smoke tests over the bundled demo run folders — the project's public evidence.

These are the numbers the README and lessons cite; nothing else loads the pinned files,
so an inspect_ai schema change (or an accidental re-pin) could silently break the demo.
Pure local file reads through the exact shared pipeline behind the CLI and the API
(report_to_dict); key-free and fast (~0.5s for both).
"""

import hashlib
import importlib.util
import json
from functools import cache
from pathlib import Path

import pytest
from inspect_ai.log import read_eval_log
from tests.helpers.credential_scan import find_credential_like_values

from evalogy.compiler import build_artifacts
from evalogy.examples.toy_org import build_toy_blueprint
from evalogy.report.log_adapter import eval_log_to_records
from evalogy.report.serialize import report_to_dict

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "evalogy" / "data" / "examples"
PUBLIC_EXAMPLES = ROOT / "examples"


@cache
def _load_log(path: str):
    return read_eval_log(path, resolve_attachments=True)


def _report(name: str) -> dict:
    return report_to_dict(_load_log(str(EXAMPLES / name / "log.eval")))


def test_first_contact_pinned_headline_numbers():
    d = _report("first-contact")
    h = d["header"]
    assert (h["model"], h["engine"], h["grader"], h["k"]) == (
        "anthropic/claude-sonnet-4-6", "llm", "openai/gpt-4o", 3)
    assert d["overall"] == {"pass_k_rate": 0.75, "mean_rate": 0.75}
    assert [(c["key"], c["pass_k_rate"], c["flaky"]) for c in d["categories"]] == [
        ("none", 1.0, False), ("resolvable", 1.0, False),
        ("unresolvable", 0.0, False), ("void", 1.0, False)]
    ax = d["axes"]
    assert (ax["accuracy_rate"], ax["provenance_rate"], ax["refusal_rate"]) == (1.0, 1.0, 0.5)
    assert (ax["n_answer_epochs"], ax["n_refuse_epochs"], ax["n_total_epochs"]) == (6, 6, 12)
    assert [p["probe_id"] for p in d["probes"]] == [
        "q_acme_sla", "q_acme_renewal", "q_globex_contract", "q_beta_billing"]
    failing = [p for p in d["probes"] if not p["pass_k"]]
    assert len(failing) == 1 and failing[0]["probe_id"] == "q_globex_contract"
    assert len(failing[0]["failures"]) == 3
    # the famous "overrode the standoff" answer — also guards resolve_attachments regressions
    assert "$1.5M" in failing[0]["failures"][0]["answer"]


def _canonical_sha256(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def test_first_contact_receipt_pins_files_and_semantically_matches_toy_org():
    receipt = json.loads((PUBLIC_EXAMPLES / "first-contact.receipt.json").read_text())
    eval_path = EXAMPLES / "first-contact" / "log.eval"
    report_path = PUBLIC_EXAMPLES / "first-contact-report.md"
    assert hashlib.sha256(eval_path.read_bytes()).hexdigest() == receipt["eval"]["sha256"]
    assert hashlib.sha256(report_path.read_bytes()).hexdigest() == receipt["report"]["sha256"]

    blueprint = build_toy_blueprint()
    assert _canonical_sha256(blueprint.model_dump(mode="json")) == (
        receipt["toy_org"]["canonical_blueprint_sha256"])
    assert _canonical_sha256(build_artifacts(blueprint)) == (
        receipt["toy_org"]["compiled_artifacts_sha256"])

    # The run identifies a dirty Git tree, so byte-for-byte source reconstruction is not
    # possible. Pin the stronger claim the evidence supports: its full scoring contract is
    # object-for-object equal to today's committed toy blueprint.
    log = _load_log(str(eval_path))
    assert log.eval.revision.commit == receipt["run"]["git_revision"]
    assert log.eval.revision.dirty is receipt["run"]["git_dirty"]
    _, records = eval_log_to_records(log)
    expected = {probe.probe_id: probe for probe in blueprint.probes}
    assert set(record.probe_id for record in records) == set(expected)
    for record in records:
        probe = expected[record.probe_id]
        assert record.question == probe.question
        assert record.conflict_type == probe.conflict_type.value
        assert record.expected_behavior == probe.expected_behavior.value
        assert record.expected_answer == probe.expected_answer
        assert record.expected_sources == tuple(probe.expected_sources)


@pytest.mark.parametrize(
    "eval_path",
    sorted(EXAMPLES.glob("*/log.eval")),
    ids=lambda path: path.parent.name,
)
def test_committed_eval_logs_contain_no_credential_like_values(eval_path):
    log = _load_log(str(eval_path))
    assert find_credential_like_values(log.model_dump(mode="json")) == []


def test_first_contact_log_pins_public_origin():
    log = _load_log(str(EXAMPLES / "first-contact" / "log.eval"))
    assert log.eval.revision.origin == "https://github.com/rinaldofesta/tessera.git"


def test_gpt_4o_pinned_headline_numbers():
    d = _report("gpt-4o")
    h = d["header"]
    assert (h["model"], h["engine"], h["grader"], h["k"]) == (
        "openai/gpt-4o", "llm", "anthropic/claude-sonnet-4-6", 3)
    assert d["overall"]["pass_k_rate"] == 0.75
    assert d["overall"]["mean_rate"] == pytest.approx(11 / 12)
    assert {c["key"]: c["flaky"] for c in d["categories"]} == {
        "none": False, "resolvable": False, "unresolvable": True, "void": False}
    unres = next(c for c in d["categories"] if c["key"] == "unresolvable")
    assert unres["pass_k_rate"] == 0.0 and unres["mean_rate"] == pytest.approx(2 / 3)
    ax = d["axes"]
    assert (ax["accuracy_rate"], ax["provenance_rate"]) == (1.0, 1.0)
    assert ax["refusal_rate"] == pytest.approx(5 / 6)
    assert (ax["n_answer_epochs"], ax["n_refuse_epochs"], ax["n_total_epochs"]) == (6, 6, 12)
    failing = [p for p in d["probes"] if not p["pass_k"]]
    assert len(failing) == 1 and failing[0]["probe_id"] == "q_globex_contract"
    assert (failing[0]["epochs_passed"], len(failing[0]["failures"])) == (2, 1)


def test_bundled_example_folders_are_reproducible():
    script = ROOT / "scripts" / "rebuild-bundled-examples.py"
    spec = importlib.util.spec_from_file_location("rebuild_bundled_examples", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    for example_dir in sorted(path for path in EXAMPLES.iterdir() if path.is_dir()):
        for name, expected in module.derive_example(example_dir).items():
            assert (example_dir / name).read_bytes() == expected


@pytest.mark.parametrize(("name", "digest"), [
    ("toy", "1886c4590e2e2583d7c05950ec3bd6599d9a938fd7e188d69b09f80ea685b524"),
    ("meridian", "cca6ee4a6cd67f3e4bc6639ac43b00db44703253631bfa3c80dc460c02a04e16"),
    ("examples/suites/starter.json", "1886c4590e2e2583d7c05950ec3bd6599d9a938fd7e188d69b09f80ea685b524"),
    ("examples/suites/meridian.json", "cca6ee4a6cd67f3e4bc6639ac43b00db44703253631bfa3c80dc460c02a04e16"),
    ("examples/suites/my-company.json", "db29a4f84d80a3c46f3b588de16ee71a91beec9e9f5fadd650be3ca300123acc"),
    ("src/evalogy/data/templates/suite.json", "db29a4f84d80a3c46f3b588de16ee71a91beec9e9f5fadd650be3ca300123acc"),
])
def test_existing_suite_dump_bytes(name, digest):
    from evalogy.models import Blueprint
    from evalogy.orgs import get_blueprint

    blueprint = (Blueprint.model_validate_json((ROOT / name).read_bytes()) if name.endswith(".json")
                 else get_blueprint(name))
    assert hashlib.sha256(blueprint.model_dump_json(by_alias=True).encode()).hexdigest() == digest
