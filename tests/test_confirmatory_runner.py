"""The launcher of the confirmatory study, on invented runs: caps, relaunches, pauses and resuming."""

import json
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "research/confirmatory-2027-01"))
import run_study  # noqa: E402


def _registration(orgs=4, cap=100.0):
    return {"k": 3, "seed": 0, "scorer_version": "s", "minimum_organisations": 2,
            "models": {"m": {"model": "p/m", "cap_usd": cap, "expected_run_usd": 1.0, "billing_factor": 1.0}},
            "organisations": {f"o{i}": {"suite": f"s{i}", "blueprint_sha256": "d", "questions": 1, "commitment": "c"} for i in range(orgs)}}


def _runner(tmp_path, outcome, **options):
    calls = []

    def launch(name, org, condition):
        calls.append((org, condition))
        return {"run": f"r{len(calls)}", "usd": 1.0, "valid": True, "refused": False, "interrupted": False, **outcome(org, condition, len(calls))}
    return run_study.Runner(_registration(**options), tmp_path / "state.jsonl", launch), calls


def test_each_condition_goes_first_equally_often():
    assert Counter(run_study.order(org, 0)[0] for org in range(12)) == {"none": 4, "ontology": 4, "text": 4}
    assert all(sorted(run_study.order(org, model)) == ["none", "ontology", "text"] for org in range(3) for model in range(4))


def test_every_cell_runs_once_and_a_second_start_adds_nothing(tmp_path):
    runner, calls = _runner(tmp_path, lambda *a: {})
    assert runner.model("m") == "m: all runs launched"
    assert Counter(calls) == {(f"o{i}", c): 1 for i in range(4) for c in run_study.CONDITIONS}
    again, more = _runner(tmp_path, lambda *a: {})
    again.model("m")
    assert more == [] and again.study() == runner.study()


def test_a_void_run_is_relaunched_once_only(tmp_path):
    runner, calls = _runner(tmp_path, lambda org, condition, n: {"valid": (org, condition) != ("o1", "text")})
    runner.model("m")
    assert Counter(calls)["o1", "text"] == 2 and len(calls) == 13


def test_the_cap_is_never_passed(tmp_path):
    runner, calls = _runner(tmp_path, lambda *a: {}, cap=5.5)
    assert "leaves no room" in runner.model("m")
    assert len(calls) == 5 and runner.spent("m") <= 5.5


def test_a_refused_key_pauses_the_model_without_using_up_the_launches(tmp_path):
    runner, calls = _runner(tmp_path, lambda *a: {"valid": False, "refused": True, "usd": 0.0})
    assert "refuses the calls" in runner.model("m")
    assert len(calls) <= run_study.ORGANISATIONS_AT_ONCE
    resumed, later = _runner(tmp_path, lambda *a: {})
    resumed.model("m")
    assert len(later) == 12


def test_an_interrupted_run_is_launched_again_and_does_not_count(tmp_path):
    runner, calls = _runner(tmp_path, lambda org, condition, n: {"valid": n > 3, "interrupted": n <= 3, "run": None if n <= 3 else f"r{n}"}, orgs=1)
    assert runner.model("m") == "m: all runs launched"
    assert len(calls) == 6 and runner.spent("m") == 6 and len(runner.study()["models"]["m"]["runs"]["o0"]) == 3


def test_a_cell_that_is_always_interrupted_pauses_the_model(tmp_path):
    runner, calls = _runner(tmp_path, lambda *a: {"valid": False, "interrupted": True, "run": None}, orgs=1)
    assert "interrupted 5 times" in runner.model("m") and len(calls) == 5


def test_a_command_is_stopped_when_the_network_goes_and_not_before(monkeypatch):
    monkeypatch.setattr(run_study, "POLL_SECONDS", 0.05)
    states = iter([True, False, True])
    monkeypatch.setattr(run_study, "online", lambda host: next(states, False))
    started = run_study.time.monotonic()
    assert run_study.supervise(["sleep", "30"], "host") is False
    assert run_study.time.monotonic() - started < 10
    monkeypatch.setattr(run_study, "online", lambda host: True)
    assert run_study.supervise(["true"], "host") is True


@pytest.mark.parametrize(("message", "refused"), [("Error code: 401 - expired", True), ("402 insufficient credits", True),
                                                  ("Your credit balance is too low", True), 
                                                  ("400 You have reached your specified API usage limits.", True), ("timed out after 1401 s", False), ("503", False)])
def test_only_key_and_credit_errors_count_as_refusals(message, refused):
    assert bool(run_study.REFUSED.search(message)) is refused


def test_the_check_reads_a_run_whose_first_call_was_refused(tmp_path, monkeypatch):
    import inspect_ai
    import pilot_check
    from inspect_ai.dataset import Sample
    from inspect_ai.solver import solver

    @solver
    def refused():
        async def solve(state, generate):
            raise RuntimeError("Error code: 401 - API key expired")
        return solve

    folder = tmp_path / "run"
    folder.mkdir()
    inspect_ai.eval(inspect_ai.Task(dataset=[Sample("q", id="a")], solver=refused()), model="mockllm/model", display="none", log_dir=str(folder))
    (folder / "run.json").write_text(json.dumps({"status": "failed", "request": {"model": "mockllm/model"}}))
    monkeypatch.setattr(pilot_check.paths, "runs_dir", lambda: tmp_path)
    result = pilot_check.check("run")
    assert result["valid"] is False and result["usd"] == 0


def test_the_registration_matches_the_code():
    from evalogy.evals.scoring import DERIVED_SCORER_VERSION
    from evalogy.ontology import load_ontology
    from evalogy.ontology.render import render_ontology, render_prose

    registration = json.loads((run_study.HERE / "registration.json").read_text())
    if registration["scorer_version"] != DERIVED_SCORER_VERSION:
        pytest.skip("the scorer has moved on since the study was registered")
    ontology = load_ontology(run_study.ONTOLOGY)
    assert registration["ontology_digest"] == ontology.digest()
    sha = run_study.hashlib.sha256
    assert registration["rendered_sha256"] == {"ontology": sha(render_ontology(ontology).encode()).hexdigest(),
                                               "text": sha(render_prose(ontology).encode()).hexdigest()}
    assert len(registration["organisations"]) == 12 and sum(m["cap_usd"] for m in registration["models"].values()) == 280
