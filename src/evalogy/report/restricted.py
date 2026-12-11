"""Compare coverages against the same complete run of a reference suite."""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from io import BytesIO
from itertools import combinations
from pathlib import Path

from evalogy.api.receipts import suite_identity
from evalogy.catalog import BUILTIN_SUITES
from evalogy.contract import ReceiptProtocol
from evalogy.evals.scoring import DERIVED_SCORER_VERSION
from evalogy.models import Blueprint, Derivation
from evalogy.ontology.build_corpus import read_corpus_files
from evalogy.ontology.build_outcome import BuildOutcome
from evalogy.ontology.built import load_built
from evalogy.ontology.comparison import check_thresholds, compare_ontologies
from evalogy.ontology.control import control_losses
from evalogy.ontology.derive import DERIVER_VERSION
from evalogy.ontology.formats import files_digest
from evalogy.ontology.levels import level, load_level_table
from evalogy.ontology.organisation import verify_organisation
from evalogy.ontology.reduction import (
    ReducedOntology,
    coverage_on,
    non_removable_elements,
    reduce_ontology,
    remove_elements,
    restrict_suite,
    stale_ontology,
)
from evalogy.ontology.structure import Ontology
from evalogy.orgs import get_blueprint
from evalogy.report.aggregate import overall_mean_rate, overall_pass_k_rate, reduce_by_probe
from evalogy.report.log_adapter import eval_log_to_records, read_log
from evalogy.report.models import ProbeEpoch, ProbeReliability
from evalogy.store import RunRecord
from evalogy.verdict import verdict_label

MEASUREMENT = ("This measures the loss of detection over the reference suite, not what a suite written "
               "from the reduced ontology by other means would detect.")

NON_ADDITIVITY = "Rows for different removals are not additive because one failed attempt can be lost by several removals."


@dataclass(frozen=True)
class BuildRestriction:
    directory: Path
    organisation: Path
    threshold: Fraction
    margin: Fraction

    def project(self, ontology: Ontology, derivation: Derivation) -> tuple[dict, ReducedOntology | None]:
        outcome = BuildOutcome.load(self.directory)
        corpus = read_corpus_files(self.organisation / "raw")
        org = verify_organisation(ontology, self.organisation, corpus=corpus)
        if org.digest != derivation.organisation_digest:
            raise ValueError(f"{self.organisation}: organisation digest differs from the derived suite")
        if files_digest(corpus) != outcome.corpus_sha256:
            raise ValueError(f"{self.directory / 'outcome.json'}: corpus digest differs from {self.organisation / 'raw'}")
        all_facts = coverage_on(ontology, date.max)
        comparison = None
        reduced = None
        if outcome.ok:
            built = load_built(self.directory / "built")
            if built.digest != outcome.built_sha256:
                raise ValueError(f"{self.directory / 'built'}: built digest differs from outcome.json")
            comparison = compare_ontologies(ontology, org, built, threshold=self.threshold, margin=self.margin)
            reduced = remove_elements(ontology, all_facts.difference(comparison.coverage))
        else:
            check_thresholds(self.threshold, self.margin)
        coverage = comparison.coverage if comparison else []
        removed = reduced.removed_elements if reduced else all_facts
        return {
            **outcome.model_dump(include={"status", "reason", "model", "declared_quantisation", "declared_server",
                                          "declared_context_window", "limits"}),
            "reference_digest": derivation.ontology_digest, "organisation_digest": org.digest,
            "corpus_digest": outcome.corpus_sha256, "built_digest": outcome.built_sha256,
            "threshold": str(self.threshold), "margin": str(self.margin),
            "layers": comparison.layers if comparison else None, "coverage": coverage,
            "removed_elements": sorted(removed), "cascade": sorted(removed.intersection(coverage)),
        }, reduced


def _check_attempts(suite: Blueprint, records: list[ProbeEpoch], k: int) -> None:
    epochs: dict[str, set[int]] = {p.probe_id: set() for p in suite.probes}
    for record in records:
        key, epoch = record.probe_id, record.epoch
        if key not in epochs:
            raise ValueError(f"outcome for unknown probe {key!r}")
        if not 1 <= epoch <= k:
            raise ValueError(f"attempt {epoch} for {key!r} outside 1..{k}")
        if epoch in epochs[key]:
            raise ValueError(f"duplicate outcome for {key!r}, attempt {epoch}")
        epochs[key].add(epoch)
    for key, seen in epochs.items():
        if len(seen) != k:
            missing = next(i for i in range(1, k + 1) if i not in seen)
            raise ValueError(f"missing outcome for {key!r}, attempt {missing}")


