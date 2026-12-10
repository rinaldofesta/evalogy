"""Render the public definitions of an ontology in a stable order."""

from collections.abc import Iterable

from .functions import function_description
from .structure import Element, OneOf, Ontology, PropertyScope


def _period(element: Element) -> str:
    period = element.period
    parts = []
    if period and period.start:
        parts.append(f"from {period.start} inclusive")
    if period and period.end:
        parts.append(f"until {period.end} exclusive")
    return " (" + ", ".join(parts) + ")" if parts else ""


def _label(name: str) -> str:
    return name.replace("_", " ")


def _named(label: str, identifier: str) -> str:
    return label if label == identifier else f"{label} ({identifier})"


def render_ontology(ontology: Ontology) -> str:
    structure = ontology.structure
    governance = ontology.governance
    lines = ["This is the organisation's ontology: what exists, what can be done, and what holds and for whom."]

    def section(title: str, rows: Iterable[str]) -> None:
        lines.append(title)
        lines.extend(f"- {row}" for row in rows)

    def field(name: str) -> str:
        owner = structure.properties[name].owner
        return _named(_label(structure.field_name(owner, name)), name)

    section("Sources", (f"{name}: {source.kind}{_period(source)}" for name, source in sorted(structure.sources.items())))
    section("Object types", (f"{_label(name)}: identified by {field(obj.key_property)}, named by {field(obj.naming_property)}{_period(obj)}"
                             for name, obj in sorted(structure.object_types.items())))
    properties = []
    for name, prop in sorted(structure.properties.items()):
        kind = prop.value_type
        value_type = f"one of {', '.join(kind.one_of)}" if isinstance(kind, OneOf) else kind
        properties.append(f"{field(name)} of {_label(prop.owner)}: {value_type}, recorded by {', '.join(prop.sources)}{_period(prop)}")
    section("Properties", properties)
    section("Links", (f"{_label(structure.field_name(link.from_type, name))}: {_label(link.from_type)} to {_label(link.to_type)}, "
                      f"{_label(link.cardinality)}, recorded by {', '.join(link.sources)}{_period(link)}"
                      for name, link in sorted(structure.links.items())))
    functions = ontology.behaviour.functions if ontology.behaviour else {}
    section("Functions", (f"{_label(name)}: {function_description(fn, structure, 'the ' + _label(fn.owner))}{_period(fn)}"
                          for name, fn in sorted(functions.items())))
    section("Actions", (f"{_named(_label(name), name)} on {_label(action.owner)}: only when {field(action.precondition.property)} "
                        f"is {' or '.join(map(str, action.precondition.values))}{_period(action)}"
                        for name, action in sorted(ontology.actions.items())))
    rules = []
    for name, rule in sorted(governance.precedence_rules.items()) if governance else []:
        scope = "every property"
        if isinstance(rule.scope, PropertyScope):
            scope = field(rule.scope.property)
        elif rule.scope != "all":
            scope = "every property of " + _named(_label(rule.scope.object_type), rule.scope.object_type)
        criterion = ("first available source in order " + ", ".join(rule.criterion)
                     if isinstance(rule.criterion, list) else _label(rule.criterion))
        rules.append(f"{name}: {scope}, {criterion}{_period(rule)}")
    section("Precedence rules (property before object type before all)", rules)
    section("Roles", (_named(_label(name), name) + _period(role) for name, role in sorted(governance.roles.items()))
            if governance else [])
    permissions = []
    for name, perm in sorted(governance.permissions.items()) if governance else []:
        exceptions = ", ".join(map(field, perm.except_properties))
        actions = ", ".join(_named(_label(a), a) for a in perm.actions)
        told = f"every property except {exceptions}" if exceptions else "every property"
        permissions.append(f"{name}: {_named(_label(perm.role), perm.role)} may be told {told} and may perform "
                           f"{actions or 'no actions'}{_period(perm)}")
    section("Permissions (by default a role may be told every property and perform no actions)", permissions)
    return "\n".join(lines)
