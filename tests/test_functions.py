import json
from collections import Counter

import pytest
from tests.helpers.ontology import DATED_BOREA, read

from evalogy.ontology import load_ontology
from evalogy.ontology.reduction import reduce_ontology, restrict_suite

FUNCTION = "client_total_days_sold"
DAYS = "engagement_days_sold"
LINK = "engagement_client"
SUM = {"op": "sum", "direction": "reverse", "link": LINK, "property": DAYS}


def test_worked_function(dated_case):
    suite, _, inventory = dated_case
    probes = [p for p in suite.probes if p.family == "function_result"]
    assert probes[0].question == ('Asked by a consultant: What is the sum of the days sold of the engagements '
                                  'linked to the client named "Alder Foods"?')
    assert [(p.probe_id, p.expected_answer) for p in probes] == [
        (f"function_result.C1.{FUNCTION}", "55"), (f"function_result.C2.{FUNCTION}", "10"),
    ]
    claims = {c.claim_id: c for c in suite.claims}
    for p, operands in zip(probes, (2, 1), strict=True):
        fields = Counter((claims[u].source, claims[u].predicate) for u in p.expected_sources)
        assert fields == {("crm", "client"): operands, ("erp", "days_sold"): operands, ("crm", "name"): 1}
        assert p.references == p.expected_sources
        assert set(p.depends_on) == {FUNCTION, "client", "client_name", "engagement", LINK, DAYS, "erp", "crm"}
        assert p.asker_role == "consultant"
        assert p.difficulty_factors == {"hops": 1, "operands": operands}
        assert p.answer_contract.value_type == "count"
        assert set(p.answer_contract.allowed_words) == {"days", "sold"}
    row = inventory["elements"][FUNCTION]
    assert row["eligible"] == 3 and row["excluded"]["link_not_materialised"] == ["C3"]
    assert row["omitted_variants"] == ["permission_denied"]
    assert row["probe_ids"] == [p.probe_id for p in probes]
    ontology = load_ontology(DATED_BOREA / "ontology")
    for element in (FUNCTION, LINK, DAYS, "engagement", "client", "erp", "crm"):
        reduced = reduce_ontology(ontology, element)
        assert FUNCTION in reduced.removed_elements
        kept = restrict_suite(suite, reduced.coverage)
        assert all(p not in kept for p in probes)
        if element == FUNCTION:
            assert len(kept) + len(probes) == len(suite.probes)


@pytest.mark.parametrize("expression", [
    {**SUM, "op": "average"}, {**SUM, "property": "engagement_status"}, {**SUM, "property": "client_payment_terms_days"},
    {**SUM, "direction": "forward"}, {**SUM, "link": "missing"}, {**SUM, "op": "count"},
    {"op": "lookup", "property": DAYS}, {"op": "difference", "left": SUM, "right": {"op": "ratio", "left": SUM, "right": SUM}},
])
def test_invalid_expression_names_its_location(borea, expression):
    log = read(borea / "public_source_log.json")
    log["modelling_choices"].append(FUNCTION)
    (borea / "public_source_log.json").write_text(json.dumps(log))
    (borea / "behaviour.json").write_text(json.dumps({"functions": {FUNCTION: {
        "owner": "client", "value_type": "count", "expression": expression,
    }}}))
    with pytest.raises(ValueError, match=rf"behaviour.json: functions\.{FUNCTION}\.expression"):
        load_ontology(borea)


def test_expression_normal_form_preserves_operator_direction_and_operand_order():
    from pydantic import TypeAdapter

    from evalogy.ontology.structure import Expression, normal_form

    parse = TypeAdapter(Expression).validate_python
    minimum = {**SUM, "op": "minimum"}
    left = {"op": "difference", "left": minimum, "right": SUM}
    assert normal_form(parse(left)) == normal_form(parse(json.loads(json.dumps(left, sort_keys=True))))
    for other in ({**left, "op": "ratio"}, {**left, "left": SUM, "right": minimum},
                  {**left, "right": {**SUM, "direction": "forward"}}):
        assert normal_form(parse(left)) != normal_form(parse(other))


