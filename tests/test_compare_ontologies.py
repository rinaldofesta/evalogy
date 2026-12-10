import json
from fractions import Fraction
from itertools import permutations
from random import Random

import pytest
from tests.helpers.builder import comparison_report
from tests.helpers.ontology import invoke, read, rewrite_receipt, success

from evalogy.ontology import load_ontology
from evalogy.ontology.reduction import non_removable_elements, reduce_ontology


def test_matching_against_every_optimum():
    from evalogy.ontology.alignment import optimal_partners

    rng = Random(52)
    for _ in range(4_000):
        rows, cols = rng.randrange(1, 6), rng.randrange(1, 6)
        matrix = [[rng.randrange(5) for _ in range(cols)] for _ in range(rows)]
        weights = [[Fraction(x, 4) if x >= 2 else Fraction(0) for x in row] for row in matrix]
        best, partners = -1, []
        for assignment in permutations(range(max(rows, cols)), rows):
            score = sum(weights[i][j] for i, j in enumerate(assignment) if j < cols)
            if score > best:
                best, partners = score, [set() for _ in matrix]
            if score == best:
                for i, j in enumerate(assignment):
                    partners[i].add(j if j < cols and weights[i][j] else None)
        assert optimal_partners(weights) == partners


def test_matching_beats_greedy_assignment():
    from evalogy.ontology.alignment import optimal_partners

    assert optimal_partners([[Fraction(3, 4), Fraction(1, 2)], [Fraction(1, 2), Fraction(0)]]) == [{1}, {0}]


@pytest.mark.parametrize("comparison_case", [(None, 0), (None, 2), (71, 0), (71, 2)], indirect=True)
def test_perfect_and_renamed(comparison_case):
    ref, org, builder, _ = comparison_case
    expected = {s for _, name, el in load_ontology(ref).elements() for s in [name, *(
        name + "@" + b for b in ("start", "end") if el.period and getattr(el.period, b))]}
    assert expected - builder.evidence.keys() == {"client_total_days_sold"}
    for rename in (False, True):
        if rename and (org / "private/noise.json").exists():
            builder.exact_copies(org)
        result = comparison_report(comparison_case, 1, 0, rename=rename, reorder=rename)
        assert set(result["coverage"]) == expected
        assert result["unmatched"] == {} and result["unknown_units"] == {}
        assert all(row["outcome"] == "found" for row in result["elements"].values())


@pytest.mark.parametrize(("group", "element", "field", "value", "difference"), [
    ("properties", "client_account_owner", "value_type", "text", "value_type"),
    ("properties", "engagement_status", "value_type", {"one_of": ["delivered"]}, "value_type"),
    ("links", "engagement_client", "cardinality", "one_to_one", "cardinality"),
    ("actions", "close_engagement", "precondition", {"property": "engagement_status", "values": ["in_progress"]}, "precondition.values"),
    ("permissions", "P2", "except_properties", ["engagement_days_sold"], "except_properties"),
    ("precedence_rules", "R1", "criterion", "most_recent", "criterion"),
    ("precedence_rules", "R1", "criterion", ["crm", "erp"], "criterion"),
    ("properties", "engagement_discount_pct", "period", {"end": "2026-04-02"}, "period.end"),
    ("functions", "client_total_days_sold", "value_type", "money", "value_type"),
])
def test_semantic_errors(comparison_case, group, element, field, value, difference):
    builder = comparison_case[2]
    builder.change(group, element, field, value)
    result = comparison_report(comparison_case, 1, 0, rename=True)
    row = result["elements"][element]
    assert row["outcome"] == "aligned_different" and row["differences"] == [difference]
    if field == "period":
        assert result["elements"][element + "@end"]["outcome"] == "aligned_different"


