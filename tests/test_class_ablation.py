import json
from fractions import Fraction
from math import comb
from pathlib import Path

import pytest
from tests.helpers.cli import cli, success

ROOT = Path(__file__).resolve().parents[1]
BOREA = ROOT / "tests/fixtures/borea"
CLASSES = ["functions", "rules", "periods", "actions", "permissions", "governance+actions"]


def build_inputs(ontology, directory, *options):
    org = directory / "org"
    suite = directory / "suite.json"
    baselines = directory / "baselines.json"
    success("ontology", "generate", ontology, *options, "--out", org)
    success("ontology", "derive", ontology, org, "--out", suite)
    success("ontology", "baselines", suite, "--out", baselines)
    return ontology, suite, baselines


@pytest.fixture(scope="module")
def professional(tmp_path_factory):
    study = ROOT / "ontologies/professional-services"
    return build_inputs(study / "ontology", tmp_path_factory.mktemp("professional"),
                        "--clean-instances", study / "clean-instances.json",
                        "--conflict-plan", study / "conflict-plan.json", "--require-discriminating")


def test_paper_table(professional, tmp_path):
    options = [arg for name in CLASSES for arg in ("--class", name)]
    output = tmp_path / "report.json"
    report = success("ontology", "ablate", *professional, *options, "--out", output)
    assert json.loads(output.read_bytes()) == report
    assert report["population"] == 299
    assert report["tests"] == 36
    assert report["excluded_strategies"] == ["rule_follower"]
    rows = report["rows"]
    assert [row["class"] for row in rows] == CLASSES
    assert [row["removed_probes"] for row in rows] == [13, 6, 10, 22, 41, 51]
    assert [row["kept"] for row in rows] == [286, 293, 289, 277, 258, 248]
    assert all("@" in key for key in rows[2]["removed_elements"])
    cells = {(row["class"], cell["strategy"]): cell for row in rows for cell in row["cells"]}
    assert len(cells) == 36
    assert sum(Fraction(c["q_exact"]) < Fraction(1, 20) for c in cells.values()) == 23
    for cell in cells.values():
        for statistic in ("p", "q"):
            assert "/" in cell[statistic + "_exact"]
            assert float(Fraction(cell[statistic + "_exact"])) == cell[statistic]
    ordered = sorted((Fraction(c["p_exact"]), Fraction(c["q_exact"])) for c in cells.values())
    for i, (_, q) in enumerate(ordered):
        assert q == min(Fraction(1), *(p * 36 / rank for rank, (p, _) in enumerate(ordered[i:], i + 1)))
    remaining = {cell["strategy"]: cell["failures"] - cell["lost"] for cell in rows[-1]["cells"]}
    assert remaining == {"always_act": 0, "ignore_permissions": 0, "most_recent": 4,
                         "never_refuse": 4, "always_refuse_conflict": 4, "read_all_apply_none": 4}
    recent = cells["rules", "most_recent"]
    assert (recent["failures"], recent["lost"]) == (47, 4)
    tail = Fraction(sum(comb(47, i) * comb(252, 6 - i) for i in (4, 5, 6)), comb(299, 6))
    assert recent["p_exact"] == f"{tail.numerator}/{tail.denominator}"
    for key, lost, q in [
        (("rules", "most_recent"), 4, "0.010"),
        (("rules", "never_refuse"), 1, "0.856"),
        (("periods", "never_refuse"), 4, "0.066"),
        (("periods", "read_all_apply_none"), 4, "0.079"),
    ]:
        assert cells[key]["lost"] == lost
        assert format(cells[key]["q"], ".3f") == q


def test_absent_class_on_borea(tmp_path):
    inputs = build_inputs(BOREA / "structure-only", tmp_path, "--seed", 5)
    report = success("ontology", "ablate", *inputs, "--class", "governance")
    assert report["population"] > 0
    assert report["tests"] == 0
    assert report["rows"] == [{"class": "governance", "removed_elements": [], "removed_probes": 0,
                               "kept": report["population"], "status": "not_evaluable", "cells": []}]


def test_worked_example_kept_set(tmp_path):
    ontology = BOREA / "ontology"
    inputs = build_inputs(ontology, tmp_path, "--clean-instances", BOREA / "clean-instances.json",
                          "--conflict-plan", BOREA / "conflict-plan.json")
    rules = set(json.loads((ontology / "governance.json").read_bytes())["precedence_rules"])
    probes = json.loads(inputs[1].read_bytes())["probes"]
    kept = [p for p in probes if not any(d.partition("@")[0] in rules for d in p["depends_on"])]
    row = success("ontology", "ablate", *inputs, "--class", "rules")["rows"][0]
    assert 0 < len(kept) < len(probes)
    assert (row["removed_probes"], row["kept"]) == (len(probes) - len(kept), len(kept))


def assert_spec_error(*args):
    result = cli("ontology", "ablate", *args, "--json")
    assert result.exit_code == 3, result.output
    return json.loads(result.stdout)["error"]["message"]


@pytest.mark.parametrize("name", ["sources", "", "actions+"])
def test_invalid_class(professional, name):
    assert "class" in assert_spec_error(*professional, "--class", name)


def test_wrong_ontology(professional):
    _, suite, baselines = professional
    assert "digest" in assert_spec_error(BOREA / "ontology", suite, baselines, "--class", "rules")


def test_existing_output(professional, tmp_path):
    out = tmp_path / "report.json"
    out.write_text("existing")
    assert "new file" in assert_spec_error(*professional, "--class", "rules", "--out", out)
    assert out.read_text() == "existing"


@pytest.mark.parametrize("sealed", [False, True])
def test_requires_unsealed_derived_suite(professional, tmp_path, sealed):
    ontology, suite, baselines = professional
    data = json.loads(suite.read_bytes())
    if sealed:
        data["derivation"]["sealed"] = {}
    else:
        del data["derivation"]
    modified = tmp_path / "modified.json"
    modified.write_text(json.dumps(data))
    message = assert_spec_error(ontology, modified, baselines, "--class", "rules")
    assert ("sealed" if sealed else "derived suite") in message.lower()


def test_unknown_baseline_probe(professional, tmp_path):
    ontology, suite, baselines = professional
    report = json.loads(baselines.read_bytes())
    report["strategies"]["most_recent"]["failures"]["absent-probe"] = "answer_not_exact"
    modified = tmp_path / "modified.json"
    modified.write_text(json.dumps(report))
    assert "absent-probe" in assert_spec_error(ontology, suite, modified, "--class", "rules")


def test_text_table(professional):
    result = cli("ontology", "ablate", *professional, "--class", "rules")
    assert result.exit_code == 0, result.output
    rows = [line.split() for line in result.stdout.splitlines() if line.startswith("rules")]
    assert len(rows) == 6
    recent = next(row for row in rows if row[1] == "most_recent")
    assert recent[2:7] == ["6", "293", "47", "4", "0.006399"]
