import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "reproduce" / "verify_paper.py"
EXPECTED = SCRIPT.with_name("expected.json")


def run_check(*args, home):
    return subprocess.run(
        [sys.executable, SCRIPT, *args], cwd=ROOT, env={**os.environ, "HOME": str(home)},
        text=True, capture_output=True, timeout=120,
    )


def status():
    return subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT)


def test_paper_check_passes_every_item_without_writing(tmp_path):
    before = status()
    run = run_check(home=tmp_path)
    assert run.returncode == 0, run.stderr + run.stdout
    assert "PASS sealing.round_trip expected True, got True" in run.stdout.splitlines()
    assert "PASS sealing.tamper_exit expected 3, got 3" in run.stdout.splitlines()
    expected = json.loads(EXPECTED.read_text())
    assert any(item["id"] == "ablation.tests" and item["value"] == 36 for item in expected)
    assert [line.split()[:2] for line in run.stdout.splitlines()] == [
        ["PASS", item["id"]] for item in expected if item.get("mode") != "full"
    ]
    assert status() == before
    assert list(tmp_path.iterdir()) == []


def test_changed_integer_is_the_only_difference(tmp_path):
    items = json.loads(EXPECTED.read_text())
    next(row for row in items if row["id"] == "ablation.significant")["value"] = 25
    path = tmp_path / "expected.json"
    path.write_text(json.dumps(items))
    run = run_check("--expected", path, home=tmp_path)
    assert run.returncode == 1, run.stderr
    diffs = [line for line in run.stdout.splitlines() if line.startswith("DIFF")]
    assert len(diffs) == 1
    assert diffs[0].split()[:2] == ["DIFF", "ablation.significant"]
    assert "25" in diffs[0] and "23" in diffs[0]


def test_wrong_decimal_and_bound_are_both_reported(tmp_path):
    items = json.loads(EXPECTED.read_text())
    changes = {"trend.z_min": "6.8", "trend.p_max": "<= 1.1e-12"}
    for row in items:
        if row["id"] in changes:
            row["printed"] = changes[row["id"]]
            row["value"] = float(row["printed"].removeprefix("<= "))
    path = tmp_path / "expected.json"
    path.write_text(json.dumps(items))
    run = run_check("--json", "--expected", path, home=tmp_path)
    assert run.returncode == 1, run.stderr
    results = json.loads(run.stdout)["items"]
    assert {row["id"] for row in results if row["status"] == "DIFF"} == changes.keys()
