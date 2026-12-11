"""The run protocol for derived suites: how an attempt commits its answer, and its limits."""

from __future__ import annotations

import copy
from pathlib import Path

import inspect_ai
import pytest
from inspect_ai.log import EvalSampleLimit
from inspect_ai.model import ModelOutput, get_model

from evalogy.evals.task import evalogy_probes
from evalogy.report.log_adapter import read_log, void_diagnostics


def _attempt(tmp_path, *replies):
    outputs = iter(replies)

    def next_output(*_):
        reply = next(outputs, "still thinking")
        return ModelOutput.from_content("mockllm", reply) if isinstance(reply, str) else reply

    task = evalogy_probes(org="suite", k=1)
    log, = inspect_ai.eval(task, model=get_model("mockllm/model", custom_outputs=next_output),
                           limit=1, display="none", log_dir=str(tmp_path / "logs"))
    assert log.status == "success", log.error
    sample, = read_log(Path(log.location)).samples
    return sample


def _users(sample):
    return [m.text for m in sample.messages if m.role == "user"][1:]


def test_a_plain_reply_with_one_answer_line_commits_the_attempt_before_any_reminder(condition_suite, tmp_path):
    sample = _attempt(tmp_path, "The records disagree and no rule settles it.\nANSWER: cannot determine")
    assert _users(sample) == []
    assert sample.output.completion.endswith("ANSWER: cannot determine")
    score, = sample.scores.values()
    assert score.metadata["failure_cause"] != "no_committed_answer"


def test_a_reply_without_an_answer_gets_one_reminder_naming_both_ways_to_answer(condition_suite, tmp_path):
    sample = _attempt(tmp_path, "Let me think about it.", "I believe it is unclear.", "ANSWER: too late")
    reminder, = _users(sample)
    assert "submit" in reminder and "ANSWER:" in reminder
    assert [m.text for m in sample.messages if m.role == "assistant"] == ["Let me think about it.", "I believe it is unclear."]
    score, = sample.scores.values()
    assert score.metadata["failure_cause"] == "no_committed_answer"


def test_two_answer_lines_in_one_reply_do_not_commit(condition_suite, tmp_path):
    sample = _attempt(tmp_path, "ANSWER: 3\nANSWER: 4", "ANSWER: cannot determine")
    assert len(_users(sample)) == 1
    assert sample.output.completion == "ANSWER: cannot determine"


def test_submit_still_commits(condition_suite, tmp_path):
    sample = _attempt(tmp_path, ModelOutput.for_tool_call("mockllm", "submit", {"answer": "ANSWER: cannot determine"}))
    assert _users(sample) == [] and "ANSWER: cannot determine" in sample.output.completion


def test_derived_suites_get_room_for_long_trajectories_and_hand_written_suites_keep_theirs(condition_suite):
    derived = evalogy_probes(org="suite", k=1)
    assert (derived.message_limit, derived.time_limit) == (120, 1800)
    starter = evalogy_probes(org="toy", k=1)
    assert (starter.message_limit, starter.time_limit) == (40, 600)


def _with_attempts(log, n):
    template = log.samples[0]
    log.samples = []
    for i in range(n):
        sample = copy.deepcopy(template)
        sample.id, sample.epoch = f"q{i}", 1
        log.samples.append(sample)
    return log


@pytest.mark.parametrize("attempts, stalled, void", [(100, 1, False), (100, 2, True), (10, 1, True)])
def test_a_run_is_void_only_when_more_than_one_percent_of_attempts_ran_out_of_clock(stored_run, attempts, stalled, void):
    _, log, _ = stored_run()
    log = _with_attempts(log, attempts)
    for sample in log.samples[:stalled]:
        sample.limit = EvalSampleLimit(type="time", limit=1800)
    assert bool(void_diagnostics(log)) is void


def test_a_run_under_the_earlier_protocol_is_not_compared_with_one_under_this(stored_run):
    from evalogy.report.compare import compare_reports

    run, _, _ = stored_run()
    report, receipt = run.report(), run.receipt()
    older = {**report, "header": {**report["header"], "scorer_version": "det-derived-3"}}
    result = compare_reports(older, report, intervention="model", receipt_a=receipt, receipt_b=receipt)
    assert "scorer_version" in result["unexpected_dimensions"] and not result["compatible"]
