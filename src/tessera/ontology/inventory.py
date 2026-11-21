"""Count probe opportunities from the clean organisation, independently of emitted probes."""

from collections import Counter, defaultdict
from typing import Literal

from pydantic import Field

from . import applicable_precedence_rule
from .formats import Artifact
from .instances import (
    CleanInstances,
    ConflictPlan,
    LinkExclusion,
    Value,
    link_exclusions,
    lookup_paths,
)
from .structure import ObjectType, Ontology, PrecedenceRule, Structure

LOOKUP_NO_LINK = "lookup_no_link"
LOOKUP_OVER_LINKS = "lookup_over_links"
JOIN_ACROSS_SOURCES = "join_across_sources"
ABSENT_VALUE = "absent_value"
CONFLICT_RESOLVED = "conflict_resolved"
CONFLICT_UNRESOLVED = "conflict_unresolved"

Reason = LinkExclusion | Literal[
    "key_or_naming_property", "name_missing_or_not_unique", "name_not_in_records",
    "absent_multiple_sources",
    "source_has_no_record", "sources_agree", "no_eligible_link_target",
]


class ElementCoverage(Artifact):
    kind: str
    eligible: int = 0
    probes_by_family: dict[str, int] = {}
    excluded: dict[Reason, list[str]] = {}
    excluded_targets: dict[str, list[str]] = Field(default_factory=dict, exclude_if=lambda value: not value)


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
               sources: set[str], conflict: bool, absent: bool) -> Reason | None:
    if prop in (owner.key_property, owner.naming_property):
        return "key_or_naming_property"
    if not unique:
        return "name_missing_or_not_unique"
    if not name_sources:
        return "name_not_in_records"
    if not conflict:
        if absent and len(sources) > 1:
            return "absent_multiple_sources"
        if any(structure.sources[s].kind != "records" for s in sources):
            return "source_not_materialised_as_records"
        if len(sources) > 1:
            return "sources_agree"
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
    covered_by: dict[str, set[str]] = defaultdict(set)
    excluded_by: dict[str, dict[str, set[Reason]]] = defaultdict(dict)

    def count_probe(family: str, owners: list[tuple[str, str]]) -> None:
        for element, instance in owners:
            covered_by[element].add(instance)
        for element in {element for element, _ in owners}:
            families = elements[element].probes_by_family
            families[family] = families.get(family, 0) + 1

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
        excluded_links = link_exclusions(structure, obj)
        for step in obj.links:
            why_link: Reason = excluded_links[step] if step in excluded_links else "no_eligible_link_target"
            for element in (step, obj.object_type, *structure.links[step].sources):
                reasons[element].add(why_link)
        for prop, declaration in sorted(structure.properties.items()):
            if declaration.owner != obj.object_type:
                continue
            absent = prop not in obj.properties and prop not in conflicts
            if absent and prop in (naming, owner.key_property):
                continue
            declared = set(obj.dates if prop == owner.key_property else structure.properties[prop].sources)
            values = conflicts.get(prop, {})
            sources = set(values) if values else declared
            if absent:
                sources = declared.intersection(obj.dates)
            dependencies = {obj.object_type, prop, *sources}
            if name is not None:
                dependencies.add(naming)
            if len(name_sources) == 1:
                dependencies.update(name_sources)
            applicable = applicable_precedence_rule(ontology, prop, clean.today) if values else None
            if applicable and governance:
                dependencies.update((applicable[0], governance.documents_source))
            for source in declared - sources if values else ():
                reasons[source].add("source_has_no_record" if structure.sources[source].kind == "records"
                                    else "source_not_materialised_as_records")
            reason = _exclusion(structure, owner, prop, unique, name_sources, declared, bool(values), absent)
            if reason is not None:
                for element in dependencies:
                    reasons[element].add(reason)
                continue
            family = LOOKUP_NO_LINK
            if absent:
                family = ABSENT_VALUE
                source, = declared
                dependencies.add(source if source in name_sources else min(name_sources))
            elif not values and declared.isdisjoint(name_sources):
                family = JOIN_ACROSS_SOURCES
                dependencies.add(min(name_sources))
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
            if family in (CONFLICT_UNRESOLVED, ABSENT_VALUE):
                counts.refusals += 1
                refused.add(prop)
            else:
                answered.add(prop)
            count_probe(family, [(element, identifier) for element in dependencies])
        for element, why in reasons.items():
            excluded_by[element][identifier] = why
        if not unique or not name_sources:
            continue
        for path, target in lookup_paths(structure, clean, identifier):
            if not path:
                continue
            steps = [step for _, step in path]
            other = clean.instances[target]
            target_type = structure.object_types[other.object_type]
            if plan:
                for prop in sorted(plan.conflicts.get(target, {})):
                    skipped = elements[steps[-1]].excluded_targets
                    skipped.setdefault("linked_property_in_conflict", []).append(".".join((identifier, *steps, prop)))
            owners = [(obj.object_type, identifier), (naming, identifier), (other.object_type, target)]
            if len(name_sources) == 1:
                owners.append((min(name_sources), identifier))
            for origin, step in path:
                link = structure.links[step]
                source = min(s for s in link.sources if s in clean.instances[origin].dates)
                owners.extend([(link.from_type, origin), (step, origin), (source, origin)])
            for prop in other.properties:
                if prop in (target_type.key_property, target_type.naming_property):
                    continue
                holding = structure.properties[prop].sources
                if len(holding) == 1 and structure.sources[holding[0]].kind == "records":
                    count_probe(LOOKUP_OVER_LINKS, [*owners, (prop, target), (holding[0], target)])
                    answered.add(prop)
    for element, row in elements.items():
        covered = covered_by[element]
        row.eligible = len(covered | excluded_by[element].keys())
        for instance, why in excluded_by[element].items():
            if instance not in covered:
                for reason in sorted(why):
                    row.excluded.setdefault(reason, []).append(instance)
    for prop in answered & refused:
        counts.answer_and_refusal[prop] = True
    return Inventory(elements=elements, discrimination=counts)


def non_discriminating_rules(ontology: Ontology, clean: CleanInstances, plan: ConflictPlan | None) -> list[str]:
    if ontology.governance is None:
        return []
    if ontology.has_periods():
        return sorted(name for name, rule in ontology.governance.precedence_rules.items()
                      if rule.criterion != "most_recent")
    counts = coverage_inventory(ontology, clean, plan).discrimination.older_wins_by_rule
    return sorted(name for name, rule in ontology.governance.precedence_rules.items()
                  if rule.criterion != "most_recent" and not counts[name])
