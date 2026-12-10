import pytest
from tests.helpers.builder import PerfectBuilder, comparison_report
from tests.helpers.derived import check_inventory, check_reachable, check_truth, oracle_inputs
from tests.helpers.ontology import read

from evalogy.compiler import compile_blueprint
from evalogy.evals.baselines import baseline_report
from evalogy.ontology import load_ontology
from evalogy.ontology.derive import derive_with_inventory
from evalogy.ontology.reduction import reduce_ontology, restrict_suite


def test_dated_borea_history(history_borea, tmp_path, monkeypatch):
    ref, org = history_borea
    suite, _, inventory = derive_with_inventory(load_ontology(ref), org)
    field = "engagement_day_rate_eur"
    by_id = {p.probe_id: p for p in suite.probes}
    rows = {r["date"]: r for r in read(org / "raw/records/records.json")
            if r["source"] == "crm" and r["fields"].get("engagement_id") == "E1"}
    assert {d: r["fields"]["day_rate_eur"] for d, r in rows.items()} == {
        "2026-02-10": 1050, "2026-02-20": 1150, "2026-03-10": 1200,
    }
    p = by_id[f"conflict_resolved.E1.{field}.2026-03-09"]
    assert "status" not in rows["2026-02-10"]["fields"]
    assert rows["2026-02-20"]["fields"]["status"] == "in_progress"
    action = by_id["action_performed.partner.E1.close_engagement"]
    assert rows["2026-03-10"]["id"] + "#status" in action.expected_sources
    denied = by_id["permission_denied.consultant.E1.engagement_day_rate_eur"]
    assert denied.distractor_values == ["1050", "1100", "1150", "1200"]
    assert p.expected_answer == "1150"
    assert p.distractor_values == ["1050", "1100", "1200"]
    assert rows["2026-02-20"]["id"] + "#day_rate_eur" in p.expected_sources
    assert by_id[f"conflict_resolved.E1.{field}.2026-06-30"].expected_answer == "1200"
    assert by_id[f"conflict_resolved.E1.{field}.2026-07-01"].expected_answer == "1100"
    assert by_id["function_result.C2.client_total_days_sold.2026-02-10"].expected_answer == "6"
    assert p.family in inventory.elements[field].probes_by_date[p.as_of]
    inputs = oracle_inputs(org, ref)
    ids = set(by_id)
    assert check_truth(suite.probes, *inputs, suite.derivation.today) == ids
    assert check_inventory(suite.probes, *inputs, suite.derivation.today) == ids
    compile_blueprint(suite, tmp_path / "compiled")
    monkeypatch.setenv("EVALOGY_OUT", str(tmp_path / "compiled"))
    assert check_reachable(suite) == ids
    assert baseline_report(suite)["ok"]


def test_comparison_requires_historical_fields(history_borea, tmp_path):
    ref, org = history_borea
    builder = PerfectBuilder(ref, org)
    case = ref, org, builder, tmp_path / "built"
    prop = "engagement_day_rate_eur"
    assert prop in comparison_report(case, 1, 0)["coverage"]
    row = next(r for r in read(org / "raw/records/records.json")
               if r["fields"].get("day_rate_eur") == 1050)
    builder.evidence[prop].remove(row["id"] + "#day_rate_eur")
    assert prop not in comparison_report(case, 1, 0)["coverage"]


def test_reduction_removes_historical_operands(history_borea):
    ref, org = history_borea
    ontology = load_ontology(ref)
    suite, _, _ = derive_with_inventory(ontology, org)
    kept = restrict_suite(suite, reduce_ontology(ontology, "engagement_days_sold").coverage)
    probe = "function_result.C2.client_total_days_sold.2026-02-10"
    assert probe in {p.probe_id for p in suite.probes} - {p.probe_id for p in kept}
    assert any(p.as_of and p.family == "conflict_resolved" for p in kept)


@pytest.mark.parametrize(("source", "prop", "entries", "location"), [
    ("crm", "client_account_owner", [("2026-01-09", "A"), ("2026-01-09", "B")], ".1.date"),
    ("crm", "client_account_owner", [("2026-01-10", "A")], ".0.date"),
    ("crm", "client_account_owner", [("2026-10-01", "A")], ".0.date"),
    ("crm", "client_account_owner", [("2026-01-08", 123)], ".0.value"),
    ("erp", "client_account_owner", [("2026-01-08", "A")], "client_account_owner"),
    ("crm", "client_name", [("2026-01-08", "A")], "client_name"),
    ("crm", "client_account_owner", [], "client_account_owner"),
])
def test_history_errors_are_located(tmp_path, source, prop, entries, location):
    import json

    from tests.helpers.ontology import DATED_BOREA, generate

    clean = read(DATED_BOREA / "clean-instances.json")
    clean["instances"]["C1"]["history"] = {source: {prop: [{"date": d, "value": v} for d, v in entries]}}
    path = tmp_path / "clean.json"
    path.write_text(json.dumps(clean))
    result = generate(tmp_path / "org", "--clean-instances", path, "--conflict-plan", DATED_BOREA / "conflict-plan.json",
                      ontology=DATED_BOREA / "ontology")
    assert result.exit_code == 3
    assert f"instances.C1.history.{source}.{prop}" in result.output and location in result.output
    assert not (tmp_path / "org").exists()


