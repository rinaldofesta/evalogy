"""The preregistered analysis of the professional-services panel (docs/panel-preregistration.md).

    uv run python scripts/panel_analysis.py panel.json > results.json

panel.json: {"suite": "professional-services", "blueprint_sha256": "<digest>", "questions": 299,
"k": 3, "seed": 0, "scorer_version": "det-derived-5", "reference": "sonnet",
"runs": {"haiku": {"model": "anthropic/claude-haiku-5-5", "none": "<id>", "ontology": "<id>"}, ...}}.
The question ids are read from the stored suite once its digest and size match. Runs are read from the Evalogy
home. A model whose runs do not match the panel is excluded with its reason; the rest go on.
"""

from __future__ import annotations

import json
import re
import sys
from math import comb, erfc, sqrt
from pathlib import Path
from typing import Any

from evalogy import paths
from evalogy.report.stats import exact_mcnemar_p, paired_difference_ci

ONE_SIDED_Z = 1.644854
MARGIN = 0.07
MIN_GAP = 0.14
RELEVANT = 0.05
_OBJECT = re.compile(r"^[A-Z][0-9]+$")


def outcomes(report: dict[str, Any]) -> dict[str, bool | None]:
    """Strict pass^k per question; None when a harness-stopped attempt leaves it undecided."""
    out: dict[str, bool | None] = {}
    for probe in report["probes"]:
        stopped = [f for f in probe["failures"] if f.get("failure_cause") in ("stopped_by_clock", "stopped_by_length")]
        real = [f for f in probe["failures"] if f not in stopped]
        out[probe["probe_id"]] = False if real else (None if stopped else True)
    return out


def paired(a: dict[str, bool | None], b: dict[str, bool | None], fill_a: bool, fill_b: bool) -> dict[str, Any]:
    if a.keys() != b.keys():
        raise ValueError("the two runs do not ask the same questions")
    keys = sorted(a)
    pa = {k: fill_a if a[k] is None else a[k] for k in keys}
    pb = {k: fill_b if b[k] is None else b[k] for k in keys}
    a_only = sum(pa[k] and not pb[k] for k in keys)
    b_only = sum(pb[k] and not pa[k] for k in keys)
    n = len(keys)
    low, high = paired_difference_ci(a_only, b_only, n)
    return {"n": n, "pass_a": sum(pa.values()) / n, "pass_b": sum(pb.values()) / n,
            "difference": (b_only - a_only) / n, "ci_low": low, "ci_high": high,
            "a_only": a_only, "b_only": b_only, "p": exact_mcnemar_p(a_only, b_only),
            "discordant": sorted(k for k in keys if pa[k] != pb[k])}


def bounded(a: dict[str, bool | None], b: dict[str, bool | None]) -> dict[str, Any]:
    """Primary (undecided = failed), and the two opposite extremes per arm."""
    return {"primary": paired(a, b, False, False), "favour_b": paired(a, b, False, True),
            "favour_a": paired(a, b, True, False)}


def holm(ps: dict[str, float]) -> dict[str, float]:
    ordered = sorted(ps.items(), key=lambda item: item[1])
    adjusted: dict[str, float] = {}
    running = 0.0
    for rank, (name, p) in enumerate(ordered):
        running = max(running, min(1.0, (len(ordered) - rank) * p))
        adjusted[name] = running
    return adjusted


def object_of(probe_id: str) -> str:
    return next((part for part in probe_id.split(".") if _OBJECT.match(part)), probe_id)


def object_sign_test(a: dict[str, bool | None], b: dict[str, bool | None]) -> dict[str, Any]:
    """Exact sign test over objects of the net discordance, a sensitivity check for dependence."""
    net: dict[str, int] = {}
    for key in a.keys() & b.keys():
        x, y = bool(a[key]), bool(b[key])
        if x != y:
            net[object_of(key)] = net.get(object_of(key), 0) + (1 if y else -1)
    up = sum(v > 0 for v in net.values())
    down = sum(v < 0 for v in net.values())
    n = up + down
    p = 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(min(up, down) + 1)) / 2 ** n)
    return {"objects_for_b": up, "objects_for_a": down, "objects_tied": sum(v == 0 for v in net.values()), "p": p}


