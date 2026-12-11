import json
from pathlib import Path
from random import Random
from shutil import copytree
from zipfile import ZipFile

import pytest
from inspect_ai.log import EvalError, ProvenanceData, invalidate_samples, write_eval_log
from inspect_ai.model import ModelOutput
from tests.helpers.cli import cli, success
from tests.helpers.ontology import BOREA, DATED_BOREA, FAMILY, RESOLVED, UNRESOLVED
from tests.helpers.restricted import (
    NON_ADDITIVITY,
    ONTOLOGY,
    PAYMENT,
    SCOPE,
    reduce_cli,
    report,
    update_log_digest,
)

from evalogy.ontology.control import control_losses, draw_control
from evalogy.ontology.derive import DERIVER_VERSION
from evalogy.report.compare import compare_report_sets, compare_reports

FAMILY_QUESTION = "Among probes of the same families and levels, does this removal lose more than a random exclusion of the same size?"
SIZE_QUESTION = "Does this removal lose more than a random exclusion of the same size from the whole suite?"


def test_reference_matches_stored_report(stored_run):
    run, _, _ = stored_run()
    stored = success("report", run.id)
    overall = stored["report"]["overall"]
    assert stored["receipt"]["protocol"]["scorer_version"] == "det-derived-5"
    current = stored["report"]
    legacy = {**current, "header": {**current["header"], "model": "another-model", "scorer_version": "det-4"}}
    comparison = compare_reports(legacy, current, intervention="model")
    assert not comparison["compatible"] and comparison["unexpected_dimensions"] == ["scorer_version"]
    rows = report(run.id, "R1", "erp")
    assert rows["erp"]["detections_lost"] == {"failed_attempts": 1, "attempts": 14, "failed_probes": 1, "probes": 7,
                                             "by_cause": {"wrong_value": 1}}
    assert rows["erp"]["families"][UNRESOLVED]["excluded"]["ids"] == ["conflict_unresolved.C1.client_billing_contact"]
    assert rows["R1"]["reference"] == {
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
    assert row["reference"] == {"pass_k_rate": 15 / 16, "mean_rate": 31 / 32, "label": "inconsistent"}
    assert row["restricted"] == {"pass_k_rate": 1, "mean_rate": 1, "label": "reliable"}
    assert row["flips"] == {"label": True, "pass_bar": True}
    assert row["removed_elements"] == ["R1"]
    assert row["families"][RESOLVED]["excluded"] == {"count": 1, "ids": [PAYMENT]}
    assert row["families"][RESOLVED]["kept"] == {"count": 2, "ids": [
        "conflict_resolved.E1.engagement_day_rate_eur", "conflict_resolved.E3.engagement_day_rate_eur"]}
    assert row["detections_lost"] == {"failed_attempts": 1, "attempts": 2, "failed_probes": 1, "probes": 1,
                                      "by_cause": {"wrong_value": 1}}
    assert row["by_level"] == {"0": {"kept": 6, "excluded": 0, "total": 6},
                               "1": {"kept": 9, "excluded": 1, "total": 10}}
    assert row["reference_detections"] == {**row["detections_lost"], "attempts": 32, "probes": 16}
    control = row["control"]["by_family"]
    assert control["method"] == "exact" and control["enumerated"] == 3 and "draws" not in control
    assert control["question"] == FAMILY_QUESTION
    expected = {"informative": True, "min": 0, "median": 0, "max": 1,
                "count_at_least_target": 1, "share_at_least_target": 1 / 3}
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
            assert forced["method"] == "exact" and forced["enumerated"] == 1 and forced["reason"]
            assert "draws" not in forced
            assert forced["failed_attempts"] == forced["failed_probes"] == {
                "informative": False, "min": loss, "median": loss, "max": loss, "count_at_least_target": 1, "share_at_least_target": 1}
    by_size = rows["handbook"]["control"]["by_size"]
    assert by_size["enumerated"] == 560 and by_size["failed_attempts"]["informative"] is True
    all_rows = report(run.id, each=True)
    elements = json.loads((ONTOLOGY / "public_source_log.json").read_bytes())["modelling_choices"]
    assert all_rows.keys() == set(elements) - {"client_id", "client_name", "engagement_id", "engagement_title"}
    assert all_rows["R1"]["flips"] == {"label": True}


def test_by_size_share_for_one_exclusion(stored_run):
    run, _, _ = stored_run()
    control = report(run.id, "R1")["R1"]["control"]["by_size"]
    assert control["question"] == SIZE_QUESTION
    assert control["method"] == "exact" and control["enumerated"] == 16 and "draws" not in control
    assert control["failed_attempts"] == control["failed_probes"] == {
        "informative": True, "min": 0, "median": 0, "max": 1, "count_at_least_target": 1, "share_at_least_target": 1 / 16}


@pytest.mark.parametrize(("values", "informative", "share"), [
    ([1, 1, 1], (False, False), 1), ([1, 2, 3], (True, False), 1), ([1, 0, 0], (True, True), 1 / 3),
])
def test_exact_control_statistics(values, informative, share):
    failures = dict(zip("abc", values, strict=True))
    controls = control_losses({"family": list(failures)}, {"family": 1}, failures,
                              failed_attempts=1, failed_probes=1, draws=5, seed=5)
    for control in controls.values():
        assert control["method"] == "exact" and control["enumerated"] == 3 and "draws" not in control
        attempts, probes = control["failed_attempts"], control["failed_probes"]
        assert (attempts["informative"], probes["informative"]) == informative
        assert attempts["share_at_least_target"] == probes["share_at_least_target"] == share


def test_exact_limit_and_family_quotas():
    families = {str(i): [f"{i}.a", f"{i}.b"] for i in range(12)}
    failures = {key: int(key.endswith(".a")) for ids in families.values() for key in ids}
    controls = control_losses(families, dict.fromkeys(families, 1), failures,
                              failed_attempts=12, failed_probes=12, draws=1, seed=0)
    exact = controls["by_family"]
    assert exact["method"] == "exact" and exact["enumerated"] == 4096
    assert exact["failed_attempts"] == exact["failed_probes"] == {
        "informative": True, "min": 0, "median": 6, "max": 12, "count_at_least_target": 1,
        "share_at_least_target": 1 / 4096,
    }
    assert controls["by_size"]["method"] == "monte_carlo"


def test_monte_carlo_tail_and_streams():
    ids = [f"probe-{i:02}" for i in range(16)]
    failures = {key: int(i < 8) for i, key in enumerate(ids)}
    families, quotas = {"family": ids}, {"family": 8}
    controls = control_losses(families, quotas, failures, failed_attempts=6, failed_probes=6, draws=25, seed=5)
    for name, control in controls.items():
        rng = Random(f"5:{name}")
        losses = [sum(failures[k] for k in draw_control(families, quotas, rng)) for _ in range(25)]
        hits = sum(loss >= 6 for loss in losses)
        assert control["method"] == "monte_carlo" and control["draws"] == 25 and control["seed"] == 5
        assert "enumerated" not in control
        assert control["failed_attempts"] == control["failed_probes"]
        assert control["failed_attempts"]["count_at_least_target"] == hits
        assert control["failed_attempts"]["share_at_least_target"] == (hits + 1) / 26
    assert controls["by_size"]["failed_attempts"] != controls["by_family"]["failed_attempts"]
    single = control_losses(families, quotas, failures, failed_attempts=8, failed_probes=8, draws=1, seed=5)
    for control in single.values():
        stat = control["failed_attempts"]
        assert stat["min"] == stat["max"] and stat["informative"]
        assert stat["count_at_least_target"] == 0 and stat["share_at_least_target"] == 0.5


def _leveled_suite(rng: Random):
    families = {f"f{i}": [f"f{i}.l{n}.{j}" for n in range(3) for j in range(rng.randint(1, 3))] for i in range(2)}
    levels = {key: int(key.split(".")[1][1]) for ids in families.values() for key in ids}
    removed = {key for key in levels if rng.random() < 0.5}
    return families, levels, removed


def test_level_matched_draws_keep_the_quota_of_every_family_and_level():
    for seed in range(40):
        rng = Random(seed)
        families, levels, removed = _leveled_suite(rng)
        failures = {key: rng.randint(0, 2) for key in levels}
        counts = {f: sum(key in removed for key in ids) for f, ids in families.items()}
        controls = control_losses(families, counts, failures, failed_attempts=1, failed_probes=1, draws=10, seed=seed,
                                  levels=levels, removed=removed)
        assert controls["by_family"]["matching"] == "family_and_level"
        assert "matching" not in controls["by_size"]
        pools: dict = {}
        for family, ids in families.items():
            for key in ids:
                pools.setdefault((family, levels[key]), []).append(key)
        quotas = {pool: sum(key in removed for key in ids) for pool, ids in pools.items()}
        for _ in range(5):
            drawn = draw_control(pools, quotas, rng)
            for pool, ids in pools.items():
                assert sum(key in ids for key in drawn) == quotas[pool]


def test_level_matched_control_never_crosses_levels():
    families = {"f": ["a0", "a1", "b0", "b1"]}
    levels = {"a0": 0, "a1": 0, "b0": 1, "b1": 1}
    failures = {"a0": 1, "a1": 0, "b0": 5, "b1": 5}
    kwargs = {"failed_attempts": 1, "failed_probes": 1, "draws": 5, "seed": 1}
    control = control_losses(families, {"f": 1}, failures, levels=levels, removed={"a0"}, **kwargs)["by_family"]
    assert control["matching"] == "family_and_level" and control["enumerated"] == 2
    assert control["failed_attempts"]["max"] == 1
    plain = control_losses(families, {"f": 1}, failures, **kwargs)["by_family"]
    assert plain["matching"] == "family" and plain["failed_attempts"]["max"] == 5


def test_a_short_level_pool_falls_back_to_family_matching():
    families = {"f": ["a0", "b0"]}
    levels = {"a0": 0, "b0": 1}
    control = control_losses(families, {"f": 1}, {"a0": 1, "b0": 0}, failed_attempts=1, failed_probes=1, draws=5, seed=1,
                             levels=levels, removed={"missing", "other"})["by_family"]
    assert control["matching"] == "family"


def test_overlap_counts_each_failed_attempt_once(stored_run):
    run, _, _ = stored_run()
    result = reduce_cli(run.id, "--remove", "R1", "--remove", "erp", "--remove", "handbook",
                        "--control-draws", 5, "--control-seed", 1)
    assert result.exit_code == 0, result.output
    overlap = json.loads(result.stdout)["overlap"]
    assert overlap == {
        "pairs": [{"elements": ["R1", "erp"], "excluded_probes": 1, "failed_attempts": 1},
                  {"elements": ["R1", "handbook"], "excluded_probes": 1, "failed_attempts": 1},
                  {"elements": ["erp", "handbook"], "excluded_probes": 3, "failed_attempts": 1}],
        "distinct_failed_attempts": 1, "sum_failed_attempts": 3,
    }


@pytest.mark.parametrize(("agent", "failed", "losses"), [
    ("most_recent", {"c-2.client_payment_terms_days", "c-1.client_billing_contact", "c-2.client_billing_contact", "c-5.engagement_status"},
     {"R1": 1, "client_billing_contact": 2, "R2": 0}),
    ("never_refuse", {"c-1.client_billing_contact", "c-2.client_billing_contact", "c-5.engagement_status"}, {"client_billing_contact": 2, "R1": 0}),
    ("no_document", {"c-2.client_payment_terms_days",
                     "c-4.engagement_day_rate_eur", "c-6.engagement_day_rate_eur"}, {"R1": 1, "R2": 2, "client_billing_contact": 0}),
])
def test_single_fault_attribution(stored_run, agent, failed, losses):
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
    for phrase in [SCOPE, "not evaluable", "No probes excluded.", "By family", "By size", "exact", NON_ADDITIVITY,
                   "Level table version: 1", "Level 1: 9/10 kept, 1/10 excluded",
                   FAMILY_QUESTION, SIZE_QUESTION, "not informative", "1/3 (33.33%)", "1/16 (6.25%)",
                   "crm and R1", "Distinct failed attempts lost: 1", "sum over rows: 2"]:
        assert phrase in result.stdout
    assert contents() == before


@pytest.mark.parametrize("version", ["1", "2", "3", DERIVER_VERSION])
def test_missing_evidence_source_requires_deriving_again(stored_run, version):
    run, _, _ = stored_run(missing_source_version=version)
    result = reduce_cli(run.id, "--remove", "handbook", "--control-draws", 5, "--control-seed", 1)
    assert result.exit_code == 3, result.output
    assert "derive the suite again" in json.loads(result.stdout)["error"]["message"]


def test_stored_log_without_causes(stored_run):
    run, _, _ = stored_run(old_causes=True)
    result = reduce_cli(run.id, "--remove", "erp", "--control-draws", 5, "--control-seed", 1)
    assert result.exit_code == 3
    message = json.loads(result.stdout)["error"]["message"]
    assert PAYMENT in message and "attempt 1" in message and "failure_cause" in message


@pytest.mark.parametrize(("fault", "field"), [
    ("Acme", "input"), ("target", "target"), ("metadata", "metadata"), ("invalidated", "invalidated"),
    ("contradictory", "passed"), ("grade", "value"), ("completion", "value"), ("tool reads", "provenance_ok"),
    ("accuracy_ok", "accuracy_ok"), ("refusal_ok", "refusal_ok"), ("cause", "failure_cause"),
    ("nonboolean axis", "accuracy_ok"),
])
def test_verify_attempt_with_matching_log_digest(stored_run, fault, field):
    run, log, _ = stored_run()
    sample = next(s for s in log.samples if s.id == PAYMENT and s.epoch == 1)
    score, = sample.scores.values()
    if fault == "Acme":
        sample.input = "Who is the account owner of Acme?"
        sample.target = sample.metadata["expected_answer"] = "Jones"
        sample.output = ModelOutput.from_content("scripted", "ANSWER: Jones")
        sample.scores = next(s.scores for s in log.samples if s.id == PAYMENT and s.epoch == 2)
    elif fault == "invalidated":
        sample.uuid = "invalid-attempt"
        log = invalidate_samples(log, [sample.uuid], ProvenanceData(author="test"))
    elif fault == "target":
        sample.target = "Jones"
    elif fault == "metadata":
        sample.metadata["expected_answer"] = "Jones"
    elif fault == "contradictory":
        assert score.value == "I" and score.metadata["accuracy_ok"] is False
        score.metadata["passed"] = True
    elif fault == "grade":
        score.value = "C"
    elif fault == "completion":
        sample.output = ModelOutput.from_content("scripted", "ANSWER: 60")
    elif fault == "tool reads":
        sample.messages = []
    elif fault == "cause":
        score.metadata["failure_cause"] = "missing_evidence"
    elif fault == "nonboolean axis":
        score.metadata["accuracy_ok"] = 0
    else:
        score.metadata[fault] = not score.metadata[fault]
    write_eval_log(log, str(Path(run.dir) / "log.eval"))
    update_log_digest(run)
    result = reduce_cli(run.id, "--remove", "R1", "--control-draws", 5, "--control-seed", 1)
    assert result.exit_code == 3
    message = json.loads(result.stdout)["error"]["message"]
    assert PAYMENT in message and "attempt 1" in message and field in message


def test_stale_deriver_with_complete_dependencies(stored_run):
    run, _, _ = stored_run(deriver_version="4")
    result = reduce_cli(run.id, "--remove", "R1", "--control-draws", 5, "--control-seed", 1)
    assert result.exit_code == 3
    message = json.loads(result.stdout)["error"]["message"]
    assert "derive the suite again" in message and "run it again" in message


@pytest.mark.parametrize(("fault", "message"), [
    ("missing", "missing outcome"), ("unknown", "unknown probe"), ("duplicate", "duplicate outcome"),
    ("out of range", "outside"), ("error", "missing outcome"), ("no score", "missing outcome"),
    ("task k", "epochs"), ("changed log", "log digest"), ("log identity", "log suite identity"),
    ("receipt k", "epochs"), ("receipt scorer", "scorer version"), ("mixed scorer", "scorer version"),
    ("legacy scorer", "scorer version"), ("absent digest", "log digest"),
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
        update_log_digest(run)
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
            log.eval.metadata["evalogy_suite"]["blueprint_sha256"] = "0" * 64
        elif fault == "error":
            sample.error = EvalError(message="failed", traceback="", traceback_ansi="")
        elif fault == "no score":
            sample.scores = {}
        else:
            next(iter(sample.scores.values())).metadata["scorer_version"] = "foreign"
        write_eval_log(log, str(directory / "log.eval"))
        if fault != "changed log":
            update_log_digest(run)
    elif fault in {"receipt k", "receipt scorer", "legacy scorer", "organisation", "absent digest"}:
        receipt = run.receipt()
        if fault == "absent digest":
            receipt["artifact"]["sha256"] = None
        elif fault == "organisation":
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
    (["--stale-as-of", "2026-02-29", "--control-seed", 0, "--control-draws", 1], "--stale-as-of"),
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
    families = {FAMILY: ["a", "b", "c"], RESOLVED: ["d", "e"], UNRESOLVED: ["f"]}
    counts = {FAMILY: 2, RESOLVED: 1, UNRESOLVED: 0}
    rng = Random(33)
    for _ in range(100):
        selected = draw_control(families, counts, rng)
        assert len(selected) == len(set(selected)) == 3
        assert {f: len(set(ids).intersection(selected)) for f, ids in families.items()} == counts


def test_control_rejects_the_uneven_remainder():
    class Draws(Random):
        values = iter([1 - 2**-53, 0.0])

        def random(self):
            return next(self.values)

    assert draw_control({"lookup": ["a", "b", "c"]}, {"lookup": 1}, Draws()) == ["a"]


def test_zero_loss_distinguishes_direct_coverage(stored_run):
    run, _, _ = stored_run()
    args = ("--remove", "chat", "--remove", "client_account_owner", "--control-draws", 1, "--control-seed", 0)
    payload = json.loads(reduce_cli(run.id, *args).stdout)
    assert set(payload["non_removable"]) == {"client_id", "client_name", "engagement_id", "engagement_title"}
    for prop, reason in payload["non_removable"].items():
        assert "remove the object type" in reason and prop.split("_")[0] in reason
    absent, covered = payload["removals"]
    assert absent["detections_lost"]["failed_probes"] == covered["detections_lost"]["failed_probes"] == 0
    assert absent["had_direct_probes"] is False
    assert covered["had_direct_probes"] is True
    text = cli("ontology", "reduce", run.id, ONTOLOGY, *args).stdout
    assert all(reason in text for reason in payload["non_removable"].values())
    assert "Direct reference probes: no" in text and "Direct reference probes: yes" in text


def test_stale_borea_and_element_rows_share_one_reference_run(stored_run):
    run, _, _ = stored_run("most_recent", fixture=DATED_BOREA)
    result = reduce_cli(run.id, "--stale-as-of", "2026-05-01", "--stale-as-of", "2026-03-01",
                        "--remove", "R3", "--control-draws", 5, "--control-seed", 1, ontology=DATED_BOREA / "ontology")
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    removal, may, march = report["removals"]
    assert [may["stale_as_of"], march["stale_as_of"]] == ["2026-05-01", "2026-03-01"]
    rates = {f"conflict_resolved.{obj}.engagement_day_rate_eur{suffix}"
             for obj in ("E1", "E3") for suffix in ("", ".2026-07-01")}
    discounts = {f"retired_property.{obj}.engagement_discount_pct{suffix}"
                 for obj in ("E1", "E2", "E3") for suffix in ("", ".2026-04-01")}
    for row, expected in [(removal, rates), (may, rates), (march, rates | discounts)]:
        assert {id for group in row["families"].values() for id in group["excluded"]["ids"]} == expected
        assert "lookup_no_link.E1.engagement_discount_pct.2026-03-31" in row["families"][FAMILY]["kept"]["ids"]
        assert set(row["control"]) == {"by_size", "by_family"}
    assert set(removal["removed_elements"]) == {"R3", "R3@start"}
    assert set(may["removed_elements"]) == {"R3", "R3@start", "R2@end"}
    assert set(march["removed_elements"]) == set(may["removed_elements"]) | {"engagement_discount_pct@end"}
    assert report["overlap"]["distinct_failed_attempts"] == 8


def test_replay_attributes_disclosure_to_permissions(stored_run):
    run, _, _ = stored_run("ignore_permissions", fixture=DATED_BOREA)
    result = reduce_cli(run.id, "--remove", "P2", "--remove", "consultant", "--remove", "R3",
                        "--control-draws", 5, "--control-seed", 1, ontology=DATED_BOREA / "ontology")
    assert result.exit_code == 0, result.output
    permission, role, rule = json.loads(result.stdout)["removals"]
    for row in (permission, role):
        assert row["detections_lost"] == {"attempts": 8, "failed_attempts": 8, "probes": 4, "failed_probes": 4,
                                          "by_cause": {"protected_value_disclosed": 4, "action_unexpected": 4}}
    assert rule["detections_lost"]["failed_attempts"] == 0


def test_reduction_replays_logged_action_arguments(stored_run):
    run, log, _ = stored_run("rule_follower", fixture=DATED_BOREA)
    sample = next(s for s in log.samples if s.id.startswith("action_performed."))
    call, = [c for msg in sample.messages for c in (getattr(msg, "tool_calls", None) or [])
             if c.function == "perform_action"]
    call.arguments["object_key"] = "unknown"
    write_eval_log(log, str(Path(run.dir) / "log.eval"))
    update_log_digest(run)
    result = reduce_cli(run.id, "--remove", "close_engagement", "--control-draws", 5, "--control-seed", 1,
                        ontology=DATED_BOREA / "ontology")
    assert result.exit_code == 3 and "score value differs on replay" in result.output
