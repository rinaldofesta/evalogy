"""Project the reference suite onto the coverage of a reduced ontology."""

from dataclasses import dataclass

from tessera.models import Blueprint, Probe

from .structure import ObjectTypeScope, Ontology, PropertyScope


@dataclass(frozen=True)
class ReducedOntology:
    removed_elements: frozenset[str]
    coverage: frozenset[str]


def removable_elements(ontology: Ontology) -> set[str]:
    elements = {name for _, name, _ in ontology.elements()}
    for obj in ontology.structure.object_types.values():
        elements.difference_update((obj.key_property, obj.naming_property))
    return elements


def reduce_ontology(ontology: Ontology, element: str) -> ReducedOntology:
    elements = frozenset(name for _, name, _ in ontology.elements())
    if element not in elements:
        raise ValueError(f"unknown element {element!r}")
    structure = ontology.structure
    for owner, obj in structure.object_types.items():
        if element in (obj.key_property, obj.naming_property):
            raise ValueError(f"{element!r} is a key or naming property: remove the object type {owner!r} instead")

    removed = {element}
    for name, prop in structure.properties.items():
        if prop.owner == element or prop.sources == [element]:
            removed.add(name)
    for name, link in structure.links.items():
        if element in (link.from_type, link.to_type) or link.sources == [element]:
            removed.add(name)
    governance = ontology.governance
    if governance is not None:
        for name, rule in governance.precedence_rules.items():
            scope = rule.scope
            if (
                element == governance.documents_source
                or (isinstance(scope, PropertyScope) and scope.property in removed)
                or (isinstance(scope, ObjectTypeScope) and scope.object_type in removed)
                or (isinstance(rule.criterion, list) and element in rule.criterion)
            ):
                removed.add(name)
    return ReducedOntology(frozenset(removed), elements - removed)


def restrict_suite(suite: Blueprint, coverage: frozenset[str]) -> list[Probe]:
    kept = []
    for probe in suite.probes:
        if probe.depends_on is None:
            raise ValueError(f"cannot restrict probe {probe.probe_id!r} without depends_on")
        if coverage.issuperset(probe.depends_on):
            kept.append(probe)
    return kept
