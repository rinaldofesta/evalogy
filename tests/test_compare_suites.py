import json
from pathlib import Path
from shutil import copytree
from zipfile import ZipFile

import pytest
from inspect_ai.log import EvalError, EvalSample, write_eval_log
from inspect_ai.model import ChatMessageAssistant, ChatMessageTool
from inspect_ai.tool import ToolCall
from tests.helpers.cli import cli, success
from tests.helpers.eval_log import _eval_log
from tests.helpers.ontology import BOREA, FAMILY, RESOLVED, UNRESOLVED, oracle_value, question_parts

from tessera.api.receipts import suite_identity
from tessera.evals.dataset import ProbeMeta, blueprint_to_dataset
from tessera.evals.scoring import score_attempt
from tessera.models import Blueprint
from tessera.report.compare import compare_report_sets, compare_reports
from tessera.store import RunStore

ONTOLOGY = BOREA / "ontology"
PAYMENT = "conflict_resolved.C1.client_payment_terms_days"
SCOPE = ("This measures the loss of detection over the reference suite, not what a suite written "
         "from the reduced ontology by other means would detect.")


def read_messages(rows, tool):
    messages = []
    for row in rows:
        call = ToolCall(id=row["id"], function=tool, arguments={"identifier": row["id"]})
        messages.extend([ChatMessageAssistant(content="", tool_calls=[call]),
                         ChatMessageTool(content=json.dumps(row), tool_call_id=call.id)])
    return messages