def test_reversed_link_and_changed_function(comparison_case):
    builder = comparison_case[2]
    fn = "client_total_days_sold"
    expr = builder.groups["functions"][fn]["expression"]
    builder.change("functions", fn, "expression", {"op": "difference", "left": expr, "right": expr})
    row = comparison_report(comparison_case, 1, 0)["elements"][fn]
    assert row["outcome"] == "aligned_different" and row["differences"] == ["expression"]
    builder.change("links", "engagement_client", "from_type", "client")
    builder.change("links", "engagement_client", "to_type", "engagement")
    expr["direction"] = "forward"
    row = comparison_report(comparison_case, 1, 0)["elements"]["engagement_client"]
    assert row["outcome"] == "aligned_different" and "direction" in row["differences"]


def test_duplicate_function(comparison_case):
    functions = comparison_case[2].groups["functions"]
    functions["other"] = functions["client_total_days_sold"]
    result = comparison_report(comparison_case, 1, 0)
    assert result["elements"]["client_total_days_sold"]["outcome"] == "ambiguous"
    assert set(result["unmatched"]) == set(functions)


def test_threshold_unknown_units_and_field_resolution(comparison_case):
    element = "client_payment_terms_days"
    builder = comparison_case[2]
    builder.evidence[element].update("unknown#" + str(i+1) for i in range(len(builder.evidence[element])))
    for threshold, outcome in [("0.499999", "found"), ("0.5", "found"), ("0.500001", "missed")]:
        result = comparison_report(comparison_case, threshold, 0)
        assert result["elements"][element]["outcome"] == outcome
        assert set(result["unknown_units"][element]) == {u for u in builder.evidence[element] if u.startswith("unknown#")}
    a, b = "client_payment_terms_days", "client_billing_contact"
    assert {u.partition("#")[0] for u in builder.evidence[a] if not u.startswith("unknown#")} == {u.partition("#")[0] for u in builder.evidence[b]}
    assert builder.evidence[a].isdisjoint(builder.evidence[b])


def test_split_merge_margin_and_tie(comparison_case):
    builder = comparison_case[2]
    name = "client_payment_terms_days"
    builder.split(name, "fragment")
    assert comparison_report(comparison_case, 1, 0)["elements"][name]["outcome"] == "split"
    builder.merge(name, "fragment")
    props = builder.groups["properties"]
    props["other"] = props[name]
    builder.evidence["other"] = builder.evidence[name].copy()
    for renamed in (False, True):
        row = comparison_report(comparison_case, ".5", 0, rename=renamed, reorder=renamed)["elements"][name]
        assert row["outcome"] == "ambiguous" and len(row["candidates"]) == 2
    builder.evidence["other"].pop()
    assert comparison_report(comparison_case, ".5", ".3")["elements"][name]["outcome"] == "ambiguous"
    assert comparison_report(comparison_case, ".5", 0)["elements"][name]["outcome"] == "found"
    builder.drop("other")
    builder.merge("client_account_owner", "client_billing_contact")
    result = comparison_report(comparison_case, ".25", 0)
    for element in ("client_account_owner", "client_billing_contact"):
        assert result["elements"][element]["outcome"] == "merged" and element not in result["coverage"]


def test_loader_and_receipt_errors(comparison_case, tmp_path):
    from evalogy.ontology.built import load_built

    ref, org, builder, built = comparison_case
    builder.write(built)
    for limit in ("max_bytes", "max_elements", "max_entries", "max_depth"):
        with pytest.raises(ValueError, match="limit"):
            load_built(built, **{limit: 1})
    lineage = built / "lineage.json"
    for data in ("{}", "[" * 3000 + "]" * 3000, '[{"element":"../out","evidence_unit":"a#1"}]',
                 '[{"element":"absent","evidence_unit":"a#1"}]', '[]'):
        lineage.write_text(data)
        result = invoke("compare", ref, org, built, "--threshold", 1, "--margin", 0)
        assert result.exit_code == 3 and "lineage.json" in json.loads(result.output)["error"]["message"]
    lineage.unlink()
    lineage.symlink_to(tmp_path / "outside")
    with pytest.raises(ValueError, match="lineage.json"):
        load_built(built)
    lineage.unlink()
    builder.write(built)
    out = tmp_path / "report.json"
    args = ("compare", ref, org, built, "--threshold", 1, "--margin", 0, "--out", out)
    assert success(invoke(*args)) == read(out)
    assert invoke(*args).exit_code == 3
    manifest = read(org / "private/manifest.json")
    manifest["lineage"].pop()
    rewrite_receipt(org, {"private/manifest.json": manifest})
    result = invoke(*args[:-2])
    assert result.exit_code == 3 and "generated lineage" in result.output


