"""Organisations in the API: list, prepare once, describe, launch run conditions, break down."""

from __future__ import annotations

import json

import pytest
from tests.test_api import _client, _folder_eval


def _runner_on(suites):
    """The fake runner, plus the suite identity a real task writes into its log."""
    def run(**kwargs):
        from inspect_ai.log import read_eval_log, write_eval_log

        from evalogy.api.receipts import suite_identity
        from evalogy.models import Blueprint

        log = _folder_eval(**kwargs)
        blueprint = Blueprint.model_validate(json.loads((suites / f"{kwargs['task_args']['org']}.json").read_bytes()))
        log = read_eval_log(log.location)
        log.eval.metadata = {**(log.eval.metadata or {}), "evalogy_suite": suite_identity(blueprint).model_dump()}
        write_eval_log(log, log.location)
        return log
    return run


@pytest.fixture(scope="module")
def prepared(tmp_path_factory, monkeypatch_module):
    tmp_path = tmp_path_factory.mktemp("org")
    monkeypatch_module.setenv("EVALOGY_HOME", str(tmp_path / "home"))
    client = _client(tmp_path, folder_eval_runner=_runner_on(tmp_path / "blueprints"))
    before = client.get("/api/catalog").json()["organisations"]
    response = client.post("/api/organisations/professional-services")
    return client, before, response


@pytest.fixture(scope="module")
def monkeypatch_module():
    with pytest.MonkeyPatch.context() as patch:
        yield patch


def test_an_authored_organisation_is_listed_before_it_is_prepared(prepared):
    _, before, _ = prepared
    assert [(o["name"], o["state"], o["questions"]) for o in before] == [("professional-services", "missing", 0)]


def test_preparing_derives_the_suite_without_a_model(prepared):
    _, _, response = prepared
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "ready"
    assert body["questions"] == 299
    assert body["levels"] == {"0": 85, "1": 190, "2": 24}
    assert len(body["families"]) == 12


def test_preparing_again_changes_nothing(prepared):
    client, _, first = prepared
    again = client.post("/api/organisations/professional-services")
    assert again.status_code == 200 and again.json() == first.json()


def test_the_detail_shows_three_layers_one_example_per_family_and_untested_elements(prepared):
    client, _, _ = prepared
    body = client.get("/api/organisations/professional-services").json()
    assert [layer["layer"] for layer in body["layers"]] == ["structure", "behaviour", "governance"]
    assert len(body["examples"]) == 12
    assert all(example["elements"] for example in body["examples"])
    elements = [e for layer in body["layers"] for g in layer["groups"] for e in g["elements"]]
    assert any(not e["tested"] for e in elements)


def test_an_unknown_organisation_is_not_found(prepared):
    client, _, _ = prepared
    assert client.get("/api/organisations/nope").status_code == 404
    assert client.get("/api/organisations/..").status_code == 404


def test_a_launch_starts_one_run_per_condition_with_one_launch_id(prepared):
    client, _, _ = prepared
    response = client.post("/api/runs", json={
        "model": "ollama/test", "suite": "professional-services", "k": 1, "conditions": ["none", "ontology"]})
    assert response.status_code == 200, response.text
    launch = response.json()["request"]["launch"]
    runs = sorted((r for r in client.get("/api/runs").json() if r["request"].get("launch") == launch),
                  key=lambda r: r["request"]["condition"])
    assert [run["request"]["condition"] for run in runs] == ["none", "ontology"]
    assert len({run["request"]["launch"] for run in runs}) == 1
    assert runs[1]["request"]["ontology"].endswith("professional-services/ontology")
    finished = [client.get(f"/api/runs/{run['id']}").json() for run in runs]
    assert [run["status"] for run in finished] == ["completed", "completed"]


def test_a_launch_refuses_a_condition_its_suite_cannot_run(prepared):
    client, _, _ = prepared
    response = client.post("/api/runs", json={
        "model": "ollama/test", "suite": "starter", "conditions": ["none", "ontology"]})
    assert response.status_code == 422


def test_a_launch_refuses_a_repeated_condition(prepared):
    client, _, _ = prepared
    response = client.post("/api/runs", json={
        "model": "ollama/test", "suite": "professional-services", "conditions": ["none", "none"]})
    assert response.status_code == 422


def test_a_run_on_an_organisation_breaks_down_by_family_and_level(prepared):
    client, _, _ = prepared
    run = client.post("/api/runs", json={
        "model": "ollama/test", "suite": "professional-services", "k": 1, "conditions": ["none"]}).json()
    body = client.get(f"/api/runs/{run['id']}").json()["breakdown"]
    assert body is not None
    families = body["families"]
    assert sum(row["questions"] for row in families) == len(body["probes"])
    assert {row["layer"] for row in families} <= {"structure", "behaviour", "governance"}


def test_a_historical_suite_run_has_no_breakdown(tmp_path):
    client = _client(tmp_path)
    run = client.post("/api/runs", json={"model": "ollama/test", "suite": "starter"}).json()
    assert client.get(f"/api/runs/{run['id']}").json()["breakdown"] is None

