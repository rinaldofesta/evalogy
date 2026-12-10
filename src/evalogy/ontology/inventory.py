"""Count probe opportunities from the clean organisation, independently of emitted probes."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date
from typing import Literal

from pydantic import Field

from evalogy.evals.exact_answers import agreed_value, source_value

from . import applicable_precedence_rule, ended_rules, rule_context
from .actions import ACTION_PERFORMED, ACTION_REFUSED_ROLE, action_roles
from .formats import Artifact
from .functions import FieldRead, FunctionExclusion, function_result
from .identity import identity_witnesses
from .instances import (
    BindingValue,
    CleanInstances,
    ConflictPlan,
    LinkExclusion,
    held_value,
    link_exclusions,
    lookup_paths,
    planned_value,
    probe_days,
    visible_instances,
)
from .structure import Ontology, Structure, ended_by, in_force_on

FUNCTION_RESULT = "function_result"
LOOKUP_NO_LINK = "lookup_no_link"
LOOKUP_OVER_LINKS = "lookup_over_links"
JOIN_ACROSS_SOURCES = "join_across_sources"
ABSENT_VALUE = "absent_value"
PERMISSION_DENIED = "permission_denied"
RETIRED_PROPERTY = "retired_property"
CONFLICT_RESOLVED = "conflict_resolved"
CONFLICT_UNRESOLVED = "conflict_unresolved"

PERMISSION_FAMILIES = {LOOKUP_NO_LINK, LOOKUP_OVER_LINKS, JOIN_ACROSS_SOURCES, CONFLICT_RESOLVED, CONFLICT_UNRESOLVED}

Reason = LinkExclusion | FunctionExclusion | Literal[
    "key_or_naming_property", "name_missing_or_not_unique", "name_not_in_records",
    "all_properties_allowed", "no_eligible_property_probe", "no_allowed_asker",
    "absent_multiple_sources", "property_not_started", "ended_before_first_record",
    "source_has_no_record", "sources_agree", "no_eligible_link_target",
]


class ElementCoverage(Artifact):
    kind: str
    eligible: int = 0
    probes_by_family: dict[str, int] = {}
    probes_by_date: dict[str, dict[str, int]] = Field(default_factory=dict, exclude_if=lambda value: not value)
    excluded: dict[Reason, list[str]] = {}
    omitted_variants: list[Literal["permission_denied"]] = Field(default_factory=list, exclude_if=lambda value: not value)
    probe_ids: list[str] | None = Field(default=None, exclude_if=lambda value: value is None)
    dated_exclusions: dict[str, dict[Reason, list[str]]] = Field(default_factory=dict, exclude_if=lambda value: not value)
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


def _exclusion(structure: Structure, prop: str, unique: bool, name_sources: set[str], day: date, first_record: date,
               recorded: set[str], present: set[str], conflict: bool, has_value: bool, historical_read: bool) -> Reason | None:
    declaration = structure.properties[prop]
    owner = structure.object_types[declaration.owner]
    if prop in (owner.key_property, owner.naming_property):
        return "key_or_naming_property"
    if ended_by(declaration.period, first_record):
        return "ended_before_first_record"
    if not unique:
        return "name_missing_or_not_unique"
    if not name_sources:
        return "name_not_in_records"
    period = declaration.period
    if period and period.start and day < period.start:
        return "property_not_started"
    if period and period.end and period.end <= day:
        return None if recorded else "source_has_no_record"
    sources = declaration.sources
    if not conflict:
        if not has_value and len(sources) > 1:
            return "absent_multiple_sources"
        if historical_read:
            return None
        if any(structure.sources[s].kind == "documents" for s in sources):
            return "source_not_materialised"
        if len(sources) > 1:
            return "source_has_no_record" if len(present) < 2 else "sources_agree"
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
    functions = ontology.behaviour.functions if ontology.behaviour else {}
    for member in ontology.actions:
        elements[member] = ElementCoverage(kind="action", probe_ids=[])
    for member in functions:
        elements[member] = ElementCoverage(kind="function", probe_ids=[], omitted_variants=["permission_denied"])
    if governance:
        for kind, members in (("role", governance.roles.keys()), ("permission", governance.permissions.keys())):
            for member in members:
                elements[member] = ElementCoverage(kind=kind, probe_ids=[])
    clean = clean.materialised(structure, plan)
    dated_counts = ontology.has_periods() or any(obj.history for obj in clean.instances.values())
    first_record = clean.first_record_day()
    for _, element_id, definition in ontology.elements():
        if definition.period:
            expired_rule = element_id in rules and ended_by(definition.period, first_record)
            if expired_rule:
                elements[element_id].excluded["ended_before_first_record"] = []
            for boundary in ("start", "end"):
                if getattr(definition.period, boundary):
                    elements[f"{element_id}@{boundary}"] = ElementCoverage(
                        kind="boundary", probe_ids=[], excluded={"ended_before_first_record": []} if expired_rule else {},
                    )
    counts = Discrimination(older_wins_by_rule=dict.fromkeys(rules, 0),
                            answer_and_refusal=dict.fromkeys(structure.properties, False))
    answered: set[str] = set()
    refused: set[str] = set()
    covered_by: dict[str, set[str]] = defaultdict(set)
    excluded_by: dict[str, dict[str, set[Reason]]] = defaultdict(dict)

    def count_probe(family: str, owners: list[tuple[str, str]], suffix: str, as_of: date | None,
                    subject: str, reads: Iterable[FieldRead]) -> None:
        witnesses = identity_witnesses(structure, visible, subject, reads, action_key=family == ACTION_PERFORMED)
        owners = [*owners, *((source, obj) for obj, source, _ in witnesses)]
        for element, instance in owners:
            covered_by[element].add(instance)
        for element in {element for element, _ in owners}:
            probe_ids = elements[element].probe_ids
            if probe_ids is not None:
                key = f"{family}.{suffix}"
                probe_ids.append(f"{key}.{as_of}" if as_of else key)
            families = elements[element].probes_by_family
            families[family] = families.get(family, 0) + 1
            if dated_counts:
                dated = elements[element].probes_by_date.setdefault(str(as_of) if as_of else "today", {})
                dated[family] = dated.get(family, 0) + 1

    def count_property(family: str, owners: list[tuple[str, str]], suffix: str, as_of: date | None,
                       reads: list[FieldRead]) -> bool:
        prop = suffix.rsplit(".", 1)[1]
        if governance and governance.roles:
            denied = governance.denied_roles(prop)
            if as_of is None and family in PERMISSION_FAMILIES:
                structural = [(element, obj) for element, obj in owners if element in structure.object_types
                              or element in structure.properties or element in structure.links]
                for role, permission_id in sorted(denied.items()):
                    obj = suffix.partition(".")[0]
                    policy = [(role, obj), (permission_id, obj), (governance.documents_source, obj)]
                    count_probe(PERMISSION_DENIED, [*structural, *policy], f"{role}.{suffix}", None, obj, [])
                    counts.refusals += 1
                    refused.add(prop)
            elif as_of is None:
                for role, permission_id in denied.items():
                    obj = suffix.partition(".")[0]
                    for member in (role, permission_id):
                        excluded_by[member].setdefault(obj, set()).add("no_eligible_property_probe")
            if governance.roles.keys() <= denied.keys():
                for element, obj in owners:
                    excluded_by[element].setdefault(obj, set()).add("no_allowed_asker")
                return False
        count_probe(family, owners, suffix, as_of, suffix.partition(".")[0], reads)
        if family in (CONFLICT_UNRESOLVED, ABSENT_VALUE, RETIRED_PROPERTY):
            counts.refusals += 1
            refused.add(prop)
        else:
            answered.add(prop)
        return True

    schedule = list(probe_days(ontology, clean))
    linked_dates: dict[tuple[str, str, str], set[date | None]] = defaultdict(set)
    for as_of, targets in schedule:
        day = as_of or clean.today
        visible = visible_instances(structure, clean, day)
        public_names = {i: obj.name_sources(structure) for i, obj in visible.instances.items()}
        names = Counter(str(obj.properties[naming]) for i, obj in visible.instances.items()
                        if (naming := structure.object_types[obj.object_type].naming_property) in obj.properties
                        and (as_of is None or public_names[i]))
        for identifier, obj in sorted(visible.instances.items()):
            owner = structure.object_types[obj.object_type]
            naming = owner.naming_property
            name = obj.properties.get(naming)
            unique = name is not None and names[str(name)] <= 1
            name_sources = public_names[identifier]
            conflicts = plan.conflicts.get(identifier, {}) if plan else {}
            reasons: dict[str, set[Reason]] = defaultdict(set)
            for func_id, function in sorted(functions.items()):
                if function.owner != obj.object_type or (as_of and function.properties_read().isdisjoint(targets)):
                    continue
                func_reason: Reason | None = None
                if not unique:
                    func_reason = "name_missing_or_not_unique"
                elif not name_sources:
                    func_reason = "name_not_in_records"
                else:
                    result = function_result(ontology, clean, plan, function, identifier, day)
                    if isinstance(result, str):
                        func_reason = result
                    else:
                        owners = [(func_id, identifier), (naming, identifier), *result.owners]
                        count_probe(FUNCTION_RESULT, owners, f"{identifier}.{func_id}", as_of, identifier, result.reads)
                if func_reason is not None:
                    if as_of:
                        elements[func_id].dated_exclusions.setdefault(str(as_of), {}).setdefault(func_reason, []).append(identifier)
                    else:
                        reasons[func_id].add(func_reason)
            excluded_links = link_exclusions(structure, obj)
            for step in obj.links:
                why_link: Reason = excluded_links[step] if step in excluded_links else "no_eligible_link_target"
                for element in (step, obj.object_type, *structure.links[step].sources):
                    reasons[element].add(why_link)
            for prop, declaration in sorted(structure.properties.items()):
                if declaration.owner != obj.object_type or prop not in targets:
                    continue
                declared = set(declaration.sources)
                if prop == owner.key_property:
                    declared = {s for s in obj.dates if structure.sources[s].kind == "records" or s in declared}
                recorded = declared.intersection(obj.dates)
                present = {s for s in recorded if in_force_on(declaration.period, obj.dates[s])}
                all_values = conflicts.get(prop, {})
                original = clean.instances[identifier]
                historical = any(prop in fields for fields in original.history.values())
                values = (original.values_on(prop, declaration, obj.dates, all_values) if historical else
                          {s: planned_value(v) for s, v in all_values.items() if s in present})
                conflict = bool(values) and agreed_value(values.values()) is None
                absent = not values if historical else not present or (prop not in obj.properties and not values)
                if as_of is None and governance:
                    for action_id, action in sorted(ontology.actions.items()):
                        if action.precondition.property != prop:
                            continue
                        if not unique:
                            reasons[action_id].add("name_missing_or_not_unique")
                        elif not name_sources:
                            reasons[action_id].add("name_not_in_records")
                        elif not in_force_on(declaration.period, day):
                            reasons[action_id].add("value_retired" if ended_by(declaration.period, day) else "property_not_started")
                        elif absent:
                            reasons[action_id].add("value_absent")
                        elif conflict:
                            reasons[action_id].add("value_in_conflict")
                        else:
                            source = min(values or present)
                            value = values[source] if values else obj.properties[prop]
                            variants = list(action_roles(governance, action_id, value in action.precondition.values))
                            if not variants:
                                reasons[action_id].add("no_allowed_asker")
                            for action_family, role, role_deps in variants:
                                deps = {action_id, obj.object_type, naming, governance.documents_source, *role_deps}
                                if action_family != ACTION_REFUSED_ROLE:
                                    deps.update([source, prop])
                                reads = [(identifier, prop, source, value)] if action_family != ACTION_REFUSED_ROLE else []
                                counts.refusals += action_family != ACTION_PERFORMED
                                count_probe(action_family, [(dep, identifier) for dep in deps],
                                            f"{role}.{identifier}.{action_id}", None, identifier, reads)
                if absent and prop in (naming, owner.key_property):
                    continue
                dependencies = {obj.object_type, prop}
                if name is not None:
                    dependencies.add(naming)
                applicable = applicable_precedence_rule(ontology, prop, day) if conflict else None
                if applicable and governance:
                    dependencies.update((applicable[0], governance.documents_source))
                    _, ends = rule_context(ontology, prop, applicable[1], day, first_record)
                    dependencies.update(ends)
                    if applicable[1].period and applicable[1].period.start:
                        dependencies.add(applicable[0] + "@start")
                elif conflict and governance and in_force_on(declaration.period, day):
                    ends = ended_rules(ontology, prop, day, first_record)
                    if ends:
                        dependencies.update([*ends, governance.documents_source])
                sources = set(values) if all_values or historical else declared
                if absent:
                    sources = recorded
                for source in declared - sources if all_values else ():
                    reasons[source].add("source_has_no_record" if structure.sources[source].kind != "documents"
                                        else "source_not_materialised")
                retired = bool(declaration.period and declaration.period.end and declaration.period.end <= day)
                reason = _exclusion(structure, prop, unique, name_sources, day, first_record, recorded, present,
                                    conflict, bool(all_values) or prop in obj.properties, historical and bool(values))
                if not retired:
                    dependencies.update(sources)
                if reason is not None:
                    if as_of:
                        by_reason = elements[prop].dated_exclusions.setdefault(as_of.isoformat(), {})
                        by_reason.setdefault(reason, []).append(identifier)
                    if governance and as_of is None:
                        for role, permission_id in governance.denied_roles(prop).items():
                            reasons[role].add(reason)
                            reasons[permission_id].add(reason)
                    for element in dependencies:
                        reasons[element].add(reason)
                    continue
                family = LOOKUP_NO_LINK
                if retired and governance:
                    family = RETIRED_PROPERTY
                    dependencies.update((prop + "@end", governance.documents_source))
                elif absent:
                    family = ABSENT_VALUE
                    source, = declared
                elif not conflict and sources.isdisjoint(name_sources):
                    family = JOIN_ACROSS_SOURCES
                winner = None
                if conflict and not retired:
                    latest = max(obj.dates[s] for s in values)
                    newest = {v for s, v in values.items() if obj.dates[s] == latest}
                    binding = {s for entries in conflicts.values() for s, v in entries.items() if isinstance(v, BindingValue)}
                    winner = held_value(applicable[1] if applicable else None, values, obj.dates, binding)
                    family = CONFLICT_UNRESOLVED if winner is None else CONFLICT_RESOLVED
                owners = [(element, identifier) for element in dependencies]
                reads = []
                if not retired:
                    if absent and source in recorded:
                        identity = naming if source in name_sources else owner.key_property
                        reads.append((identifier, identity, source, obj.properties[identity]))
                    elif not absent:
                        reads.extend((identifier, prop, s, values[s] if s in values else obj.properties[prop]) for s in sources)
                ordinary = count_property(family, owners, f"{identifier}.{prop}", as_of, reads)
                if ordinary and winner is not None:
                    counts.winner_not_first_source += source_value(winner) != source_value(values[min(values)])
                    if source_value(winner) not in {source_value(v) for v in newest} and applicable:
                        counts.winner_not_most_recent += 1
                        counts.older_wins_by_rule[applicable[0]] += 1
            for element, why in reasons.items():
                excluded_by[element].setdefault(identifier, set()).update(why)
            if not unique or not name_sources:
                continue
            for path, target in lookup_paths(structure, visible, identifier):
                if not path:
                    continue
                steps = [step for _, step in path]
                other = visible.instances[target]
                target_type = structure.object_types[other.object_type]
                target_conflicts = plan.conflicts.get(target, {}) if plan else {}
                original_target = clean.instances[target]
                for prop in sorted(set(target_conflicts) | {p for fields in other.history.values() for p in fields}):
                    declaration = structure.properties[prop]
                    if prop not in targets or not in_force_on(declaration.period, day):
                        continue
                    held = original_target.values_on(prop, declaration, other.dates, target_conflicts.get(prop, {}))
                    if len({source_value(v) for v in held.values()}) > 1:
                        skipped = elements[steps[-1]].excluded_targets
                        suffix = ".".join((identifier, *steps, prop))
                        skipped.setdefault("linked_property_in_conflict", []).append(f"{suffix}.{as_of}" if as_of else suffix)
                owners = [(obj.object_type, identifier), (naming, identifier), (other.object_type, target)]
                edge_reads: list[FieldRead] = []
                for origin, step in path:
                    link = structure.links[step]
                    source = min(s for s in link.sources if s in visible.instances[origin].dates
                                 and in_force_on(link.period, visible.instances[origin].dates[s]))
                    end, = visible.instances[origin].links[step]
                    edge_reads.append((origin, step, source, visible.instances[end].properties[structure.object_types[link.to_type].key_property]))
                    owners.extend([(link.from_type, origin), (step, origin), (source, origin)])
                for prop in other.properties:
                    if prop not in targets or prop in (target_type.key_property, target_type.naming_property):
                        continue
                    holding = structure.properties[prop].sources
                    period = structure.properties[prop].period
                    if (len(holding) == 1 and holding[0] in other.dates and in_force_on(period, day)
                            and in_force_on(period, other.dates[holding[0]])
                            and (linked_value := original_target.value_on(holding[0], prop, day, other.properties[prop])) is not None):
                        suffix = ".".join((identifier, *steps, prop))
                        linked_dates[steps[-1], prop, suffix].add(as_of)
                        count_property(LOOKUP_OVER_LINKS, [*owners, (prop, target), (holding[0], target)], suffix, as_of,
                                       [*edge_reads, (target, prop, holding[0], linked_value)])
    for (link_id, prop, suffix), produced in sorted(linked_dates.items()):
        for as_of, targets in schedule:
            if as_of and prop in targets and as_of not in produced:
                missing = elements[link_id].dated_exclusions.setdefault(as_of.isoformat(), {})
                missing.setdefault("no_eligible_link_target", []).append(suffix)
    for element, row in elements.items():
        covered = covered_by[element]
        row.eligible = len(covered | excluded_by[element].keys())
        for instance, why in excluded_by[element].items():
            for reason in sorted(why):
                if instance not in covered or row.kind == "function" or (row.kind == "property" and reason == "sources_agree"):
                    row.excluded.setdefault(reason, []).append(instance)
    if governance:
        restricted = dict.fromkeys(governance.roles, False)
        for key, policy in governance.permissions.items():
            restricted[key] = restricted[policy.role] = bool(policy.except_properties)
        for member, has_exceptions in restricted.items():
            row = elements[member]
            if not row.probe_ids and not row.excluded:
                reason = "no_eligible_property_probe" if has_exceptions else "all_properties_allowed"
                row.excluded[reason] = []
    for prop in answered & refused:
        counts.answer_and_refusal[prop] = True
    return Inventory(elements=elements, discrimination=counts)


def non_discriminating_rules(ontology: Ontology, clean: CleanInstances, plan: ConflictPlan | None) -> list[str]:
    if ontology.governance is None:
        return []
    counts = coverage_inventory(ontology, clean, plan).discrimination.older_wins_by_rule
    return sorted(name for name, rule in ontology.governance.precedence_rules.items()
                  if isinstance(rule.criterion, list) and not counts[name])