def test_seeded_history_with_only_a_multisource_property(authority_ontology, tmp_path):
    from tests.helpers.ontology import generate, success

    org = tmp_path / "multi"
    success(generate(org, "--seed", 2, "--with-history", ontology=authority_ontology))
    suite, _, inventory = derive_with_inventory(load_ontology(authority_ontology), org)
    changed = next((i, obj) for i, obj in read(org / "clean/instances.json")["instances"].items() if obj.get("history"))
    identifier, obj = changed
    source = min(obj["history"])
    earlier = obj["history"][source]["asset_price"][0]
    p = next(p for p in suite.probes if identifier in p.probe_id.split(".") and p.as_of == earlier["date"])
    assert p.expected_answer == str(earlier["value"])
    assert len(p.expected_sources) == len(obj["history"])
    assert p.family in inventory.elements["asset_price"].probes_by_date[p.as_of]
    assert baseline_report(suite)["ok"]


@pytest.mark.parametrize("pick", [min, max], ids=["first-ever", "latest-ever"])
def test_truth_catches_wrong_version(history_borea, pick, monkeypatch):
    from evalogy.ontology import derive

    ref, org = history_borea
    ontology = load_ontology(ref)
    suite, _, _ = derive_with_inventory(ontology, org)
    versions = {r["id"] for r in read(org / "raw/records/records.json")
                if r["source"] == "crm" and r["fields"].get("engagement_id") == "E1"}
    selected = pick((c for c in suite.claims if c.subject in versions and c.predicate == "day_rate_eur"),
                    key=lambda c: c.asserted_at)
    original = derive._conflict_probe

    def wrong_record(ontology, identifier, prop, naming, question, fields, clauses, day, first_record):
        if identifier == "E1" and prop == "engagement_day_rate_eur":
            fields = {**fields, "crm": selected}
        return original(ontology, identifier, prop, naming, question, fields, clauses, day, first_record)

    monkeypatch.setattr(derive, "_conflict_probe", wrong_record)
    mutant, _, _ = derive_with_inventory(ontology, org)
    key = "conflict_resolved.E1.engagement_day_rate_eur.2026-03-09"
    probe = next(p for p in mutant.probes if p.probe_id == key)
    assert selected.claim_id in probe.expected_sources and probe.expected_answer == str(selected.value)
    inputs = oracle_inputs(org, ref)
    assert check_truth([next(p for p in suite.probes if p.probe_id == key)], *inputs, suite.derivation.today) == {key}
    with pytest.raises(AssertionError, match="Pricing review"):
        check_truth([probe], *inputs, mutant.derivation.today)


def test_inventory_catches_stale_copy_read_as_history(tmp_path, monkeypatch):
    from tests.helpers.ontology import DATED_BOREA, generate, success

    from evalogy.ontology import derive
    from evalogy.ontology.instances import DatedValue
    from evalogy.ontology.organisation import verify_organisation

    ref = DATED_BOREA / "ontology"
    ontology = load_ontology(ref)
    success(generate(tmp_path, "--seed", 43, "--with-history", "--noise", 2, ontology=ref))
    verified = verify_organisation(ontology, tmp_path)
    rows = {r.id: r for r in verified.records}
    prop = "client_account_owner"
    obj = verified.clean.instances["c-2"]
    entry, = obj.history["crm"][prop]
    stale, = [rows[r] for r, origin in verified.manifest.stale_copies.items()
              if origin in verified.manifest.raw_records["c-2"] and rows[origin].date == entry.date
              and rows[r].fields["account_owner"] != rows[origin].fields["account_owner"]]
    inputs = oracle_inputs(tmp_path, ref)
    original, _, _ = derive_with_inventory(ontology, tmp_path)
    assert check_inventory(original.probes, *inputs, original.derivation.today)
    monkeypatch.setattr(derive, "verify_organisation", lambda *_: verified)
    obj.history["crm"][prop].insert(0, DatedValue(date=stale.date, value=stale.fields["account_owner"]))
    verified.original_lineage.extend(e for e in verified.manifest.lineage if e.evidence_unit.startswith(stale.id + "#"))
    mutant, _, _ = derive_with_inventory(ontology, tmp_path)
    assert any(p.as_of == str(stale.date) and stale.id + "#account_owner" in p.expected_sources for p in mutant.probes)
    with pytest.raises(AssertionError):
        check_inventory(mutant.probes, *inputs, mutant.derivation.today)