def test_function_period_and_origin(borea, tmp_path):
    from tests.helpers.ontology import generate

    function = {"owner": "client", "value_type": "count", "expression": SUM, "period": {"end": "2027-01-01"}}
    file = borea / "behaviour.json"
    file.write_text(json.dumps({"functions": {FUNCTION: function}}))
    with pytest.raises(ValueError, match="needs a public source or a modelling choice"):
        load_ontology(borea)
    log = read(borea / "public_source_log.json")
    log["modelling_choices"].append(FUNCTION)
    (borea / "public_source_log.json").write_text(json.dumps(log))
    assert load_ontology(borea).has_periods()
    result = generate(tmp_path / "org", "--seed", 7, ontology=borea)
    assert result.exit_code == 3 and f"functions.{FUNCTION}.period" in result.output
    file.write_text(json.dumps({"functions": {LINK: function}}))
    with pytest.raises(ValueError, match="repeated identifier"):
        load_ontology(borea)


def test_operator_results_eligibility_and_dates(function_case, monkeypatch):
    from tests.helpers.derived import check_inventory, check_reachable, check_truth, oracle_inputs

    from evalogy.evals.baselines import baseline_report

    low, high = {**SUM, "op": "minimum"}, {**SUM, "op": "maximum"}
    functions = {name: {"owner": "client", "value_type": "count", "expression": expr} for name, expr in (
        ("low", low), ("high", high), ("number", {"op": "count", "direction": "reverse", "link": LINK}),
        ("delta", {"op": "difference", "left": low, "right": high}), ("fraction", {"op": "ratio", "left": low, "right": high}),
        ("rates", {**SUM, "property": "engagement_day_rate_eur"}), ("discount", {**SUM, "property": "engagement_discount_pct"}),
    )}
    functions["direct"] = {"owner": "engagement", "value_type": "count", "expression": {"op": "lookup", "property": DAYS}}
    functions["terms"] = {"owner": "engagement", "value_type": "count", "expression": {
        **SUM, "direction": "forward", "property": "client_payment_terms_days",
    }}

    def change(structure, governance, instances, plan):
        instances["E3"]["properties"][DAYS] = 0
        instances["E2"]["properties"]["engagement_discount_pct"] = 12
        del plan["E1"]["engagement_day_rate_eur"]
        instances["E1"]["properties"]["engagement_day_rate_eur"] = 100

    suite, rows, ontology, org = function_case(functions, change=change)
    probes = {p.probe_id.removeprefix("function_result."): p for p in suite.probes if p.family == "function_result"}
    expected = {"low": "20", "high": "35", "number": "2", "delta": "-15", "fraction": "0.571429", "rates": "1100"}
    for name, answer in expected.items():
        assert probes["C1." + name].expected_answer == answer
    group = 'the engagements linked to the client named "Alder Foods"'
    minimum = f"the minimum of the days sold of {group}"
    maximum = f"the maximum of the days sold of {group}"
    for function, computation in {
        "low": minimum, "high": maximum, "number": f"the count of {group}",
        "delta": f"the result of ({minimum}) minus ({maximum})",
        "fraction": f"the ratio of ({minimum}) to ({maximum}), rounded to six decimals with trailing zeros omitted",
    }.items():
        assert probes["C1." + function].question == f"Asked by a consultant: What is {computation}?"
    assert probes["E3.terms"].question.endswith(
        'the sum of the payment terms days of the client linked to the engagement named "Route study"?')
    assert probes["E3.direct"].question.endswith('the value of the days sold of the engagement named "Route study"?')
    assert probes["C1.rates"].asker_role == "partner"
    assert probes["C1.discount.2026-03-31"].expected_answer == "17"
    assert rows["discount"]["excluded"]["value_retired"] == ["C1", "C2"]
    assert rows["fraction"]["excluded"]["division_by_zero"] == ["C2"]
    assert probes["E3.terms"].expected_answer == "30"
    assert probes["E3.direct"].expected_answer == "0"
    inputs = oracle_inputs(org, ontology)
    check_inventory(suite.probes, *inputs, suite.derivation.today)
    check_truth(suite.probes, *inputs, suite.derivation.today)
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    check_reachable(suite)
    assert baseline_report(suite)["ok"]


