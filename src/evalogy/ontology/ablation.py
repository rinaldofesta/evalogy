"""Measure lost strategy failures under class removals from the reference ontology."""

from datetime import date
from fractions import Fraction
from math import comb

from evalogy.models import Blueprint

from .reduction import coverage_on, remove_elements, restrict_suite
from .structure import Ontology


def _element_classes(ontology: Ontology) -> dict[str, set[str]]:
    governance = ontology.governance
    rules = set(governance.precedence_rules) if governance else set()
    permissions = set(governance.permissions) if governance else set()
    roles = set(governance.roles) if governance else set()
    return {
        "functions": set(ontology.behaviour.functions) if ontology.behaviour else set(),
        "rules": rules,
        "periods": {key for key in coverage_on(ontology, date.max) if "@" in key},
        "actions": set(ontology.actions),
        "permissions": permissions,
        "governance": roles | permissions | rules,
    }


def _strategy_failures(baselines: object, probes: set[str]) -> dict[str, set[str]]:
    if not isinstance(baselines, dict) or not isinstance(baselines.get("strategies"), dict):
        raise ValueError("baseline report requires strategies")
    failures = {}
    for name, strategy in baselines["strategies"].items():
        if not isinstance(strategy, dict) or not isinstance(strategy.get("failures"), dict):
            raise ValueError(f"baseline strategy {name!r} requires failures keyed by probe")
        failed = set(strategy["failures"])
        if unknown := failed - probes:
            raise ValueError(f"baseline strategy {name!r} names unknown probe {min(unknown)!r}")
        failures[name] = failed
    return failures


def _upper_tail(population: int, failures: int, draws: int, lost: int) -> Fraction:
    outcomes = sum(comb(failures, i) * comb(population - failures, draws - i)
                   for i in range(lost, min(failures, draws) + 1))
    return Fraction(outcomes, comb(population, draws))


def _exact(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


def class_ablation(ontology: Ontology, suite: Blueprint, suite_name: str,
                   baselines: object, classes: list[str]) -> dict[str, object]:
    digest = ontology.digest()
    if suite.derivation is None:
        raise ValueError("class ablation requires a derived suite")
    if digest != suite.derivation.ontology_digest:
        raise ValueError("ontology digest differs from the derived suite")
    probes = {probe.probe_id for probe in suite.probes}
    failures = _strategy_failures(baselines, probes)
    elements = _element_classes(ontology)
    rows = []
    tests: list[tuple[Fraction, dict[str, object]]] = []
    for label in classes:
        missing = set[str]()
        for name in label.split("+"):
            if name not in elements:
                raise ValueError(f"unknown element class {name!r}")
            missing.update(elements[name])
        reduced = remove_elements(ontology, frozenset(missing))
        kept = {probe.probe_id for probe in restrict_suite(suite, reduced.coverage)}
        draws = len(probes) - len(kept)
        cells = []
        if draws:
            for strategy, failed in failures.items():
                if not failed:
                    continue
                lost = len(failed - kept)
                p = _upper_tail(len(probes), len(failed), draws, lost)
                cell: dict[str, object] = {"strategy": strategy, "failures": len(failed),
                                           "lost": lost, "p": float(p), "p_exact": _exact(p)}
                cells.append(cell)
                tests.append((p, cell))
        rows.append({"class": label, "removed_elements": sorted(reduced.removed_elements),
                     "removed_probes": draws, "kept": len(kept),
                     "status": "evaluable" if draws else "not_evaluable", "cells": cells})

    tests.sort(key=lambda test: test[0])
    q = Fraction(1)
    for rank in range(len(tests), 0, -1):
        p, cell = tests[rank - 1]
        q = min(q, p * len(tests) / rank)
        cell.update(q=float(q), q_exact=_exact(q))
    return {"ok": True, "ontology_digest": digest, "suite": suite_name, "population": len(probes),
            "tests": len(tests), "excluded_strategies": [s for s, failed in failures.items() if not failed],
            "rows": rows}