def _reference_run(run: RunRecord, suites_dir: Path, ontology: Ontology) -> tuple[Blueprint, list[ProbeReliability], str, str, str]:
    status = run.data["status"]
    if status != "completed":
        raise ValueError(f"run {run.id} is {status}: a completed run is required")
    suite_name = run.data["request"]["suite"]
    org = BUILTIN_SUITES.get(suite_name, {}).get("org", suite_name)
    suite = get_blueprint(org, store_dir=suites_dir)
    if suite.derivation is None:
        raise ValueError("restriction requires a derived suite with probe dependencies")
    if suite.derivation.deriver_version != DERIVER_VERSION:
        raise ValueError("unexpected deriver version: derive the suite again and run it again")
    receipt = run.receipt()
    if not receipt or not receipt.get("protocol"):
        raise ValueError("missing run receipt protocol")
    protocol = ReceiptProtocol.model_validate(receipt["protocol"])
    identity = suite_identity(suite)
    if identity.blueprint_sha256 != protocol.blueprint_sha256:
        raise ValueError("suite digest differs from the run receipt")
    if protocol.derivation is None:
        raise ValueError("missing derivation in the run receipt")
    for field, value in suite.derivation.model_dump().items():
        if value != getattr(protocol.derivation, field):
            raise ValueError(f"{field.replace('_', ' ')} differs from the run receipt")
    if ontology.digest() != suite.derivation.ontology_digest:
        raise ValueError(f"run {run.id}, suite {suite_name}.derivation.ontology_digest: ontology digest differs from the derived suite")
    version = DERIVED_SCORER_VERSION
    if protocol.engine != "deterministic" or protocol.scorer_version != version:
        raise ValueError(f"the receipt must record deterministic scorer version {version}")

    digest = (receipt.get("artifact") or {}).get("sha256")
    if not digest:
        raise ValueError("missing log digest in the run receipt")
    path = Path(run.dir) / "log.eval"
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"cannot read stored log for run {run.id}: {exc}") from exc
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError("stored log digest differs from the run receipt")
    try:
        log = read_log(BytesIO(payload))
    except Exception as exc:
        raise ValueError(f"cannot read stored log for run {run.id}: {exc}") from exc
    if log.status != "success":
        raise ValueError(f"stored log status is {log.status}: a successful run is required")
    if (log.eval.metadata or {}).get("evalogy_suite") != identity.model_dump():
        raise ValueError("stored log suite identity differs from the run receipt")
    header, records = eval_log_to_records(log, verify_suite=suite)
    if header.condition != (protocol.condition or "none"):
        raise ValueError("stored log condition differs from the run receipt")
    if header.org != org or protocol.org != org:
        raise ValueError("stored log or receipt names a different organisation from the run")
    if header.engine != "deterministic":
        raise ValueError("stored log must use the deterministic scorer")
    task_k = (log.eval.task_args or {}).get("k", header.k)
    if header.k != protocol.epochs or protocol.epochs < 1 or str(task_k) != str(header.k):
        raise ValueError("epochs in receipt and log must match and be positive")
    _check_attempts(suite, records, header.k)
    return suite, reduce_by_probe(records), header.condition, identity.blueprint_sha256, digest


def _result(probes: list[ProbeReliability]) -> dict:
    pass_k = overall_pass_k_rate(probes)
    mean = overall_mean_rate(probes)
    return {"pass_k_rate": pass_k, "mean_rate": mean, "label": verdict_label(pass_k, mean)}


def _detections(probes: list[ProbeReliability]) -> dict:
    causes = Counter(f.failure_cause or "unknown" for p in probes for f in p.failures)
    return {
        "failed_attempts": sum(causes.values()), "attempts": sum(p.epochs_total for p in probes),
        "failed_probes": sum(not p.pass_k for p in probes), "probes": len(probes), "by_cause": dict(causes),
    }


def _inventory(ids: list[str]) -> dict:
    return {"count": len(ids), "ids": ids}


