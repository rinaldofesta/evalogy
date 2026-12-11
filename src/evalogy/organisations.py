"""Authored synthetic organisations as the UI sees them: list, prepare, describe, break down.

An authored organisation is a directory holding a reference ontology, its clean instances
and its conflict plan. Preparing it runs the same `ontology generate` and `ontology derive`
commands a user would type, so the UI never has a second way to build a suite.
"""

from __future__ import annotations

import io
import json
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from importlib import resources
from pathlib import Path
from typing import Any

from evalogy import paths
from evalogy.errors import SpecError

# Every derived family belongs to the ontology layer whose elements decide its answer.
FAMILY_LAYER = {
    "lookup_no_link": "structure",
    "lookup_over_links": "structure",
    "join_across_sources": "structure",
    "absent_value": "structure",
    "function_result": "behaviour",
    "action_performed": "behaviour",
    "action_refused_precondition": "behaviour",
    "conflict_resolved": "governance",
    "conflict_unresolved": "governance",
    "permission_denied": "governance",
    "action_refused_role": "governance",
    "retired_property": "governance",
}

_LAYERS = {
    "structure": ("object_types", "properties", "links", "sources"),
    "behaviour": ("functions", "actions"),
    "governance": ("roles", "permissions", "precedence_rules"),
}


def authored_root() -> Path:
    """Packaged organisations in an installed wheel, the repository's otherwise."""
    packaged = Path(str(resources.files("evalogy.data").joinpath("organisations")))
    if packaged.is_dir():
        return packaged
    return Path(__file__).resolve().parents[2] / "ontologies"


def _authored(name: str) -> Path:
    directory = authored_root() / name
    if not name.replace("-", "").isalnum() or not (directory / "ontology").is_dir():
        raise SpecError(f"unknown organisation: {name}")
    return directory


def _title(directory: Path) -> str:
    readme = directory / "README.md"
    first = readme.read_text(encoding="utf-8").splitlines()[0] if readme.is_file() else directory.name
    return first.lstrip("# ").removesuffix(" reference ontology").strip() or directory.name


def _suite_path(name: str, suites_dir: Path | None) -> Path:
    return (suites_dir or paths.suites_dir()) / f"{name}.json"


def _suite(name: str, suites_dir: Path | None) -> dict[str, Any] | None:
    path = _suite_path(name, suites_dir)
    return json.loads(path.read_bytes()) if path.is_file() else None


def _ontology_digest(directory: Path) -> str:
    from evalogy.ontology import load_ontology

    return load_ontology(directory / "ontology").digest()


def _counts(suite: dict[str, Any]) -> tuple[dict[str, int], dict[str, int]]:
    from evalogy.models import Probe
    from evalogy.ontology.levels import level, load_level_table

    table = load_level_table()
    families: Counter[str] = Counter()
    levels: Counter[str] = Counter()
    for raw in suite["probes"]:
        probe = Probe.model_validate(raw)
        families[probe.family or "unknown"] += 1
        levels[str(level(probe, table))] += 1
    return dict(families), dict(levels)


def summary(name: str, suites_dir: Path | None = None) -> dict[str, Any]:
    directory = _authored(name)
    digest = _ontology_digest(directory)
    suite = _suite(name, suites_dir)
    derivation = (suite or {}).get("derivation") or {}
    state = "missing" if suite is None else ("ready" if derivation.get("ontology_digest") == digest else "stale")
    families, levels = _counts(suite) if state == "ready" and suite else ({}, {})
    return {
        "name": name,
        "label": _title(directory),
        "sector": name.replace("-", " "),
        "state": state,
        "questions": sum(families.values()),
        "families": families,
        "levels": levels,
        "ontology_sha256": digest,
        "organisation_sha256": derivation.get("organisation_digest"),
        "today": derivation.get("today"),
    }


def list_organisations(suites_dir: Path | None = None) -> list[dict[str, Any]]:
    root = authored_root()
    names = sorted(p.name for p in root.iterdir() if (p / "ontology").is_dir()) if root.is_dir() else []
    return [summary(name, suites_dir) for name in names]