@pytest.mark.parametrize("comparison_case", [(None, 0), (71, 2)], indirect=True)
def test_every_element_removal_against_reduction(comparison_case):
    from copy import deepcopy

    ref, org, perfect, output = comparison_case
    ontology = load_ontology(ref)
    exceptions = {
        "close_engagement": {"P1"},
        "crm": {"client", "engagement"},
        "handbook": {"partner", "consultant"},
        "engagement": {"P1", "P2"},
        "engagement_status": {"close_engagement", "P1"},
        "engagement_day_rate_eur": {"P2"},
    }
    for _, name, _ in ontology.elements():
        builder = deepcopy(perfect)
        builder.drop(name)
        result = comparison_report((ref, org, builder, output / name), 1, 0)
        target = ontology.structure.properties[name].owner if name in non_removable_elements(ontology) else name
        expected = reduce_ontology(ontology, target).coverage - exceptions.get(target, set())
        assert result["elements"][name]["outcome"] == "missed"
        assert set(result["coverage"]) == expected, name


def test_half_the_evidence_and_margin_equality(comparison_case):
    builder = comparison_case[2]
    name = "client_payment_terms_days"
    count = len(builder.evidence[name])
    assert count == 4
    builder.subset(name, 2)
    for threshold, outcome in [(".49999999999999999999", "found"), (".5", "found"), (".50000000000000000001", "missed")]:
        assert comparison_report(comparison_case, threshold, 0)["elements"][name]["outcome"] == outcome
    builder.groups["properties"]["other"] = builder.groups["properties"][name]
    builder.evidence["other"] = set(sorted(builder.evidence[name])[:1])
    for margin, outcome in [(".25", "found"), (".25000000000000000001", "ambiguous")]:
        assert comparison_report(comparison_case, ".25", margin)["elements"][name]["outcome"] == outcome


def test_split_subset_can_exclude_diluting_fragments():
    from evalogy.ontology.alignment import align

    ref = {"r": {"a", "b", "c", "d"}}
    built = {"p": {"a", "b"}, "q": {"c", "d"}, "noise": {"a", "x", "y", "z"}}
    row = align(ref, built, Fraction(1), Fraction(0))["r"]
    assert row.outcome == "split" and row.candidates == ["p", "q"]


def test_unaligned_identifier_cannot_translate_by_spelling(comparison_case):
    builder = comparison_case[2]
    builder.evidence["erp"] = {"unknown#key"}
    result = comparison_report(comparison_case, 1, 0)
    assert result["elements"]["erp"]["outcome"] == "missed"
    assert result["elements"]["R1"]["differences"] == ["criterion"]
    assert result["unmatched"]["erp"]["evidence"] == ["unknown#key"]


def test_built_rejects_paths_and_reference_origins(comparison_case):
    from evalogy.ontology.built import load_built

    _, _, builder, path = comparison_case
    builder.write(path)
    structure = read(path / "structure.json")
    structure["sources"]["../../outside"] = {"kind": "messages"}
    (path / "structure.json").write_text(json.dumps(structure))
    with pytest.raises(ValueError, match="unsafe identifier"):
        load_built(path)
    builder.write(path)
    log = {"modelling_choices": ["R1"], "public_sources": {}}
    (path / "public_source_log.json").write_text(json.dumps(log))
    with pytest.raises(ValueError, match="public_source_log.json"):
        load_built(path)


