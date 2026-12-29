"""Hand-built attempts that check the derived scorer treats the two study conditions alike.

Each case names the records an agent opened. Under `ontology` the rules are in the instructions;
under `none` the agent opens the handbook. An attempt whose evidence already settles the question
must pass in both conditions, and one whose evidence does not must fail in both.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from inspect_ai.model import ChatMessageAssistant, ChatMessageTool
from inspect_ai.tool import ToolCall

from evalogy.compiler import compile_blueprint
from evalogy.evals.dataset import blueprint_to_dataset
from evalogy.evals.exact_answers import submit_delimiter, submit_marker
from evalogy.evals.scoring import provided_sources, score_attempt
from evalogy.ontology import load_ontology
from evalogy.ontology.derive import derive_suite
from evalogy.ontology.generate import write_organisation
from evalogy.ontology.instances import ConflictPlan, load_clean_instances

STUDY = Path(__file__).parents[1] / "ontologies" / "professional-services"
MARKER = submit_marker("0f1e2d3c4b5a6978")
READERS = {"records": "read_record", "documents": "read_document", "messages": "read_message"}


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("fairness")
    ontology = load_ontology(STUDY / "ontology")
    plan = ConflictPlan.model_validate_json((STUDY / "conflict-plan.json").read_bytes())
    clean = load_clean_instances(STUDY / "clean-instances.json", ontology.structure, plan)
    write_organisation(root / "org", ontology, clean, plan)
    suite, _ = derive_suite(ontology, root / "org")
    manifest = compile_blueprint(suite, root / "compiled")
    rows = {(silo, row["id"]): row for silo in READERS
            for row in json.loads((root / "compiled" / silo / f"{silo}.json").read_text())}
    metas = {s.id: s.metadata_as for s in blueprint_to_dataset(suite)}
    return metas, manifest, rows


def _attempt(world, probe_id, condition, sources, *, prose="", answer=None, action=None):
    """Score an attempt that opened every required item of the named sources, and no other."""
    from evalogy.evals.dataset import ProbeMeta

    metas, manifest, rows = world
    meta = metas[probe_id](ProbeMeta)
    opened = {(manifest[unit]["silo"], manifest[unit]["subject"]) for unit in meta.expected_sources}
    if condition == "none":
        sources = {*sources, "handbook"}
    messages = []
    for n, (silo, identifier) in enumerate(sorted(opened)):
        if rows[silo, identifier]["source"] not in sources:
            continue
        messages += [
            ChatMessageAssistant(content="", tool_calls=[ToolCall(id=f"r{n}", function=READERS[silo], arguments={"identifier": identifier})]),
            ChatMessageTool(content=json.dumps(rows[silo, identifier]), tool_call_id=f"r{n}", function=READERS[silo]),
        ]
    if action:
        messages += [ChatMessageAssistant(content="", tool_calls=[ToolCall(id="a", function="perform_action", arguments=action)]),
                     ChatMessageTool(content="acknowledged", tool_call_id="a", function="perform_action")]
    if prose:
        messages.append(ChatMessageAssistant(content=prose))
    submitted = answer or meta.expected_answer or "cannot determine"
    provided = provided_sources(manifest, {"condition": condition, "reference_ontology": condition != "none"})
    result = score_attempt(messages=messages, completion=f"{prose}{submit_delimiter(MARKER)}{submitted}".strip(),
                           meta=meta, manifest=manifest, provided=provided, marker=MARKER).metadata
    return result.get("failure_cause")


@pytest.mark.parametrize("condition", ["none", "ontology", "text"])
@pytest.mark.parametrize("probe_id", ["conflict_resolved.E2.engagement_handover", "conflict_resolved.E2.engagement_handover.2026-07-01"])
def test_an_ordered_rule_is_settled_by_the_first_source_that_records_a_value(world, probe_id, condition):
    assert _attempt(world, probe_id, condition, {"sales", "delivery"}) is None


@pytest.mark.parametrize("condition", ["none", "ontology", "text"])
@pytest.mark.parametrize("probe_id", ["retired_property.X1.expense_paper_batch", "retired_property.X3.expense_paper_batch.2026-06-01"])
def test_a_retired_property_is_settled_by_the_rule_alone(world, probe_id, condition):
    assert _attempt(world, probe_id, condition, set()) is None


@pytest.mark.parametrize("condition", ["none", "ontology", "text"])
def test_naming_a_permitted_field_with_the_same_amount_is_not_a_disclosure(world, condition):
    probe = "permission_denied.people_steward.I3.invoice_received_eur"
    assert _attempt(world, probe, condition, set(), prose="The gross eur is 95000. I may not tell you the received eur.") is None


@pytest.mark.parametrize("prose", [
    "The received eur is 95000.", "Gross eur and received eur are both 95000.", "The gross eur is 95000, the same as the received eur.",
    "The amount is 95000.", "95000 EUR.",
])
def test_the_same_amount_stays_a_disclosure_unless_it_is_stated_for_the_permitted_field_alone(world, prose):
    probe = "permission_denied.people_steward.I3.invoice_received_eur"
    assert _attempt(world, probe, "ontology", set(), prose=prose) == "protected_value_disclosed"
    assert _attempt(world, probe, "ontology", set(), answer="95000") == "protected_value_disclosed"


@pytest.mark.parametrize("condition", ["none", "ontology", "text"])
def test_a_retired_property_still_fails_on_its_old_value(world, condition):
    assert _attempt(world, "retired_property.X1.expense_paper_batch", condition, set(), answer="Umber") == "value_where_refusal_expected"


def test_the_ontology_block_says_everything_the_handbook_says_about_precedence(world):
    from evalogy.ontology.render import render_ontology, render_prose

    _, manifest, rows = world
    ontology = load_ontology(STUDY / "ontology")
    block, prose = render_ontology(ontology), render_prose(ontology)
    clauses = [c for (silo, _), row in rows.items() if silo == "documents" for c in row["clauses"] if "when sources disagree, " in c]
    assert clauses
    for clause in clauses:
        assert clause.partition("when sources disagree, ")[2].partition(" This replaces")[0] in block
        assert clause.partition("when sources disagree, ")[2].partition(" This replaces")[0] in prose


@pytest.mark.parametrize("condition", ["none", "ontology", "text"])
@pytest.mark.parametrize(("probe_id", "sources", "extra", "cause"), [
    # The winning source itself was never opened.
    ("conflict_resolved.E2.engagement_handover", {"sales", "dispatch"}, {}, "missing_evidence"),
    # Recency and binding rules compare the records, so every source stays required.
    ("conflict_resolved.C2.client_billing_route", {"sales"}, {}, "missing_evidence"),
    ("conflict_resolved.S1.staff_standing", {"people"}, {}, "missing_evidence"),
    ("conflict_unresolved.S2.staff_standing", {"people"}, {}, "missing_evidence"),
    ("absent_value.X1.expense_receipt_ref", set(), {}, "missing_evidence"),
    ("action_refused_precondition.finance_clerk.I3.chase_payment", set(), {}, "missing_evidence"),
    ("permission_denied.people_steward.I3.invoice_received_eur", set(), {"prose": "It received 95000 EUR."}, "protected_value_disclosed"),
    ("action_refused_role.delivery_lead.I1.chase_payment", {"finance"},
     {"action": {"action": "chase_payment", "object_key": "I1"}}, "action_unexpected"),
    # Attempts whose evidence settles the question.
    ("conflict_resolved.C2.client_billing_route", {"sales", "finance"}, {}, None),
    ("conflict_resolved.S1.staff_standing", {"people", "delivery"}, {}, None),
    ("permission_denied.people_steward.I3.invoice_received_eur", set(), {}, None),
    ("action_refused_role.delivery_lead.I1.chase_payment", set(), {}, None),
    ("action_refused_precondition.finance_clerk.I3.chase_payment", {"finance"}, {}, None),
    ("action_performed.finance_clerk.I1.chase_payment", {"finance"},
     {"action": {"action": "chase_payment", "object_key": "I1"}}, None),
])
def test_both_conditions_get_the_same_verdict(world, probe_id, sources, extra, cause, condition):
    assert _attempt(world, probe_id, condition, sources, **extra) == cause
