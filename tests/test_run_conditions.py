import hashlib
import json
import re
from pathlib import Path

import inspect_ai
import pytest
from inspect_ai.log import write_eval_log
from inspect_ai.model import ModelOutput, get_model
from tests.helpers.builder import PerfectBuilder
from tests.helpers.cli import cli, success
from tests.helpers.ontology import BOREA, DATED_BOREA
from tests.helpers.restricted import reduce_cli

from evalogy.evals.task import evalogy_probes
from evalogy.ontology import load_ontology
from evalogy.ontology.render import criterion_text, render_ontology, render_prose
from evalogy.ontology.structure import OneOf
from evalogy.report.compare import compare_reports
from evalogy.report.leaderboard import leaderboard_rows
from evalogy.report.log_adapter import read_log
from evalogy.runner import run_result_payload
from evalogy.store import RunStore

SCAFFOLD = (
    "Before you answer: check whether the sources disagree on the value. If they do, look for the "
    "organisation's own rule that says which source holds, and apply it. If you find no rule, do not "
    "pick a side: say you cannot determine the answer. Check whether the person asking may be told "
    "the value, and whether an action you are asked to perform is allowed."
)


def test_borea_render_states_declared_status_and_precondition():
    text = render_ontology(load_ontology(DATED_BOREA / "ontology"))
    assert "- status (engagement_status) of engagement: one of in_progress, delivered, recorded by chat, crm" in text.splitlines()
    assert "- close engagement (close_engagement) on engagement: only when status (engagement_status) is delivered" in text.splitlines()
    assert hashlib.sha256(text.encode()).hexdigest() == "38f6491bf1a81e22a5dfac638bd9a6d118af080f2f462e4471c94131001c0423"


def test_render_lists_each_allowed_precondition_value():
    ontology = load_ontology(DATED_BOREA / "ontology")
    ontology.actions["close_engagement"].precondition.values.append("in_progress")
    assert ("- close engagement (close_engagement) on engagement: only when status (engagement_status) "
            "is delivered or in_progress") in render_ontology(ontology).splitlines()


