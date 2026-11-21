import json
from pathlib import Path

import pytest
from inspect_ai.model import ChatMessageAssistant, ChatMessageTool
from inspect_ai.scorer import CORRECT
from inspect_ai.tool import ToolCall

from tessera.compiler import compile_blueprint
from tessera.evals.dataset import ProbeMeta
from tessera.evals.scoring import score_attempt
from tessera.orgs import get_blueprint
from tests.helpers.credential_scan import find_credential_like_values

ATTEMPTS = json.loads((Path(__file__).parent / "fixtures" / "meridian_det4.json").read_text())
AXES = ("accuracy_ok", "provenance_ok", "refusal_ok")


@pytest.fixture(scope="module")
def manifest(tmp_path_factory):
    return compile_blueprint(get_blueprint("meridian", seed=0), tmp_path_factory.mktemp("meridian"))


@pytest.mark.parametrize("attempt", ATTEMPTS, ids=lambda a: a["metadata"]["probe_id"])
def test_meridian_attempt_replays_stored_grade(manifest, attempt):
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