@pytest.fixture
def stored_run(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("TESSERA_HOME", str(home))
    store = RunStore(home)

    def build(agent="intermittent", seed=None, handwritten=False, old_causes=False, missing_source_version=None):
        org = tmp_path / "organisation"
        args = ["--clean-instances", BOREA / "clean-instances.json", "--conflict-plan", BOREA / "conflict-plan.json"]
        success("ontology", "generate", ONTOLOGY, *(args if seed is None else ["--seed", seed]), "--out", org)
        suite_file = home / "suites/borea.json"
        success("ontology", "derive", ONTOLOGY, org, "--out", suite_file)
        suite = Blueprint.model_validate_json(suite_file.read_bytes())
        if handwritten:
            suite.derivation = None
            for p in suite.probes:
                p.depends_on = None
            suite_file.write_text(suite.model_dump_json(by_alias=True))
        if missing_source_version is not None:
            suite.derivation.deriver_version = missing_source_version
            payment = next(p for p in suite.probes if p.probe_id == PAYMENT)
            payment.depends_on.remove("handbook")
            suite_file.write_text(suite.model_dump_json(by_alias=True))
        records = json.loads((org / "raw/records/records.json").read_bytes())
        rules = json.loads((ONTOLOGY / "governance.json").read_bytes())["precedence_rules"]
        messages = read_messages(records, "read_record")
        if agent != "no_document":
            documents = json.loads((org / "raw/documents/documents.json").read_bytes())
            messages += read_messages(documents, "read_document")

        samples = []
        for sample in blueprint_to_dataset(suite):
            meta = ProbeMeta(**sample.metadata)
            owner, name, label = question_parts(sample.input)
            key = owner + "_id"
            naming = "name" if owner == "client" else "title"
            identifier, = {r["fields"][key] for r in records if r["fields"].get(naming) == name}
            field = label.replace(" ", "_")
            rows = [r for r in records if r["fields"].get(key) == identifier and field in r["fields"]]
            values = {r["source"]: r["fields"][field] for r in rows}
            dates = {r["source"]: r["date"] for r in rows}
            value = rows[0]["fields"][field]
            if len(set(values.values())) > 1:
                value = oracle_value(owner, owner + "_" + field, values, dates, rules)
                if agent == "newest" or (agent == "never_refuse" and value is None):
                    value = max(rows, key=lambda row: row["date"])["fields"][field]
            for epoch in (1, 2):
                answer = "cannot determine" if value is None else str(value)
                if agent == "intermittent" and sample.id == PAYMENT and epoch == 1:
                    answer = "30"
                score = score_attempt(messages=messages, completion="ANSWER: " + answer, meta=meta, manifest={})
                if old_causes:
                    score.metadata.pop("failure_cause", None)
                samples.append(EvalSample(id=sample.id, input=sample.input, target=sample.target, epoch=epoch,
                                          messages=messages, metadata=sample.metadata, scores={"deterministic_reliability_scorer": score}))
        path = tmp_path / "scripted.eval"
        log = _eval_log(samples, judge="deterministic", epochs=2, grader=None, location=str(path))
        log.status = "success"
        log.eval.task_args["org"] = "borea"
        log.eval.metadata = {"tessera_suite": suite_identity(suite).model_dump()}
        write_eval_log(log, str(path))
        record = store.import_log(path)
        return record, log, suite_file
    return build


def reduce_cli(ref, *args, ontology=ONTOLOGY):
    return cli("ontology", "reduce", ref, ontology, *args, "--json")


def report(ref, *elements, bar=None, each=False):
    args = ["--each-element"] if each else [item for e in elements for item in ("--remove", e)]
    if bar is not None:
        args.extend(["--pass-bar", bar])
    result = reduce_cli(ref, *args, "--control-draws", 5, "--control-seed", 1)
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["ok"] and payload["measurement"] == SCOPE
    return {r["element"]: r for r in payload["removals"]}


def test_reference_matches_stored_report(stored_run):
    run, _, _ = stored_run()
    stored = success("report", run.id)
    overall = stored["report"]["overall"]
    assert stored["receipt"]["protocol"]["scorer_version"] == "det-derived-1"
    current = stored["report"]
    legacy = {**current, "header": {**current["header"], "model": "another-model", "scorer_version": "det-4"}}
    comparison = compare_reports(legacy, current, intervention="model")
    assert not comparison["compatible"] and comparison["unexpected_dimensions"] == ["scorer_version"]
    assert report(run.id, "R1")["R1"]["reference"] == {
        "pass_k_rate": overall["pass_k_rate"], "mean_rate": overall["mean_rate"], "label": stored["verdict"]["label"],
    }


@pytest.mark.parametrize(("second_a", "second_b", "compatible"), [
    ("det-derived-1", "det-derived-1", True),
    ("det-derived-1", "det-4", False),
    ("det-4", "det-4", False),
])
def test_only_one_scorer_version_can_contribute_to_a_pooled_comparison(second_a, second_b, compatible):
    a = {"header": {"model": "a", "scorer_version": "det-derived-1"}, "probes": []}
    b = {"header": {"model": "b", "scorer_version": "det-derived-1"}, "probes": []}
    result = compare_report_sets(
        [(1, a), (2, {**a, "header": {**a["header"], "scorer_version": second_a}})],
        [(1, b), (2, {**b, "header": {**b["header"], "scorer_version": second_b}})],
        intervention="model",
    )
    assert result["compatible"] is compatible
    assert result["unexpected_dimensions"] == ([] if compatible else ["scorer_version"])


def test_paired_rates_losses_control_and_flips(stored_run):
    run, _, _ = stored_run()
    (Path(run.dir) / "report.json").unlink()
    rows = report("latest", "R1", "chat", "crm", "handbook", bar=1)
    row = rows["R1"]
    assert row["reference"] == {"pass_k_rate": 5 / 6, "mean_rate": 11 / 12, "label": "inconsistent"}
    assert row["restricted"] == {"pass_k_rate": 1, "mean_rate": 1, "label": "reliable"}
    assert row["flips"] == {"label": True, "pass_bar": True}
    assert row["removed_elements"] == ["R1"]
    assert row["families"][RESOLVED]["excluded"] == {"count": 1, "ids": [PAYMENT]}
    assert row["families"][RESOLVED]["kept"] == {"count": 2, "ids": [
        "conflict_resolved.E1.engagement_day_rate_eur", "conflict_resolved.E3.engagement_day_rate_eur"]}
    assert row["detections_lost"] == {"failed_attempts": 1, "attempts": 2, "failed_probes": 1, "probes": 1,
                                      "by_cause": {"wrong_value": 1}}
    assert row["reference_detections"] == {**row["detections_lost"], "attempts": 12, "probes": 6}
    control = row["control"]["by_family"]
    assert control["informative"] is True and control["draws"] == 5
    # Of five draws among three resolved probes, only the first and fourth select C1.
    expected = {"min": 0, "median": 0, "max": 1, "count_at_least_target": 2, "share_at_least_target": 2 / 5}
    assert control["failed_attempts"] == control["failed_probes"] == expected
    assert rows["chat"]["excluded_count"] == 0
    assert rows["chat"]["restricted"] == row["reference"]
    assert rows["crm"]["restricted"] is None and rows["crm"]["evaluable"] is False
    assert rows["crm"]["flips"] == {"label": None, "pass_bar": None}
    assert report(run.id, "R1", bar=1)["R1"] == row
    assert report(run.id, "R1", bar=0)["R1"]["flips"] == {"label": True, "pass_bar": False}
    for element, loss, forms in [("chat", 0, ["by_family", "by_size"]), ("crm", 1, ["by_family", "by_size"]),
                                 ("handbook", 1, ["by_family"])]:
        for form in forms:
            forced = rows[element]["control"][form]
            assert forced["informative"] is False and forced["reason"]
            assert forced["draws"] == 1
            assert forced["failed_attempts"] == forced["failed_probes"] == {
                "min": loss, "median": loss, "max": loss, "count_at_least_target": 1, "share_at_least_target": 1}
    by_size = rows["handbook"]["control"]["by_size"]
    assert by_size["informative"] is True and by_size["draws"] == 5
    all_rows = report(run.id, each=True)
    elements = json.loads((ONTOLOGY / "public_source_log.json").read_bytes())["modelling_choices"]
    assert all_rows.keys() == set(elements) - {"client_id", "client_name", "engagement_id", "engagement_title"}
    assert all_rows["R1"]["flips"] == {"label": True}


def test_by_size_share_for_one_exclusion(stored_run):
    run, _, _ = stored_run()
    control = report(run.id, "R1")["R1"]["control"]["by_size"]
    # With seed 1 the five draws pick indices 0, 5, 4, 1, 2. Only probe 0 failed.
    assert control["informative"] is True and control["draws"] == 5
    assert control["failed_attempts"] == control["failed_probes"] == {
        "min": 0, "median": 0, "max": 1, "count_at_least_target": 1, "share_at_least_target": 1 / 5}


@pytest.mark.parametrize(("agent", "failed", "losses"), [
    ("newest", {"c-2.client_payment_terms_days", "c-1.client_billing_contact", "c-2.client_billing_contact"},
     {"R1": 1, "client_billing_contact": 2, "R2": 0}),
    ("never_refuse", {"c-1.client_billing_contact", "c-2.client_billing_contact"}, {"client_billing_contact": 2, "R1": 0}),
    ("no_document", {"c-1.client_payment_terms_days", "c-2.client_payment_terms_days",
                     "c-4.engagement_day_rate_eur", "c-5.engagement_day_rate_eur"}, {"R1": 2, "R2": 2, "client_billing_contact": 0}),
])
def test_single_fault_attribution(stored_run, agent, failed, losses):
    """Seed 10 has two ERP-first conflicts (one older ERP), two recency wins and two unresolved contacts.

    Newest fails on the older winner and both unresolved contacts. Never refusing fails only on the contacts.
    Omitting document reads loses every resolved conflict on evidence alone. An unrelated removal loses none.
    """
    run, log, _ = stored_run(agent, seed=10)
    failures = [s for s in log.samples if not next(iter(s.scores.values())).metadata["passed"]]
    assert {s.id.split(".", 1)[1] for s in failures} == failed
    rows = report(run.id, *losses)
    for element, count in losses.items():
        row = rows[element]
        assert row["reference_detections"]["failed_attempts"] == 2 * len(failed)
        lost = row["detections_lost"]
        assert (lost["failed_probes"], lost["failed_attempts"]) == (count, 2 * count)
        for form in ("by_family", "by_size"):
            control = row["control"][form]
            for statistic in ("min", "median", "max"):
                assert control["failed_attempts"][statistic] == 2 * control["failed_probes"][statistic]
        if agent == "no_document" and count:
            assert lost["by_cause"] == {"missing_evidence": 2 * count}


def test_text_output_and_read_only_store(stored_run):
    run, _, suite_file = stored_run()
    home = suite_file.parents[1]

    def contents():
        return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in home.rglob("*") if p.is_file()}

    before = contents()
    result = cli("ontology", "reduce", run.id, ONTOLOGY, "--remove", "crm", "--remove", "chat", "--remove", "R1",
                 "--control-draws", 5, "--control-seed", 1)
    assert result.exit_code == 0, result.output
    for phrase in [SCOPE, "not evaluable", "No probes excluded.", "By family", "By size", "1 draw",
                   "not informative", "2/5 (40.00%)", "1/5 (20.00%)"]:
        assert phrase in result.stdout
    assert contents() == before


