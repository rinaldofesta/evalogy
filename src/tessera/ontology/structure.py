"""Structure elements and their public-source log."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Mapping
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, HttpUrl, model_validator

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
        return self

    def _check_sources(self, location: str, sources: list[str]) -> None:
        for source in sources:
            if source not in self.sources:
                raise ValueError(f"{location}.sources: undeclared source {source!r}")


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

    @model_validator(mode="after")
    def _check_elements(self) -> Ontology:
        elements: dict[str, Element] = {}
        for location, name, element in self.structure.elements():
            if name in elements:
                raise ValueError(f"structure.json: {location}: repeated identifier {name!r}")
            elements[name] = element
            citation = element.public_source
            if citation is not None and citation not in self.public_source_log.public_sources:
                raise ValueError(
                    f"structure.json: {location}.public_source: {citation!r} missing from the public-source log"
                )
        for choice in self.public_source_log.modelling_choices:
            location = "public_source_log.json: modelling_choices"
            if choice not in elements:
                raise ValueError(f"{location}: unknown element {choice!r}")
            if elements[choice].public_source is not None:
                raise ValueError(f"{location}: {choice!r} also cites a public source")
        choices = set(self.public_source_log.modelling_choices)
        for location, name, element in self.structure.elements():
            if element.public_source is None and name not in choices:
                raise ValueError(f"structure.json: {location}: needs a public source or a modelling choice")
        return self

    def digest(self) -> str:
        canonical = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