def compare_suites(run: RunRecord, suites_dir: Path, ontology: Ontology, elements: list[str],
                   draws: int, seed: int, pass_bar: float | None, stale_dates: tuple[date, ...] = (),
                   *, build: BuildRestriction | None = None) -> dict:
    suite, outcomes, condition, suite_digest, log_digest = _reference_run(run, suites_dir, ontology)
    families: dict[str, list[str]] = defaultdict(list)
    table = load_level_table()
    levels = {p.probe_id: level(p, table) for p in suite.probes}
    level_totals = Counter(levels.values())
    sources = {c.claim_id: c.source for c in suite.claims}
    direct: set[str] = set()
    all_elements = coverage_on(ontology, date.max)
    for probe in sorted(suite.probes, key=lambda p: (p.family or "", p.probe_id)):
        if not probe.family:
            raise ValueError(f"missing family for probe {probe.probe_id!r}")
        dependencies = probe.depends_on
        if dependencies is None or any(sources.get(unit) not in dependencies for unit in probe.expected_sources):
            raise ValueError(f"probe {probe.probe_id!r} lacks evidence source dependencies. Please derive the suite again.")
        if not all_elements.issuperset(dependencies):
            raise ValueError(f"unknown dependency for probe {probe.probe_id!r}")
        direct.update(dependencies)
        families[probe.family].append(probe.probe_id)

    reference = _result(outcomes)
    totals = _detections(outcomes)
    failures = {p.probe_id: len(p.failures) for p in outcomes}
    removals = []
    exclusions: list[tuple[str, set[str]]] = []
    projections: list[tuple[str, date | None, ReducedOntology, bool]] = [
        (name, None, reduce_ontology(ontology, name), name in direct) for name in elements
    ]
    for day in stale_dates:
        stale = stale_ontology(ontology, day)
        projections.append((f"stale-as-of:{day}", day, stale, bool(direct & stale.removed_elements)))
    build_section = None
    if build is not None:
        assert suite.derivation is not None
        build_section, projection = build.project(ontology, suite.derivation)
        build_section.update(run=run.id, suite_digest=suite_digest, log_digest=log_digest, reference=reference)
        if projection is not None:
            projections.append(("build", None, projection, bool(direct.difference(build_section["coverage"]))))
    for element, day, reduced, had_direct_probes in projections:
        kept = {p.probe_id for p in restrict_suite(suite, reduced.coverage)}
        kept_by_level = Counter(levels[key] for key in kept)
        exclusions.append((element, failures.keys() - kept))
        restricted = _result([p for p in outcomes if p.probe_id in kept]) if kept else None
        lost = _detections([p for p in outcomes if p.probe_id not in kept])
        inventory = {}
        counts = {}
        for family, ids in families.items():
            excluded = [key for key in ids if key not in kept]
            counts[family] = len(excluded)
            inventory[family] = {"kept": _inventory([key for key in ids if key in kept]), "excluded": _inventory(excluded)}
        flips = {"label": restricted["label"] != reference["label"] if restricted else None}
        if pass_bar is not None:
            flips["pass_bar"] = ((restricted["pass_k_rate"] >= pass_bar) != (reference["pass_k_rate"] >= pass_bar)
                                 if restricted else None)
        removals.append({
            "element": element, **({"stale_as_of": day.isoformat()} if day else {}),
            "had_direct_probes": had_direct_probes,
            "removed_elements": sorted(reduced.removed_elements), "families": inventory,
            "by_level": {n: {"kept": kept_by_level[n], "excluded": total - kept_by_level[n], "total": total}
                         for n, total in sorted(level_totals.items())},
            "excluded_count": lost["probes"], "evaluable": bool(kept), "reference": reference, "restricted": restricted,
            "reference_detections": totals, "detections_lost": lost, "flips": flips,
            "control": control_losses(families, counts, failures, failed_attempts=lost["failed_attempts"],
                                      failed_probes=lost["failed_probes"], draws=draws, seed=seed,
                                      levels=levels, removed=failures.keys() - kept),
        })
    report = {"ok": True, "run": run.id, "condition": condition, "measurement": MEASUREMENT, "non_additivity": NON_ADDITIVITY,
              "pass_bar": pass_bar, "non_removable": non_removable_elements(ontology), "removals": removals,
              "level_table_version": table.version}
    if build_section is not None:
        build_section["evaluable"] = bool(removals and removals[0]["evaluable"])
        report["build"] = build_section
    if len(exclusions) > 1:
        pairs = []
        for (first, left), (second, right) in combinations(exclusions, 2):
            shared = left & right
            pairs.append({"elements": [first, second], "excluded_probes": len(shared),
                          "failed_attempts": sum(failures[key] for key in shared)})
        distinct = set.union(*(ids for _, ids in exclusions))
        report["overlap"] = {"pairs": pairs, "distinct_failed_attempts": sum(failures[key] for key in distinct),
                             "sum_failed_attempts": sum(row["detections_lost"]["failed_attempts"] for row in removals)}
    return report


def _verdict_line(group: str, result: dict | None) -> str:
    if result is None:
        return "Restricted suite is not evaluable."
    return f"{group.capitalize()}: {result['label']}, pass^k {result['pass_k_rate']:.2%}, mean {result['mean_rate']:.2%}"


