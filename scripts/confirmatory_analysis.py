"""The analysis of the confirmatory study (docs/confirmatory-preregistration.md).

    uv run --frozen python scripts/confirmatory_analysis.py study.json > results.json

study.json: {"k": 3, "seed": 0, "scorer_version": "det-derived-7", "minimum_organisations": 10,
"organisations": {"o01": {"suite": "<stored name>", "blueprint_sha256": "<digest>", "questions": 150}, ...},
"models": {"haiku": {"model": "anthropic/claude-haiku-5-5",
                     "runs": {"o01": {"none": "<id>", "ontology": "<id>", "text": "<id>"}, ...}}, ...}}.
The `text` run is optional. The organisation is the independent unit: the effect is the difference in strict
pass^k over all questions, and its p-value flips the sign of whole organisations.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from evalogy import paths

sys.path.insert(0, str(Path(__file__).parent))
from panel_analysis import (  # noqa: E402
    RELEVANT,
    SCENARIOS,
    _run_meta,
    bounded,
    check_runs,
    holm,
    outcomes,
)

ALPHA = 0.05
RULE_REFUSALS = frozenset({"permission_denied", "action_refused_role"})
Outcome = dict[str, bool | None]


def family_of(probe_id: str) -> str:
    return probe_id.partition(".")[0]


def without_causes(report: dict[str, Any], causes: Iterable[str]) -> dict[str, Any]:
    """The report as if failures with these causes had passed, for the sensitivity analyses."""
    ignored = set(causes)
    return {"probes": [{**p, "failures": [f for f in p["failures"] if f.get("failure_cause") not in ignored]}
                       for p in report["probes"]]}


def _signed_sums(values: list[int]) -> list[int]:
    sums = [0]
    for value in values:
        sums = [s + sign * value for s in sums for sign in (1, -1)]
    return sums


def sign_flip(net: list[int], sizes: list[int]) -> dict[str, float]:
    """Exact two-sided test over organisations, with the 95% interval that inverts it.

    With no effect, each organisation's net gain is as likely to have either sign, whatever the
    dependence between its questions. `net` holds gained minus lost questions per organisation."""
    if not net:
        raise ValueError("no organisation to compare")
    gains, weights = _signed_sums(net), _signed_sums(sizes)

    def p(shift: float) -> float:
        observed = abs(gains[0] - shift * weights[0]) - 1e-9
        return sum(abs(g - shift * w) >= observed for g, w in zip(gains, weights, strict=True)) / len(gains)

    centre = sum(net) / sum(sizes)

    def bound(direction: int) -> float:
        inside, outside = centre, centre + direction * 2.0
        if p(outside) > ALPHA:
            return max(-1.0, min(1.0, outside))
        for _ in range(40):
            middle = (inside + outside) / 2
            inside, outside = (middle, outside) if p(middle) > ALPHA else (inside, middle)
        return max(-1.0, min(1.0, inside))

    return {"difference": centre, "p": p(0.0), "ci_low": bound(-1), "ci_high": bound(1)}


def compare(before: dict[str, Outcome], after: dict[str, Outcome], *, exclude: frozenset[str] = frozenset()) -> dict[str, Any]:
    """The effect of `after` against `before`, with stopped attempts as failures and at both extremes."""
    if before.keys() != after.keys():
        raise ValueError("the two conditions do not cover the same organisations")
    kept = {org: tuple({q: v for q, v in arm[org].items() if family_of(q) not in exclude} for arm in (before, after))
            for org in sorted(before)}
    tables = {org: bounded(a, b) for org, (a, b) in kept.items()}
    result: dict[str, Any] = {}
    for scenario in SCENARIOS:
        rows = {org: table[scenario] for org, table in tables.items()}
        sizes = [r["n"] for r in rows.values()]
        gained, lost = sum(r["b_only"] for r in rows.values()), sum(r["a_only"] for r in rows.values())
        result[scenario] = {**sign_flip([r["b_only"] - r["a_only"] for r in rows.values()], sizes),
                            "organisations": len(rows), "questions": sum(sizes), "gained": gained, "lost": lost,
                            "per_organisation": {org: r["difference"] for org, r in rows.items()}}
    from evalogy.report.stats import exact_mcnemar_p

    result["mcnemar_p_pooled"] = exact_mcnemar_p(result["primary"]["lost"], result["primary"]["gained"])
    return result


def verdict(row: dict[str, float]) -> str:
    if row["p_holm"] < ALPHA and row["difference"] >= RELEVANT:
        return "relevant_benefit"
    if row["p_holm"] < ALPHA:
        return "benefit_below_bar" if row["difference"] > 0 else "harm"
    return "no_relevant_benefit" if row["ci_high"] < RELEVANT else "inconclusive"


def decide(results: dict[str, dict[str, Any]]) -> None:
    """Holm across the models of one question, taken again at each extreme for stopped attempts."""
    for scenario in SCENARIOS:
        adjusted = holm({m: r[scenario]["p"] for m, r in results.items()})
        for model, result in results.items():
            result[scenario]["p_holm"] = adjusted[model]
            result[scenario]["verdict"] = verdict(result[scenario])
    for result in results.values():
        result["verdict"] = result["primary"]["verdict"]
        result["robust_to_stops"] = len({result[s]["verdict"] for s in SCENARIOS}) == 1


def analyse(study: dict[str, Any], reports: dict[str, dict[str, Any]], meta: dict[str, dict[str, Any]]) -> dict[str, Any]:
    excluded: dict[str, dict[str, str]] = {}
    arms: dict[str, dict[str, dict[str, dict[str, Any]]]] = {}
    for model, entry in study["models"].items():
        excluded[model] = {}
        valid: dict[str, dict[str, dict[str, Any]]] = {}
        for org, expected in study["organisations"].items():
            ids = entry["runs"].get(org)
            if ids is None or not {"none", "ontology"} <= ids.keys():
                excluded[model][org] = "a run is missing"
                continue
            panel = {**{key: study[key] for key in ("k", "seed", "scorer_version")}, **expected,
                     "runs": {model: {**ids, "model": entry["model"]}}}
            problem = check_runs(panel, meta).get(model)
            if problem is None and "text" in ids:
                # The text run answers to the same checks as a run without help, bar its condition.
                relabelled = {ids["text"]: {**meta[ids["text"]], "condition": "none"}, ids["ontology"]: meta[ids["ontology"]]}
                text_panel = {**panel, "runs": {model: {"none": ids["text"], "ontology": ids["ontology"], "model": entry["model"]}}}
                problem = (f"text run has condition {meta[ids['text']]['condition']}" if meta[ids["text"]]["condition"] != "text"
                           else "text run did not use the reference ontology" if not meta[ids["text"]]["reference_ontology"]
                           else check_runs(text_panel, relabelled).get(model, "").replace("none run", "text run") or None)
            if problem:
                excluded[model][org] = problem
            else:
                valid[org] = {arm: reports[run] for arm, run in ids.items()}
        if len(valid) >= study["minimum_organisations"]:
            arms[model] = valid

    def outcome(model: str, arm: str, ignore: Iterable[str] = ()) -> dict[str, Outcome]:
        return {org: outcomes(without_causes(runs[arm], ignore)) for org, runs in arms[model].items()}

    primary = {m: compare(outcome(m, "none"), outcome(m, "ontology")) for m in arms}
    decide(primary)
    helped = [m for m, r in primary.items() if r["verdict"] == "relevant_benefit"]
    # The secondary questions are asked only of models whose primary benefit holds.
    outside = {m: compare(outcome(m, "none"), outcome(m, "ontology"), exclude=RULE_REFUSALS) for m in helped}
    decide(outside)
    with_text = [m for m in helped if all("text" in runs for runs in arms[m].values())]
    structure = {m: compare(outcome(m, "text"), outcome(m, "ontology")) for m in with_text}
    decide(structure)
    described = {
        m: {"outside_rule_refusals": compare(outcome(m, "none"), outcome(m, "ontology"), exclude=RULE_REFUSALS)["primary"],
            "without_evidence_requirement": compare(outcome(m, "none", ["missing_evidence"]), outcome(m, "ontology", ["missing_evidence"]))["primary"],
            "format_errors_forgiven": compare(outcome(m, "none", ["answer_not_exact"]), outcome(m, "ontology", ["answer_not_exact"]))["primary"]}
        for m in arms}
    shares = {m: {arm: max(meta[ids[arm]]["message_limit_share"] for org, ids in study["models"][m]["runs"].items() if org in arms[m])
                  for arm in ("none", "ontology")} for m in arms}
    return {"excluded": excluded, "not_evaluable": sorted(study["models"].keys() - arms.keys()), "primary": primary,
            "outside_rule_refusals": outside, "ontology_against_text": structure, "described_not_tested": described,
            "largest_message_limit_share": shares}


def main() -> None:
    study = json.loads(Path(sys.argv[1]).read_text())
    for org, expected in study["organisations"].items():
        data = (paths.suites_dir() / f"{expected['suite']}.json").read_bytes()
        if hashlib.sha256(data).hexdigest() != expected["blueprint_sha256"]:
            raise SystemExit(f"{org}: the stored suite is not the registered one (digest differs)")
        expected["probe_ids"] = [p["probe_id"] for p in json.loads(data)["probes"]]
        if len(expected["probe_ids"]) != expected["questions"]:
            raise SystemExit(f"{org}: the stored suite has {len(expected['probe_ids'])} questions, not {expected['questions']}")
    meta: dict[str, dict[str, Any]] = {}
    reports: dict[str, dict[str, Any]] = {}
    for run_id in sorted({i for m in study["models"].values() for ids in m["runs"].values() for i in ids.values()}):
        meta[run_id], report = _run_meta(run_id)
        if report is not None:
            reports[run_id] = report
    json.dump(analyse(study, reports, meta), sys.stdout, indent=2, sort_keys=True)


if __name__ == "__main__":
    main()
