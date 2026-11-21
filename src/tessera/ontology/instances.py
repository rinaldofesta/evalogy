"""Clean instances of a structure, keyed by their private identifiers."""

from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from random import Random

from . import read_document
from .formats import Artifact, Date, Identifier
from .structure import OneOf, Property, Structure

Value = str | int | float
OBJECTS_PER_TYPE = 3


class CleanInstance(Artifact):
    object_type: Identifier
    properties: dict[Identifier, Value]
    links: dict[Identifier, list[Identifier]] = {}
    dates: dict[Identifier, Date]


def _matches(prop: Property, value: Value) -> bool:
    kind = prop.value_type
    if isinstance(kind, OneOf):
        return value in kind.one_of
    if kind in ("text", "person"):
        return isinstance(value, str) and bool(value)
    if kind == "count":
        return isinstance(value, int) and value >= 0
    if kind == "percent":
        return isinstance(value, (int, float)) and 0 <= value <= 100
    return isinstance(value, (int, float))


class CleanInstances(Artifact):
    instances: dict[Identifier, CleanInstance]

    def validate_structure(self, structure: Structure) -> None:
        keys: set[tuple[str, Value]] = set()
        incoming: dict[str, set[str]] = defaultdict(set)
        for identifier, obj in self.instances.items():
            if obj.object_type not in structure.object_types:
                raise ValueError(f"{identifier}: unknown object type {obj.object_type!r}")
            key = structure.object_types[obj.object_type].key_property
            if key not in obj.properties:
                raise ValueError(f"{identifier}: missing key property {key!r}")
            typed_key = (obj.object_type, obj.properties[key])
            if typed_key in keys:
                raise ValueError(f"{identifier}: duplicate key {key!r}")
            keys.add(typed_key)
            required: set[str] = set()
            for name, value in obj.properties.items():
                prop = structure.properties.get(name)
                if prop is None or prop.owner != obj.object_type:
                    raise ValueError(f"{identifier}: unknown property {name!r} for {obj.object_type}")
                if not _matches(prop, value):
                    raise ValueError(f"{identifier}.{name}: value does not match {prop.value_type}")
                if name != key:
                    required.update(prop.sources)
            for name, targets in obj.links.items():
                link = structure.links.get(name)
                if link is None or link.from_type != obj.object_type:
                    raise ValueError(f"{identifier}: unknown link {name!r} for {obj.object_type}")
                if not targets or len(set(targets)) != len(targets):
                    raise ValueError(f"{identifier}.{name}: expected distinct link targets")
                if link.cardinality.endswith("_to_one") and len(targets) > 1:
                    raise ValueError(f"{identifier}.{name}: expected at most one target")
                for target in targets:
                    other = self.instances.get(target)
                    if other is None or other.object_type != link.to_type:
                        raise ValueError(f"{identifier}.{name}: missing {link.to_type} target {target!r}")
                    if link.cardinality.startswith("one_to_") and target in incoming[name]:
                        raise ValueError(f"{identifier}.{name}: target {target!r} already linked")
                    incoming[name].add(target)
                required.update(link.sources)
            required = {s for s in required if structure.sources[s].kind == "records"}
            allowed = required | {s for s in structure.properties[key].sources if structure.sources[s].kind == "records"}
            if unexpected := sorted(obj.dates.keys() - allowed):
                raise ValueError(f"{identifier}.dates: unexpected recording source {unexpected}")
            if missing := sorted(required - obj.dates.keys()):
                raise ValueError(f"{identifier}.dates: missing recording date for {missing}")


def load_clean_instances(path: Path, structure: Structure) -> CleanInstances:
    data = read_document(path)
    try:
        clean = CleanInstances.model_validate(data)
        clean.validate_structure(structure)
        return clean
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _draw_value(prop: Property, name: str, index: int, rng: Random, key: bool) -> Value:
    kind = prop.value_type
    if isinstance(kind, OneOf):
        return kind.one_of[index if key else int(rng.random() * len(kind.one_of))]
    # Disjoint numeric ranges keep keys unique without retries, even for a percent key.
    number = (index if key else 0) * 30 + int(rng.random() * 30)
    if kind == "person":
        surnames = ("Reed", "Lane", "Vale", "Park")
        initial, surname = divmod(number, len(surnames))
        return f"{chr(ord('A') + initial)}. {surnames[surname]}"
    if kind == "text":
        return f"{name.replace('_', ' ')} {number}"
    if kind == "money":
        return (number + 1) * 100
    return number


def draw_clean_instances(structure: Structure, seed: int) -> CleanInstances:
    rng = Random(seed)
    instances: dict[str, CleanInstance] = {}
    by_type: dict[str, list[str]] = {}
    for owner, object_type in sorted(structure.object_types.items()):
        key = object_type.key_property
        key_type = structure.properties[key].value_type
        count = min(OBJECTS_PER_TYPE, len(key_type.one_of)) if isinstance(key_type, OneOf) else OBJECTS_PER_TYPE
        by_type[owner] = []
        for index in range(count):
            identifier = f"c-{len(instances) + 1}"
            by_type[owner].append(identifier)
            values = {
                name: _draw_value(prop, name, index, rng, key=name == key)
                for name, prop in sorted(structure.properties.items()) if prop.owner == owner
            }
            instances[identifier] = CleanInstance(object_type=owner, properties=values, dates={})

    for name, link in sorted(structure.links.items()):
        owners, targets = by_type[link.from_type], by_type[link.to_type]
        offset = int(rng.random() * len(targets))
        targets = targets[offset:] + targets[:offset]
        for index, identifier in enumerate(owners):
            if link.cardinality == "one_to_one":
                linked = targets[index:index + 1]
            elif link.cardinality == "one_to_many":
                linked = targets[index::len(owners)]
            elif link.cardinality == "many_to_one":
                linked = [targets[int(rng.random() * len(targets))]]
            else:
                start = index % len(targets)
                linked = (targets + targets)[start:start + min(2, len(targets))]
            if linked:
                instances[identifier].links[name] = sorted(linked)

    for identifier in sorted(instances):
        obj = instances[identifier]
        sources = {s for p in obj.properties for s in structure.properties[p].sources}
        sources.update(s for name in obj.links for s in structure.links[name].sources)
        for source in sorted(sources):
            if structure.sources[source].kind == "records":
                obj.dates[source] = date(2026, 1, 1) + timedelta(days=int(rng.random() * 365))
    records_sources = {name for name, source_type in structure.sources.items() if source_type.kind == "records"}
    recorded = {name for obj in instances.values() for name in obj.dates}
    if missing := sorted(records_sources - recorded):
        raise ValueError(f"records sources with no property or link to record: {missing}")
    return CleanInstances(instances=instances)
