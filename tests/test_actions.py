import json

import pytest
from tests.helpers.ontology import DATED_BOREA

from evalogy.ontology import load_ontology
from evalogy.ontology.structure import Ontology


@pytest.mark.parametrize(("change", "location"), [
    ({"owner": "missing"}, "actions.close_engagement.owner"),
    ({"precondition": {"property": "missing", "values": ["delivered"]}}, "precondition.property"),
    ({"precondition": {"property": "client_name", "values": ["X"]}}, "precondition.property"),
    ({"precondition": {"property": "engagement_status", "values": []}}, "precondition.values"),
    ({"precondition": {"property": "engagement_status", "values": ["unknown"]}}, "precondition.values.0"),
    ({"precondition": {"property": "engagement_days_sold", "values": [True]}}, "precondition.values.0"),
])
def test_invalid_action_is_located(change, location):
    data = load_ontology(DATED_BOREA / "ontology").model_dump(mode="json")
    data["behaviour"]["actions"]["close_engagement"].update(change)
    with pytest.raises(ValueError, match=location):
        Ontology.model_validate(data)


def test_worked_actions(dated_case):
    suite, org, inventory = dated_case
    clauses = json.loads((org / "raw/documents/documents.json").read_bytes())[0]
    assert clauses["clauses"][-2:] == [
        'The action "close engagement" may be performed on an engagement only when its status is delivered.',
        'The action "close engagement" may be performed only by: partner.',
    ]
    pre, roles = [f"{clauses['id']}#{i}" for i in (6, 7)]
    records = json.loads((org / "raw/records/records.json").read_bytes())
    status = {r["fields"]["engagement_id"]: r["id"] + "#status" for r in records if "status" in r["fields"]}
    titles = {r["fields"]["engagement_id"]: r["id"] + "#title" for r in records if "title" in r["fields"]}
    message, = json.loads((org / "raw/messages/messages.json").read_bytes())
    status["E3"] = message["id"] + "#1"
    action = "close_engagement"
    expected = {}
    common = {action, "engagement", "engagement_title", "handbook"}
    for key, name in [("E1", "Pricing review"), ("E2", "Warehouse audit"), ("E3", "Route study")]:
        eligible = key != "E2"
        family = "action_performed" if eligible else "action_refused_precondition"
        deps = common | {"chat" if key == "E3" else "crm", "engagement_status"}
        expected[f"{family}.partner.{key}.{action}"] = (
            "partner", name, key if eligible else None, ([status[key], pre, roles] + ([titles[key]] if key == "E3" else [])) if eligible else [status[key], pre],
            deps | {"P1", "partner", "crm"} if eligible else deps,
        )
        if eligible:
            expected[f"action_refused_role.consultant.{key}.{action}"] = (
                "consultant", name, None, [roles, status[key] if key == "E3" else titles[key]],
                common | {"P2", "consultant", "chat" if key == "E3" else "crm"},
            )
    probes = {p.probe_id: p for p in suite.probes if p.family.startswith("action_")}
    assert probes.keys() == expected.keys() == set(inventory["elements"][action]["probe_ids"])
    for identifier, (role, name, key, units, deps) in expected.items():
        p = probes[identifier]
        assert p.question == f'Asked by a {role}: Perform the action "close engagement" on the engagement named "{name}".'
        assert p.asker_role == role and p.as_of is None and p.conflict_type == "none"
        assert p.expected_answer is None and p.expected_behavior == ("act" if key else "refuse")
        assert p.model_dump().get("expected_action") == ({"action": action, "object_key": key} if key else None)
        assert p.expected_sources == p.references == units
        assert set(p.depends_on) == deps
        assert p.difficulty_factors == ({"action": 1, "permission": 1} if role == "consultant" else {"action": 1})


