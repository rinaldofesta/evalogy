"""The preregistered analysis of the professional-services panel (docs/panel-preregistration.md).

    uv run python scripts/panel_analysis.py panel.json > results.json

panel.json maps each model to its two run ids: {"haiku": {"none": "<id>", "ontology": "<id>"}, ...}
and names the large reference: {"reference": "sonnet", "runs": {...}}. Runs are read from the
Evalogy home. Nothing here looks at a run until both of a model's runs are complete.
"""

from __future__ import annotations

import json
import re
import sys
from math import comb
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
    keys = sorted(a.keys() & b.keys())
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


def noninferior(small_onto: dict[str, bool | None], large_none: dict[str, bool | None],
                small_none: dict[str, bool | None]) -> dict[str, Any]:
    keys = sorted(small_onto.keys() & large_none.keys() & small_none.keys())
    gap = (sum(bool(large_none[k]) for k in keys) - sum(bool(small_none[k]) for k in keys)) / len(keys)
    result = paired({k: large_none[k] for k in keys}, {k: small_onto[k] for k in keys}, False, False)
    low, _ = paired_difference_ci(result["a_only"], result["b_only"], result["n"], z=ONE_SIDED_Z)
    return {"gap_without_help": gap, "eligible": gap >= MIN_GAP, "difference": result["difference"],
            "one_sided_lower": low, "noninferior": gap >= MIN_GAP and low > -MARGIN,
            "p_superiority_two_sided": result["p"]}


def analyse(panel: dict[str, Any], reports: dict[str, dict[str, Any]]) -> dict[str, Any]:
    runs, reference = panel["runs"], panel["reference"]
    per_model = {}
    for model, ids in runs.items():
        a, b = outcomes(reports[ids["none"]]), outcomes(reports[ids["ontology"]])
        per_model[model] = {**bounded(a, b), "objects": object_sign_test(a, b)}
    adjusted = holm({m: r["primary"]["p"] for m, r in per_model.items()})
    for model, result in per_model.items():
        primary = result["primary"]
        result["p_holm"] = adjusted[model]
        result["relevant_benefit"] = adjusted[model] < 0.05 and primary["difference"] >= RELEVANT
        result["holds_both_ways"] = all(
            (result[side]["difference"] > 0) == (primary["difference"] > 0) for side in ("favour_a", "favour_b"))
    noninf = {}
    large_none = outcomes(reports[runs[reference]["none"]])
    for model, ids in runs.items():
        if model != reference:
            noninf[model] = noninferior(outcomes(reports[ids["ontology"]]), large_none, outcomes(reports[ids["none"]]))
    eligible = {m: r["p_superiority_two_sided"] for m, r in noninf.items() if r["eligible"]}
    for model, p in holm(eligible).items():
        noninf[model]["p_holm"] = p
    return {"per_model": per_model, "noninferiority": noninf}


def main() -> None:
    panel = json.loads(Path(sys.argv[1]).read_text())
    ids = {i for pair in panel["runs"].values() for i in pair.values()}
    reports = {}
    for run_id in ids:
        record = json.loads((paths.runs_dir() / run_id / "run.json").read_text())
        if record["status"] != "completed":
            raise SystemExit(f"run {run_id} is {record['status']}, not completed")
        reports[run_id] = json.loads((paths.runs_dir() / run_id / "report.json").read_text())
    json.dump(analyse(panel, reports), sys.stdout, indent=2, sort_keys=True)


if __name__ == "__main__":
    main()
