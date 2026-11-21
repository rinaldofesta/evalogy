import json
from pathlib import Path

import pytest

from tessera.ontology import load_ontology

BOREA = Path(__file__).parent / "fixtures" / "borea" / "ontology"


def test_borea_round_trip_and_content_digest(tmp_path):
    ontology = load_ontology(BOREA.parent / "structure-only")
    structure = ontology.structure
    assert {name: source.kind for name, source in structure.sources.items()} == {
        "crm": "records", "erp": "records", "handbook": "documents", "chat": "messages"
    }
    assert {name: obj.key_property for name, obj in structure.object_types.items()} == {
        "client": "client_id", "engagement": "engagement_id"
    }
    assert ontology.digest() == "2a9f78c850cb2c9f25153cd280b3ad803623e2e632bf54ebc5811af94aed1d59"
    assert structure.object_types["client"].naming_property == "client_name"
    assert structure.object_types["engagement"].naming_property == "engagement_title"
    assert len(structure.properties) == 11
    status = structure.properties["engagement_status"]
    assert set(status.value_type.one_of) == {"delivered", "in_progress"}
    link = structure.links["engagement_client"]
    assert (link.from_type, link.to_type, link.cardinality) == ("engagement", "client", "many_to_one")
    assert set(ontology.public_source_log.modelling_choices) == (
        structure.sources.keys() | structure.object_types.keys()
        | structure.properties.keys() | structure.links.keys()
    )
    assert ontology.public_source_log.public_sources == {}

    for name, document in reversed(ontology.model_dump(mode="json").items()):
        (tmp_path / f"{name}.json").write_text(json.dumps(document, indent=3, sort_keys=True))
    assert load_ontology(tmp_path) == ontology
    path = tmp_path / "structure.json"
    data = json.loads(path.read_text())
    data["properties"]["client_id"]["sources"].reverse()
    path.write_text(json.dumps(data))
    assert load_ontology(tmp_path).digest() == ontology.digest()
    data["links"]["engagement_client"]["cardinality"] = "one_to_one"
    path.write_text(json.dumps(data))
    assert load_ontology(tmp_path).digest() != ontology.digest()


@pytest.mark.parametrize(("location", "value", "reason"), [
    ("links.engagement_client.from_type", "office", "missing object type"),
    ("links.engagement_client.to_type", "office", "missing object type"),
    ("links.engagement_client.sources", ["ledger"], "undeclared source"),
    ("properties.client_name.sources", ["ledger"], "undeclared source"),
    ("properties.client_name.owner", "office", "undeclared owner"),
    ("properties.client_id.owner", "office", "undeclared owner"),
    ("object_types.client.key_property", "absent", "missing key property"),
    ("object_types.client.key_property", "engagement_id", "owned by"),
    ("object_types.client.naming_property", "absent", "missing naming property"),
    ("object_types.client.naming_property", "engagement_title", "owned by"),
    ("sources.client", {"kind": "records"}, "repeated identifier"),
    ("sources.unsafe/name", {"kind": "messages"}, "unsafe identifier"),
    ("properties.client_name.sources", ["../crm"], "unsafe identifier"),
    ("properties.client_name.public_source", "unlogged", "missing from the public-source log"),
    ("properties.client_name.role", "consultant", "Extra inputs"),
    ("links.engagement_client.cardinality", "sometimes", "Input should be"),
])
def test_incoherence_names_field_and_reason(borea, location, value, reason):
    path = borea / "structure.json"
    structure = json.loads(path.read_text())
    parent = structure
    *parts, field = location.split(".")
    for part in parts:
        parent = parent[part]
    parent[field] = value
    path.write_text(json.dumps(structure))
    with pytest.raises(ValueError) as error:
        load_ontology(borea)
    message = str(error.value)
    assert "structure.json" in message
    assert (field if reason == "repeated identifier" else location) in message
    assert reason in message


