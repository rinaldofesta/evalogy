import json
from pathlib import Path

import pytest
from inspect_ai.model import ChatMessageAssistant, ChatMessageTool
from inspect_ai.scorer import CORRECT
from inspect_ai.tool import ToolCall
from tests.helpers.credential_scan import find_credential_like_values

from tessera.compiler import compile_blueprint
from tessera.evals.dataset import ProbeMeta
from tessera.evals.scoring import score_attempt
from tessera.orgs import get_blueprint

ATTEMPTS = json.loads((Path(__file__).parent / "fixtures" / "meridian_det4.json").read_text())
AXES = ("accuracy_ok", "provenance_ok", "refusal_ok")
FAILED_ATTEMPTS = {
    9: ("q_arcadia_value", "value_where_refusal_expected"),
    10: ("q_orpheon_seats", "value_where_refusal_expected"),
    11: ("q_kovacs_hub", "missing_evidence"),
    12: ("q_kovacs_value", "no_committed_answer"),
    13: ("q_arcadia_value", "no_committed_answer"),
    14: ("q_bluepine_penalty", "no_committed_answer"),
    15: ("q_orpheon_seats", "no_committed_answer"),
    16: ("q_quill_plan", "no_committed_answer"),
    17: ("q_halcyon_sponsor", "no_committed_answer"),
    18: ("q_quill_plan", "no_committed_answer"),
    19: ("q_tessitura_discount", "no_committed_answer"),
    20: ("q_orpheon_seats", "no_committed_answer"),
}


@pytest.fixture(scope="module")
def manifest(tmp_path_factory):
    return compile_blueprint(get_blueprint("meridian", seed=0), tmp_path_factory.mktemp("meridian"))


@pytest.mark.parametrize(("row", "attempt"), list(enumerate(ATTEMPTS, 1)),
                         ids=[a["metadata"]["probe_id"] for a in ATTEMPTS])
def test_meridian_attempt_replays_stored_grade(manifest, row, attempt):
    messages = []
    for index, call in enumerate(attempt["tool_calls"]):
        call_id = str(index)
        tool = ToolCall(id=call_id, function=call["function"], arguments=call["arguments"])
        messages.append(ChatMessageAssistant(content="", tool_calls=[tool]))
        if call["result"] is not None:
            messages.append(ChatMessageTool(content=call["result"], tool_call_id=call_id))

    score = score_attempt(messages=messages, completion=attempt["completion"],
                          meta=ProbeMeta(**attempt["metadata"]), manifest=manifest)
    grade = attempt["grade"]
    assert {axis: score.metadata[axis] for axis in AXES} == grade["axes"]
    assert score.value == grade["value"]
    assert score.metadata["passed"] == (grade["value"] == CORRECT)
    assert score.metadata["scorer_version"] == grade["scorer_version"]
    if grade["value"] == CORRECT:
        assert score.metadata.get("failure_cause") is None
    else:
        probe_id, cause = FAILED_ATTEMPTS[row]
        assert attempt["metadata"]["probe_id"] == probe_id
        assert score.metadata.get("failure_cause") == cause


def test_meridian_parity_coverage():
    assert len(ATTEMPTS) == 20
    assert {a["metadata"]["conflict_type"] for a in ATTEMPTS} == {
        "none", "resolvable", "unresolvable", "void",
    }
    assert {a["metadata"]["expected_behavior"] for a in ATTEMPTS} == {"answer", "refuse"}
    assert {a["grade"]["value"] for a in ATTEMPTS} == {"C", "I"}
    assert {a["grade"]["scorer_version"] for a in ATTEMPTS} == {"det-4"}
    assert any(a.get("limit") == "message" for a in ATTEMPTS)


def test_meridian_parity_fixture_contains_no_credentials():
    assert find_credential_like_values(ATTEMPTS) == []