@pytest.mark.parametrize("mutation", ["operator", "target", "operand", "conflict"])
def test_function_mutations_invalidate_original_probes(dated_case, mutation):
    from tests.helpers.derived import check_inventory, check_truth, oracle_inputs

    suite, org, _ = dated_case
    inputs = oracle_inputs(org, DATED_BOREA / "ontology")
    structure, instances, plan, _ = inputs
    original = [p for p in suite.probes if p.family == "function_result"]
    if mutation == "operator":
        structure["functions"][FUNCTION]["expression"]["op"] = "maximum"
    elif mutation == "target":
        instances["E1"]["links"][LINK] = ["C3"]
    elif mutation == "operand":
        instances["E2"]["properties"][DAYS] = 36
    else:
        del instances["E2"]["properties"][DAYS]
        plan.setdefault("E2", {})[DAYS] = {"crm": 35, "erp": 36}
        structure["properties"][DAYS]["sources"] = ["crm", "erp"]
    with pytest.raises(AssertionError):
        check_truth(original, *inputs, suite.derivation.today)
    if mutation in ("target", "conflict"):
        with pytest.raises(AssertionError):
            check_inventory(suite.probes, *inputs, suite.derivation.today)


@pytest.mark.parametrize(("reason", "expected"), [
    ("value_in_conflict", ["C2"]), ("value_absent", ["C2"]), ("no_allowed_asker", []),
    ("link_not_materialised", ["C2"]),
])
def test_one_unavailable_input_excludes_the_whole_computation(function_case, reason, expected):
    def change(structure, governance, instances, plan):
        if reason == "value_in_conflict":
            structure["properties"][DAYS]["sources"] = ["erp", "crm"]
            del instances["E2"]["properties"][DAYS]
            plan.setdefault("E2", {})[DAYS] = {"erp": 35, "crm": 36}
        elif reason == "value_absent":
            del instances["E2"]["properties"][DAYS]
        elif reason == "link_not_materialised":
            structure["links"][LINK]["sources"] = ["chat"]
        else:
            for permission in governance["permissions"].values():
                permission.setdefault("except_properties", []).append(DAYS)

    suite, rows, _, _ = function_case({FUNCTION: {"owner": "client", "value_type": "count", "expression": SUM}}, change=change)
    assert [p.probe_id.split(".")[1] for p in suite.probes if p.family == "function_result"] == expected
    assert "C1" in rows[FUNCTION]["excluded"][reason]
    assert not any(p.family == "permission_denied" and FUNCTION in p.depends_on for p in suite.probes)


def test_forward_and_reverse_multivalued_edges_select_each_field(function_case, monkeypatch):
    from tests.helpers.derived import check_reachable

    count = {"op": "count", "link": LINK, "direction": "forward"}

    def change(structure, governance, instances, plan):
        structure["links"][LINK]["cardinality"] = "many_to_many"
        instances["E1"]["links"][LINK].append("C2")

    suite, _, _, org = function_case({
        FUNCTION: {"owner": "client", "value_type": "count", "expression": SUM},
        "clients": {"owner": "engagement", "value_type": "count", "expression": count},
    }, change=change)
    ps = {p.probe_id: p for p in suite.probes}
    forward = ps["function_result.E1.clients"]
    assert forward.question == ('Asked by a consultant: What is the count of the clients '
                                'that the engagement named "Pricing review" links to?')
    assert ps["function_result.E3.clients"].question.endswith('the clients that the engagement named "Route study" links to?')
    assert forward.expected_answer == "2"
    assert {u.split("#")[1] for u in forward.references} == {"client", "client-2"}
    brava = ps[f"function_result.C2.{FUNCTION}"]
    assert brava.expected_answer == "30" and any(u.endswith("#client-2") for u in brava.references)
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    check_reachable(suite)
    path = org / "raw/records/records.json"
    records = read(path)
    record = next(r for r in records if "client-2" in r["fields"])
    record["fields"]["client-2"] = "C3"
    path.write_text(json.dumps(records))
    with pytest.raises(AssertionError):
        check_reachable(suite)