@pytest.mark.parametrize(("content", "reason"), [
    (None, "cannot read"),
    (b"{\n!", "line 2"),
    (b"\xff", "UTF-8"),
    (b'{"sources":{"crm":{},"crm":{}}}', "repeated identifier or field 'crm'"),
])
def test_unreadable_or_invalid_file_names_its_location(borea, content, reason):
    path = borea / "structure.json"
    if content is None:
        path.unlink()
    else:
        path.write_bytes(content)
    with pytest.raises(ValueError) as error:
        load_ontology(borea)
    assert path.name in str(error.value)
    assert reason in str(error.value)


def test_log_preserves_public_source_and_changes_digest(borea):
    original = load_ontology(borea)
    structure = json.loads((borea / "structure.json").read_text())
    structure["sources"]["crm"]["public_source"] = "manual"
    (borea / "structure.json").write_text(json.dumps(structure))
    log_path = borea / "public_source_log.json"
    log = json.loads(log_path.read_text())
    log["modelling_choices"].remove("crm")
    log["public_sources"]["manual"] = {
        "url": "https://example.org/manual", "date_read": "2024-02-29", "licence": "CC0"
    }
    log_path.write_text(json.dumps(log))
    cited = load_ontology(borea)
    assert cited.structure.sources["crm"].public_source == "manual"
    assert cited.digest() != original.digest()
    log["public_sources"]["manual"]["licence"] = "CC BY"
    log_path.write_text(json.dumps(log))
    assert load_ontology(borea).digest() != cited.digest()


@pytest.mark.parametrize(("choice", "citation", "reason"), [
    ("absent", None, "unknown element"),
    ("crm", "manual", "also cites"),
])
def test_log_checks_modelling_choices(borea, choice, citation, reason):
    log_path = borea / "public_source_log.json"
    log = json.loads(log_path.read_text())
    log["modelling_choices"] = [choice]
    if citation:
        log["public_sources"][citation] = {
            "url": "https://example.org/manual", "date_read": "2024-02-29", "licence": "CC0"
        }
        path = borea / "structure.json"
        structure = json.loads(path.read_text())
        structure["sources"]["crm"]["public_source"] = citation
        path.write_text(json.dumps(structure))
    log_path.write_text(json.dumps(log))
    with pytest.raises(ValueError) as error:
        load_ontology(borea)
    assert "public_source_log.json" in str(error.value)
    assert "modelling_choices" in str(error.value)
    assert choice in str(error.value)
    assert reason in str(error.value)


def test_element_without_origin_names_element_and_required_origin(borea):
    path = borea / "public_source_log.json"
    log = json.loads(path.read_text())
    log["modelling_choices"].remove("client_name")
    path.write_text(json.dumps(log))
    with pytest.raises(ValueError) as error:
        load_ontology(borea)
    assert "structure.json: properties.client_name: needs a public source or a modelling choice" in str(error.value)


def test_unrecognised_file_is_reported(borea):
    (borea / "unexpected.json").write_text("!")
    with pytest.raises(ValueError, match="unexpected file.*unexpected.json"):
        load_ontology(borea)


def test_ontology_validate_cli(borea):
    from typer.testing import CliRunner

    from tessera.cli import app

    runner = CliRunner()
    args = ["ontology", "validate", str(borea)]
    result = runner.invoke(app, [*args, "--json"])
    assert result.exit_code == 0, result.output
    digest = load_ontology(borea).digest()
    assert json.loads(result.output) == {"ok": True, "digest": digest}
    assert digest in runner.invoke(app, args).output
    (borea / "structure.json").write_text("!")
    result = runner.invoke(app, [*args, "--json"])
    assert result.exit_code == 3
    payload = json.loads(result.output)
    assert payload["ok"] is False
    assert set(payload["error"]) == {"code", "message", "fix"}
    assert payload["error"]["code"] == "spec_error"
    assert "structure.json" in payload["error"]["message"]
    assert "line 1" in payload["error"]["message"]
    plain = runner.invoke(app, args)
    assert plain.exit_code == 3
    assert "structure.json" in plain.output