def _cli(*args: str) -> dict[str, Any]:
    from evalogy.cli import app

    buffer = io.StringIO()
    with redirect_stdout(buffer):
        try:
            app([*args, "--json"], standalone_mode=False)
        except SystemExit as exc:
            if exc.code:
                raise SpecError(f"preparing the organisation failed: {buffer.getvalue().strip()[-300:]}") from None
    return json.loads(buffer.getvalue().strip().splitlines()[-1])


def prepare(name: str, suites_dir: Path | None = None) -> dict[str, Any]:
    """Generate the organisation's data and derive its suite, once. Local, no model calls."""
    current = summary(name, suites_dir)
    if current["state"] == "ready":
        return current
    if current["state"] == "stale":
        raise SpecError(f"the stored suite {name} was derived from another version of its ontology")
    directory = _authored(name)
    organisation = paths.home() / "organisations" / name
    if not (organisation / "private/digests.json").is_file():
        _cli("ontology", "generate", str(directory / "ontology"),
             "--clean-instances", str(directory / "clean-instances.json"),
             "--conflict-plan", str(directory / "conflict-plan.json"), "--out", str(organisation))
    _cli("ontology", "derive", str(directory / "ontology"), str(organisation),
         "--out", str(_suite_path(name, suites_dir)))
    return summary(name, suites_dir)


def reference_ontology(name: str) -> Path:
    return _authored(name) / "ontology"


def _read_layer(directory: Path, layer: str) -> dict[str, Any]:
    return json.loads((directory / "ontology" / f"{layer}.json").read_bytes())


def detail(name: str, suites_dir: Path | None = None) -> dict[str, Any]:
    """The three layers as element lists, plus what the derived suite tests of them."""
    directory = _authored(name)
    head = summary(name, suites_dir)
    suite = _suite(name, suites_dir) if head["state"] == "ready" else None
    used: set[str] = set()
    examples: dict[str, dict[str, Any]] = {}
    for probe in (suite or {}).get("probes", []):
        used.update(probe.get("depends_on") or [])
        family = probe.get("family") or "unknown"
        if family not in examples:
            examples[family] = {
                "probe_id": probe["probe_id"], "question": probe["question"], "family": family,
                "layer": FAMILY_LAYER.get(family, "structure"),
                "expected_behavior": probe["expected_behavior"], "expected_answer": probe.get("expected_answer"),
                "elements": sorted(probe.get("depends_on") or []),
            }
    layers = []
    for layer, kinds in _LAYERS.items():
        data = _read_layer(directory, layer)
        groups = []
        for kind in kinds:
            items = data.get(kind) or {}
            groups.append({"kind": kind, "elements": [
                {"id": key, "summary": _element_summary(kind, value), "tested": key in used}
                for key, value in items.items()
            ]})
        layers.append({"layer": layer, "groups": groups})
    return {**head, "layers": layers, "examples": [examples[f] for f in sorted(examples, key=_family_order)]}


def _family_order(family: str) -> tuple[int, str]:
    order = list(FAMILY_LAYER)
    return (order.index(family) if family in order else len(order), family)


