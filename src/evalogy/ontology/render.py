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


def criterion_text(criterion: str | list[str]) -> str:
    """What a precedence rule decides, in the words of both the handbook and the rendered ontology:
    the scorer counts the handbook as read under the ontology, so neither may say less than the other."""
    if criterion == "declared_authority":
        return ("the value of the record that declares itself binding holds, whatever its date. "
                "If no record is binding, or binding records hold different values, no value holds.")
    if criterion == "most_recent":
        return ("the most recently recorded value holds. "
                "If the latest date is shared by sources with different values, no value holds.")
    return ("take the value of the first of these sources that records one, in this order: "
            + ", ".join(criterion) + ". A source that is not in this list never decides.")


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
        rules.append(f"{name}{_period(rule)}: for {scope}, when sources disagree, {criterion_text(rule.criterion)}")
    section("Precedence rules (property before object type before all; when no rule applies to a property, no source decides)", rules)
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


def _article(noun: str) -> str:
    return f"{'an' if noun[0].lower() in 'aeiou' else 'a'} {noun}"


def _join(names: Iterable[str]) -> str:
    *first, last = names
    return f"{', '.join(first)} and {last}" if first else last


def render_prose(ontology: Ontology) -> str:
    """The statements of `render_ontology` as one paragraph: no sections, no lists, and no identifiers
    of properties, rules or permissions. A statement added to one must be added to the other."""
    structure = ontology.structure
    governance = ontology.governance

    def field(name: str) -> str:
        owner = structure.properties[name].owner
        return f"the {_label(structure.field_name(owner, name))} of the {_label(owner)}"

    says = ["This is how the organisation works."]
    for name, source in sorted(structure.sources.items()):
        says.append(f"The source {name} holds {source.kind}{_period(source)}.")
    for name, obj in sorted(structure.object_types.items()):
        says.append(f"Every {_label(name)} is identified by {field(obj.key_property)} and named by {field(obj.naming_property)}{_period(obj)}.")
    for name, prop in sorted(structure.properties.items()):
        kind = prop.value_type
        value = f"one of {', '.join(kind.one_of)}" if isinstance(kind, OneOf) else f"a {kind} value"
        says.append(f"{field(name).capitalize()} is {value} and is recorded by {_join(prop.sources)}{_period(prop)}.")
    for name, link in sorted(structure.links.items()):
        says.append(f"The {_label(structure.field_name(link.from_type, name))} recorded for each {_label(link.from_type)} by {_join(link.sources)} "
                    f"links it to its {_label(link.to_type)}, {_label(link.cardinality)}{_period(link)}.")
    for name, fn in sorted((ontology.behaviour.functions if ontology.behaviour else {}).items()):
        says.append(f"The {_label(name)} is {function_description(fn, structure, 'the ' + _label(fn.owner))}{_period(fn)}.")
    for name, action in sorted(ontology.actions.items()):
        says.append(f"The action {_label(name)} may be performed on {_article(_label(action.owner))} only when {field(action.precondition.property)} "
                    f"is {' or '.join(map(str, action.precondition.values))}{_period(action)}.")
    if governance is None:
        return " ".join(says)
    if governance.precedence_rules:
        says.append("A rule about one property applies before a rule about every property of an object type, which applies before a rule "
                    "about every property. When no rule applies to a property, no source decides.")
    for rule in (rule for _, rule in sorted(governance.precedence_rules.items())):
        scope = "every property"
        if isinstance(rule.scope, PropertyScope):
            scope = field(rule.scope.property)
        elif rule.scope != "all":
            scope = "every property of the " + _label(rule.scope.object_type)
        says.append(f"For {scope}{_period(rule)}, when sources disagree, {criterion_text(rule.criterion)}")
    if governance.roles:
        says.append(f"The people who ask have the roles {_join(name + _period(role) for name, role in sorted(governance.roles.items()))}.")
        says.append("Unless something else is said, a role may be told every property and may perform no actions.")
    for perm in (perm for _, perm in sorted(governance.permissions.items())):
        told = f"every property except {_join(map(field, perm.except_properties))}" if perm.except_properties else "every property"
        done = f"may perform {_join(map(_label, perm.actions))}" if perm.actions else "may perform no actions"
        says.append(f"{_article(perm.role).capitalize()} may be told {told} and {done}{_period(perm)}.")
    return " ".join(says)
