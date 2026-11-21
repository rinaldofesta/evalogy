"""Shared test wiring."""

from __future__ import annotations

import json
import os
from functools import partial
from shutil import copytree

import pytest
from tests.helpers.builder import PerfectBuilder, build_command, call, submission
from tests.helpers.functions import build_function_case
from tests.helpers.noise import borea_inputs
from tests.helpers.ontology import BOREA, DATED_BOREA, derive, invoke, read, success, write_ontology
from tests.helpers.restricted import build_stored_run

from evalogy.models import Blueprint
from evalogy.ontology import load_ontology
from evalogy.ontology.instances import CleanInstances, ConflictPlan


@pytest.fixture(scope="session", autouse=True)
def _isolated_evalogy_home(tmp_path_factory):
    """No test may read or write the user's real ~/.evalogy tree."""
    test_home = tmp_path_factory.mktemp("evalogy-home")
    previous = os.environ.get("EVALOGY_HOME")
    os.environ["EVALOGY_HOME"] = str(test_home)
    yield test_home
    if previous is None:
        os.environ.pop("EVALOGY_HOME", None)
    else:
        os.environ["EVALOGY_HOME"] = previous


@pytest.fixture(autouse=True)
def _no_real_eval(monkeypatch):
    """The suite is network-free by construction: no test may reach inspect_ai.eval.
    A test that forgets to inject `eval_fn` / `folder_eval_runner` fails here at once
    instead of starting a real eval in a background thread (which once held the
    process-wide eval lock for ten minutes while inspect retried an absent Ollama)."""
    def refuse(**_kwargs):
        raise AssertionError(
            "a test reached evalogy.runner._default_eval — inject eval_fn or folder_eval_runner"
        )
    monkeypatch.setattr("evalogy.runner._default_eval", refuse)


@pytest.fixture
def borea(tmp_path):
    return copytree(BOREA / "ontology", tmp_path / "ontology")


@pytest.fixture
def organisation(tmp_path):
    out = tmp_path / "organisation"
    result = success(invoke("generate", BOREA / "ontology", "--clean-instances", BOREA / "clean-instances.json",
                            "--conflict-plan", BOREA / "conflict-plan.json", "--out", out))
    return out, result["digests"]


@pytest.fixture
def derived(organisation, tmp_path):
    org, digests = organisation
    path = tmp_path / "suite.json"
    result = success(derive(BOREA / "ontology", org, path))
    return Blueprint.model_validate_json(path.read_bytes()), path, result


@pytest.fixture(params=["authored", 71, 22, 4])
def check_case(request, tmp_path):
    org = tmp_path / "org"
    args = (["--clean-instances", BOREA / "clean-instances.json", "--conflict-plan", BOREA / "conflict-plan.json"]
            if request.param == "authored" else ["--seed", request.param])
    success(invoke("generate", BOREA / "ontology", *args, "--out", org))
    path = tmp_path / "suite.json"
    success(derive(BOREA / "ontology", org, path))
    return Blueprint.model_validate_json(path.read_bytes()), org


@pytest.fixture
def stored_run(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("EVALOGY_HOME", str(home))
    return partial(build_stored_run, tmp_path, home)


@pytest.fixture
def dated_case(tmp_path, request):
    seed = getattr(request, "param", None)
    org, path = tmp_path / "org", tmp_path / "suite.json"
    args = (["--clean-instances", DATED_BOREA / "clean-instances.json", "--conflict-plan", DATED_BOREA / "conflict-plan.json"]
            if seed is None else ["--seed", seed])
    success(invoke("generate", DATED_BOREA / "ontology", *args, "--out", org))
    result = success(derive(DATED_BOREA / "ontology", org, path))
    return Blueprint.model_validate_json(path.read_bytes()), org, result["inventory"]


@pytest.fixture
def history_borea(tmp_path):
    ref = DATED_BOREA / "ontology"
    data = read(DATED_BOREA / "clean-instances.json")
    data["instances"]["E1"]["history"] = {"crm": {
        "engagement_day_rate_eur": [{"date": "2026-02-10", "value": 1050}, {"date": "2026-02-20", "value": 1150}],
        "engagement_status": [{"date": "2026-02-20", "value": "in_progress"}],
    }}
    data["instances"]["E3"]["history"] = {"erp": {"engagement_days_sold": [
        {"date": "2026-02-10", "value": 6},
    ]}}
    clean = tmp_path / "history.json"
    clean.write_text(json.dumps(data))
    org = tmp_path / "history"
    success(invoke("generate", ref, "--clean-instances", clean, "--conflict-plan",
                   DATED_BOREA / "conflict-plan.json", "--out", org))
    return ref, org


@pytest.fixture
def authority_ontology(tmp_path):
    sources = ["alpha", "beta", "gamma"]
    structure = {
        "sources": {**{s: {"kind": "records"} for s in sources}, "policy": {"kind": "documents"}},
        "object_types": {"asset": {"key_property": "asset_id"}},
        "properties": {"asset_id": {"owner": "asset", "value_type": "text", "sources": sources},
                       "asset_price": {"owner": "asset", "value_type": "money", "sources": sources}},
        "links": {},
    }
    log = {"public_sources": {}, "modelling_choices": [*sources, "policy", "asset", "asset_id", "asset_price", "R"]}
    ontology = write_ontology(tmp_path / "authority", structure, log)
    (ontology / "governance.json").write_text(json.dumps({
        "documents_source": "policy", "precedence_rules": {"R": {"scope": "all", "criterion": "declared_authority"}},
    }))
    return ontology


@pytest.fixture
def function_case(tmp_path):
    return partial(build_function_case, tmp_path)


@pytest.fixture
def action_inputs():
    data = load_ontology(DATED_BOREA / "ontology").model_dump(mode="json")
    clean = CleanInstances.model_validate_json((DATED_BOREA / "clean-instances.json").read_bytes())
    plan = ConflictPlan.model_validate_json((DATED_BOREA / "conflict-plan.json").read_bytes())
    return data, clean, plan


@pytest.fixture
def condition_suite(dated_case, tmp_path, monkeypatch):
    home = tmp_path / "home"
    suites = home / "suites"
    suites.mkdir(parents=True)
    (tmp_path / "suite.json").rename(suites / "suite.json")
    monkeypatch.setenv("EVALOGY_HOME", str(home))
    monkeypatch.setenv("EVALOGY_BLUEPRINT_DIR", str(suites))
    monkeypatch.setenv("EVALOGY_OUT", str(tmp_path / "compiled"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    return dated_case[0]


@pytest.fixture
def comparison_case(tmp_path, request):
    seed, level = getattr(request, "param", (None, 0))
    ref = DATED_BOREA / "ontology"
    org = tmp_path / "org"
    success(invoke("generate", ref, *borea_inputs(seed), "--noise", level, "--out", org))
    return ref, org, PerfectBuilder(ref, org), tmp_path / "built"


@pytest.fixture
def build_experiment(tmp_path, stored_run, monkeypatch):
    ref = DATED_BOREA / "ontology"
    org = tmp_path / "organisation"
    run, _, _ = stored_run("most_recent", fixture=DATED_BOREA)

    def execute(change=None, *, script=None, options=(), corpus_org=None):
        source = corpus_org or org
        if script is None:
            files = submission(ref, source, tmp_path / "submission", change)
            script = [call("submit", submission=files)]
        with monkeypatch.context() as patch:
            outcome = build_command(patch, tmp_path, source, script, *options)
        return outcome

    return run, ref, org, tmp_path / "output", execute
