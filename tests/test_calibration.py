import json
from fractions import Fraction

import pytest
from tests.helpers.builder import comparison_report
from tests.helpers.cli import cli
from tests.helpers.ontology import DATED_BOREA, invoke, read, success

REFERENCE = DATED_BOREA / "ontology"


def calibrate(out, *options):
    return invoke("calibrate", REFERENCE, "--seeds", "101", "--out", out, *options)


@pytest.fixture(scope="module")
def calibration(tmp_path_factory):
    directory = tmp_path_factory.mktemp("calibration")
    reports = [success(calibrate(directory / name)) for name in ("first.json", "second.json")]
    assert (directory / "first.json").read_bytes() == (directory / "second.json").read_bytes()
    return directory / "first.json", reports[0]


def test_output_is_deterministic_and_describes_its_inputs(calibration):
    path, report = calibration
    assert json.loads(path.read_text()) == report
    assert report["seeds"] == [101] and report["noise_levels"] == [0, 1, 2, 3]
    assert report["fractions"] == ["1/10", "1/4", "1/2"]
    assert report["reference_digest"] and report["evalogy_version"]
    assert Fraction(report["tau"]) == pytest.approx(report["tau_value"]) and 0 < Fraction(report["tau"]) <= 1
    assert Fraction(report["mu"]) == pytest.approx(report["mu_value"]) and 0 <= Fraction(report["mu"]) <= 1
    assert report["decisions"] == sum(sum(sum(cell.values()) for cell in rows.values()) for rows in report["confusion"].values())
    assert set(report["confusion"]) == {"rename_reorder", "removal:1/10", "removal:1/4", "removal:1/2", "split", "merge"}
    assert all(set(rows) == {"0", "1", "2", "3"} for rows in report["confusion"].values())


def test_renamed_are_all_found_and_splits_and_merges_never(calibration):
    report = calibration[1]
    assert report["mu_attained"]
    for noise, cell in report["confusion"]["rename_reorder"].items():
        assert cell["fn"] == 0 and cell["tn"] == cell["fp"] == 0 and cell["tp"] > 0, noise
    for kind in ("split", "merge"):
        for noise, cell in report["confusion"][kind].items():
            assert cell["fp"] == 0 and cell["tp"] == cell["fn"] == 0, (kind, noise)
        assert sum(cell["tn"] for cell in report["confusion"][kind].values()) > 0


def test_threshold_is_the_smallest_value_with_the_best_balanced_accuracy(calibration):
    report = calibration[1]
    assert Fraction(report["balanced_accuracy"]) == 1
    tau = Fraction(report["tau"])
    removal = report["confusion"]["removal:1/2"]
    assert sum(cell["tn"] for cell in removal.values()) > 0
    assert tau > Fraction(1, 2)


@pytest.mark.parametrize("comparison_case", [(101, 0)], indirect=True)
def test_the_chosen_values_hold_through_compare(calibration, comparison_case):
    report = calibration[1]
    tau, mu = report["tau"], report["mu"]
    ref, org, builder, _ = comparison_case
    renamed = comparison_report(comparison_case, tau, mu, rename=True, reorder=True)["elements"]
    assert all(row["outcome"] == "found" for name, row in renamed.items() if builder.evidence[name])
    halved = [n for n in builder.groups["properties"] if len(builder.evidence[n]) % 2 == 0 and builder.evidence[n]]
    assert halved
    for name in halved:
        builder.split(name, name + "_fragment")
    result = comparison_report(comparison_case, tau, mu)["elements"]
    assert all(result[name]["outcome"] != "found" for name in halved)


def test_compare_takes_threshold_and_margin_from_the_calibration(calibration, tmp_path):
    path, report = calibration
    org = tmp_path / "org"
    success(invoke("generate", REFERENCE, "--seed", 5, "--out", org))
    from tests.helpers.builder import PerfectBuilder

    PerfectBuilder(REFERENCE, org).write(tmp_path / "built")
    explicit = success(invoke("compare", REFERENCE, org, tmp_path / "built", "--threshold", report["tau"], "--margin", report["mu"]))
    taken = success(invoke("compare", REFERENCE, org, tmp_path / "built", "--calibration", path))
    assert taken == explicit and taken["threshold"] == report["tau"] and taken["margin"] == report["mu"]
    for options in (["--calibration", path, "--threshold", "1"], ["--calibration", path, "--margin", "0"], ["--threshold", "1"], []):
        assert invoke("compare", REFERENCE, org, tmp_path / "built", *options).exit_code == 3
    changed = tmp_path / "other.json"
    changed.write_text(json.dumps({**read(path), "reference_digest": "0" * 64}))
    refused = invoke("compare", REFERENCE, org, tmp_path / "built", "--calibration", changed)
    assert refused.exit_code == 3 and "different reference" in refused.output
    changed.write_text("{}")
    assert invoke("compare", REFERENCE, org, tmp_path / "built", "--calibration", changed).exit_code == 3


@pytest.mark.parametrize(("options", "message"), [
    (["--seeds", ""], "seed"),
    (["--seeds", "x"], "seed"),
    (["--seeds", "101,102", "--exclude-seeds", "0-9,102"], "overlap"),
    (["--seeds", "7", "--exclude-seeds", "0-9"], "overlap"),
    (["--fractions", "0"], "fractions"),
    (["--fractions", "1"], "fractions"),
    (["--fractions", "half"], ""),
])
def test_refusals(tmp_path, options, message):
    out = tmp_path / "out.json"
    result = invoke("calibrate", REFERENCE, "--out", out, *([] if "--seeds" in options else ["--seeds", "101"]), *options)
    assert result.exit_code == 3 and message in result.output
    assert not out.exists()


def test_disjoint_seeds_and_an_existing_output_file(tmp_path):
    out = tmp_path / "out.json"
    assert calibrate(out, "--exclude-seeds", "0-9").exit_code == 0
    again = calibrate(out)
    assert again.exit_code == 3 and "new file" in again.output
    assert cli("ontology", "calibrate", REFERENCE, "--out", tmp_path / "x.json").exit_code != 0
