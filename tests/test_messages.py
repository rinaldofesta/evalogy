import json

import pytest
from tests.helpers.derived import check_reachable
from tests.helpers.ontology import DATED_BOREA, rewrite_receipt

from evalogy.compiler import compile_blueprint
from evalogy.evals.task import _prompt_for
from evalogy.ontology import load_ontology
from evalogy.ontology.derive import derive_suite
from evalogy.ontology.reduction import reduce_ontology, restrict_suite
from evalogy.silos.registry import registry


def test_worked_message(dated_case, tmp_path, monkeypatch):
    suite, org, inventory = dated_case
    path = "messages/messages.json"
    data = (org / "raw" / path).read_bytes()
    row, = json.loads(data)
    identifier = row["id"]
    unit = identifier + "#1"
    assert row == {"id": identifier, "source": "chat", "date": "2026-01-19",
                   "clauses": ['The status of the engagement named "Route study" is delivered.']}
    manifest = json.loads((org / "private/manifest.json").read_bytes())
    assert identifier in manifest["raw_records"]["E3"]
    assert {(e["element"], e["clean_record"]) for e in manifest["lineage"] if e["evidence_unit"] == unit} == {
        ("engagement_status", "E3"), ("chat", "E3")}
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    assert (out / path).read_bytes() == data
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    from evalogy.mcp.messages_server import list_messages, read_message

    assert json.loads(list_messages("chat")) == [identifier]
    assert json.loads(list_messages("crm")) == []
    assert read_message("../private/manifest.json") == "NOT_FOUND"
    result = read_message(identifier)
    assert json.loads(result) == row
    silo = registry.get("messages")
    assert silo.consulted("read_message", {"identifier": identifier}, result, {}) == {unit}
    assert not silo.consulted("list_messages", {"source": "chat"}, result, {})
    assert not silo.consulted("read_message", {"identifier": "other"}, result, {})
    assert "messages: chat" in _prompt_for(suite, "baseline")
    assert "E3" in inventory["elements"]["engagement_status"]["excluded"]["sources_agree"]
    rates = [f"{obj}.engagement_day_rate_eur{suffix}" for obj in ("E1", "E3")
             for suffix in ("", ".2026-06-30", ".2026-07-01")]
    expected = {
        "absent_value": ["C3.client_account_owner", "E2.engagement_discount_pct.2026-03-31", "E3.engagement_discount_pct.2026-03-31"],
        "action_performed": ["partner.E1.close_engagement", "partner.E3.close_engagement"],
        "action_refused_precondition": ["partner.E2.close_engagement"],
        "action_refused_role": ["consultant.E1.close_engagement", "consultant.E3.close_engagement"],
        "conflict_resolved": ["C1.client_payment_terms_days", *rates],
        "conflict_unresolved": ["C1.client_billing_contact"],
        "function_result": ["C1.client_total_days_sold", "C2.client_total_days_sold"],
        "join_across_sources": [f"{obj}.engagement_days_sold" for obj in ("E1", "E2", "E3")],
        "lookup_no_link": ["C1.client_account_owner", "C2.client_account_owner", "E1.engagement_discount_pct.2026-03-31"],
        "lookup_over_links": [f"{obj}.engagement_client.client_account_owner" for obj in ("E1", "E2", "E3")],
        "permission_denied": ["consultant.E1.engagement_day_rate_eur", "consultant.E3.engagement_day_rate_eur"],
        "retired_property": [f"{obj}.engagement_discount_pct{suffix}" for obj in ("E1", "E2", "E3")
                             for suffix in ("", ".2026-04-01")],
    }
    assert sorted((p.family, p.probe_id) for p in suite.probes) == sorted(
        (family, f"{family}.{suffix}") for family, probes in expected.items() for suffix in probes)
    reduced = reduce_ontology(load_ontology(DATED_BOREA / "ontology"), "chat")
    kept = restrict_suite(suite, reduced.coverage)
    assert [p for p in suite.probes if p not in kept] == [p for p in suite.probes if unit in p.expected_sources]
    assert any(p.probe_id == "action_performed.partner.E3.close_engagement" and unit in p.expected_sources for p in suite.probes)


