"""Solve each public question with only the whole items credited to that question."""

import re
from datetime import date

from pydantic import TypeAdapter

from evalogy.evals.exact_answers import answer_cause
from evalogy.evals.task import _prompt_for
from evalogy.mcp.actions_server import list_actions
from evalogy.mcp.documents_server import read_document
from evalogy.mcp.messages_server import read_message
from evalogy.mcp.records_server import read_record
from evalogy.ontology.actions import PublicAction
from evalogy.ontology.formats import ClauseRecord, StructuredRecord
from evalogy.ontology.public_records import message_rows, named_rows
from evalogy.ontology.strategies import (
    question_date,
    question_evidence,
    question_parts,
    rule_decision,
)


def solve_required(question, today, records, documents, posts, catalogue):
    chain, name, label = question_parts(question)
    owner = chain.split(" linked to the ")[-1].replace(" ", "_")
    day = question_date(question) or today
    visible = [r for r in records if r.date <= day]
    rows = visible + message_rows([m for m in posts if m.date <= day], visible)
    assert named_rows(owner, name, rows), "missing named object"

    # A role prohibition settles a request without looking up the protected field or precondition.
    role_match = re.match(r"Asked by an? ([\w-]+): ", question)
    if role_match:
        role = role_match[1]
        target = chain.split(" linked to the ")[0]
        article = "an" if target[0].lower() in "aeiou" else "a"
        for doc in documents:
            if doc.date > day:
                continue
            for n, clause in enumerate(doc.clauses, 1):
                prefix = f"A {role} may be told every property except: "
                if clause.startswith(prefix) and f"the {label} of {article} {target}" in clause[len(prefix):-1].split(", "):
                    return "permission_denied", None, None, {f"{doc.id}#{n}"}
                if "Perform the action " in question:
                    prefix = f'The action "{label}" may be performed '
                    if clause == prefix + "by nobody." or (clause.startswith(prefix + "only by: ")
                            and role not in clause[len(prefix + "only by: "):-1].split(", ")):
                        return "action_refused_role", None, None, {f"{doc.id}#{n}"}

    evidence = question_evidence(question, records, documents, posts=posts, today=today, catalogue=catalogue)
    if request := evidence.request:
        if request.perform("rule_follower"):
            return "action_performed", None, request.call, set(request.evidence)
        return "action_refused_precondition", None, None, set(request.evidence)
    value, clauses = rule_decision(evidence)
    basis = set(clauses) | set(evidence.link_units)
    if value is not None:
        return "answer", value, None, basis
    if any(" is retired from " in evidence.clauses[u] for u in clauses):
        return "retired_property", None, None, basis
    return "conflict_unresolved" if evidence.rows else "absent_value", None, None, basis


def required_reader(suite):
    """Read only the required evidence. list_actions describes tool use and contains no object data."""
    prompt = _prompt_for(suite, "baseline")
    today = date.fromisoformat(re.search(r"Today is ([0-9-]+)\.", prompt)[1])
    catalogue = TypeAdapter(list[PublicAction]).validate_json(list_actions()) if "list_actions" in prompt else []
    readers = {"records": (StructuredRecord, read_record), "documents": (ClauseRecord, read_document),
               "messages": (ClauseRecord, read_message)}
    silos = {c.claim_id: c.silo for c in suite.claims}

    def read_question(question, units):
        records, documents, messages = {}, {}, {}
        items = {"records": records, "documents": documents, "messages": messages}
        for unit in units:
            silo = silos[unit]
            identifier, field = unit.split("#")
            model, read = readers[silo]
            if identifier not in items[silo]:
                items[silo][identifier] = model.model_validate_json(read(identifier))
            item = items[silo][identifier]
            assert (field in item.fields if silo == "records" else 1 <= int(field) <= len(item.clauses)), unit
        return solve_required(question, today, list(records.values()), list(documents.values()), list(messages.values()), catalogue)

    return read_question


def required_failures(suite):
    read = required_reader(suite)
    failures = {}
    for p in suite.probes:
        try:
            decision, value, action, _ = read(p.question, p.expected_sources)
            assert decision == ("answer" if p.expected_behavior == "answer" else p.family), "wrong grounds for decision"
            assert action == p.expected_action, "wrong action target or decision"
            if value is not None:
                assert answer_cause(str(value), p.expected_answer, p.answer_contract, []) is None, "wrong answer"
        except (AssertionError, ValueError, ArithmeticError) as exc:
            failures[p.probe_id] = str(exc)
    return failures
