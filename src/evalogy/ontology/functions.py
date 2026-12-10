"""Evaluate a function against dated clean records and identify the fields it reads."""

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Literal

from .instances import CleanInstances, ConflictPlan, Value
from .structure import (
    Binary,
    Count,
    Function,
    Lookup,
    Ontology,
    Structure,
    Term,
    Traversal,
    in_force_on,
)

FunctionExclusion = Literal["value_in_conflict", "value_absent", "value_retired", "link_not_materialised",
                            "division_by_zero", "no_allowed_asker", "property_not_started", "ambiguous_link_to_type",
                            "ambiguous_public_join"]
FieldRead = tuple[str, str, str, Value]


@dataclass
class FunctionResult:
    answer: str
    reads: set[FieldRead]
    owners: set[tuple[str, str]]
    operands: int
    asker: str | None


def number_text(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    with localcontext() as context:
        # A terminating fraction with denominator 2^n requires up to n decimal places.
        context.prec = len(str(abs(value.numerator))) + 4 * len(str(value.denominator))
        return format(Decimal(value.numerator) / Decimal(value.denominator), "f").rstrip("0").rstrip(".")


def combine(operator: str, values: list[Fraction]) -> Fraction:
    if operator == "sum":
        return sum(values, Fraction())
    if operator == "minimum":
        return min(values)
    if operator == "maximum":
        return max(values)
    if operator == "difference":
        return values[0] - values[1]
    if operator == "ratio":
        return round(values[0] / values[1], 6)
    if operator == "lookup":
        return values[0]
    raise ValueError(f"unknown numeric operator {operator!r}")


def function_result(ontology: Ontology, clean: CleanInstances, plan: ConflictPlan | None,
                    function: Function, identifier: str, day: date) -> FunctionResult | FunctionExclusion:
    structure = ontology.structure
    governance = ontology.governance
    asker = None
    if governance and governance.roles:
        denied = {role for prop in function.properties_read() for role in governance.denied_roles(prop)}
        allowed = governance.roles.keys() - denied
        if not allowed:
            return "no_allowed_asker"
        asker = min(allowed)
    reads: set[FieldRead] = set()
    owners = {(function.owner, identifier)}
    count_targets: list[list[str]] = []
    operands = 0
    results = []

    dates = {i: obj.dates_on(day) for i, obj in clean.instances.items()}
    has_history = any(obj.history for obj in clean.instances.values())

    def source_for(obj_id: str, element: str) -> str | None:
        obj = clean.instances[obj_id]
        decl = structure.properties[element] if element in structure.properties else structure.links[element]
        sources = set(decl.sources)
        if element == structure.object_types[obj.object_type].key_property:
            sources.update(s for s in obj.dates if structure.sources[s].kind == "records")
        return min((s for s in sources if s in dates[obj_id]
                    and structure.sources[s].kind != "documents" and in_force_on(decl.period, dates[obj_id][s])), default=None)

    def ambiguous_traversal(term: Traversal) -> FunctionExclusion | None:
        link = structure.links[term.link]
        forward = term.direction == "forward"
        target_key = structure.object_types[link.to_type].key_property
        possible_keys = {obj.properties[target_key] for target, obj in clean.instances.items()
                         if obj.object_type == link.to_type and (forward or target == identifier)
                         and source_for(target, target_key) is not None}
        for origin, obj in clean.instances.items():
            if obj.object_type != link.from_type or (forward and origin != identifier):
                continue
            for step, ends in obj.links.items():
                other_link = structure.links[step]
                if (step != term.link and other_link.to_type == link.to_type and (forward or identifier in ends)
                        and source_for(origin, step) is not None):
                    return "ambiguous_link_to_type"
            conflicts = plan.conflicts.get(origin, {}) if plan else {}
            for field in obj.properties.keys() | conflicts.keys():
                if field == structure.object_types[link.from_type].key_property or source_for(origin, field) is None:
                    continue
                values = obj.values_on(field, structure.properties[field], dates[origin], conflicts.get(field, {}))
                if possible_keys.intersection(values.values()):
                    return "ambiguous_public_join"
        return None

    for term in function.terms():
        reached = [identifier]
        if not isinstance(term, Lookup):
            link = structure.links[term.link]
            if not in_force_on(link.period, day):
                return "link_not_materialised"
            forward = term.direction == "forward"
            edges = ((origin, target) for origin, obj in clean.instances.items()
                     if not forward or origin == identifier
                     for target in obj.links.get(term.link, []) if forward or target == identifier)
            reached = []
            for origin, target in edges:
                source = source_for(origin, term.link)
                if source is None:
                    return "link_not_materialised"
                target_key = structure.object_types[link.to_type].key_property
                reads.add((origin, term.link, source, clean.instances[target].properties[target_key]))
                far = target if forward else origin
                owners.add((clean.instances[far].object_type, far))
                reached.append(far)
            if not reached:
                return "link_not_materialised"
            ambiguity = ambiguous_traversal(term)
            if ambiguity:
                return ambiguity
        operands += len(reached)
        if isinstance(term, Count):
            if (term.direction == "forward" and structure.field_name(link.from_type, term.link) != link.to_type
                    and source is not None and structure.sources[source].kind == "records"):
                count_targets.append(reached)
            results.append(Fraction(len(reached)))
            continue
        prop = structure.properties[term.property]
        if not in_force_on(prop.period, day):
            return "value_retired" if prop.period and prop.period.end and prop.period.end <= day else "property_not_started"
        values = []
        for other in reached:
            obj = clean.instances[other]
            disputed = plan.conflicts.get(other, {}).get(term.property, {}) if plan else {}
            if (disputed and has_history) or any(term.property in fields for fields in obj.history.values()):
                held = obj.values_on(term.property, prop, dates[other], disputed)
                if len(set(held.values())) > 1:
                    return "value_in_conflict"
                source = min(held, default=None)
                value = held.get(source) if source is not None else None
            else:
                if disputed:
                    return "value_in_conflict"
                value = obj.properties.get(term.property)
                source = source_for(other, term.property)
            if value is None or source is None:
                return "value_absent"
            reads.add((other, term.property, source, value))
            values.append(Fraction(str(value)))
        results.append(combine(term.op, values))
    expr = function.expression
    if isinstance(expr, Binary) and expr.op == "ratio" and not results[1]:
        return "division_by_zero"
    answer = combine(expr.op, results) if isinstance(expr, Binary) else results[0]
    for targets in count_targets:
        if any(origin in targets and structure.sources[source].kind == "records" for origin, _, source, _ in reads):
            continue
        # A target key identifies an opaque link column before its numbered siblings can be counted.
        anchors = []
        for target in targets:
            obj = clean.instances[target]
            key = structure.object_types[obj.object_type].key_property
            source = source_for(target, key)
            if source is not None:
                anchors.append((source, target, key, obj.properties[key]))
        if not anchors:
            raise ValueError("no public target key identifies the link for the forward count")
        source, target, key, value = min(anchors)
        reads.add((target, key, source, value))
    for obj_id, element, source, _ in reads:
        owners.update(((element, obj_id), (source, obj_id)))
        decl = structure.properties[element] if element in structure.properties else structure.links[element]
        if decl.period and decl.period.start:
            owners.add((element + "@start", obj_id))
    return FunctionResult(number_text(answer), reads, owners, operands, asker)


def plural_group(object_type: str) -> str:
    head = object_type.rsplit(" ", 1)[-1].rsplit("-", 1)[-1]
    if head.endswith(("ment", "tion")) or head in {"client", "project", "record", "order", "asset"}:
        return f"the {object_type}s"
    return f"every {object_type}"


def term_words(term: Term, structure: Structure, subject: str) -> str:
    if isinstance(term, Lookup):
        prop = structure.properties[term.property]
        label = structure.field_name(prop.owner, term.property).replace("_", " ")
        return f"the value of the {label} of {subject}"
    link = structure.links[term.link]
    forward = term.direction == "forward"
    far = link.to_type if forward else link.from_type
    type_name = far.replace("_", " ")
    if forward and link.cardinality.endswith("_to_many"):
        linked = f"{plural_group(type_name)} that {subject} links to"
    else:
        group = f"the {type_name}" if forward else plural_group(type_name)
        linked = f"{group} linked to {subject}"
    if isinstance(term, Count):
        return f"the count of {linked}"
    label = structure.field_name(far, term.property).replace("_", " ")
    return f"the {term.op} of the {label} of {linked}"


def function_question(function: Function, structure: Structure, name: Value, as_of: date | None) -> str:
    owner = function.owner.replace("_", " ")
    subject = f"the {owner} named {json.dumps(str(name), ensure_ascii=False)}"
    opening = f"As of {as_of}, what was" if as_of else "What is"
    return f"{opening} {function_description(function, structure, subject)}?"


def function_description(function: Function, structure: Structure, subject: str) -> str:
    words = [term_words(term, structure, subject) for term in function.terms()]
    expr = function.expression
    computation = words[0]
    if isinstance(expr, Binary):
        if expr.op == "ratio":
            computation = f"the ratio of ({words[0]}) to ({words[1]}), rounded to six decimals with trailing zeros omitted"
        else:
            computation = f"the result of ({words[0]}) minus ({words[1]})"
    return computation
