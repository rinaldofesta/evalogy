"""Structure elements and their public-source log."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Mapping
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, HttpUrl, model_validator

from tessera.models import SAFE_NAME

from .formats import Artifact, Date, Identifier


def _unordered(values: list[str]) -> list[str]:
    if len(values) != len(set(values)):
        raise ValueError("repeated value")
    return sorted(values)


RecordedIn = Annotated[list[Identifier], Field(min_length=1), AfterValidator(_unordered)]


class Element(Artifact):
    public_source: Identifier | None = None


class Source(Element):
    kind: Literal["records", "documents", "messages"]


class ObjectType(Element):
    key_property: Identifier
    naming_property: Identifier = Field(default_factory=lambda data: data["key_property"])


class OneOf(Artifact):
    one_of: Annotated[list[str], Field(min_length=1), AfterValidator(_unordered)]


class Property(Element):
    owner: Identifier
    value_type: Literal["text", "person", "count", "money", "percent"] | OneOf
    sources: RecordedIn


class Link(Element):
    from_type: Identifier
    to_type: Identifier
    cardinality: Literal["one_to_one", "one_to_many", "many_to_one", "many_to_many"]
    sources: RecordedIn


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
            self._check_sources(f"properties.{name}", prop.sources)
        for name, link in self.links.items():
            for field, end in (("from_type", link.from_type), ("to_type", link.to_type)):
                if end not in self.object_types:
                    raise ValueError(f"links.{name}.{field}: missing object type {end!r}")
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


class PropertyScope(Artifact):
    property: Identifier


class ObjectTypeScope(Artifact):
    object_type: Identifier


Scope = PropertyScope | ObjectTypeScope | Literal["all"]


class PrecedenceRule(Element):
    scope: Scope
    criterion: list[Identifier] | Literal["most_recent"]


class Governance(Artifact):
    documents_source: Identifier
    precedence_rules: dict[Identifier, PrecedenceRule]

    def validate_structure(self, structure: Structure) -> None:
        source = structure.sources.get(self.documents_source)
        location = "governance.json: documents_source"
        if source is None:
            raise ValueError(f"{location}: undeclared source {self.documents_source!r}")
        if source.kind != "documents":
            raise ValueError(f"{location}: expected a documents source")
        scopes: set[tuple[str, str]] = set()
        for name, rule in self.precedence_rules.items():
            location = f"governance.json: precedence_rules.{name}"
            scope = rule.scope
            key = ("all", "")
            if isinstance(scope, PropertyScope):
                key = ("property", scope.property)
                if scope.property not in structure.properties:
                    raise ValueError(f"{location}.scope.property: undeclared property {scope.property!r}")
            elif isinstance(scope, ObjectTypeScope):
                key = ("object_type", scope.object_type)
                if scope.object_type not in structure.object_types:
                    raise ValueError(f"{location}.scope.object_type: undeclared object type {scope.object_type!r}")
            if key in scopes:
                raise ValueError(f"{location}.scope: two rules have the same scope")
            scopes.add(key)
            if isinstance(rule.criterion, list):
                if len(rule.criterion) < 2:
                    raise ValueError(f"{location}.criterion: expected at least two named sources")
                seen: set[str] = set()
                for i, identifier in enumerate(rule.criterion):
                    location_source = f"{location}.criterion.{i}"
                    if identifier not in structure.sources:
                        raise ValueError(f"{location_source}: undeclared source {identifier!r}")
                    if structure.sources[identifier].kind != "records":
                        raise ValueError(f"{location_source}: {identifier!r} must be of kind records")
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

    def elements(self) -> Iterator[tuple[str, str, Element]]:
        for location, name, element in self.structure.elements():
            yield f"structure.json: {location}", name, element
        if self.governance is not None:
            for name, rule in self.governance.precedence_rules.items():
                yield f"governance.json: precedence_rules.{name}", name, rule

    @model_validator(mode="after")
    def _check_elements(self) -> Ontology:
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
            if element.public_source is None and name not in choices:
                raise ValueError(f"{location}: needs a public source or a modelling choice")
        if self.governance is not None:
            self.governance.validate_structure(self.structure)
        return self

    def digest(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
