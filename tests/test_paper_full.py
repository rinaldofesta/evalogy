import json
import os
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "reproduce" / "verify_paper.py"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def run_check(tmp_path, *args, mypy_exit=0):
    for name, options in [("pytest", ["-q", "--durations=10", "-o", "faulthandler_timeout=60"]), ("mypy", []), ("ruff", ["check", "."])]:
        (tmp_path / f"{name}.py").write_text(
            "import sys\nfrom pathlib import Path\n"
            f"assert Path.cwd() == Path({str(ROOT)!r})\n"
            f"assert sys.argv[1:] == {options!r}\n"
            f"sys.exit({mypy_exit if name == 'mypy' else 0})\n"
        )
    return subprocess.run(
        [sys.executable, SCRIPT, "--json", *args], cwd=tmp_path, capture_output=True,
        text=True, timeout=120, env={**os.environ, "PYTHONPATH": str(tmp_path)},
    )


def test_full_checks_report_independent_exit_codes(tmp_path):
    run = run_check(tmp_path, "--full", mypy_exit=2)
    assert run.returncode == 1, run.stderr
    rows = json.loads(run.stdout)["items"]
    assert {row["id"] for row in rows if row["status"] == "DIFF"} == {"software.mypy"}
    assert [row["id"] for row in rows if row["id"].startswith("software.")] == ["software.pytest", "software.mypy", "software.ruff"]


def test_manuscript_requires_full(tmp_path):
    run = run_check(tmp_path, "--manuscript", tmp_path / "absent.txt")
    assert run.returncode == 2 and "--manuscript requires --full" in run.stderr


@pytest.mark.parametrize("suffix", ["txt", "docx"])
def test_manuscript_locations(tmp_path, suffix):
    items = json.loads(SCRIPT.with_name("expected.json").read_text())
    wanted = {
        "ontology.objects": ["Abstract", "Sec. X", "Sec. X-C", "Table VIII", "Fig. 7 caption", "Fig. 7"],
        "trend.p_max": ["Sec. X-C"],
        "trend.z_min": ["Sec. X-C"],
        "sizing.ceiling.60": ["Sec. X-C"],
    }
    for item in items:
        item["locations"] = wanted.get(item["id"], [])
    expected = tmp_path / "expected.json"
    expected.write_text(json.dumps(items))
    manuscript = tmp_path / f"paper.{suffix}"
    for present in (True, False):
        paragraphs = [
            "Abstract", "26 objects", "1 Introduction", "10 Results", "10.3 Ablations",
            "p≤1.2 × 10⁻¹²", "6.9 and p <\u20095%", "26 objects", "Table VIII. Counts", "26",
            "Fig. 7. " + ("26" if present else "1,026"), "Fig. 7 shows 26 objects.",
        ]
        if suffix == "txt":
            manuscript.write_text("\n\n".join(paragraphs))
        else:
            body = []
            for line in paragraphs:
                p = (f"<w:p><m:oMath><m:r><m:t>{escape(line)}</m:t></m:r></m:oMath></w:p>"
                     if line.startswith("p≤") else f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>")
                body.append(f"<w:tbl><w:tr><w:tc>{p}</w:tc></w:tr></w:tbl>" if line == "26" else p)
            with ZipFile(manuscript, "w") as archive:
                archive.writestr("word/document.xml", f'<w:document xmlns:w="{W}" xmlns:m="{M}">'
                                 f'<w:body>{"".join(body)}</w:body></w:document>')
        run = run_check(tmp_path, "--full", "--expected", expected, "--manuscript", manuscript)
        assert run.returncode == int(not present), [r for r in json.loads(run.stdout)["items"] if r["status"] == "DIFF"]
        rows = {r["id"]: r["status"] for r in json.loads(run.stdout)["items"]}
        for key, locations in wanted.items():
            for loc in locations:
                status = "SKIP" if loc == "Fig. 7" else "PASS"
                if loc == "Fig. 7 caption" and not present:
                    status = "DIFF"
                assert rows[f"manuscript.{key}@{loc}"] == status