@pytest.mark.parametrize("version", ["1", "2", "3"])
def test_missing_evidence_source_requires_deriving_again(stored_run, version):
    run, _, _ = stored_run(missing_source_version=version)
    result = reduce_cli(run.id, "--remove", "handbook", "--control-draws", 5, "--control-seed", 1)
    assert result.exit_code == 3, result.output
    assert "derive the suite again" in json.loads(result.stdout)["error"]["message"]


def test_stored_log_without_causes(stored_run):
    run, _, _ = stored_run(old_causes=True)
    row = report(run.id, "erp")["erp"]
    assert row["detections_lost"] == {"failed_attempts": 1, "attempts": 8, "failed_probes": 1, "probes": 4,
                                      "by_cause": {"unknown": 1}}
    assert row["families"][UNRESOLVED]["excluded"]["ids"] == ["conflict_unresolved.C1.client_billing_contact"]


@pytest.mark.parametrize(("fault", "message"), [
    ("missing", "missing outcome"), ("unknown", "unknown probe"), ("duplicate", "duplicate outcome"),
    ("out of range", "outside"), ("error", "missing outcome"), ("no score", "missing outcome"),
    ("task k", "epochs"), ("changed log", "log digest"), ("log identity", "log suite identity"),
    ("receipt k", "epochs"), ("receipt scorer", "scorer version"), ("mixed scorer", "scorer version"),
    ("legacy scorer", "scorer version"),
    ("suite", "suite digest"), ("ontology", "ontology digest"), ("handwritten", "derived suite"),
    ("organisation", "organisation digest"), ("running", "running"), ("failed", "failed"),
])
def test_integrity(stored_run, tmp_path, fault, message):
    run, log, suite_path = stored_run(handwritten=fault == "handwritten")
    directory = Path(run.dir)
    ontology = ONTOLOGY
    if fault == "duplicate":
        with ZipFile(directory / "log.eval", "a") as archive:
            entry = next(name for name in archive.namelist() if name.startswith("samples/") and name.endswith(".json"))
            archive.writestr("samples/duplicate.json", archive.read(entry))
    elif fault in {"missing", "unknown", "out of range", "error", "no score", "mixed scorer",
                   "task k", "changed log", "log identity"}:
        sample = log.samples[-1]
        if fault == "missing":
            log.samples.pop()
        elif fault == "unknown":
            sample.id = "foreign"
        elif fault == "out of range":
            sample.epoch = 3
        elif fault == "task k":
            log.eval.task_args["k"] = "3"
        elif fault == "changed log":
            sample.scores = log.samples[0].scores
        elif fault == "log identity":
            log.eval.metadata["tessera_suite"]["blueprint_sha256"] = "0" * 64
        elif fault == "error":
            sample.error = EvalError(message="failed", traceback="", traceback_ansi="")
        elif fault == "no score":
            sample.scores = {}
        else:
            next(iter(sample.scores.values())).metadata["scorer_version"] = "foreign"
        write_eval_log(log, str(directory / "log.eval"))
    elif fault in {"receipt k", "receipt scorer", "legacy scorer", "organisation"}:
        receipt = run.receipt()
        if fault == "organisation":
            receipt["protocol"]["derivation"]["organisation_digest"] = "0" * 64
        elif fault == "receipt k":
            receipt["protocol"]["epochs"] = 3
        else:
            receipt["protocol"]["scorer_version"] = "det-4" if fault == "legacy scorer" else "foreign"
        (directory / "receipt.json").write_text(json.dumps(receipt))
    elif fault == "suite":
        data = json.loads(suite_path.read_bytes())
        data["probes"][0]["question"] += " Changed?"
        suite_path.write_text(json.dumps(data))
    elif fault == "ontology":
        ontology = copytree(BOREA / "structure-only", tmp_path / "other")
    elif fault in {"running", "failed"}:
        (directory / "run.json").write_text(json.dumps({**run.data, "status": fault}))
    result = reduce_cli(run.id, "--remove", "R1", "--control-draws", 1, "--control-seed", 0, ontology=ontology)
    assert result.exit_code == 3, result.output
    error = json.loads(result.stdout)["error"]
    assert error["code"] == "spec_error" and message in error["message"]


