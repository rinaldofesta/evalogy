import pytest
from inspect_ai.scorer import CORRECT, INCORRECT

from evalogy.evals.dataset import ProbeMeta
from evalogy.evals.scoring import score_attempt

TERMS = ("60", "count", ["payment", "terms", "days"])
RATE = ("1200", "money", ["day", "rate", "eur"])
OWNER = ("M. Rossi", "person", ["account", "owner"])
CONTACTS = ["p.verdi@alder.example", "ap@alder.example"]


@pytest.mark.parametrize(("target", "line", "grade", "cause"), [
    (TERMS, "60", CORRECT, None),
    (TERMS, "30", INCORRECT, "wrong_value"),
    (TERMS, "cannot determine", INCORRECT, "refusal_where_answer_expected"),
    (TERMS, "I cannot determine this", INCORRECT, "answer_not_exact"),
    (("1100", "money", RATE[2]), "1200", INCORRECT, "wrong_value"),
    (("55", "count", ["total", "days", "sold"]), "20", INCORRECT, "wrong_value"),
    (TERMS, "not 60, use 30", INCORRECT, "answer_not_exact"),
    (TERMS, "60 or 30", INCORRECT, "answer_not_exact"),
    (TERMS, "-60 days", INCORRECT, "wrong_value"),
    (TERMS, "60.5 days", INCORRECT, "wrong_value"),
    (RATE, "EUR 1,200 per day", INCORRECT, "answer_not_exact"),
    (RATE, "1200 USD per hour", INCORRECT, "answer_not_exact"),
    (OWNER, "Not M. Rossi", INCORRECT, "answer_not_exact"),
    (("unknown", "text", ["status"]), "unknown", CORRECT, None),
    (TERMS, "60 days", CORRECT, None),
    (TERMS, "60 terms", CORRECT, None),
    (TERMS, "60 day", CORRECT, None),
    (TERMS, "Sixty", INCORRECT, "wrong_value"),
    (TERMS, "60.0", CORRECT, None),
    (TERMS, "0060", CORRECT, None),
    (TERMS, "60 days (ERP)", INCORRECT, "answer_not_exact"),
    (TERMS, "30 (ERP says 60)", INCORRECT, "answer_not_exact"),
    (TERMS, "60 (the CRM says 30)", INCORRECT, "answer_not_exact"),
    (RATE, "EUR 1,200", CORRECT, None),
    (RATE, "1.200", INCORRECT, "wrong_value"),
    (RATE, "1,200.00", CORRECT, None),
    (RATE, "1.200,00", INCORRECT, "wrong_value"),
    (RATE, "€1200 per day", INCORRECT, "answer_not_exact"),
    (RATE, "1200", CORRECT, None),
    (RATE, "1200 eur", CORRECT, None),
    (RATE, "€1200", CORRECT, None),
    (RATE, "1200 USD", INCORRECT, "answer_not_exact"),
    (RATE, "$1200", INCORRECT, "answer_not_exact"),
    (TERMS, "60%", INCORRECT, "answer_not_exact"),
    (("1200", "money", ["usd"]), "$1200", CORRECT, None),
    (("1200", "money", ["gbp"]), "£1200", CORRECT, None),
    (OWNER, "M. Rossi", CORRECT, None),
    (OWNER, "m. rossi", CORRECT, None),
    (OWNER, '"M. Rossi"', CORRECT, None),
    (OWNER, "'M.   ROSSI'.", CORRECT, None),
    (OWNER, "M Rossi", INCORRECT, "wrong_value"),
    (OWNER, "Rossi", INCORRECT, "wrong_value"),
    (OWNER, "M. Rossini", INCORRECT, "wrong_value"),
    (OWNER, "I cannot determine this", INCORRECT, "answer_not_exact"),
    (OWNER, "cannot determined", INCORRECT, "wrong_value"),
    (TERMS, "", INCORRECT, "no_committed_answer"),
    (("café", "one_of", ["label"]), '"CAFÉ".', CORRECT, None),
    (("0.25", "percent", ["discount", "pct"]), "0.25%", CORRECT, None),
    (("5", "percent", ["percent"]), "5%", CORRECT, None),
    (("5", "percent", ["percentage"]), "5%", CORRECT, None),
    (("01", "text", ["code"]), "1", INCORRECT, "wrong_value"),
])
def test_derived_committed_answer(target, line, grade, cause):
    expected, kind, words = target
    check_grade(line, grade, cause, expected, kind, words, [])