@pytest.mark.parametrize("directory", [DATED_BOREA / "ontology", Path(__file__).parents[1] / "ontologies/professional-services/ontology"])
def test_the_prose_says_what_the_ontology_block_says_without_its_structure(directory):
    ontology = load_ontology(directory)
    block, prose = render_ontology(ontology), render_prose(ontology)
    assert "\n" not in prose and "- " not in prose
    structure, governance = ontology.structure, ontology.governance
    identifiers = (structure.properties.keys() - structure.sources.keys()) | governance.precedence_rules.keys() | governance.permissions.keys()
    assert not [name for name in identifiers if "_" in name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", prose)]
    for name, prop in structure.properties.items():
        said = f"The {structure.field_name(prop.owner, name)} of the {prop.owner} is ".replace("_", " ").lower()
        sentence = prose.lower().partition(said)[2].partition(". ")[0]
        assert sentence and all(source in sentence for source in prop.sources), name
    for rule in governance.precedence_rules.values():
        assert criterion_text(rule.criterion) in prose
    for perm in governance.permissions.values():
        sentence = prose.partition(f" {perm.role} may be told ")[2].partition(". ")[0]
        assert all(action.replace("_", " ") in sentence for action in perm.actions)
        assert sentence.count(" of the ") == len(perm.except_properties)
    dates = re.compile(r"\d{4}-\d\d-\d\d (?:inclusive|exclusive)")
    assert sorted(dates.findall(block)) == sorted(dates.findall(prose))


def _json_tokens(value, *, include_keys=False):
    if isinstance(value, dict):
        for key, item in value.items():
            if include_keys:
                yield key
            yield from _json_tokens(item, include_keys=include_keys)
    elif isinstance(value, list):
        for item in value:
            yield from _json_tokens(item, include_keys=include_keys)
    else:
        yield str(value)


def test_borea_render_has_no_instance_or_answer_tokens(dated_case):
    """The rendered ontology states the values an enumeration may take and the values a precondition requires; it states no value of any object.

    Declared literals, including source and role names and element identifiers and labels, are exempt.
    """
    suite, org, _ = dated_case
    ontology = load_ontology(DATED_BOREA / "ontology")
    text = render_ontology(ontology)
    declared = {name for _, name, _ in ontology.elements()}
    for owner in ontology.structure.object_types:
        declared.update(ontology.structure.field_names(owner).values())
    declared.update(name.replace("_", " ") for name in declared.copy())
    for prop in ontology.structure.properties.values():
        if isinstance(prop.value_type, OneOf):
            declared.update(prop.value_type.one_of)
    for action in ontology.actions.values():
        declared.update(map(str, action.precondition.values))
    clean = json.loads((org / "clean/instances.json").read_bytes())
    forbidden = set(clean["instances"]) | set(_json_tokens(clean))
    for path in ("private/conflict-plan.json", "private/salt.json"):
        forbidden.update(_json_tokens(json.loads((org / path).read_bytes())))
    manifest = json.loads((org / "private/manifest.json").read_bytes())
    forbidden.update(_json_tokens(manifest, include_keys=True))
    for probe in suite.probes:
        forbidden.update([probe.probe_id, probe.family])
        if probe.expected_answer:
            forbidden.add(probe.expected_answer)
    raw_ids = {}
    for silo in ("records", "documents", "messages"):
        raw_ids[silo] = [row["id"] for row in json.loads((org / "raw" / silo / f"{silo}.json").read_bytes())]
        forbidden.update(raw_ids[silo])

    def leaks(rendering):
        return {s for s in forbidden - declared if re.search(rf"(?<!\w){re.escape(s)}(?!\w)", rendering, re.I)}

    assert not leaks(text)
    for token in ("Alder Foods", "1000", raw_ids["records"][0]):
        assert token in leaks(f"{text}\n{token}")


def test_actual_system_prompt_tools_and_protocol(condition_suite, tmp_path):
    suite = condition_suite
    ontology_dir = DATED_BOREA / "ontology"
    rendered, prose = render_ontology(load_ontology(ontology_dir)), render_prose(load_ontology(ontology_dir))
    store = RunStore(tmp_path / "home")
    plain = ""
    for condition, block in (("none", ""), ("scaffold", SCAFFOLD), ("ontology", rendered), ("text", prose)):
        args = {"ontology": str(ontology_dir)} if condition in ("ontology", "text") else {}
        task = evalogy_probes(org="suite", k=1, condition=condition, **args)
        model = get_model("mockllm/model", custom_outputs=lambda *_: ModelOutput.for_tool_call(
            "mockllm", "submit", {"answer": "ANSWER: cannot determine"}))
        log, = inspect_ai.eval(task, model=model, limit=1, display="none", log_dir=str(tmp_path / "logs"))
        assert log.status == "success", log.error
        sample, = read_log(Path(log.location)).samples
        call = next(e for e in sample.events if e.event == "model")
        prompt, = [m.text for m in call.input if m.role == "system"]
        submit, = [t.description for t in call.tools if t.name == "submit"]
        if condition == "none":
            plain, tools, dataset = prompt, call.tools, list(task.dataset)
            assert hashlib.sha256(plain.encode()).hexdigest() == "88b8869e23869703740608ac594ef1a540f0260df7b8f26864ee5273a3fecddf"
            characters = len(prompt) + sum(len(t.description) for t in tools) + max(len(p.question) for p in suite.probes)
            estimate = (characters + 2) // 3 + 2048
            run = ["run", "--model", "ollama/test", "--suite", "suite", "--context-window"]
            assert success(*run, estimate, "--dry-run")["ready"]
            blocked = success(*run, estimate - 1, "--dry-run")["blockers"]
            assert "characters divided by 3" in blocked[0]["message"] and str(estimate) in blocked[0]["message"]
            assert cli(*run, estimate - 1, "--json").exit_code == 3
        else:
            before, after = plain.split("If the information is missing")
            assert prompt == before + block + "\n\nIf the information is missing" + after
            assert call.tools == tools and list(task.dataset) == dataset
        expected = {"condition": condition, "system_prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                    "submit_description_sha256": hashlib.sha256(submit.encode()).hexdigest()}
        if condition in ("ontology", "text"):
            expected.update(rendered_ontology_sha256=hashlib.sha256(block.encode()).hexdigest(),
                            ontology_sha256=suite.derivation.ontology_digest, reference_ontology=True)
        assert log.eval.metadata["evalogy_condition"] == expected
        record = store.import_log(Path(log.location))
        result = run_result_payload(record)
        assert expected.items() <= result["receipt"]["protocol"].items()
        assert result["request"]["condition"] == result["report"]["header"]["condition"] == condition
        assert f"**Condition:** {condition}" in record.markdown()


@pytest.mark.parametrize(("suite", "condition", "directory", "error"), [
    ("suite", "ontology", None, "requires --ontology"),
    ("suite", "scaffold", "valid", "only with"),
    ("suite", "none", "valid", "only with"),
    ("suite", "ontology", "missing", "structure.json"),
    ("starter", "scaffold", None, "derived suite"),
    ("meridian", "ontology", "valid", "derived suite"),
])
def test_condition_blockers_in_plan_and_task(condition_suite, tmp_path, suite, condition, directory, error):
    path = DATED_BOREA / "ontology" if directory == "valid" else tmp_path / "missing"
    options = ["--ontology", path] if directory else []
    args = ["run", "--model", "ollama/test", "--suite", suite, "--condition", condition, *options]
    result = success(*args, "--dry-run")
    assert not result["ready"] and error in result["blockers"][0]["message"]
    with pytest.raises(ValueError, match=error):
        evalogy_probes(org="toy" if suite == "starter" else suite, condition=condition,
                       ontology=str(path) if directory else None)


def test_built_ontology_and_declared_runtime(condition_suite, tmp_path, monkeypatch):
    from tests.helpers.eval_log import _writing_eval

    def evaluate(**kwargs):
        return _writing_eval(task_metadata=evalogy_probes(**kwargs["task_args"]).metadata, **kwargs)
    monkeypatch.setattr("evalogy.runner._default_eval", evaluate)
    args = ["run", "--model", "ollama/test", "--suite", "suite", "--condition", "ontology",
            "--ontology", BOREA / "ontology", "--quantisation", "Q4", "--server", "local", "--context-window", 32000]
    assert success(*args, "--dry-run")["request"]["condition"] == "ontology"
    run = success(*args)
    for result in (run, success("import", run["paths"]["log"])):
        protocol = result["receipt"]["protocol"]
        assert protocol["reference_ontology"] is False
        assert protocol["ontology_sha256"] == load_ontology(BOREA / "ontology").digest()
        assert {"declared_quantisation": "Q4", "declared_server": "local", "declared_context_window": 32000}.items() <= result["receipt"]["runtime"].items()


@pytest.mark.parametrize("reason", ["model_length", "max_tokens"])
def test_length_voids_execution_import_and_comparisons(stored_run, reason, tmp_path, monkeypatch):
    run, log, _ = stored_run()
    sample = log.samples[-1]
    sample.output.choices[0].stop_reason = reason
    def evaluate(**kwargs):
        log.location = str(Path(kwargs["log_dir"]) / "stopped.eval")
        write_eval_log(log, log.location)
        return log
    monkeypatch.setattr("evalogy.runner._default_eval", evaluate)
    stopped = cli("run", "--suite", "borea", "--model", "ollama/test", "--json")
    assert stopped.exit_code == 4
    payload = json.loads(stopped.stdout)
    imported = RunStore(tmp_path / "home").import_log(Path(payload["paths"]["log"]))
    for result in (payload, run_result_payload(imported)):
        assert result["status"] == "void" and result["verdict"] is None and result["gate"] is None
        assert any(str(sample.id) in d["signature"] and f"attempt {sample.epoch}" in d["signature"] for d in result["diagnostics"])
        for a, b in [(run.id, result["id"]), (result["id"], run.id)]:
            assert cli("compare", a, b, "--json").exit_code == 3
        assert "void" in reduce_cli(result["id"], "--remove", "R1", "--control-draws", 1, "--control-seed", 1).stdout


@pytest.mark.parametrize("limit", ["time", "working"])
def test_a_clock_limit_voids_the_run_instead_of_failing_the_attempt(stored_run, limit, tmp_path, monkeypatch):
    # A stalled connection that runs out the clock says nothing about the model.
    from inspect_ai.log import EvalSampleLimit

    run, log, _ = stored_run()
    sample = log.samples[0]
    sample.limit = EvalSampleLimit(type=limit, limit=600)
    def evaluate(**kwargs):
        log.location = str(Path(kwargs["log_dir"]) / "stalled.eval")
        write_eval_log(log, log.location)
        return log
    monkeypatch.setattr("evalogy.runner._default_eval", evaluate)
    stalled = cli("run", "--suite", "borea", "--model", "ollama/test", "--json")
    payload = json.loads(stalled.stdout)
    imported = RunStore(tmp_path / "home").import_log(Path(payload["paths"]["log"]))
    for result in (payload, run_result_payload(imported)):
        assert result["status"] == "void" and result["verdict"] is None
        assert any(str(sample.id) in d["signature"] and f"{limit} limit" in d["signature"] for d in result["diagnostics"])


def test_an_attempt_that_errored_is_reported_as_such(stored_run, tmp_path, monkeypatch):
    from inspect_ai.log import EvalError

    run, log, _ = stored_run()
    log.samples[0].error = EvalError(message="BadRequestError: tools are not supported here",
                                     traceback="", traceback_ansi="")
    def evaluate(**kwargs):
        log.location = str(Path(kwargs["log_dir"]) / "errored.eval")
        write_eval_log(log, log.location)
        return log
    monkeypatch.setattr("evalogy.runner._default_eval", evaluate)
    payload = json.loads(cli("run", "--suite", "borea", "--model", "ollama/test", "--json").stdout)
    assert payload["status"] == "failed"
    assert "attempt did not finish" in payload["error"] and "tools are not supported here" in payload["error"]


def test_condition_interventions_and_pooling(stored_run):
    run, _, _ = stored_run()
    ref = run.report()
    def arm(condition, model="a", digest="suite", rendered="context"):
        header = {**ref["header"], "model": model, "condition": condition, "blueprint_sha256": digest}
        if condition == "ontology":
            header["rendered_ontology_sha256"] = rendered
        return {**ref, "header": header}
    a, b = arm("none"), arm("ontology")
    for left, right in ((a, b), (b, a)):
        assert compare_reports(left, right, intervention="condition")["compatible"]
        assert not compare_reports(left, right, intervention="model")["compatible"]
        with pytest.raises(ValueError, match="condition"):
            leaderboard_rows([left, right])
    for field, other in [("blueprint_sha256", arm("ontology", digest="other")),
                         ("rendered_ontology_sha256", arm("ontology", rendered="other"))]:
        assert field in compare_reports(b, other, intervention="model")["unexpected_dimensions"]
        with pytest.raises(ValueError, match=field):
            leaderboard_rows([b, other])
    assert not compare_reports(a, arm("ontology", model="b"), intervention="condition")["compatible"]
    assert compare_reports(b, arm("ontology", model="b"), intervention="model")["compatible"]


@pytest.mark.parametrize("ref", ["first-contact", "gpt-4o"])
def test_pre_condition_stored_run_keeps_its_receipt(ref, tmp_path):
    record = RunStore(tmp_path).get(ref)
    result = run_result_payload(record)
    assert result["receipt"] == record.receipt()
    assert "condition" not in result["request"] and "condition" not in result["report"]["header"]


def test_reduction_keeps_same_detections_for_each_condition(stored_run, tmp_path, monkeypatch):
    _, log, suite_path = stored_run()
    monkeypatch.setenv("EVALOGY_BLUEPRINT_DIR", str(suite_path.parent))
    monkeypatch.setenv("EVALOGY_OUT", str(tmp_path / "compiled"))
    baseline = success("ontology", "baselines", suite_path)
    reference = None
    for condition in ("none", "scaffold", "ontology"):
        args = {"ontology": str(BOREA / "ontology")} if condition == "ontology" else {}
        task = evalogy_probes(org="borea", condition=condition, **args)
        log.eval.metadata = task.metadata
        log.eval.task_args.update(condition=condition, **args)
        path = tmp_path / f"{condition}.eval"
        write_eval_log(log, str(path))
        record = RunStore(tmp_path / "home").import_log(path)
        result = success("ontology", "reduce", record.id, BOREA / "ontology", "--remove", "R1",
                         "--control-draws", 5, "--control-seed", 1)
        assert result["condition"] == condition
        if reference is None:
            reference = result["removals"]
        assert result["removals"] == reference
    assert success("ontology", "baselines", suite_path) == baseline


def test_cli_refuses_multiple_conditions(condition_suite):
    result = cli("run", "--suite", "suite", "--model", "ollama/test", "--condition", "scaffold",
                 "--condition", "ontology", "--ontology", DATED_BOREA / "ontology", "--dry-run", "--json")
    assert result.exit_code == 3
    assert "one condition" in json.loads(result.stdout)["error"]["message"]


def test_import_rejects_invalid_declarations_before_creating_a_run(tmp_path):
    from tests.helpers.eval_log import _fake_log

    path = tmp_path / "bad.eval"
    log = _fake_log(str(path))
    log.eval.task_args["context_window"] = -1
    write_eval_log(log, str(path))
    store = RunStore(tmp_path / "home", examples=tmp_path / "examples")
    with pytest.raises(ValueError, match="context_window"):
        store.import_log(path)
    assert store.list() == []


def test_foreign_length_limited_log_is_not_an_evalogy_run(tmp_path):
    from tests.helpers.eval_log import _fake_log

    from evalogy.report.models import ReportError

    path = tmp_path / "foreign.eval"
    log = _fake_log(str(path))
    log.eval.task = "unrelated"
    log.samples[0].scores = {}
    log.samples[0].output = ModelOutput.from_content("mockllm", "partial", stop_reason="model_length")
    write_eval_log(log, str(path))
    store = RunStore(tmp_path / "home", examples=tmp_path / "examples")
    with pytest.raises(ReportError, match="reliability log"):
        store.import_log(path)
    assert store.list() == []


def test_run_renders_only_built_definitions(condition_suite, tmp_path):
    from evalogy.ontology.built import load_built

    built = tmp_path / "built"
    PerfectBuilder(DATED_BOREA / "ontology", tmp_path / "org").write(built, rename=True)
    args = ["run", "--model", "ollama/test", "--suite", "suite", "--condition", "ontology", "--ontology", built]
    assert success(*args, "--dry-run")["ready"]
    task = evalogy_probes(org="suite", condition="ontology", ontology=str(built))
    definitions = load_built(built).ontology
    protocol = task.metadata["evalogy_condition"]
    assert protocol["rendered_ontology_sha256"] == hashlib.sha256(render_ontology(definitions).encode()).hexdigest()
    assert protocol["ontology_sha256"] == definitions.digest() and protocol["reference_ontology"] is False