def _one_sided_p(a_only: int, b_only: int, n: int, margin: float) -> float:
    """P-value of H0: difference (B minus A) <= -margin, Agresti-Min variance, one-sided."""
    a, b, total = a_only + 0.5, b_only + 0.5, n + 2
    centre = (b - a) / total
    se = sqrt(max(1e-12, (a + b) - (b - a) ** 2 / total)) / total
    return 0.5 * erfc((centre + margin) / se / sqrt(2))


def _fill(outcome: dict[str, bool | None], value: bool) -> dict[str, bool]:
    return {k: value if v is None else v for k, v in outcome.items()}


def noninferior(small_onto: dict[str, bool | None], large_none: dict[str, bool | None],
                small_none: dict[str, bool | None]) -> dict[str, Any]:
    """Small with the ontology against large without, judged at the extremes least favourable to
    the claim: undecided questions fail the small model and pass the large one."""
    if not small_onto.keys() == large_none.keys() == small_none.keys():
        raise ValueError("the runs do not ask the same questions")
    keys = sorted(small_onto)
    worst_small, worst_large = _fill(small_onto, False), _fill(large_none, True)
    # The gap must be real even when undecided questions narrow it most.
    gap = (sum(_fill(large_none, False)[k] for k in keys) - sum(_fill(small_none, True)[k] for k in keys)) / len(keys)
    result = paired({k: worst_large[k] for k in keys}, {k: worst_small[k] for k in keys}, False, False)
    low, _ = paired_difference_ci(result["a_only"], result["b_only"], result["n"], z=ONE_SIDED_Z)
    p = _one_sided_p(result["a_only"], result["b_only"], result["n"], MARGIN)
    return {"gap_without_help": gap, "eligible": gap >= MIN_GAP, "difference": result["difference"],
            "one_sided_lower": low, "p_noninferiority": p}


SCENARIOS = ("primary", "favour_a", "favour_b")


def check_runs(panel: dict[str, Any], meta: dict[str, dict[str, Any]]) -> dict[str, str]:
    """Models whose runs cannot enter the analysis, with the reason; the rest go on."""
    excluded = {}
    for model, ids in panel["runs"].items():
        for arm in ("none", "ontology"):
            info = meta[ids[arm]]
            problem = (
                f"{arm} run is {info['status']}" if info["status"] != "completed"
                else f"{arm} run has condition {info['condition']}" if info["condition"] != arm
                else f"{arm} run is model {info['model']}" if info["model"] != ids["model"]
                else f"{arm} run scored by {info['scorer_version']}" if info["scorer_version"] != panel["scorer_version"]
                else f"{arm} run has k={info['k']}" if info["k"] != panel["k"]
                else f"{arm} run has seed {info['seed']}" if info["seed"] != panel["seed"]
                else f"{arm} run is on {info['suite']}" if info["suite"] != panel["suite"]
                else f"{arm} run used another suite digest" if info["blueprint_sha256"] != panel["blueprint_sha256"]
                else f"{arm} run asked {len(info['probe_ids'])} questions, not the panel's"
                if info["probe_ids"] != set(panel["probe_ids"])
                else f"{arm} run did not use the reference ontology"
                if arm == "ontology" and not info["reference_ontology"]
                else None
            )
            if problem:
                excluded[model] = problem
                break
    return excluded