def _element_summary(kind: str, value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    if kind == "properties":
        return f"{value.get('owner')} · {value.get('value_type')} · from {', '.join(value.get('sources') or [])}"
    if kind == "links":
        return f"{value.get('from_type')} → {value.get('to_type')} ({value.get('cardinality', '').replace('_', ' ')})"
    if kind == "sources":
        return str(value.get("kind", ""))
    if kind == "functions":
        expression = value.get("expression") or {}
        return f"{expression.get('op', '')} over {expression.get('property') or expression.get('link') or ''}".strip()
    if kind == "actions":
        condition = value.get("precondition") or {}
        values = ", ".join(map(str, condition.get("values") or []))
        return f"on {value.get('owner')}" + (f", when {condition.get('property')} is {values}" if condition else "")
    if kind == "permissions":
        hidden = ", ".join(value.get("except_properties") or [])
        return f"{value.get('role')}" + (f": cannot read {hidden}" if hidden else "")
    if kind == "precedence_rules":
        return f"{value.get('scope')}: {str(value.get('criterion', '')).replace('_', ' ')}"
    return ", ".join(f"{k}: {v}" for k, v in value.items() if isinstance(v, str))[:120]


# Element classes as the glossary names them, in the order the report shows them.
COVERAGE_CLASSES = ("rules", "permissions", "periods", "actions", "functions", "governance")


def coverage(report: dict[str, Any], suite: dict[str, Any], ontology: Path) -> list[dict[str, Any]]:
    """Per element class: how many of this run's failed questions leave the suite when the class
    is removed from the ontology, against the loss from removing as many questions at random."""
    from evalogy.models import Blueprint
    from evalogy.ontology import load_ontology
    from evalogy.ontology.ablation import class_ablation

    failed = {p["probe_id"]: {} for p in report["probes"] if not p["pass_k"]}
    if not failed:
        return []
    result = class_ablation(load_ontology(ontology), Blueprint.model_validate(suite), "run",
                            {"strategies": {"run": {"failures": failed}}}, list(COVERAGE_CLASSES))
    population = int(result["population"])
    rows = []
    for row in result["rows"]:
        cell = row["cells"][0] if row["cells"] else None
        removed = int(row["removed_probes"])
        rows.append({
            "element_class": row["class"], "removed_questions": removed, "failed_questions": len(failed),
            "lost": int(cell["lost"]) if cell else 0,
            "expected_lost": len(failed) * removed / population if population else 0.0,
            "p": float(cell["p"]) if cell else None,
        })
    return rows


def breakdown(report: dict[str, Any], suite: dict[str, Any], ontology: Path | None = None) -> dict[str, Any]:
    """Per-family (with its layer) and per-level strict pass^k, mean and failure causes."""
    from evalogy.models import Probe
    from evalogy.ontology.levels import level, load_level_table
    from evalogy.ontology.strategies import question_date

    table = load_level_table()
    dated = {raw["probe_id"] for raw in suite["probes"] if question_date(raw["question"]) is not None}
    meta = {}
    for raw in suite["probes"]:
        probe = Probe.model_validate(raw)
        meta[probe.probe_id] = (probe.family or "unknown", str(level(probe, table)), sorted(probe.depends_on or []))
    by_family: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_level: dict[str, list[dict[str, Any]]] = defaultdict(list)
    probes = []
    for probe in report["probes"]:
        family, number, elements = meta.get(probe["probe_id"], ("unknown", "0", []))
        by_family[family].append(probe)
        by_level[number].append(probe)
        probes.append({"probe_id": probe["probe_id"], "family": family, "layer": FAMILY_LAYER.get(family, "structure"),
                       "level": int(number), "elements": elements})

    def stratum(group: list[dict[str, Any]]) -> dict[str, Any] | None:
        return {"questions": len(group), "pass_k_rate": sum(1 for p in group if p["pass_k"]) / len(group)} if group else None

    def row(key: str, group: list[dict[str, Any]]) -> dict[str, Any]:
        causes: Counter[str] = Counter(
            failure.get("failure_cause") or "unclassified" for probe in group for failure in probe["failures"])
        return {"key": key, "questions": len(group),
                "pass_k_rate": sum(1 for p in group if p["pass_k"]) / len(group),
                "mean_rate": sum(p["mean_pass"] for p in group) / len(group),
                "failure_causes": dict(causes.most_common()),
                "dated": stratum([p for p in group if p["probe_id"] in dated]),
                "undated": stratum([p for p in group if p["probe_id"] not in dated])}

    families = [{**row(key, group), "layer": FAMILY_LAYER.get(key, "structure")}
                for key, group in sorted(by_family.items(), key=lambda item: _family_order(item[0]))]
    levels = [row(key, group) for key, group in sorted(by_level.items())]
    rows = coverage(report, suite, ontology) if ontology is not None else []
    return {"families": families, "levels": levels, "probes": probes, "coverage": rows}
