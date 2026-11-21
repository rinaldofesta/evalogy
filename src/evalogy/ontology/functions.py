"""Evaluate a function against dated clean records and identify the fields it reads."""

import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Literal

from .instances import CleanInstances, ConflictPlan, Value
from .structure import Binary, Count, Function, Lookup, Ontology, Structure, Term, in_force_on

FunctionExclusion = Literal["value_in_conflict", "value_absent", "value_retired", "link_not_materialised",
                            "division_by_zero", "no_allowed_asker", "property_not_started"]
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
    operands = 0
    results = []

    def source_for(obj_id: str, element: str) -> str | None:
        obj = clean.instances[obj_id]
        decl = structure.properties[element] if element in structure.properties else structure.links[element]
        sources = obj.dates if element == structure.object_types[obj.object_type].key_property else decl.sources
        return min((s for s in sources if s in obj.dates and obj.dates[s] <= day
                    and structure.sources[s].kind == "records" and in_force_on(decl.period, obj.dates[s])), default=None)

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
        operands += len(reached)
        if isinstance(term, Count):
            results.append(Fraction(len(reached)))
            continue
        prop = structure.properties[term.property]
        if not in_force_on(prop.period, day):
            return "value_retired" if prop.period and prop.period.end and prop.period.end <= day else "property_not_started"
        values = []
        for other in reached:
            if plan and term.property in plan.conflicts.get(other, {}):
                return "value_in_conflict"
            value = clean.instances[other].properties.get(term.property)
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
    for obj_id, element, source, _ in reads:
        owners.update(((element, obj_id), (source, obj_id)))
        decl = structure.properties[element] if element in structure.properties else structure.links[element]
        if decl.period and decl.period.start:
            owners.add((element + "@start", obj_id))
    return FunctionResult(number_text(answer), reads, owners, operands, asker)


def term_words(term: Term, structure: Structure) -> str:
    if isinstance(term, Lookup):
        prop = structure.properties[term.property]
        return f'value of "{structure.field_name(prop.owner, term.property).replace("_", " ")}"'
    link = structure.links[term.link]
    forward = term.direction == "forward"
    far = link.to_type if forward else link.from_type
    via = structure.field_name(link.from_type, term.link)
    reserved = sorted(field for field in structure.field_names(link.from_type).values()
                      if re.fullmatch(re.escape(via) + r"-[0-9]+", field))
    exceptions = " excluding " + ", ".join(reserved) if reserved else ""
    edge = "pointed to by this object's" if forward else "pointing here through their"
    far_key = structure.field_name(far, structure.object_types[far].key_property)
    group = f'{far} objects (key "{far_key}") {edge} "{via}" link{exceptions}'
    if isinstance(term, Count):
        return f"count of {group}"
    field = structure.field_name(far, term.property).replace("_", " ")
    return f'{term.op} of "{field}" across {group}'


def function_question(function: Function, structure: Structure, name: Value, as_of: date | None) -> str:
    words = [term_words(term, structure) for term in function.terms()]
    expr = function.expression
    computation = words[0]
    if isinstance(expr, Binary):
        if expr.op == "ratio":
            computation = f"ratio of ({words[0]}) to ({words[1]}), rounded to six decimals with trailing zeros omitted"
        else:
            computation = f"difference of ({words[0]}) minus ({words[1]})"
    owner = structure.object_types[function.owner]
    naming = structure.field_name(function.owner, owner.naming_property)
    key = structure.field_name(function.owner, owner.key_property)
    opening = f"As of {as_of}, what was" if as_of else "What is"
    return (f'{opening} the {computation} for the {function.owner} named {json.dumps(str(name), ensure_ascii=False)} '
            f'(name field "{naming}", key "{key}")?')
