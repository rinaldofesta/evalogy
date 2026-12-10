"""Structure elements and their public-source log."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Mapping
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, HttpUrl, ValidationInfo, model_validator

from evalogy.models import SAFE_NAME

from .formats import Artifact, Date, Identifier


def _distinct(values: list[str]) -> list[str]:
    if len(values) != len(set(values)):
        raise ValueError("repeated value")
    return values


def _unordered(values: list[str]) -> list[str]:
    return sorted(_distinct(values))


DistinctIdentifiers = Annotated[list[Identifier], Field(min_length=1), AfterValidator(_unordered)]


class ExistencePeriod(Artifact):
    start: Date | None = Field(default=None, exclude_if=lambda value: value is None)
    end: Date | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _check_bounds(self) -> ExistencePeriod:
        if self.start is not None and self.end is not None and self.start >= self.end:
            raise ValueError("start must be before end")
        return self


def in_force_on(period: ExistencePeriod | None, day: date) -> bool:
    return period is None or ((period.start is None or period.start <= day)
                              and (period.end is None or day < period.end))


def ended_by(period: ExistencePeriod | None, day: date) -> bool:
    return period is not None and period.end is not None and period.end <= day


def _check_contained(period: ExistencePeriod | None, owner: ExistencePeriod | None, location: str) -> None:
    if owner is not None and (
        (owner.start is not None and (period is None or period.start is None or period.start < owner.start))
        or (owner.end is not None and (period is None or period.end is None or period.end > owner.end))
    ):
        raise ValueError(f"{location}.period: lies outside its owner's period")


class Element(Artifact):
    period: Annotated[ExistencePeriod, AfterValidator(
        lambda period: period if period.start is not None or period.end is not None else None
    )] | None = Field(default=None, exclude_if=lambda value: value is None)
    public_source: Identifier | None = None


class Source(Element):
    kind: Literal["records", "documents", "messages"]


class ObjectType(Element):
    key_property: Identifier
    naming_property: Identifier = Field(default_factory=lambda data: data["key_property"])


class OneOf(Artifact):
    one_of: Annotated[list[str], Field(min_length=1), AfterValidator(_distinct)]


class Property(Element):
    owner: Identifier
    value_type: Literal["text", "person", "count", "money", "percent"] | OneOf
    sources: DistinctIdentifiers

    def matches(self, value: str | int | float) -> bool:
        kind = self.value_type
        if isinstance(kind, OneOf):
            return value in kind.one_of
        if kind in ("text", "person"):
            return isinstance(value, str) and bool(value)
        if kind == "count":
            return isinstance(value, int) and value >= 0
        if kind == "percent":
            return isinstance(value, (int, float)) and 0 <= value <= 100
        return isinstance(value, (int, float))


class Link(Element):
    from_type: Identifier
    to_type: Identifier
    cardinality: Literal["one_to_one", "one_to_many", "many_to_one", "many_to_many"]
    sources: DistinctIdentifiers


class Structure(Artifact):
    sources: dict[Identifier, Source]
    object_types: dict[Identifier, ObjectType]
    properties: dict[Identifier, Property]
    links: dict[Identifier, Link]

    def field_name(self, owner: str, name: str) -> str:
        field = name if name == self.object_types[owner].key_property else name.removeprefix(owner + "_")
        if not SAFE_NAME.fullmatch(field) or field.isdigit():
            field = name
        return f"field-{field}" if field.isdigit() else field

    def field_names(self, owner: str) -> dict[str, str]:
        fields = {}
        by_field: dict[str, str] = {}
        for group, names in (
            ("properties", [n for n, prop in self.properties.items() if prop.owner == owner]),
            ("links", [n for n, link in self.links.items() if link.from_type == owner]),
        ):
            for name in names:
                field = self.field_name(owner, name)
                if field in by_field:
                    raise ValueError(f"{group}.{name}: public field {field!r} also names {by_field[field]!r}")
                fields[name] = field
                by_field[field] = name
        return fields

    def elements(self) -> Iterator[tuple[str, str, Element]]:
        groups: dict[str, Mapping[str, Element]] = {
            "sources": self.sources,
            "object_types": self.object_types,
            "properties": self.properties,
            "links": self.links,
        }
        for group, members in groups.items():
            for name, element in members.items():
                yield f"{group}.{name}", name, element

    @model_validator(mode="after")
    def _check_references(self) -> Structure:
        for name, prop in self.properties.items():
            if prop.owner not in self.object_types:
                raise ValueError(f"properties.{name}.owner: undeclared owner {prop.owner!r}")
            if prop.period is not None:
                owner = self.object_types[prop.owner]
                if name in (owner.key_property, owner.naming_property):
                    raise ValueError(f"properties.{name}.period: a key or naming property inherits its owner's period")
                _check_contained(prop.period, owner.period, f"properties.{name}")
            self._check_sources(f"properties.{name}", prop.sources)
        for name, link in self.links.items():
            for field, end in (("from_type", link.from_type), ("to_type", link.to_type)):
                if end not in self.object_types:
                    raise ValueError(f"links.{name}.{field}: missing object type {end!r}")
            if link.period is not None:
                _check_contained(link.period, self.object_types[link.from_type].period, f"links.{name}")
            self._check_sources(f"links.{name}", link.sources)
        for name, object_type in self.object_types.items():
            for role, identifier in (("key", object_type.key_property), ("naming", object_type.naming_property)):
                owned = self.properties.get(identifier)
                location = f"object_types.{name}.{role}_property"
                if owned is None:
                    raise ValueError(f"{location}: missing {role} property {identifier!r}")
                if owned.owner != name:
                    raise ValueError(f"{location}: {identifier!r} is owned by {owned.owner!r}")
            self.field_names(name)
        return self

    def _check_sources(self, location: str, sources: list[str]) -> None:
        for source in sources:
            if source not in self.sources:
                raise ValueError(f"{location}.sources: undeclared source {source!r}")


class Lookup(Artifact):
    op: Literal["lookup"]
    property: Identifier


class Traversal(Artifact):
    link: Identifier
    direction: Literal["forward", "reverse"]


class Aggregate(Traversal):
    op: Literal["sum", "minimum", "maximum"]
    property: Identifier


class Count(Traversal):
    op: Literal["count"]


Term = Annotated[Lookup | Aggregate | Count, Field(discriminator="op")]


class Binary(Artifact):
    op: Literal["difference", "ratio"]
    left: Term
    right: Term


Expression = Annotated[Lookup | Aggregate | Count | Binary, Field(discriminator="op")]


def normal_form(expression: Expression) -> str:
    return json.dumps(expression.model_dump(), sort_keys=True, separators=(",", ":"))


class Function(Element):
    owner: Identifier
    value_type: Literal["count", "money", "percent"]
    expression: Expression

    def terms(self) -> tuple[Term, ...]:
        expr = self.expression
        return (expr.left, expr.right) if isinstance(expr, Binary) else (expr,)

    def properties_read(self) -> set[str]:
        return {term.property for term in self.terms() if not isinstance(term, Count)}

    def validate_structure(self, structure: Structure, location: str) -> None:
        if self.owner not in structure.object_types:
            raise ValueError(f"{location}.owner: unknown object type {self.owner!r}")
        for index, term in enumerate(self.terms()):
            path = location + ".expression"
            if isinstance(self.expression, Binary):
                path += (".left", ".right")[index]
            owner = self.owner
            if isinstance(term, Traversal):
                link = structure.links.get(term.link)
                if link is None:
                    raise ValueError(f"{path}.link: unknown link {term.link!r}")
                start, owner = ((link.from_type, link.to_type) if term.direction == "forward"
                                else (link.to_type, link.from_type))
                if start != self.owner:
                    raise ValueError(f"{path}.direction: {term.link!r} starts at {start!r} in this direction")
            if not isinstance(term, Count):
                prop = structure.properties.get(term.property)
                if prop is None or prop.owner != owner or prop.value_type not in ("count", "money", "percent"):
                    raise ValueError(f"{path}.property: expected a numeric property of {owner!r}, got {term.property!r}")


class Precondition(Artifact):
    property: Identifier
    values: Annotated[list[str | int | float], Field(min_length=1)]


class Action(Element):
    owner: Identifier
    precondition: Precondition

    def validate_structure(self, structure: Structure, location: str) -> None:
        if self.owner not in structure.object_types:
            raise ValueError(f"{location}.owner: undeclared object type {self.owner!r}")
        condition = self.precondition
        prop = structure.properties.get(condition.property)
        if prop is None:
            raise ValueError(f"{location}.precondition.property: undeclared property {condition.property!r}")
        if prop.owner != self.owner:
            raise ValueError(f"{location}.precondition.property: {condition.property!r} belongs to {prop.owner!r}, expected {self.owner!r}")
        for i, value in enumerate(condition.values):
            if not prop.matches(value):
                raise ValueError(f"{location}.precondition.values.{i}: value does not match {prop.value_type}")


class Behaviour(Artifact):
    actions: dict[Identifier, Action] = Field(default_factory=dict, exclude_if=lambda value: not value)
    functions: dict[Identifier, Function] = Field(default_factory=dict)


class PropertyScope(Artifact):
    property: Identifier


class ObjectTypeScope(Artifact):
    object_type: Identifier


Scope = PropertyScope | ObjectTypeScope | Literal["all"]


class PrecedenceRule(Element):
    scope: Scope
    criterion: list[Identifier] | Literal["most_recent", "declared_authority"]

    @property
    def scope_id(self) -> str | None:
        if isinstance(self.scope, PropertyScope):
            return self.scope.property
        if isinstance(self.scope, ObjectTypeScope):
            return self.scope.object_type
        return None


class Role(Element):
    pass


class Permission(Element):
    role: Identifier
    actions: Annotated[list[Identifier], AfterValidator(_unordered)] = Field(default_factory=list, exclude_if=lambda v: not v)
    except_properties: DistinctIdentifiers = Field(default_factory=list, exclude_if=lambda value: not value)


class Governance(Artifact):
    documents_source: Identifier
    precedence_rules: dict[Identifier, PrecedenceRule]

    roles: dict[Identifier, Role] = Field(default_factory=dict, exclude_if=lambda value: not value)
    permissions: dict[Identifier, Permission] = Field(default_factory=dict, exclude_if=lambda value: not value)

    def denied_roles(self, prop: str) -> dict[str, str]:
        return {p.role: name for name, p in self.permissions.items() if prop in p.except_properties}

    def validate_structure(self, structure: Structure) -> None:
        source = structure.sources.get(self.documents_source)
        location = "governance.json: documents_source"
        if source is None:
            raise ValueError(f"{location}: undeclared source {self.documents_source!r}")
        if source.kind != "documents":
            raise ValueError(f"{location}: expected a documents source")
        seen_roles = set()
        for name, permission in self.permissions.items():
            location = f"governance.json: permissions.{name}"
            if permission.role not in self.roles:
                raise ValueError(f"{location}.role: undeclared role {permission.role!r}")
            if permission.role in seen_roles:
                raise ValueError(f"{location}.role: second permission for role {permission.role!r}")
            seen_roles.add(permission.role)
            for prop_id in permission.except_properties:
                prop = structure.properties.get(prop_id)
                if prop is None:
                    raise ValueError(f"{location}.except_properties: undeclared property {prop_id!r}")
                owner = structure.object_types[prop.owner]
                if prop_id in (owner.key_property, owner.naming_property):
                    raise ValueError(f"{location}.except_properties: key or naming property {prop_id!r}")
        scopes: dict[str | None, list[ExistencePeriod | None]] = {}
        for name, rule in self.precedence_rules.items():
            location = f"governance.json: precedence_rules.{name}"
            scope = rule.scope
            scope_period = None
            if isinstance(scope, PropertyScope):
                if scope.property not in structure.properties:
                    raise ValueError(f"{location}.scope.property: undeclared property {scope.property!r}")
                prop = structure.properties[scope.property]
                scope_period = prop.period or structure.object_types[prop.owner].period
            elif isinstance(scope, ObjectTypeScope):
                if scope.object_type not in structure.object_types:
                    raise ValueError(f"{location}.scope.object_type: undeclared object type {scope.object_type!r}")
                scope_period = structure.object_types[scope.object_type].period
            _check_contained(rule.period, scope_period, location)
            start = rule.period.start if rule.period and rule.period.start else date.min
            same_scope = scopes.setdefault(rule.scope_id, [])
            for previous in same_scope:
                other_start = previous.start if previous and previous.start else date.min
                later = max(start, other_start)
                if in_force_on(previous, later) and in_force_on(rule.period, later):
                    raise ValueError(f"{location}.scope: two rules have the same scope and overlapping periods")
            same_scope.append(rule.period)
            if isinstance(rule.criterion, list):
                if len(rule.criterion) < 2:
                    raise ValueError(f"{location}.criterion: expected at least two named sources")
                seen: set[str] = set()
                for i, identifier in enumerate(rule.criterion):
                    location_source = f"{location}.criterion.{i}"
                    if identifier not in structure.sources:
                        raise ValueError(f"{location_source}: undeclared source {identifier!r}")
                    if structure.sources[identifier].kind == "documents":
                        raise ValueError(f"{location_source}: {identifier!r} must be of kind records or messages")
                    if isinstance(scope, PropertyScope) and identifier not in structure.properties[scope.property].sources:
                        raise ValueError(f"{location_source}: {identifier!r} does not record {scope.property!r}")
                    if identifier in seen:
                        raise ValueError(f"{location_source}: repeated source {identifier!r}")
                    seen.add(identifier)


class PublicSource(Artifact):
    url: HttpUrl
    date_read: Date
    licence: Annotated[str, Field(min_length=1)]


class PublicSourceLog(Artifact):
    public_sources: dict[Identifier, PublicSource]
    modelling_choices: Annotated[list[Identifier], AfterValidator(_unordered)]


class Ontology(Artifact):
    structure: Structure
    public_source_log: PublicSourceLog
    governance: Governance | None = Field(default=None, exclude_if=lambda value: value is None)

    behaviour: Behaviour | None = Field(default=None, exclude_if=lambda value: value is None)

    def elements(self) -> Iterator[tuple[str, str, Element]]:
        for name, action in self.actions.items():
            yield f"behaviour.json: actions.{name}", name, action
        if self.behaviour:
            for name, function in self.behaviour.functions.items():
                yield f"behaviour.json: functions.{name}", name, function
        for location, name, element in self.structure.elements():
            yield f"structure.json: {location}", name, element
        if self.governance is not None:
            groups: dict[str, Mapping[str, Element]] = {
                "precedence_rules": self.governance.precedence_rules,
                "roles": self.governance.roles,
                "permissions": self.governance.permissions,
            }
            for group, members in groups.items():
                for name, element in members.items():
                    yield f"governance.json: {group}.{name}", name, element

    @model_validator(mode="after")
    def _check_elements(self, info: ValidationInfo) -> Ontology:
        built = info.context == "built"
        if built and (self.public_source_log.public_sources or self.public_source_log.modelling_choices):
            raise ValueError("public_source_log.json: a built ontology requires an empty public-source log")
        elements: dict[str, Element] = {}
        for location, name, element in self.elements():
            if name in elements:
                raise ValueError(f"{location}: repeated identifier {name!r}")
            elements[name] = element
            citation = element.public_source
            if citation is not None and citation not in self.public_source_log.public_sources:
                raise ValueError(
                    f"{location}.public_source: {citation!r} missing from the public-source log"
                )
        for choice in self.public_source_log.modelling_choices:
            location = "public_source_log.json: modelling_choices"
            if choice not in elements:
                raise ValueError(f"{location}: unknown element {choice!r}")
            if elements[choice].public_source is not None:
                raise ValueError(f"{location}: {choice!r} also cites a public source")
        choices = set(self.public_source_log.modelling_choices)
        for location, name, element in self.elements():
            if not built and element.public_source is None and name not in choices:
                raise ValueError(f"{location}: needs a public source or a modelling choice")
        if self.governance is not None:
            self.governance.validate_structure(self.structure)
            for name, permission in self.governance.permissions.items():
                for i, identifier in enumerate(permission.actions):
                    if identifier not in self.actions:
                        raise ValueError(f"governance.json: permissions.{name}.actions.{i}: undeclared action {identifier!r}")
        for name, action in self.actions.items():
            action.validate_structure(self.structure, f"behaviour.json: actions.{name}")
        if self.behaviour:
            for name, function in self.behaviour.functions.items():
                function.validate_structure(self.structure, f"behaviour.json: functions.{name}")
        return self

    @property
    def actions(self) -> dict[str, Action]:
        return self.behaviour.actions if self.behaviour else {}

    def has_periods(self) -> bool:
        return any(element.period is not None for _, _, element in self.elements())

    def digest(self) -> str:
        content = self.model_dump(mode="json")
        for prop in content["structure"]["properties"].values():
            kind = prop["value_type"]
            if isinstance(kind, dict):
                kind["one_of"].sort()
        canonical = json.dumps(content, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
