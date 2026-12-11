"""Calibrate the evidence threshold and ambiguity margin on generated organisations."""

import json
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import floor
from pathlib import Path
from tempfile import TemporaryDirectory

from evalogy import __version__

from .alignment import similarity
from .built import load_built
from .comparison import EvidenceView, align_evidence, canonical_unit, evidence_view
from .formats import Artifact
from .generate import write_organisation
from .instances import draw_organisation
from .noise import Noise
from .organisation import verify_organisation
from .perturb import ReferenceBuilder
from .structure import Ontology

NOISE_LEVELS = (0, 1, 2, 3)
DEFAULT_FRACTIONS = (Fraction(1, 10), Fraction(1, 4), Fraction(1, 2))
MARGIN_STEP = Fraction(1, 100)
RULE = ("An element keeps its identity when more than half of its evidence units remain in one built element. "
        "Renaming and reordering keep every unit. A split halves an element with an even number of units; "
        "a merge joins two elements with the same number of units. Neither leaves a majority, so no split "
        "or merged element may be found.")


class Confusion(Artifact):
    tp: int = 0
    fp: int = 0
    tn: int = 0
    fn: int = 0


class Calibration(Artifact):
    tau: str
    tau_value: float
    mu: str
    mu_value: float
    mu_attained: bool
    balanced_accuracy: str
    balanced_accuracy_value: float
    balanced_accuracy_at_mu: str
    balanced_accuracy_at_mu_value: float
    decisions: int
    confusion: dict[str, dict[str, Confusion]]
    seeds: list[int]
    fractions: list[str]
    noise_levels: list[int]
    reference_digest: str
    evalogy_version: str
    ground_truth: str

    def canonical(self) -> str:
        return json.dumps(self.model_dump(), indent=2, sort_keys=True) + "\n"


def load_calibration(path: Path) -> Calibration:
    try:
        return Calibration.model_validate_json(path.read_bytes())
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror}") from None
    except ValueError as exc:
        raise ValueError(f"{path}: not a calibration file: {exc}") from None


def parse_seeds(text: str) -> list[int]:
    """Comma-separated integers and inclusive ranges such as 0-9."""
    seeds: set[int] = set()
    for part in text.split(","):
        low, dash, high = part.strip().partition("-")
        try:
            seeds.update(range(int(low), int(high) + 1) if dash else [int(low)])
        except ValueError:
            raise ValueError(f"not a seed or a range of seeds: {part.strip()!r}") from None
    return sorted(seeds)


@dataclass
class Case:
    seed: int
    noise: int
    perturbation: str
    view: EvidenceView
    truth: dict[str, bool]


def _scored(view: EvidenceView) -> list[str]:
    return [name for kind, names in view.refs.items() if kind in {"sources", "object_types", "properties", "links",
            "actions", "roles", "permissions", "precedence_rules"} for name in names if view.evidence[name]]


def _cases(ontology: Ontology, reference: Path, seed: int, noise: int, fractions: tuple[Fraction, ...],
           workdir: Path) -> list[Case]:
    clean, plan, salt = draw_organisation(ontology, seed)
    organisation = workdir / "organisation"
    write_organisation(organisation, ontology, clean, plan, salt=salt, noise=Noise(level=noise, seed=seed) if noise else None)
    verified = verify_organisation(ontology, organisation)
    canonical = canonical_unit(verified)
    lineage = [(entry.element, canonical(entry.evidence_unit)) for entry in verified.manifest.lineage]
    cases: list[Case] = []

    def case(label: str, builder: ReferenceBuilder, truth_for: dict[str, bool] | None = None, **options: bool) -> None:
        directory = workdir / f"built-{len(cases)}"
        builder.write(directory, **options)
        view = evidence_view(ontology, verified, load_built(directory))
        scored = _scored(view)
        truth = {n: t for n, t in (truth_for or dict.fromkeys(scored, True)).items() if n in scored}
        cases.append(Case(seed, noise, label, view, truth))

    case("rename_reorder", ReferenceBuilder(reference, lineage), rename=True, reorder=True)
    elements = list(cases[0].truth)
    for fraction in fractions:
        builder = ReferenceBuilder(reference, lineage)
        truth = {}
        for name in elements:
            units = len(builder.evidence[name])
            kept = units - floor(fraction * units)
            builder.subset(name, kept)
            truth[name] = 2 * kept > units
        case(f"removal:{fraction}", builder, truth)
    builder = ReferenceBuilder(reference, lineage)
    properties = [name for name in builder.groups["properties"] if len(builder.evidence[name]) % 2 == 0 and builder.evidence[name]]
    for name in properties:
        builder.split(name, name + "_fragment")
    case("split", builder, dict.fromkeys(properties, False))
    builder = ReferenceBuilder(reference, lineage)
    by_size = defaultdict(list)
    for name in sorted(builder.groups["properties"]):
        if builder.evidence[name]:
            by_size[len(builder.evidence[name])].append(name)
    merged = []
    for names in by_size.values():
        for first, second in zip(names[::2], names[1::2], strict=False):
            keep, drop = (first, second) if builder.unreferenced(second) else (second, first)
            if builder.unreferenced(drop):
                builder.merge(keep, drop)
                merged += [first, second]
    case("merge", builder, dict.fromkeys(merged, False))
    return cases