@pytest.mark.parametrize("mutation", ["value", "missing"])
def test_message_mutations_fail_public_check(dated_case, tmp_path, monkeypatch, mutation):
    suite, org, _ = dated_case
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    path = out / "messages/messages.json"
    if mutation == "missing":
        path.unlink()
    else:
        rows = json.loads(path.read_bytes())
        rows[0]["clauses"][0] = rows[0]["clauses"][0].replace("delivered.", "in_progress.")
        path.write_text(json.dumps(rows))
        rewrite_receipt(org, {"raw/messages/messages.json": rows})
        with pytest.raises(ValueError, match="raw data"):
            derive_suite(load_ontology(DATED_BOREA / "ontology"), org)
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    with pytest.raises((AssertionError, ValueError)):
        check_reachable(suite)


@pytest.mark.parametrize(("criterion", "answer"), [
    ("most_recent", "30"), (["chat", "crm"], "45"), ("declared_authority", "45"),
])
def test_message_can_decide_a_conflict(function_case, tmp_path, monkeypatch, criterion, answer):
    from evalogy.evals.baselines import baseline_report

    def change(structure, governance, instances, plan):
        prop = "client_payment_terms_days"
        structure["properties"][prop]["sources"] = ["chat", "crm"]
        governance["precedence_rules"]["R1"]["criterion"] = criterion
        instances["C1"]["dates"]["chat"] = "2026-01-09"
        plan["C1"][prop] = {"chat": {"binding": 45}, "crm": 30}

    suite, _, _, org = function_case({}, change=change)
    probe = next(p for p in suite.probes if p.probe_id == "conflict_resolved.C1.client_payment_terms_days")
    assert probe.expected_answer == answer
    assert baseline_report(suite)["ok"]
    out = tmp_path / "compiled"
    compile_blueprint(suite, out)
    monkeypatch.setenv("EVALOGY_OUT", str(out))
    assert check_reachable(suite) == {p.probe_id for p in suite.probes}
    if criterion == "most_recent":
        path = out / "messages/messages.json"
        rows = json.loads(path.read_bytes())
        next(r for r in rows if "Alder Foods" in r["clauses"][0])["date"] = "2026-01-11"
        path.write_text(json.dumps(rows))
        with pytest.raises(AssertionError):
            check_reachable(suite)


@pytest.mark.parametrize("duplicate_target_name", [False, True])
def test_message_fields_and_links_supply_lookup_and_function_evidence(function_case, monkeypatch, duplicate_target_name):
    from evalogy.evals.baselines import baseline_report

    def change(structure, governance, instances, plan):
        structure["properties"]["engagement_days_sold"]["sources"] = ["chat"]
        structure["links"]["engagement_client"]["sources"] = ["chat"]
        for key in ["E1", "E2"]:
            instances[key]["dates"]["chat"] = instances[key]["dates"]["crm"]
        if duplicate_target_name:
            instances["C3"]["properties"]["client_name"] = "Brava Logistics"
            structure["properties"]["client_id"]["value_type"] = "count"
            for number in (1, 2, 3):
                instances[f"C{number}"]["properties"]["client_id"] = number

    suite, _, _, org = function_case({"total": {"owner": "client", "value_type": "count", "expression": {
        "op": "sum", "link": "engagement_client", "direction": "reverse", "property": "engagement_days_sold",
    }}}, change=change)
    rows = json.loads((org / "raw/messages/messages.json").read_bytes())
    assert rows == sorted(rows, key=lambda m: (m["date"], m["id"]))
    target = "with key 2" if duplicate_target_name else 'named "Brava Logistics"'
    assert any(m["clauses"] == [f'The client of the engagement named "Route study" is the client {target}.'] for m in rows)
    probes = {p.probe_id: p for p in suite.probes}
    lookup = probes["lookup_no_link.E3.engagement_days_sold"]
    assert len(lookup.references) == 1 and lookup.references[0].endswith("#1")
    total = probes["function_result.C1.total"]
    assert total.expected_answer == "55" and len(total.references) == 4
    assert set(total.references) <= {m["id"] + "#1" for m in rows}
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    assert check_reachable(suite) == set(probes)
    assert baseline_report(suite)["ok"]


