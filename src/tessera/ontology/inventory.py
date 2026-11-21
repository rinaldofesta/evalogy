"""Count probe opportunities from the clean organisation, independently of emitted probes."""

from collections import Counter, defaultdict
from typing import Literal

from . import applicable_precedence_rule
from .formats import Artifact
from .instances import CleanInstances, ConflictPlan, Value
from .structure import ObjectType, Ontology, PrecedenceRule, Structure

LOOKUP_NO_LINK = "lookup_no_link"
CONFLICT_RESOLVED = "conflict_resolved"
CONFLICT_UNRESOLVED = "conflict_unresolved"

Reason = Literal[
    "key_or_naming_property", "name_missing_or_not_unique", "name_not_in_records",
    "name_not_in_lookup_source", "source_not_materialised_as_records",
    "source_has_no_record", "sources_agree", "no_link_family",
]


class ElementCoverage(Artifact):
    kind: str
    eligible: int = 0
    probes_by_family: dict[str, int] = {}
    excluded: dict[Reason, list[str]] = {}


class Discrimination(Artifact):
    winner_not_most_recent: int = 0
    winner_not_first_source: int = 0
    refusals: int = 0
    older_wins_by_rule: dict[str, int]
    answer_and_refusal: dict[str, bool]


class Inventory(Artifact):
    elements: dict[str, ElementCoverage]
    discrimination: Discrimination


def _winner(rule: PrecedenceRule | None, values: dict[str, Value], newest: set[Value]) -> Value | None:
    if rule is None:
        return None
    if rule.criterion == "most_recent":
        return next(iter(newest)) if len(newest) == 1 else None
    return next((values[s] for s in rule.criterion if s in values), None)


def _exclusion(structure: Structure, owner: ObjectType, prop: str, unique: bool, name_sources: set[str],
               sources: set[str], conflict: bool) -> Reason | None:
    if prop in (owner.key_property, owner.naming_property):
        return "key_or_naming_property"
    if not unique:
        return "name_missing_or_not_unique"
    if not name_sources:
        return "name_not_in_records"
    if not conflict:
        if any(structure.sources[s].kind != "records" for s in sources):
            return "source_not_materialised_as_records"
        if len(sources) > 1:
            return "sources_agree"
        if not name_sources.intersection(sources):
            return "name_not_in_lookup_source"
    return None


def coverage_inventory(ontology: Ontology, clean: CleanInstances, plan: ConflictPlan | None) -> Inventory:
    structure = ontology.structure
    governance = ontology.governance
    rules = governance.precedence_rules if governance else {}
    elements = {
        name: ElementCoverage(kind=kind)
        for kind, group in (("object_type", structure.object_types.keys()), ("property", structure.properties.keys()),
                            ("link", structure.links.keys()), ("source", structure.sources.keys()), ("rule", rules.keys()))
        for name in sorted(group)
    }
    counts = Discrimination(older_wins_by_rule=dict.fromkeys(rules, 0),
                            answer_and_refusal=dict.fromkeys(structure.properties, False))
    names = Counter(str(name) for obj in clean.instances.values()
                    if (name := obj.properties.get(structure.object_types[obj.object_type].naming_property)) is not None)
    answered: set[str] = set()
    refused: set[str] = set()
    for identifier, obj in sorted(clean.instances.items()):
        owner = structure.object_types[obj.object_type]
        naming = owner.naming_property
        name = obj.properties.get(naming)
        unique = name is not None and names[str(name)] == 1
        name_sources = set(obj.dates)
        if naming != owner.key_property:
            name_sources.intersection_update(structure.properties[naming].sources)
        conflicts = plan.conflicts.get(identifier, {}) if plan else {}
        reasons: dict[str, set[Reason]] = defaultdict(set)
        covered: set[str] = set()
        for link in obj.links:
            for element in (link, obj.object_type, *structure.links[link].sources):
                reasons[element].add("no_link_family")
        for prop in sorted(obj.properties.keys() | conflicts.keys()):
            declared = set(obj.dates if prop == owner.key_property else structure.properties[prop].sources)
            values = conflicts.get(prop, {})
            sources = set(values) if values else declared
            dependencies = {obj.object_type, prop, *sources}
            if name is not None:
                dependencies.add(naming)
            if len(name_sources) == 1:
                dependencies.update(name_sources)
            applicable = applicable_precedence_rule(ontology, prop) if values else None
            if applicable and governance:
                dependencies.update((applicable[0], governance.documents_source))
            for source in declared - sources:
                reasons[source].add("source_has_no_record" if structure.sources[source].kind == "records"
                                    else "source_not_materialised_as_records")
            reason = _exclusion(structure, owner, prop, unique, name_sources, declared, bool(values))
            if reason is not None:
                for element in dependencies:
                    reasons[element].add(reason)
                continue
            family = LOOKUP_NO_LINK
            if values:
                latest = max(obj.dates[s] for s in values)
                newest = {v for s, v in values.items() if obj.dates[s] == latest}
                winner = _winner(applicable[1] if applicable else None, values, newest)
                family = CONFLICT_UNRESOLVED if winner is None else CONFLICT_RESOLVED
                if winner is not None:
                    counts.winner_not_first_source += winner != values[min(values)]
                    if winner not in newest and applicable:
                        counts.winner_not_most_recent += 1
                        counts.older_wins_by_rule[applicable[0]] += 1
            if family == CONFLICT_UNRESOLVED:
                counts.refusals += 1
                refused.add(prop)
            else:
                answered.add(prop)
            covered.update(dependencies)
            for element in dependencies:
                families = elements[element].probes_by_family
                families[family] = families.get(family, 0) + 1
        for element in covered | reasons.keys():
            row = elements[element]
            row.eligible += 1
            if element not in covered:
                for reason in sorted(reasons[element]):
                    row.excluded.setdefault(reason, []).append(identifier)
    for prop in answered & refused:
        counts.answer_and_refusal[prop] = True
    return Inventory(elements=elements, discrimination=counts)


def non_discriminating_rules(ontology: Ontology, clean: CleanInstances, plan: ConflictPlan | None) -> list[str]:
    if ontology.governance is None:
        return []
    counts = coverage_inventory(ontology, clean, plan).discrimination.older_wins_by_rule
    return sorted(name for name, rule in ontology.governance.precedence_rules.items()
                  if rule.criterion != "most_recent" and not counts[name])