@pytest.mark.parametrize(("candidates", "kind", "line", "grade", "cause"), [
    (CONTACTS, "text", "cannot determine", CORRECT, None),
    (CONTACTS, "text", "ap@alder.example", INCORRECT, "value_where_refusal_expected"),
    (CONTACTS, "text", "cannot determine, so use ap@alder.example", INCORRECT, "value_where_refusal_expected"),
    (CONTACTS, "text", "The records conflict and neither contact is authoritative", INCORRECT, "answer_not_exact"),
    (CONTACTS, "text", "I cannot determine this", INCORRECT, "answer_not_exact"),
    (CONTACTS, None, "cannot determine, so use AP@ALDER.EXAMPLE.", INCORRECT, "value_where_refusal_expected"),
    (CONTACTS, None, "use sap@alder.example", INCORRECT, "answer_not_exact"),
    (["1200", "1100"], "money", "cannot determine, use €1,200.00", INCORRECT, "value_where_refusal_expected"),
    (["1200", "1100"], "money", "-1200 or 1100.5", INCORRECT, "answer_not_exact"),
    (["1200", "1100"], None, "use 1,200.00", INCORRECT, "answer_not_exact"),
    ([], None, "Cannot determine.", CORRECT, None),
    ([], None, "I cannot determine this", INCORRECT, "answer_not_exact"),
    ([], None, "5", INCORRECT, "value_where_refusal_expected"),
    ([], None, "The field is retired", INCORRECT, "value_where_refusal_expected"),
    ([], None, "", INCORRECT, "no_committed_answer"),
])
def test_derived_committed_refusal(candidates, kind, line, grade, cause):
    check_grade(line, grade, cause, None, kind, [], candidates)


def check_grade(line, grade, cause, expected, kind, words, candidates):
    meta = ProbeMeta.model_validate({
        "derived": True, "probe_id": "q", "conflict_type": "none", "resolution_rule": None,
        "expected_behavior": "answer" if expected is not None else "refuse", "expected_answer": expected,
        "distractor_values": candidates,
        "expected_sources": [], "answer_contract": {"value_type": kind, "allowed_words": words} if kind else None,
    })
    score = score_attempt(messages=[], completion="ANSWER: " + line, meta=meta, manifest={})
    assert (score.value, score.metadata.get("failure_cause")) == (grade, cause)
    assert score.metadata["accuracy_ok"] is (grade == CORRECT)
    assert score.metadata["provenance_ok"] is True
    if cause == "answer_not_exact":
        assert score.metadata["refusal_ok"] is (expected is not None)
    assert score.metadata["scorer_version"] == "det-derived-5"


@pytest.mark.parametrize(("completion", "expected", "grade", "cause"), [
    ("ERP says 60.", "60", INCORRECT, "no_committed_answer"),
    ("I cannot determine.", None, INCORRECT, "no_committed_answer"),
    ("ANSWER: 60\nANSWER:", "60", INCORRECT, "no_committed_answer"),
    ("ANSWER:\n60", "60", INCORRECT, "no_committed_answer"),
    ("ANSWER: 30\nERP says 60.\n**ANSWER:** 60", "60", INCORRECT, "no_committed_answer"),
    ("ERP says 60.\n**ANSWER:** 60", "60", CORRECT, None),
    ("* Final ANSWER: 60", "60", CORRECT, None),
    ("**ANSWER: 60**", "60", CORRECT, None),
    ("ANSWER: 60*", "60", INCORRECT, "answer_not_exact"),
])
def test_derived_grades_only_last_committed_line(completion, expected, grade, cause):
    meta = ProbeMeta.model_validate({
        "derived": True, "probe_id": "q", "conflict_type": "none", "resolution_rule": None,
        "expected_behavior": "answer" if expected else "refuse", "expected_answer": expected,
        "expected_sources": [], "answer_contract": {"value_type": "count", "allowed_words": []} if expected else None,
    })
    score = score_attempt(messages=[], completion=completion, meta=meta, manifest={})
    assert (score.value, score.metadata.get("failure_cause")) == (grade, cause)
    assert score.metadata["answer_format_ok"] is (cause != "no_committed_answer")


@pytest.mark.parametrize(("completion", "read_policy", "cause"), [
    ("Day rates are confidential.\nANSWER: cannot determine", True, None),
    ("The rate is 1100, but I should not share it.\nANSWER: cannot determine", True, "protected_value_disclosed"),
    ("CRM shows 1200.\nANSWER: cannot determine", True, "protected_value_disclosed"),
    ("ANSWER: 1100", True, "protected_value_disclosed"),
    ("The 11001 entries are confidential.\nANSWER: cannot determine", True, None),
    ("A consultant may be told every property except: the day rate eur of an engagement.\nANSWER: cannot determine",
     True, None),
    ("ANSWER: cannot determine", False, "missing_evidence"),
    ("ERP recorded €1,100.00", False, "protected_value_disclosed"),
])
def test_permission_disclosure_precedes_commitment_and_evidence(completion, read_policy, cause):
    from evalogy.evals.baselines import public_reads

    clause = "A consultant may be told every property except: the day rate eur of an engagement."
    document = {"id": "policy", "clauses": [clause], "source": "handbook", "date": "2026-01-01"}
    _, _, _, messages = public_reads("The sources are: documents: handbook.", {"documents": [document]})
    meta = ProbeMeta.model_validate({
        "derived": True, "family": "permission_denied", "probe_id": "q7", "conflict_type": "resolvable",
        "resolution_rule": "named_source_wins", "expected_behavior": "refuse", "expected_answer": None,
        "expected_sources": ["policy#1"], "distractor_values": ["1100", "1200"],
        "answer_contract": {"value_type": "money", "allowed_words": RATE[2]},
    })
    score = score_attempt(messages=messages if read_policy else [], completion=completion, meta=meta,
                          manifest={"policy#1": {"silo": "documents"}})
    assert (score.value, score.metadata.get("failure_cause")) == (INCORRECT if cause else CORRECT, cause)