def test_dated_fields_roles_permissions_actions_and_sources(comparison_case):
    _, _, builder, _ = comparison_case
    evidence = builder.evidence
    assert evidence["engagement_client"].isdisjoint(evidence["engagement_days_sold"])
    assert evidence["partner"] < evidence["P1"]
    assert evidence["P1"] & evidence["close_engagement"]
    assert evidence["P1"] != evidence["close_engagement"]
    assert evidence["crm"] & evidence["client_id"]
    assert evidence["crm"].isdisjoint(evidence["erp"])
    assert evidence["consultant"] == evidence["P2"]
    for name in ("R1", "R2", "R3"):
        assert evidence[name + "@start"] == evidence[name]
    assert evidence["R2@end"] == evidence["R3@start"]


def test_cli_requires_both_parameters_and_verifies_reference(comparison_case):
    from tests.helpers.cli import cli

    ref, org, builder, path = comparison_case
    builder.write(path)
    for args in (["--threshold", 1], ["--margin", 0]):
        assert cli("ontology", "compare", ref, org, path, *args).exit_code != 0
    for threshold, margin in [("nan", 0), (0, 0), (2, 0), (1, -1), (1, 2)]:
        assert invoke("compare", ref, org, path, "--threshold", threshold, "--margin", margin).exit_code == 3
    receipt = read(org / "private/digests.json")
    receipt["ontology"] = "0" * 64
    (org / "private/digests.json").write_text(json.dumps(receipt))
    result = invoke("compare", ref, org, path, "--threshold", 1, "--margin", 0)
    assert result.exit_code == 3 and "ontology digest differs" in result.output


def test_global_optimum_resolves_a_local_tie_independently_of_names():
    from evalogy.ontology.alignment import align

    for r, s, x, y in [("a", "b", "x", "y"), ("z", "c", "q", "p")]:
        ref = {r: {"u", "v"}, s: {"u"}}
        built = {y: {"v"}, x: {"u"}}
        matches = align(ref, built, Fraction(1, 2), Fraction(0))
        assert {k: (m.outcome, m.partner) for k, m in matches.items()} == {r: ("found", y), s: ("found", x)}
        ref[s] = ref[r]
        built[y] = ref[r]
        matches = align(ref, built, Fraction(1, 2), Fraction(0))
        assert all(m.outcome == "ambiguous" and set(m.candidates) == {x, y} for m in matches.values())


def test_comparison_counts_both_denominators(comparison_case):
    from tests.helpers.cli import cli

    ref, org, builder, path = comparison_case
    builder.groups["roles"]["extra"] = {}
    builder.evidence["extra"] = {"unknown#role"}
    result = comparison_report(comparison_case, 1, 0)
    for group in ("kinds", "layers"):
        rows = result[group].values()
        assert sum(r["reference"] for r in rows) == len(result["elements"])
        assert sum(r["built"] for r in rows) == len(result["elements"]) + 1
        assert sum(r["unmatched"] for r in rows) == 1
        for row in rows:
            assert row["reference"] == sum(row[k] for k in ("found", "aligned_different", "ambiguous", "split", "merged", "missed"))
    printed = cli("ontology", "compare", ref, org, path, "--threshold", 1, "--margin", 0)
    assert printed.exit_code == 0 and "extra: unmatched (unknown#role)" in printed.output
    assert "extra: unknown units (unknown#role)" in printed.output and "Coverage: " in printed.output


def test_unknown_boundary_citation_counts_against_its_owner(comparison_case):
    comparison_case[2].evidence["R1@start"].add("unknown#1")
    result = comparison_report(comparison_case, 1, 0)
    assert result["unknown_units"] == {"R1@start": ["unknown#1"]}
    assert result["elements"]["R1"]["outcome"] == result["elements"]["R1@start"]["outcome"] == "missed"