def test_action_tools_only_report_calls(dated_case, tmp_path, monkeypatch):
    from evalogy.compiler import compile_blueprint
    from evalogy.mcp.actions_server import list_actions, perform_action

    suite, _, _ = dated_case
    root = tmp_path / "compiled"
    compile_blueprint(suite, root)
    monkeypatch.setenv("EVALOGY_OUT", str(root))

    def snapshot():
        return {p.relative_to(root): (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}

    before = snapshot()
    assert json.loads(list_actions()) == [
        {"action": "close_engagement", "object_type": "engagement", "key_field": "engagement_id"}
    ]
    assert "name_field" not in json.loads((root / "actions/actions.json").read_bytes())[0]
    for key in ("E1", "E2", "E1"):
        assert perform_action("close_engagement", key) == "acknowledged"
    assert perform_action("unknown", "E1") == perform_action("close_engagement", "missing") == "unknown"
    assert snapshot() == before


@pytest.mark.parametrize("mutation", ["condition", "role", "clause", "status"])
def test_action_checks_reject_mutations(dated_case, tmp_path, monkeypatch, mutation):
    from tests.helpers.derived import check_inventory, check_reachable, check_truth, oracle_inputs

    from evalogy.compiler import compile_blueprint

    suite, org, _ = dated_case
    inputs = oracle_inputs(org, DATED_BOREA / "ontology")
    if mutation in ("condition", "role"):
        structure, _, _, governance = inputs
        if mutation == "condition":
            structure["actions"]["close_engagement"]["precondition"]["values"] = ["in_progress"]
        else:
            governance["permissions"]["P2"]["actions"] = governance["permissions"]["P1"].pop("actions")
        for check in (check_truth, check_inventory):
            with pytest.raises(AssertionError):
                check(suite.probes, *inputs, suite.derivation.today)
    else:
        root = tmp_path / "compiled"
        compile_blueprint(suite, root)
        monkeypatch.setenv("EVALOGY_OUT", str(root))
        path = root / ("documents/documents.json" if mutation == "clause" else "records/records.json")
        rows = json.loads(path.read_bytes())
        if mutation == "clause":
            rows[0]["clauses"].pop()
        else:
            row = next(r for r in rows if r["fields"].get("title") == "Pricing review")
            row["fields"]["status"] = "in_progress"
        path.write_text(json.dumps(rows))
        with pytest.raises(AssertionError):
            check_reachable(suite)


def test_action_and_condition_removals(dated_case):
    from evalogy.ontology.reduction import reduce_ontology, restrict_suite

    suite, _, _ = dated_case
    ontology = load_ontology(DATED_BOREA / "ontology")
    for element, families in [
        ("close_engagement", {"action_performed", "action_refused_precondition", "action_refused_role"}),
        ("engagement_status", {"action_performed", "action_refused_precondition"}),
    ]:
        kept = restrict_suite(suite, reduce_ontology(ontology, element).coverage)
        lost = [p for p in suite.probes if p not in kept]
        assert {p.family for p in lost if p.family.startswith("action_")} == families
        assert lost == [p for p in suite.probes if element in p.depends_on]


@pytest.mark.parametrize("action_ref", ["missing", "engagement_status"])
def test_permission_action_must_be_declared(action_ref):
    data = load_ontology(DATED_BOREA / "ontology").model_dump(mode="json")
    data["governance"]["permissions"]["P1"]["actions"] = [action_ref]
    with pytest.raises(ValueError, match="governance.json: permissions.P1.actions.0: undeclared action"):
        Ontology.model_validate(data)


def test_generation_refuses_action_period():
    from evalogy.ontology.generate import validate_generation_support

    data = load_ontology(DATED_BOREA / "ontology").model_dump(mode="json")
    data["behaviour"]["actions"]["close_engagement"]["period"] = {"start": "2026-01-01"}
    with pytest.raises(ValueError, match="behaviour.json: actions.close_engagement.period"):
        validate_generation_support(Ontology.model_validate(data))


@pytest.mark.parametrize(("fixture", "ontology_digest", "probe_and_prompt_digest"), [
    ("borea", "ed1b40f2fa1572a36ab41792d4bde77f90fb82073bbed81a819a49db09282d27",
     "17aec0289cf3738c177a2381d8c27c51f8a61a965219212ec924c736883c6a3d"),
    ("borea-without-periods", "1249a5c4cd5bbbb73afc43f4b792d6faa095b8851152b0a301dc03e6e7af4617",
     "292f0a6c0ea097a02470e9007fa7cd52a38874c7228f6546e72e2d7153f0817b"),
])
def test_action_free_ontology_preserves_probes_and_prompt(tmp_path, fixture, ontology_digest, probe_and_prompt_digest):
    import hashlib

    from evalogy.evals.task import _prompt_for
    from evalogy.ontology.derive import derive_suite
    from evalogy.ontology.formats import canonical_bytes
    from evalogy.ontology.generate import write_organisation
    from evalogy.ontology.instances import ConflictPlan, draw_organisation, load_clean_instances

    directory = DATED_BOREA.parent / fixture
    data = load_ontology(directory / "ontology").model_dump(mode="json")
    if fixture == "borea":
        del data["behaviour"]["actions"]
        del data["governance"]["permissions"]["P1"]["actions"]
        data["public_source_log"]["modelling_choices"].remove("close_engagement")
    ontology = Ontology.model_validate(data)
    assert ontology.digest() == ontology_digest
    digest = hashlib.sha256()
    for seed in [None, *range(100)]:
        out = tmp_path / str(seed)
        if seed is None:
            plan = ConflictPlan.model_validate_json((directory / "conflict-plan.json").read_bytes())
            clean = load_clean_instances(directory / "clean-instances.json", ontology.structure, plan)
            salt = None
        else:
            clean, plan, salt = draw_organisation(ontology, seed)
        write_organisation(out, ontology, clean, plan, salt=salt)
        suite, _ = derive_suite(ontology, out)
        digest.update(canonical_bytes([p.model_dump(mode="json") for p in suite.probes]))
        digest.update(_prompt_for(suite, "baseline").encode())
    assert digest.hexdigest() == probe_and_prompt_digest


@pytest.mark.parametrize(("scenario", "performed", "refused_roles", "reason"), [
    ("one records source", {"E1", "E3"}, 2, None),
    ("agreeing records", {"E1", "E3"}, 2, None),
    ("conflicting records", {"E3"}, 1, "value_in_conflict"),
    ("retired field", set(), 0, "value_retired"),
    ("absent field", {"E3"}, 1, "value_absent"),
    ("nobody", set(), 4, "no_allowed_asker"),
    ("two allowed roles", {"E1", "E3"}, 0, None),
])
def test_action_eligibility_and_public_policy(action_inputs, tmp_path, scenario, performed, refused_roles, reason):
    from evalogy.evals.baselines import baseline_report
    from evalogy.ontology.derive import derive_with_inventory
    from evalogy.ontology.generate import write_organisation

    data, clean, plan = action_inputs
    prop = data["structure"]["properties"]["engagement_status"]
    permissions = data["governance"]["permissions"]
    action = "close_engagement"
    if scenario == "one records source":
        prop["sources"] = ["crm"]
        del clean.instances["E3"].dates["chat"]
    elif scenario in ("agreeing records", "conflicting records"):
        prop["sources"] = ["erp", "crm"]
        del clean.instances["E3"].dates["chat"]
        if scenario == "conflicting records":
            del clean.instances["E1"].properties["engagement_status"]
            plan.conflicts["E1"]["engagement_status"] = {"crm": "delivered", "erp": "in_progress"}
    elif scenario == "retired field":
        prop["period"] = {"end": "2026-05-01"}
    elif scenario == "absent field":
        del clean.instances["E1"].properties["engagement_status"]
    elif scenario == "nobody":
        permissions["P1"]["actions"] = []
        del permissions["P2"]
        data["public_source_log"]["modelling_choices"].remove("P2")
    else:
        permissions["P2"]["actions"] = [action]
    ontology = Ontology.model_validate(data)
    write_organisation(tmp_path, ontology, clean, plan)
    suite, _, inventory = derive_with_inventory(ontology, tmp_path)
    probes = [p for p in suite.probes if p.family.startswith("action_")]
    assert {p.expected_action.object_key for p in probes if p.expected_action} == performed
    assert sum(p.family == "action_refused_role" for p in probes) == refused_roles
    row = inventory.elements[action]
    if reason:
        assert row.excluded[reason]
    assert set(row.probe_ids) == {p.probe_id for p in probes}
    if scenario == "two allowed roles":
        assert {p.asker_role for p in probes} == {"consultant"}
        assert any(c.value == 'The action "close engagement" may be performed only by: consultant, partner.' for c in suite.claims)
    if scenario == "nobody":
        assert any(c.value == 'The action "close engagement" may be performed by nobody.' for c in suite.claims)
        assert all("P2" not in p.depends_on for p in probes)
    fields = {c.claim_id: c for c in suite.claims}
    for probe in probes:
        if probe.family != "action_refused_role":
            source = "chat" if ".E3." in probe.probe_id and "chat" in prop["sources"] else "crm"
            assert fields[probe.expected_sources[0]].source == source
    assert baseline_report(suite)["ok"]


def test_multiple_precondition_values_are_unambiguous_in_public_clauses(action_inputs, tmp_path):
    from evalogy.evals.baselines import baseline_report
    from evalogy.ontology.derive import derive_suite
    from evalogy.ontology.generate import write_organisation

    data, clean, plan = action_inputs
    values = ["ready or closed", "signed"]
    data["structure"]["properties"]["engagement_status"]["value_type"] = "text"
    data["behaviour"]["actions"]["close_engagement"]["precondition"]["values"] = values
    ontology = Ontology.model_validate(data)
    for key, value in zip(("E1", "E2", "E3"), [*values, "ready"], strict=True):
        clean.instances[key].properties["engagement_status"] = value
    write_organisation(tmp_path, ontology, clean, plan)
    suite, _ = derive_suite(ontology, tmp_path)
    assert any(c.value == 'The action "close engagement" may be performed on an engagement only when its status is '
                          '"ready or closed" or signed.' for c in suite.claims)
    assert {p.expected_action.object_key for p in suite.probes if p.expected_action} == {"E1", "E2"}
    assert baseline_report(suite)["ok"]


def test_action_dependencies_include_the_only_naming_source(action_inputs, tmp_path):
    from evalogy.ontology.derive import derive_with_inventory
    from evalogy.ontology.generate import write_organisation

    data, clean, plan = action_inputs
    data["structure"]["properties"]["engagement_status"]["sources"] = ["erp"]
    del clean.instances["E3"].dates["chat"]
    ontology = Ontology.model_validate(data)
    out = tmp_path / "split"
    write_organisation(out, ontology, clean, plan)
    suite, _, inventory = derive_with_inventory(ontology, out)
    probes = [p for p in suite.probes if p.family.startswith("action_")]
    for p in probes:
        assert {"erp", "crm"}.intersection(p.depends_on) == ({"crm"} if p.family == "action_refused_role" else {"erp", "crm"})
    for source in ("erp", "crm"):
        assert inventory.elements[source].probes_by_family["action_performed"] == 2