def test_narrowest_precedence_rule_applies(borea):
    from tessera.ontology import applicable_precedence_rule

    ontology = load_ontology(borea)
    assert applicable_precedence_rule(ontology, "client_name") is None
    path = borea / "governance.json"
    governance = json.loads(path.read_bytes())
    rules = governance["precedence_rules"]
    rules["A"] = {"scope": "all", "criterion": "most_recent"}
    rules["B"] = {"scope": {"object_type": "client"}, "criterion": "most_recent"}
    path.write_text(json.dumps(governance))
    log = borea / "public_source_log.json"
    data = json.loads(log.read_bytes())
    data["modelling_choices"].extend(["A", "B"])
    log.write_text(json.dumps(data))
    ontology = load_ontology(borea)
    for prop, rule in [("engagement_title", "A"), ("client_name", "B"), ("client_payment_terms_days", "R1")]:
        assert applicable_precedence_rule(ontology, prop) == (rule, ontology.governance.precedence_rules[rule])
    digest = ontology.digest()
    rules["R1"]["criterion"].reverse()
    path.write_text(json.dumps(governance))
    assert load_ontology(borea).digest() != digest


@pytest.mark.parametrize(("field", "value", "reason"), [
    ("scope", {"property": "absent"}, "undeclared property"),
    ("scope", {"object_type": "absent"}, "undeclared object type"),
    ("scope", {"property": "engagement_day_rate_eur"}, "same scope"),
    ("criterion", ["erp", "x"], "undeclared source"),
    ("criterion", ["erp", "erp"], "repeated source"),
    ("criterion", ["erp", "handbook"], "records"),
    ("criterion", ["erp"], "at least two"),
    ("documents_source", "missing", "undeclared source"),
    ("documents_source", "crm", "documents source"),
    ("documents_source", None, "required"),
    ("public_source", "unknown", "missing from the public-source log"),
])
def test_governance_errors_are_located(borea, field, value, reason):
    path = borea / "governance.json"
    data = json.loads(path.read_bytes())
    target = data if field == "documents_source" else data["precedence_rules"]["R1"]
    if value is None:
        del target[field]
    else:
        target[field] = value
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError) as error:
        load_ontology(borea)
    assert all(word in str(error.value) for word in ("governance.json", field, reason))


@pytest.mark.parametrize(("identifier", "reason"), [("crm", "repeated identifier"), ("new", "needs a public source")])
def test_rules_share_element_identifiers_and_origin_requirements(borea, identifier, reason):
    path = borea / "governance.json"
    data = json.loads(path.read_bytes())
    data["precedence_rules"][identifier] = {"scope": "all", "criterion": "most_recent"}
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError) as error:
        load_ontology(borea)
    assert f"governance.json: precedence_rules.{identifier}: {reason}" in str(error.value)


def test_property_rule_rejects_source_that_does_not_record_it(borea):
    path = borea / "governance.json"
    data = json.loads(path.read_bytes())
    data["precedence_rules"]["R1"]["scope"] = {"property": "client_account_owner"}
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError) as error:
        load_ontology(borea)
    assert "governance.json: precedence_rules.R1.criterion.0: 'erp' does not record 'client_account_owner'" in str(error.value)


@pytest.mark.parametrize(("group", "new", "original"), [
    ("properties", "payment_terms_days", "client_payment_terms_days"),
    ("links", "account_owner", "client_account_owner"),
])
def test_public_field_collision_is_located(borea, group, new, original):
    path = borea / "structure.json"
    data = json.loads(path.read_bytes())
    data[group][new] = (data["properties"][original] if group == "properties" else
                        {**data["links"]["engagement_client"], "from_type": "client"})
    path.write_text(json.dumps(data))
    log = borea / "public_source_log.json"
    choices = json.loads(log.read_bytes())
    choices["modelling_choices"].append(new)
    log.write_text(json.dumps(choices))
    with pytest.raises(ValueError) as error:
        load_ontology(borea)
    assert all(word in str(error.value) for word in ("structure.json", group, new, original, "public field"))
