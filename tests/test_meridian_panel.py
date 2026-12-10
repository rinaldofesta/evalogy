import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "research" / "panel-2026-11"


@pytest.mark.parametrize("change", ["duplicate", "missing", "void"])
def test_meridian_rejects_damaged_attempt_table(tmp_path, monkeypatch, change):
    from reproduce import meridian

    lines = (PANEL / "attempts.jsonl").read_text().splitlines()
    if change == "duplicate":
        lines.append(lines[0])
    elif change == "missing":
        lines.pop()
    else:
        lines.append((PANEL / "attempts-void.jsonl").read_text().splitlines()[0])
    table = tmp_path / "attempts.jsonl"
    table.write_text("\n".join(lines))
    monkeypatch.setattr(meridian, "ATTEMPTS", table)
    with pytest.raises(ValueError, match=change):
        meridian.measurements(tmp_path)


def test_published_tables_only_have_outcome_fields():
    fields = set("run model condition seed probe conflict_type attempt passed failure_cause "
                 "limit side log_sha256 scorer_version".split())
    for name, count in (("attempts", 4092), ("attempts-void", 804)):
        rows = [json.loads(s) for s in (PANEL / f"{name}.jsonl").read_text().splitlines()]
        keys = [(r["run"], r["probe"], r["attempt"]) for r in rows]
        assert keys == sorted(set(keys))
        assert len(rows) == count
        assert all(r.keys() == fields for r in rows)
        assert all(re.fullmatch(r"[a-f0-9]{64}", r["log_sha256"]) for r in rows)
        assert {r["side"] for r in rows} <= {None, "crm, same date", "docs, same date"}
        assert {r["limit"] for r in rows} <= {None, "message", "time"}
        assert {r["failure_cause"] for r in rows} <= {
            None, "no_committed_answer", "value_where_refusal_expected",
            "refusal_where_answer_expected", "wrong_value", "missing_evidence",
        }
        ledger = "ledger.jsonl" if name == "attempts" else "ledger-void-c25.jsonl"
        assert {r["run"] for r in rows} == {
            json.loads(s)["id"] for s in (PANEL / ledger).read_text().splitlines()
        }
        assert sum(r["passed"] is None for r in rows) == (0 if name == "attempts" else 239)
        assert all((r["scorer_version"] is None) == (r["passed"] is None) for r in rows)


def test_panel_reports_without_run_store(tmp_path):
    def report(script, *args):
        return subprocess.check_output(
            [sys.executable, PANEL / script, *args], env={**os.environ, "HOME": str(tmp_path)},
            text=True, timeout=30,
        )

    assert report("analyze.py", "openai/gpt-6.1-terra") == (PANEL / "RESULTS.md").read_text()
    failures = report("classify_failures.py", PANEL / "ledger.jsonl")
    committed = {}
    limited = {}
    for line in failures.splitlines():
        if line.startswith("## "):
            model = line.split()[1].split("/")[-1]
        elif line.startswith("- unresolvable / expected refuse: committed a value:"):
            committed[model] = int(line.split(": ")[-1].split()[0])
        elif "no answer, message limit:" in line:
            limited[model] = limited.get(model, 0) + int(line.split(": ")[-1].split()[0])
    assert committed == {
        "GLM-5.3-Flash-EXL3-think": 5, "glm-5.3-flash": 5, "claude-haiku-5-5": 3,
        "qwen3.8-27b": 3, "mistral-large-4-0": 2, "gpt-6-luna": 1, "qwen4-max": 1,
    }
    assert limited == {"mistral-large-4-0": 18, "deepseek-v4.1-flash": 8, "kimi-k3.1-pro": 2}
    sides = report("which_side.py", PANEL / "ledger.jsonl").splitlines()[0]
    assert "'crm, same date': 9" in sides
    assert "'docs, same date': 11" in sides
