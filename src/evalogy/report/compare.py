"""Paired, compatibility-aware comparison of Evalogy report payloads."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any

from evalogy.report.stats import exact_mcnemar_p, paired_difference_ci

_DIMENSIONS = (
    "model", "org", "engine", "grader", "k", "scaffold", "seed", "harness",
    "scorer_version", "inspect_ai_version", "condition", "blueprint_sha256",
)
_INTERVENTIONS = {"model", "org", "engine", "grader", "k", "scaffold", "seed", "harness", "condition"}


def _outcomes(report: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for probe in report.get("probes", []):
        failed = {int(item["epoch"]): item for item in probe.get("failures", [])}
        for epoch in range(1, int(probe.get("epochs_total", 0)) + 1):
            key = f"{probe['probe_id']}::{epoch}"
            out[key] = {
                "passed": epoch not in failed,
                "probe_id": str(probe["probe_id"]),
                "epoch": epoch,
                "conflict_type": str(probe.get("conflict_type", "")),
                "failure": failed.get(epoch),
            }
    return out


def diagnose_report(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    counts: Counter[tuple[str, str]] = Counter()
    for probe in report.get("probes", []):
        if 0 < int(probe.get("epochs_passed", 0)) < int(probe.get("epochs_total", 0)):
            counts[("flaky_probe", str(probe["probe_id"]))] += 1
        for failure in probe.get("failures", []):
            if not failure.get("accuracy_ok", True):
                counts[("accuracy", str(probe["probe_id"]))] += 1
            if not failure.get("provenance_ok", True):
                counts[("provenance", str(probe["probe_id"]))] += 1
            if not failure.get("refusal_ok", True):
                counts[("refusal", str(probe["probe_id"]))] += 1
            if failure.get("answer_format_ok") is False:
                counts[("answer_format", str(probe["probe_id"]))] += 1
            for source in failure.get("missing", []):
                counts[("missing_source", str(source))] += 1
    return [
        {"kind": kind, "signature": signature, "count": count}
        for (kind, signature), count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]


def _categorize(outcomes_a: Mapping[str, dict[str, Any]],
                outcomes_b: Mapping[str, dict[str, Any]]) -> list[dict[str, Any]]:
    category_keys = sorted(
        {item["conflict_type"] for item in outcomes_a.values()} |
        {item["conflict_type"] for item in outcomes_b.values()}
    )
    categories = []
    for key in category_keys:
        arm_a = {k: value for k, value in outcomes_a.items() if value["conflict_type"] == key}
        arm_b = {k: value for k, value in outcomes_b.items() if value["conflict_type"] == key}
        categories.append({"key": key, **_compare_outcomes(arm_a, arm_b)})
    return categories


def _compare_outcomes(a: Mapping[str, dict[str, Any]], b: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    shared = sorted(a.keys() & b.keys())
    dropped = sorted(a.keys() ^ b.keys())
    a_wins = sum(1 for key in shared if a[key]["passed"] and not b[key]["passed"])
    b_wins = sum(1 for key in shared if b[key]["passed"] and not a[key]["passed"])
    both_pass = sum(1 for key in shared if a[key]["passed"] and b[key]["passed"])
    both_fail = len(shared) - a_wins - b_wins - both_pass
    return {
        "matched": len(shared),
        "a_wins": a_wins,
        "b_wins": b_wins,
        "both_pass": both_pass,
        "both_fail": both_fail,
        "discordant": a_wins + b_wins,
        "p_value": exact_mcnemar_p(a_wins, b_wins),
        "dropped": dropped,
    }


def _compare_questions(report_a: Mapping[str, Any], report_b: Mapping[str, Any]) -> dict[str, Any]:
    """One strict pass^k outcome per question and run, paired by question identifier."""
    def strict(report: Mapping[str, Any]) -> dict[str, bool]:
        return {str(p["probe_id"]): not p.get("failures") for p in report.get("probes", [])}

    a, b = strict(report_a), strict(report_b)
    counts = _compare_outcomes({k: {"passed": v} for k, v in a.items()}, {k: {"passed": v} for k, v in b.items()})
    n = counts["matched"]
    low, high = paired_difference_ci(counts["a_wins"], counts["b_wins"], n)
    pass_a = (counts["both_pass"] + counts["a_wins"]) / n if n else 0.0
    pass_b = (counts["both_pass"] + counts["b_wins"]) / n if n else 0.0
    return {**counts, "pass_k_a": pass_a, "pass_k_b": pass_b,
            "difference": (counts["b_wins"] - counts["a_wins"]) / n if n else 0.0, "ci_low": low, "ci_high": high}


def _protocol_header(report: Mapping[str, Any], receipt: Mapping[str, Any] | None) -> dict:
    header = dict(report["header"])
    protocol = (receipt or {}).get("protocol", {})
    if protocol.get("derivation"):
        header.update(condition=protocol.get("condition", "none"), blueprint_sha256=protocol["blueprint_sha256"],
                      rendered_ontology_sha256=protocol.get("rendered_ontology_sha256"))
    return header


def compare_reports(report_a: Mapping[str, Any], report_b: Mapping[str, Any],
                    *, intervention: str,
                    receipt_a: Mapping[str, Any] | None = None,
                    receipt_b: Mapping[str, Any] | None = None) -> dict[str, Any]:
    if intervention not in _INTERVENTIONS:
        raise ValueError(f"unknown intervention: {intervention}")
    header_a = _protocol_header(report_a, receipt_a)
    header_b = _protocol_header(report_b, receipt_b)
    changed = [name for name in _DIMENSIONS if header_a.get(name) != header_b.get(name)]
    blueprint_a = (receipt_a or {}).get("protocol", {}).get("blueprint_sha256")
    blueprint_b = (receipt_b or {}).get("protocol", {}).get("blueprint_sha256")
    if header_a.get("condition") == header_b.get("condition") == "ontology":
        if header_a.get("rendered_ontology_sha256") != header_b.get("rendered_ontology_sha256"):
            changed.append("rendered_ontology_sha256")
    if "blueprint_sha256" not in changed and blueprint_a and blueprint_b and blueprint_a != blueprint_b:
        changed.append("blueprint")
    unexpected = [name for name in changed if name != intervention]
    for header in (header_a, header_b):
        required = []
        if header.get("condition"):
            required.append("blueprint_sha256")
        if header.get("condition") == "ontology":
            required.append("rendered_ontology_sha256")
        for field in required:
            if not header.get(field) and field not in unexpected:
                unexpected.append(field)
    if intervention not in changed:
        unexpected.append(f"{intervention} did not change")

    outcomes_a, outcomes_b = _outcomes(report_a), _outcomes(report_b)
    overall = _compare_outcomes(outcomes_a, outcomes_b)
    categories = _categorize(outcomes_a, outcomes_b)

    return {
        "compatible": not unexpected,
        "intervention": intervention,
        "changed_dimensions": changed,
        "unexpected_dimensions": unexpected,
        "overall": overall,
        "questions": _compare_questions(report_a, report_b),
        "categories": categories,
        "diagnostics": {"a": diagnose_report(report_a), "b": diagnose_report(report_b)},
    }