@pytest.mark.parametrize("history", [False, True])
def test_irregular_type_and_opaque_join_fields(function_case, monkeypatch, history):
    from tests.helpers.derived import check_reachable

    def change(structure, governance, instances, plan):
        if history:
            instances["E3"]["history"] = {"erp": {"engagement_days_sold": [{"date": "2026-02-10", "value": 6}]}}
        structure["object_types"]["person"] = structure["object_types"].pop("engagement")
        for owner, new_key in (("client", "ref7"), ("person", "ref9")):
            identity = structure["object_types"][owner]
            old_key = identity["key_property"]
            identity["key_property"] = new_key
            structure["properties"][new_key] = structure["properties"].pop(old_key)
            for row in instances.values():
                if old_key in row["properties"]:
                    row["properties"][new_key] = row["properties"].pop(old_key)
                    row["object_type"] = owner
        for prop in structure["properties"].values():
            if prop["owner"] == "engagement":
                prop["owner"] = "person"
        old = structure["links"].pop(LINK)
        structure["links"]["purchaser"] = {**old, "from_type": "person"}
        for row in instances.values():
            if LINK in row.get("links", {}):
                row["links"]["purchaser"] = row["links"].pop(LINK)

    functions = {
        FUNCTION: {"owner": "client", "value_type": "count", "expression": {**SUM, "link": "purchaser"}},
        "clients": {"owner": "person", "value_type": "count",
                    "expression": {"op": "count", "direction": "forward", "link": "purchaser"}},
    }
    suite, _, _, org = function_case(functions, change=change)
    probe = next(p for p in suite.probes if p.probe_id == f"function_result.C1.{FUNCTION}")
    assert probe.question.endswith('the sum of the engagement days sold of every person linked to the client named "Alder Foods"?')
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    check_reachable(suite)


def test_parallel_visible_links_exclude_only_the_ambiguous_questions(function_case, monkeypatch):
    from tests.helpers.derived import check_inventory, check_reachable, check_truth, oracle_inputs

    def change(structure, governance, instances, plan):
        structure["links"]["engagement_sponsor"] = structure["links"][LINK].copy()
        instances["E3"]["links"]["engagement_sponsor"] = ["C1"]

    functions = {FUNCTION: {"owner": "client", "value_type": "count", "expression": SUM},
                 "clients": {"owner": "engagement", "value_type": "count",
                             "expression": {"op": "count", "link": LINK, "direction": "forward"}}}
    suite, rows, ontology, org = function_case(functions, change=change)
    assert rows[FUNCTION]["excluded"]["ambiguous_link_to_type"] == ["C1"]
    assert rows["clients"]["excluded"]["ambiguous_link_to_type"] == ["E3"]
    assert {p.probe_id for p in suite.probes if p.family == "function_result"} == {
        f"function_result.C2.{FUNCTION}", "function_result.E1.clients", "function_result.E2.clients",
    }
    inputs = oracle_inputs(org, ontology)
    check_inventory(suite.probes, *inputs, suite.derivation.today)
    check_truth(suite.probes, *inputs, suite.derivation.today)
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    check_reachable(suite)


def test_second_public_reference_field_makes_the_join_ambiguous(function_case):
    from tests.helpers.derived import check_inventory, oracle_inputs

    def change(structure, governance, instances, plan):
        structure["properties"]["engagement_ref"] = {"owner": "engagement", "value_type": "text", "sources": ["crm"]}
        instances["E3"]["properties"]["engagement_ref"] = "C1"

    suite, rows, ontology, org = function_case({FUNCTION: {"owner": "client", "value_type": "count", "expression": SUM}}, change=change)
    check_inventory(suite.probes, *oracle_inputs(org, ontology), suite.derivation.today)
    assert rows[FUNCTION]["excluded"]["ambiguous_public_join"] == ["C1"]
    assert [p.expected_answer for p in suite.probes if p.family == "function_result"] == ["10"]


@pytest.mark.parametrize(("answer", "accepted"), [
    ("0.571429 days", True), ("0.5714290", False), ("0.5714286", False), ("5.71429e-1", False),
    ("+0.571429", False), ("0.571429 EUR", False),
])
def test_function_grading_requires_the_canonical_number(answer, accepted):
    from evalogy.evals.dataset import ProbeMeta
    from evalogy.evals.scoring import score_attempt

    meta = ProbeMeta.model_validate({
        "derived": True, "probe_id": "q", "family": "function_result", "expected_behavior": "answer",
        "expected_answer": "0.571429", "expected_sources": [], "conflict_type": "none", "resolution_rule": None,
        "answer_contract": {"value_type": "count", "allowed_words": ["days", "sold"]},
    })
    score = score_attempt(messages=[], completion=f"ANSWER: {answer}", meta=meta, manifest={})
    assert score.metadata["passed"] is accepted