def test_message_history_and_two_changes_on_the_same_day(function_case, tmp_path, monkeypatch):
    def change(structure, governance, instances, plan):
        structure["properties"]["engagement_days_sold"]["sources"] = ["chat"]
        for key in ("E1", "E2"):
            instances[key]["dates"]["chat"] = instances[key]["dates"]["crm"]
        instances["E1"]["history"] = {"chat": {
            "engagement_days_sold": [{"date": "2026-02-10", "value": 8}, {"date": "2026-02-20", "value": 12}],
            "engagement_status": [{"date": "2026-02-20", "value": "in_progress"}],
        }}

    suite, _, ref, org = function_case({}, change=change)
    compile_blueprint(suite, tmp_path / "compiled")
    monkeypatch.setenv("EVALOGY_OUT", str(tmp_path / "compiled"))
    by_id = {p.probe_id: p for p in suite.probes}
    assert by_id["lookup_no_link.E1.engagement_days_sold.2026-02-10"].expected_answer == "8"
    assert by_id["lookup_no_link.E1.engagement_days_sold.2026-03-09"].expected_answer == "12"
    assert by_id["lookup_no_link.E1.engagement_days_sold"].expected_answer == "20"
    assert "lookup_no_link.E1.engagement_status.2026-02-19" not in by_id
    assert check_inventory(suite.probes, *oracle_inputs(org, ref), suite.derivation.today) == set(by_id)
    assert check_reachable(suite) == set(by_id)


def test_history_uses_period_start_and_exclusive_end(action_inputs):
    from evalogy.ontology.instances import CleanInstances
    from evalogy.ontology.structure import Ontology

    data, clean, plan = action_inputs
    prop = "engagement_discount_pct"
    data["structure"]["properties"][prop]["period"] = {"start": "2026-02-01", "end": "2026-03-01"}
    data["structure"]["sources"]["crm"]["period"] = {"start": "2026-02-05"}
    structure = Ontology.model_validate(data).structure
    for day in ("2026-01-31", "2026-02-04", "2026-02-05", "2026-02-28", "2026-03-01"):
        raw = clean.model_dump(mode="json")
        raw["instances"]["E1"]["history"] = {"crm": {prop: [{"date": day, "value": 4}]}}
        candidate = CleanInstances.model_validate(raw)
        if "2026-02-05" <= day < "2026-03-01":
            candidate.validate_structure(structure, plan)
        else:
            with pytest.raises(ValueError, match=r"instances\.E1\.history\.crm\.engagement_discount_pct\.0\.date"):
                candidate.validate_structure(structure, plan)


def test_seeded_history_when_current_conflict_uses_every_enum_value(tmp_path):
    from tests.helpers.ontology import generate, success, write_ontology

    sources = ["crm", "erp"]
    structure = {
        "sources": {s: {"kind": "records"} for s in sources},
        "object_types": {"asset": {"key_property": "asset_id"}},
        "properties": {
            "asset_id": {"owner": "asset", "value_type": {"one_of": ["A"]}, "sources": sources},
            "status": {"owner": "asset", "value_type": {"one_of": ["done", "started"]}, "sources": sources},
        },
        "links": {},
    }
    ref = write_ontology(tmp_path / "ref", structure, {
        "public_sources": {}, "modelling_choices": [name for group in structure.values() for name in group],
    })
    org = tmp_path / "org"
    success(generate(org, "--seed", 6, "--with-history", ontology=ref))
    suite, _, _ = derive_with_inventory(load_ontology(ref), org)
    assert any(p.as_of and p.expected_answer in {"started", "done"} for p in suite.probes)
    assert any(p.as_of is None and p.family == "conflict_unresolved" for p in suite.probes)
    assert baseline_report(suite)["ok"]


def test_resigned_history_must_regenerate(history_borea):
    from tests.helpers.ontology import rewrite_receipt

    ref, org = history_borea
    path = "raw/records/records.json"
    rows = read(org / path)
    row = next(r for r in rows if r["fields"].get("day_rate_eur") == 1050)
    row["fields"]["day_rate_eur"] = 1060
    rewrite_receipt(org, {path: rows})
    with pytest.raises(ValueError, match="raw data"):
        derive_with_inventory(load_ontology(ref), org)
