"""Reproduce Borea's worked example and the two built ontology comparisons."""

import json
from collections import Counter
from datetime import date
from pathlib import Path

from generate_borea_builds import BOREA, REFERENCE, generate

from evalogy.models import Blueprint
from evalogy.ontology import load_ontology
from evalogy.ontology.levels import level, load_level_table
from evalogy.ontology.reduction import (
    reduce_ontology,
    remove_elements,
    restrict_suite,
    stale_ontology,
)

BUILDS = Path(__file__).parent / "fixtures/borea-builds"
QUESTIONS = {
    "Q1": "lookup_no_link.C1.client_account_owner",
    "Q2": "lookup_over_links.E3.engagement_client.client_account_owner",
    "Q3": "conflict_resolved.C1.client_payment_terms_days",
    "Q4": "conflict_unresolved.C1.client_billing_contact",
    "Q5": "conflict_resolved.E1.engagement_day_rate_eur.2026-06-30",
    "Q6": "conflict_resolved.E1.engagement_day_rate_eur.2026-07-01",
    "Q7": "permission_denied.consultant.E1.engagement_day_rate_eur",
    "Q8": "retired_property.E1.engagement_discount_pct",
    "Q9": "lookup_no_link.E1.engagement_discount_pct.2026-03-31",
    "Q10": "absent_value.C3.client_account_owner",
    "Q11": "function_result.C1.client_total_days_sold",
    "Q12": "action_performed.partner.E1.close_engagement",
    "Q13": "action_refused_precondition.partner.E2.close_engagement",
    "Q14": "action_refused_role.consultant.E3.close_engagement",
}


def measurements(work):
    from verify_paper import evalogy

    org = work / "organisation"
    evalogy(work, "ontology", "generate", REFERENCE, "--clean-instances", BOREA / "clean-instances.json",
            "--conflict-plan", BOREA / "conflict-plan.json", "--out", org)
    suite_path = work / "suite.json"
    report = evalogy(work, "ontology", "derive", REFERENCE, org, "--out", suite_path)
    suite = Blueprint.model_validate_json(suite_path.read_bytes())
    ontology = load_ontology(REFERENCE)
    documents = json.loads((org / "raw/documents/documents.json").read_bytes())
    values = {
        "borea.properties": len(ontology.structure.properties),
        "borea.handbook.documents": sum(doc["source"] == "handbook" for doc in documents),
        "borea.suite.total": len(suite.probes),
        "borea.suite.families": len(report["counts"]),
    }
    for n, count in report["counts_by_level"].items():
        values[f"borea.suite.level.{n}"] = count
    probes = {probe.probe_id: probe for probe in suite.probes}
    table = load_level_table()
    selected_levels = Counter()
    for question, probe_id in QUESTIONS.items():
        probe = probes[probe_id]
        if question not in ("Q1", "Q2", "Q9", "Q10"):
            answer = probe.expected_behavior.value
            if answer == "answer":
                answer = probe.expected_answer
            elif answer == "act":
                answer = probe.expected_action.model_dump()
            values[f"borea.{question}.answer"] = answer
        difficulty = level(probe, table)
        selected_levels[difficulty] += 1
        values[f"borea.{question}.level"] = difficulty
        if question in ("Q5", "Q9"):
            values[f"borea.{question}.date"] = str(probe.as_of)

    for n, count in selected_levels.items():
        values[f"borea.selected.level.{n}"] = count

    selected = set(QUESTIONS.values())
    reductions = {name: reduce_ontology(ontology, name) for name in
                  ("R1", "R3", "P2", "erp", "close_engagement", "engagement_client", "engagement")}
    for day in ("2026-05-01", "2026-03-01"):
        reductions[day] = stale_ontology(ontology, date.fromisoformat(day))
    for name, reduction in reductions.items():
        kept = {p.probe_id for p in restrict_suite(suite, reduction.coverage)}
        values[f"borea.table-vi.{name}.kept"] = sorted(selected & kept)

    regenerated = work / "builds"
    generate(org, regenerated)
    paths = {p.relative_to(root) for root in (regenerated, BUILDS) for p in root.rglob("*")}
    for path in sorted(paths):
        ready, fresh = BUILDS / path, regenerated / path
        if ready.is_dir() and fresh.is_dir():
            continue
        if not ready.is_file() or not fresh.is_file() or ready.read_bytes() != fresh.read_bytes():
            raise ValueError(f"Borea build differs: {path}")

    for variant in ("renamed", "changed-rule"):
        comparison = evalogy(work, "ontology", "compare", REFERENCE, org, regenerated / variant,
                             "--threshold", "1", "--margin", "0")
        elements = comparison["elements"]
        values[f"borea.{variant}.total"] = len(elements)
        values[f"borea.{variant}.found"] = sum(row["outcome"] == "found" for row in elements.values())
        if variant == "changed-rule":
            values["borea.changed-rule.aligned_different"] = sorted(
                name for name, row in elements.items() if row["outcome"] == "aligned_different")
            missing = frozenset(elements.keys() - set(comparison["coverage"]))
            reduced = remove_elements(ontology, missing)
            kept = restrict_suite(suite, reduced.coverage)
            values["borea.changed-rule.kept"] = sorted(p.probe_id for p in kept)
            values["borea.changed-rule.kept_count"] = len(kept)
    return values