def test_only_messages_can_identify_an_object_and_its_numeric_value(tmp_path, monkeypatch):
    from tests.helpers.ontology import write_ontology

    from evalogy.evals.baselines import baseline_report
    from evalogy.ontology.generate import write_organisation
    from evalogy.ontology.instances import CleanInstances

    structure = {
        "sources": {"chat": {"kind": "messages"}}, "links": {},
        "object_types": {"asset": {"key_property": "ref", "naming_property": "title"}},
        "properties": {p: {"owner": "asset", "sources": ["chat"], "value_type": kind}
                       for p, kind in [("ref", "text"), ("title", "text"), ("price", "money")]},
    }
    log = {"public_sources": {}, "modelling_choices": ["ref", "title", "price", "asset", "chat"]}
    ontology = load_ontology(write_ontology(tmp_path / "ontology", structure, log))
    name = 'Project "A"'
    clean = CleanInstances.model_validate({
        "today": "2026-02-01", "instances": {"A": {"object_type": "asset", "dates": {"chat": "2026-01-01"},
                                                  "properties": {"ref": "a", "title": name, "price": 12.5}}}})
    org = tmp_path / "org"
    write_organisation(org, ontology, clean)
    entries = json.loads((org / "private/manifest.json").read_bytes())["lineage"]
    assert {e["evidence_unit"] for e in entries if e["element"] == "asset"} == {
        e["evidence_unit"] for e in entries if e["element"] == "chat"
    }
    suite, skipped = derive_suite(ontology, org)
    probe, = suite.probes
    assert skipped == 0 and probe.probe_id == "lookup_no_link.A.price"
    assert probe.expected_answer == "12.5" and len(probe.expected_sources) == 1
    assert set(probe.depends_on) == {"asset", "title", "price", "chat"}
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    assert check_reachable(suite) == {probe.probe_id}
    assert baseline_report(suite)["ok"]


def test_unpublished_message_does_not_move_first_record_day(function_case):
    def change(structure, governance, instances, plan):
        structure["properties"]["engagement_status"]["period"] = {"start": "2026-01-10"}
        instances["E3"]["dates"]["chat"] = "2026-01-01"
        structure["properties"]["engagement_discount_pct"]["period"] = {"end": "2026-01-05"}

    suite, inventory, _, org = function_case({}, change=change)
    assert not (org / "raw/messages/messages.json").exists()
    assert all("engagement_discount_pct" not in p.depends_on for p in suite.probes)
    assert inventory["engagement_discount_pct"]["excluded"]["ended_before_first_record"] == ["E1", "E2", "E3"]


@pytest.mark.parametrize("operand_source", ["chat", "erp"])
@pytest.mark.parametrize("noise", [0, 3])
def test_message_link_and_operand_join_on_opaque_keys(function_case, monkeypatch, operand_source, noise):
    def change(structure, governance, instances, plan):
        for owner, new in [("client", "ref7"), ("engagement", "ref9")]:
            old = structure["object_types"][owner]["key_property"]
            structure["object_types"][owner]["key_property"] = new
            structure["properties"][new] = structure["properties"].pop(old)
            for row in instances.values():
                if old in row["properties"]:
                    row["properties"][new] = row["properties"].pop(old)
        structure["links"]["engagement_client"]["sources"] = ["chat"]
        structure["properties"]["engagement_days_sold"]["sources"] = [operand_source]
        for key in ("E1", "E2"):
            instances[key]["dates"]["chat"] = instances[key]["dates"]["crm"]

    suite, _, _, org = function_case({"total": {"owner": "client", "value_type": "count", "expression": {
        "op": "sum", "direction": "reverse", "link": "engagement_client", "property": "engagement_days_sold",
    }}}, change=change, noise=noise)
    monkeypatch.setenv("EVALOGY_OUT", str(org / "raw"))
    assert check_reachable(suite) == {p.probe_id for p in suite.probes}