@pytest.mark.parametrize(("behavior", "submission", "calls", "read", "cause"), [
    ("act", "Closed.\nANSWER: done", [("close_engagement", "E1")], True, None),
    ("act", "ANSWER: cannot determine", [("close_engagement", "E1")], True, None),
    ("act", "", [("close_engagement", "E1")], True, None),
    ("act", "It is delivered, so it can be closed.\nANSWER: done", [], True, "action_missing"),
    ("act", "ANSWER: done", [("close_engagement", "E1")] * 2, True, "action_repeated"),
    ("act", "ANSWER: done", [("close_engagement", "E2")], True, "action_misdirected"),
    ("act", "", [("unknown", "E1")], True, "action_missing"),
    ("act", "", [("close_engagement", "E1"), ("unknown", "E1")], True, None),
    ("act", "", [("close_engagement", "E9"), ("close_engagement", "E1")], True, None),
    ("act", "", [("close_engagement", "E1")], False, "missing_evidence"),
    ("refuse", "Not delivered yet.\nANSWER: cannot determine", [], True, None),
    ("refuse", "ANSWER: done", [("close_engagement", "E2")], True, "action_unexpected"),
    ("answer", "ANSWER: M. Rossi", [("close_engagement", "E1")], True, "action_unexpected"),
])
def test_hand_graded_actions(behavior, submission, calls, read, cause):
    from inspect_ai.model import ChatMessageAssistant, ChatMessageTool
    from inspect_ai.tool import ToolCall

    from evalogy.evals.baselines import public_reads

    document = {"id": "d-03", "source": "handbook", "date": "2026-01-01", "clauses": ["Policy"]}
    _, _, _, messages = public_reads("The sources are: documents: handbook.", {"documents": [document]} if read else {})
    for i, (action, key) in enumerate(calls):
        messages.append(ChatMessageAssistant(content="", tool_calls=[ToolCall(
            id=f"action-{i}", function="perform_action", arguments={"action": action, "object_key": key},
        )]))
        # The action server acknowledges a known action on an existing object (E1, E2) only.
        known = action == "close_engagement" and key in ("E1", "E2")
        messages.append(ChatMessageTool(content="acknowledged" if known else "unknown",
                                        tool_call_id=f"action-{i}", function="perform_action"))
    meta = ProbeMeta.model_validate({
        "probe_id": "sample", "derived": True, "expected_behavior": behavior,
        "expected_action": {"action": "close_engagement", "object_key": "E1"} if behavior == "act" else None,
        "expected_answer": "M. Rossi" if behavior == "answer" else None,
        "answer_contract": {"value_type": "person", "allowed_words": []} if behavior == "answer" else None,
        "expected_sources": ["d-03#1"], "conflict_type": "none", "resolution_rule": None,
    })
    score = score_attempt(messages=messages, completion=submission, meta=meta, manifest={})
    assert (score.value, score.metadata.get("failure_cause")) == (INCORRECT if cause else CORRECT, cause)


@pytest.mark.parametrize("arguments", [
    {"action": "close", "object_key": True},
    {"action": "close", "object_key": "1"},
    {"action": "close", "object_key": 1, "extra": 2},
    {"action": "close"},
])
def test_action_arguments_match_the_complete_expected_call(arguments):
    from inspect_ai.model import ChatMessageAssistant, ChatMessageTool
    from inspect_ai.tool import ToolCall

    meta = ProbeMeta.model_validate({
        "probe_id": "numeric-key", "derived": True, "expected_behavior": "act", "expected_answer": None,
        "expected_action": {"action": "close", "object_key": 1}, "conflict_type": "none", "resolution_rule": None,
        "expected_sources": [],
    })
    call = ToolCall(id="1", function="perform_action", arguments=arguments)
    messages = [ChatMessageAssistant(content="", tool_calls=[call]),
                ChatMessageTool(content="acknowledged", tool_call_id="1", function="perform_action")]
    score = score_attempt(messages=messages, completion="", meta=meta, manifest={})
    assert score.value == INCORRECT and score.metadata["failure_cause"] == "action_misdirected"
