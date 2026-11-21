"""Project the reference suite onto the coverage of a reduced ontology."""

from dataclasses import dataclass
from datetime import date

from evalogy.models import Blueprint, Probe

from .structure import ObjectTypeScope, Ontology, PropertyScope, Traversal


@dataclass(frozen=True)
class ReducedOntology:
    removed_elements: frozenset[str]
    coverage: frozenset[str]


def non_removable_elements(ontology: Ontology) -> dict[str, str]:
    return {prop: f"{prop!r} is a key or naming property: remove the object type {owner!r} instead"
            for owner, obj in ontology.structure.object_types.items()
            for prop in (obj.key_property, obj.naming_property)}


def removable_elements(ontology: Ontology) -> set[str]:
    return {name for _, name, _ in ontology.elements()} - non_removable_elements(ontology).keys()


def coverage_on(ontology: Ontology, day: date) -> frozenset[str]:
    held = set()
    for _, name, element in ontology.elements():
        period = element.period
        if period and period.start:
            if period.start > day:
                continue
            held.add(name + "@start")
        held.add(name)
        if period and period.end and period.end <= day:
            held.add(name + "@end")
    return frozenset(held)


def stale_ontology(ontology: Ontology, day: date) -> ReducedOntology:
    held = coverage_on(ontology, day)
    return ReducedOntology(coverage_on(ontology, date.max) - held, held)


def reduce_ontology(ontology: Ontology, element: str) -> ReducedOntology:
    elements = frozenset(name for _, name, _ in ontology.elements())
    if element not in elements:
        raise ValueError(f"unknown element {element!r}")
    structure = ontology.structure
    if reason := non_removable_elements(ontology).get(element):
        raise ValueError(reason)

    removed = {element}
    for name, prop in structure.properties.items():
        if prop.owner == element or prop.sources == [element]:
            removed.add(name)
    for name, link in structure.links.items():
        if element in (link.from_type, link.to_type) or link.sources == [element]:
            removed.add(name)
    removed.update(name for name, action in ontology.actions.items() if action.owner == element)
    if ontology.behaviour:
        for name, function in ontology.behaviour.functions.items():
            links = {term.link for term in function.terms() if isinstance(term, Traversal)}
            if function.owner in removed or removed.intersection(function.properties_read() | links):
                removed.add(name)
    governance = ontology.governance
    if governance is not None:
        removed.update(name for name, permission in governance.permissions.items()
                       if element in (permission.role, governance.documents_source))
        for name, rule in governance.precedence_rules.items():
            scope = rule.scope
            if (
                element == governance.documents_source
                or (isinstance(scope, PropertyScope) and scope.property in removed)
                or (isinstance(scope, ObjectTypeScope) and scope.object_type in removed)
                or (isinstance(rule.criterion, list) and element in rule.criterion)
            ):
                removed.add(name)
    known = coverage_on(ontology, date.max)
    missing = frozenset(key for key in known if key.partition("@")[0] in removed)
    return ReducedOntology(missing, known - missing)


def restrict_suite(suite: Blueprint, coverage: frozenset[str]) -> list[Probe]:
    kept = []
    for probe in suite.probes:
        if probe.depends_on is None:
            raise ValueError(f"cannot restrict probe {probe.probe_id!r} without depends_on")
        if coverage.issuperset(probe.depends_on):
            kept.append(probe)
    return kept
