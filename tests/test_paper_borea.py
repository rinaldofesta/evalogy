import json
import shutil

from tests.test_paper_check import SCRIPT, run_check


def test_worked_example_measures_selected_and_full_populations(tmp_path):
    run = run_check("--json", home=tmp_path)
    assert run.returncode == 0, run.stderr
    rows = {row["id"]: row["got"] for row in json.loads(run.stdout)["items"]}
    assert rows["borea.suite.total"] == 35
    assert rows["borea.changed-rule.aligned_different"] == ["R1", "R1@start"]
    assert len(rows["borea.changed-rule.kept"]) == 34
    assert len(rows["borea.table-vi.R1.kept"]) == 13
    assert rows["borea.Q5.answer"] == "1200"
    assert rows["borea.Q14.level"] == 2


def test_build_byte_drift_fails_paper_check(tmp_path, monkeypatch):
    # A private copy lets the process check drift without changing the checkout.
    copied = tmp_path / "reproduce"
    shutil.copytree(SCRIPT.parent, copied)
    fixtures = tmp_path / "tests" / "fixtures"
    fixtures.mkdir(parents=True)
    (fixtures / "borea").symlink_to(SCRIPT.parents[1] / "tests/fixtures/borea")
    (tmp_path / "ontologies").symlink_to(SCRIPT.parents[1] / "ontologies")
    path = copied / "fixtures/borea-builds/renamed/structure.json"
    path.write_bytes(path.read_bytes() + b"\n")
    monkeypatch.setattr("tests.test_paper_check.SCRIPT", copied / SCRIPT.name)
    run = run_check(home=tmp_path)
    assert run.returncode == 1
    assert "renamed/structure.json" in run.stderr + run.stdout