def analyse(panel: dict[str, Any], reports: dict[str, dict[str, Any]],
            meta: dict[str, dict[str, Any]]) -> dict[str, Any]:
    excluded = check_runs(panel, meta)
    runs = {m: ids for m, ids in panel["runs"].items() if m not in excluded}
    per_model: dict[str, dict[str, Any]] = {}
    for model, ids in runs.items():
        a, b = outcomes(reports[ids["none"]]), outcomes(reports[ids["ontology"]])
        per_model[model] = {**bounded(a, b), "objects": object_sign_test(a, b),
                            "message_limit_share": {arm: meta[ids[arm]]["message_limit_share"] for arm in ("none", "ontology")}}
    for scenario in SCENARIOS:
        adjusted = holm({m: r[scenario]["p"] for m, r in per_model.items()})
        for model, result in per_model.items():
            result[scenario]["p_holm"] = adjusted[model]
            result[scenario]["relevant_benefit"] = adjusted[model] < 0.05 and result[scenario]["difference"] >= RELEVANT
    for result in per_model.values():
        result["relevant_benefit"] = result["primary"]["relevant_benefit"]
        result["robust_to_stops"] = all(result[s]["relevant_benefit"] == result["primary"]["relevant_benefit"]
                                        for s in SCENARIOS)
        result["budget_bound"] = any(share > 0.01 for share in result["message_limit_share"].values())
    noninf: dict[str, dict[str, Any]] = {}
    reference = panel["reference"]
    if reference in runs:
        large_none = outcomes(reports[runs[reference]["none"]])
        for model, ids in runs.items():
            if model != reference:
                noninf[model] = noninferior(outcomes(reports[ids["ontology"]]), large_none, outcomes(reports[ids["none"]]))
                shares = [meta[ids["none"]]["message_limit_share"], meta[ids["ontology"]]["message_limit_share"],
                          meta[runs[reference]["none"]]["message_limit_share"]]
                noninf[model]["budget_bound"] = any(share > 0.01 for share in shares)
        adjusted = holm({m: r["p_noninferiority"] for m, r in noninf.items() if r["eligible"]})
        for model, result in noninf.items():
            result["p_holm"] = adjusted.get(model)
            result["noninferior"] = result["eligible"] and adjusted[model] < 0.05
    return {"excluded": excluded, "per_model": per_model, "noninferiority": noninf}


def _run_meta(run_id: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    from inspect_ai.log import read_eval_log

    directory = paths.runs_dir() / run_id
    record = json.loads((directory / "run.json").read_text())
    request = record["request"]
    info: dict[str, Any] = {"status": record["status"], "condition": request.get("condition"), "k": request["k"],
                            "suite": request["suite"], "model": request["model"], "seed": request["seed"],
                            "scorer_version": None, "blueprint_sha256": None, "probe_ids": set(),
                            "reference_ontology": False, "message_limit_share": 0.0}
    if record["status"] != "completed":
        return info, None
    report = json.loads((directory / "report.json").read_text())
    log = read_eval_log(str(next(directory.glob("*.eval"))))
    samples = log.samples or []
    protocol = (log.eval.metadata or {}).get("evalogy_condition") or {}
    info.update(scorer_version=report["header"].get("scorer_version"),
                blueprint_sha256=report["header"].get("blueprint_sha256"),
                probe_ids={p["probe_id"] for p in report["probes"]},
                reference_ontology=bool(protocol.get("reference_ontology")),
                message_limit_share=sum(1 for s in samples if s.limit and s.limit.type == "message") / max(1, len(samples)))
    return info, report


def main() -> None:
    import hashlib

    panel = json.loads(Path(sys.argv[1]).read_text())
    data = (paths.suites_dir() / f"{panel['suite']}.json").read_bytes()
    # The panel names the preregistered suite by digest and size; a stored suite that differs stops here.
    if hashlib.sha256(data).hexdigest() != panel["blueprint_sha256"]:
        raise SystemExit("the stored suite is not the preregistered one (digest differs)")
    panel["probe_ids"] = [p["probe_id"] for p in json.loads(data)["probes"]]
    if len(panel["probe_ids"]) != panel["questions"] or len(set(panel["probe_ids"])) != panel["questions"]:
        raise SystemExit(f"the stored suite has {len(panel['probe_ids'])} questions, not {panel['questions']}")
    meta, reports = {}, {}
    for run_id in {ids[arm] for ids in panel["runs"].values() for arm in ("none", "ontology")}:
        meta[run_id], report = _run_meta(run_id)
        if report is not None:
            reports[run_id] = report
    json.dump(analyse(panel, reports, meta), sys.stdout, indent=2, sort_keys=True)


if __name__ == "__main__":
    main()