def _decisions(cases: list[Case], threshold: Fraction, margin: Fraction) -> list[tuple[Case, str, bool, bool]]:
    rows = []
    for case in cases:
        matches = align_evidence(case.view, threshold, margin)
        rows += [(case, name, expected, matches[name].outcome == "found") for name, expected in case.truth.items()]
    return rows


def _balanced_accuracy(rows: list[tuple[Case, str, bool, bool]]) -> Fraction:
    positives = [found for _, _, expected, found in rows if expected]
    negatives = [found for _, _, expected, found in rows if not expected]
    if not positives or not negatives:
        raise ValueError("the perturbations produced no positive or no negative decision to calibrate on")
    return (Fraction(sum(positives), len(positives)) + Fraction(negatives.count(False), len(negatives))) / 2


def _thresholds(cases: list[Case]) -> list[Fraction]:
    values: set[Fraction] = set()
    for case in cases:
        view = case.view
        for kind, declared in view.refs.items():
            if kind in {"functions", "period_boundaries"}:
                continue
            values.update(similarity(view.evidence[r], view.submitted[b]) for r in declared if case.truth.get(r) is not None
                          for b in view.builds[kind])
    return sorted(values - {Fraction(0)})


def calibrate(reference: Ontology, path: Path, seeds: list[int], fractions: tuple[Fraction, ...],
              exclude: frozenset[int] = frozenset()) -> Calibration:
    if not seeds:
        raise ValueError("at least one calibration seed is required")
    if overlap := sorted(exclude.intersection(seeds)):
        raise ValueError("calibration seeds overlap the excluded study seeds: " + ", ".join(map(str, overlap)))
    if not fractions or any(not 0 < f < 1 for f in fractions):
        raise ValueError("removal fractions must be in (0, 1)")
    cases: list[Case] = []
    for seed in seeds:
        for noise in NOISE_LEVELS:
            with TemporaryDirectory() as workdir:
                cases += _cases(reference, path, seed, noise, fractions, Path(workdir))
    best, tau = Fraction(-1), Fraction(1)
    for candidate in _thresholds(cases):
        accuracy = _balanced_accuracy(_decisions(cases, candidate, Fraction(0)))
        if accuracy > best:
            best, tau = accuracy, candidate
    margins = [MARGIN_STEP * k for k in range(int(1 / MARGIN_STEP) + 1)]
    outcomes = {}
    for margin in margins:
        rows = _decisions(cases, tau, margin)
        wrong = sum(found for case, _, _, found in rows if case.perturbation in {"split", "merge"})
        lost = sum(not found for case, _, _, found in rows if case.perturbation == "rename_reorder")
        outcomes[margin] = (wrong, lost, rows)
        if wrong == 0 and lost == 0:
            break
    attained = any(wrong == 0 and lost == 0 for wrong, lost, _ in outcomes.values())
    mu = next(m for m, (wrong, lost, _) in outcomes.items() if wrong == 0 and lost == 0) if attained else min(
        outcomes, key=lambda m: (outcomes[m][0], outcomes[m][1], m))
    rows = outcomes[mu][2]
    confusion: dict[str, dict[str, Confusion]] = defaultdict(dict)
    for case, _, expected, found in rows:
        cell = confusion[case.perturbation].setdefault(str(case.noise), Confusion())
        name = ("tp" if found else "fn") if expected else ("fp" if found else "tn")
        setattr(cell, name, getattr(cell, name) + 1)
    at_mu = _balanced_accuracy(rows)
    return Calibration(
        tau=str(tau), tau_value=float(tau), mu=str(mu), mu_value=float(mu), mu_attained=attained,
        balanced_accuracy=str(best), balanced_accuracy_value=float(best),
        balanced_accuracy_at_mu=str(at_mu), balanced_accuracy_at_mu_value=float(at_mu), decisions=len(rows),
        confusion=dict(sorted(confusion.items())), seeds=seeds, fractions=[str(f) for f in fractions],
        noise_levels=list(NOISE_LEVELS), reference_digest=reference.digest(), evalogy_version=__version__,
        ground_truth=RULE)