@pytest.mark.parametrize(("args", "message"), [
    (["--each-element", "--remove", "R1", "--control-seed", 0, "--control-draws", 1], "exactly one"),
    (["--each-element", "--control-seed", 0], "--control-draws"),
    (["--each-element", "--control-draws", 1], "--control-seed"),
    (["--remove", "R1", "--control-seed", 0, "--control-draws", 0], "positive"),
    (["--remove", "R1", "--control-seed", 0, "--control-draws", -1], "positive"),
    (["--each-element", "--control-draws", 1, "--control-seed", 0, "--pass-bar", "nan"], "--pass-bar"),
])
def test_invalid_options(args, message):
    result = reduce_cli("latest", *args)
    assert result.exit_code == 3, result.output
    assert message in json.loads(result.stdout)["error"]["message"]


def test_control_draws_match_each_family():
    from random import Random

    from tessera.ontology.control import draw_control

    families = {FAMILY: ["a", "b", "c"], RESOLVED: ["d", "e"], UNRESOLVED: ["f"]}
    counts = {FAMILY: 2, RESOLVED: 1, UNRESOLVED: 0}
    rng = Random(33)
    for _ in range(100):
        selected = draw_control(families, counts, rng)
        assert len(selected) == len(set(selected)) == 3
        assert {f: len(set(ids).intersection(selected)) for f, ids in families.items()} == counts


def test_control_rejects_the_uneven_remainder():
    from random import Random

    from tessera.ontology.control import draw_control

    class Draws(Random):
        values = iter([1 - 2**-53, 0.0])

        def random(self):
            return next(self.values)

    assert draw_control({"lookup": ["a", "b", "c"]}, {"lookup": 1}, Draws()) == ["a"]