def render_restrictions(report: dict) -> str:
    lines = [report["measurement"], report["non_additivity"], f"Run {report['run']} (condition: {report['condition']})"]
    lines.append(f"Level table version: {report['level_table_version']}")
    if build := report.get("build"):
        state = "evaluable" if build["evaluable"] else "not evaluable"
        lines.extend([f"Build {build['model']} ({state}): {build['status']}, {build['reason']}",
                      f"Quantisation: {build['declared_quantisation']}, server: {build['declared_server']}, "
                      f"context window: {build['declared_context_window']}",
                      "Limits: " + ", ".join(f"{k}={v}" for k, v in build["limits"].items()),
                      f"Evidence threshold {build['threshold']}, ambiguity margin {build['margin']}"])
        for key in ("reference_digest", "organisation_digest", "corpus_digest", "built_digest", "suite_digest", "log_digest"):
            lines.append(f"{key.replace('_', ' ').capitalize()}: {build[key] or 'unavailable'}")
        for layer, counts in (build["layers"] or {}).items():
            lines.append(f"{layer}: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
        for field in ("coverage", "removed_elements", "cascade"):
            lines.append(f"{field.replace('_', ' ').capitalize()} ({len(build[field])}): {', '.join(build[field]) or 'none'}")
        if not report["removals"]:
            lines.append(_verdict_line("reference", build["reference"]))
    lines.extend(report["non_removable"].values())
    for row in report["removals"]:
        if build:
            lines.extend(["", "Build restriction"])
        else:
            label = f"Stale as of {row['stale_as_of']}" if "stale_as_of" in row else f"Remove {row['element']}"
            lines.extend(["", f"{label} ({', '.join(row['removed_elements'])})"])
        for family, inventory in row["families"].items():
            for group, probes in inventory.items():
                lines.append(f"  {family} {group} {probes['count']}: {', '.join(probes['ids']) or 'none'}")
        for number, counts in row["by_level"].items():
            lines.append(f"  Level {number}: {counts['kept']}/{counts['total']} kept, "
                         f"{counts['excluded']}/{counts['total']} excluded")
        lines.append("Direct reference probes: " + ("yes" if row["had_direct_probes"] else "no"))
        if row["excluded_count"] == 0:
            lines.append("No probes excluded.")
        for group in ("reference", "restricted"):
            lines.append(_verdict_line(group, row[group]))
        for key in ("reference_detections", "detections_lost"):
            d = row[key]
            causes = ", ".join(f"{c} {n}" for c, n in sorted(d["by_cause"].items()))
            lines.append(f"{key.replace('_', ' ').capitalize()}: {d['failed_attempts']}/{d['attempts']} attempts, "
                         f"{d['failed_probes']}/{d['probes']} probes. Causes: {causes or 'none'}.")
        for name, control in row["control"].items():
            exact = control["method"] == "exact"
            if exact:
                total = control["enumerated"]
                method = f"exact, exclusions enumerated: {total}"
            else:
                total = control["draws"]
                method = f"Monte Carlo, draws: {total}, seed {control['seed']}"
            if "matching" in control:
                method += ", matched by " + control["matching"].replace("_", " ")
            lines.append(f"{name.replace('_', ' ').capitalize()} control ({method}). {control['question']}")
            if "reason" in control:
                lines.append(control["reason"])
            for key in ("failed_attempts", "failed_probes"):
                dist = control[key]
                status = "informative" if dist["informative"] else "not informative"
                count = dist["count_at_least_target"]
                share = dist["share_at_least_target"]
                tail = f"{count}/{total} ({share:.2%})" if exact else f"{count}/{total}, corrected estimate {share:.2%}"
                lines.append(f"  {key.replace('_', ' ')} lost ({status}): min {dist['min']}, median {dist['median']}, "
                             f"max {dist['max']}, at least target {tail}")
        for key, flip in row["flips"].items():
            label = "Verdict label" if key == "label" else f"Pass bar {report['pass_bar']:g}"
            lines.append(f"{label} flip: " + ("not evaluable" if flip is None else "yes" if flip else "no"))
    if "overlap" in report:
        overlap = report["overlap"]
        lines.extend(["", "Overlap between removals"])
        for pair in overlap["pairs"]:
            first, second = pair["elements"]
            lines.append(f"{first} and {second}: shared excluded probes: {pair['excluded_probes']}, "
                         f"shared failed attempts: {pair['failed_attempts']}")
        lines.append(f"Distinct failed attempts lost: {overlap['distinct_failed_attempts']}, "
                     f"sum over rows: {overlap['sum_failed_attempts']}.")
    return "\n".join(lines)
