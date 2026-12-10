"""Each suite tells the user what it contains, so the Run page can explain the test."""

from evalogy.catalog import build_catalog


def test_every_suite_counts_its_questions_by_kind_and_names_its_sources(tmp_path):
    suites = build_catalog(env={}, suites_dir=tmp_path)["suites"]
    assert {suite["name"] for suite in suites} >= {"starter", "meridian"}
    for suite in suites:
        assert sum(suite["kinds"].values()) == suite["questions"]
        assert set(suite["kinds"]) <= {"none", "resolvable", "unresolvable", "void"}
        assert suite["sources"]


def test_builtin_suites_carry_a_description():
    suites = {suite["name"]: suite for suite in build_catalog(env={})["suites"]}
    assert suites["starter"]["kinds"] == {"none": 1, "resolvable": 1, "unresolvable": 1, "void": 1}
    assert all(suites[name]["description"] for name in ("starter", "meridian"))
