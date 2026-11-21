"""Clean instances of a structure, keyed by their private identifiers."""

from collections import Counter, defaultdict
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from random import Random
from typing import Literal

from . import read_document
from .formats import Artifact, Date, Identifier
from .structure import OneOf, Ontology, Property, Structure, ended_by, in_force_on

Value = str | int | float
OBJECTS_PER_TYPE = 3
DRAW_EPOCH = date(2026, 1, 1)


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


class ConflictPlan(Artifact):
    conflicts: dict[Identifier, dict[Identifier, dict[Identifier, Value]]]

    def validate_instances(self, structure: Structure, instances: dict[str, CleanInstance]) -> None:
        for identifier, properties in self.conflicts.items():
            obj = instances.get(identifier)
            if obj is None:
                raise ValueError(f"conflicts.{identifier}: unknown instance")
            for name, values in properties.items():
                location = f"conflicts.{identifier}.{name}"
                prop = structure.properties.get(name)
                if prop is None or prop.owner != obj.object_type:
                    raise ValueError(f"{location}: unknown property for {obj.object_type!r}")
                if name == structure.object_types[obj.object_type].naming_property:
                    raise ValueError(f"{location}: naming property cannot be in a conflict plan")
                sources = {s for s in prop.sources if structure.sources[s].kind == "records"}
                if len(sources) < 2:
                    raise ValueError(f"{location}: a disagreement needs at least two records sources")
                if name in obj.properties:
                    raise ValueError(f"{location}: property also present in clean instance")
                for source, value in values.items():
                    if source not in structure.sources:
                        raise ValueError(f"{location}.{source}: unknown source")
                    if source not in sources:
                        raise ValueError(f"{location}.{source}: source does not record this property in records")
                    if not _matches(prop, value):
                        raise ValueError(f"{location}.{source}: value does not match {prop.value_type}")
                if missing := sorted((sources & obj.dates.keys()) - values.keys()):
                    raise ValueError(f"{location}: missing values for {missing}")
                if len(values) < 2:
                    raise ValueError(f"{location}: a disagreement needs values from at least two records sources")
                if len(set(values.values())) == 1:
                    raise ValueError(f"{location}: values are all equal")


class CleanInstances(Artifact):
    instances: dict[Identifier, CleanInstance]
    today: Date = DRAW_EPOCH

    def first_record_day(self) -> date:
        return min((day for obj in self.instances.values() for day in obj.dates.values()), default=self.today)

    def validate_structure(self, structure: Structure, plan: ConflictPlan | None = None) -> None:
        if plan is not None:
            plan.validate_instances(structure, self.instances)
        keys: set[tuple[str, Value]] = set()
        incoming: dict[str, set[str]] = defaultdict(set)
        for identifier, obj in self.instances.items():
            for source, day in obj.dates.items():
                if "today" not in self.model_fields_set:
                    raise ValueError("today is required when an instance has a recording date")
                if day > self.today:
                    raise ValueError(f"instances.{identifier}.dates.{source}: {day} is after today ({self.today})")
            if obj.object_type not in structure.object_types:
                raise ValueError(f"{identifier}: unknown object type {obj.object_type!r}")
            key = structure.object_types[obj.object_type].key_property
            if key not in obj.properties:
                raise ValueError(f"{identifier}: missing key property {key!r}")
            typed_key = (obj.object_type, obj.properties[key])
            if typed_key in keys:
                raise ValueError(f"{identifier}: duplicate key {key!r}")
            keys.add(typed_key)
            conflicts = plan.conflicts.get(identifier, {}) if plan is not None else {}
            required = {source for values in conflicts.values() for source in values}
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


MAX_LOOKUP_HOPS = 2


LinkExclusion = Literal["link_has_multiple_targets", "source_not_materialised_as_records", "ambiguous_link_to_type"]
LookupPath = tuple[tuple[str, str], ...]


def link_exclusions(structure: Structure, obj: CleanInstance) -> dict[str, LinkExclusion]:
    public = {name for name in obj.links if set(structure.links[name].sources).intersection(obj.dates)}
    ends = Counter(structure.links[name].to_type for name in public)
    excluded: dict[str, LinkExclusion] = {}
    for name in obj.links:
        link = structure.links[name]
        if name not in public:
            excluded[name] = "source_not_materialised_as_records"
        elif not link.cardinality.endswith("_to_one"):
            excluded[name] = "link_has_multiple_targets"
        elif ends[link.to_type] > 1:
            excluded[name] = "ambiguous_link_to_type"
    return excluded


def lookup_paths(structure: Structure, clean: CleanInstances, start: str) -> Iterator[tuple[LookupPath, str]]:
    """Yield (origin, link) steps and their final instance, including the zero-hop path."""
    def walk(current: str, path: LookupPath, visited: set[str]) -> Iterator[tuple[LookupPath, str]]:
        yield path, current
        if len(path) == MAX_LOOKUP_HOPS:
            return
        obj = clean.instances[current]
        for name in sorted(obj.links.keys() - link_exclusions(structure, obj)):
            end = structure.links[name].to_type
            if end not in visited:
                target, = obj.links[name]
                yield from walk(target, (*path, (current, name)), visited | {end})

    yield from walk(start, (), {clean.instances[start].object_type})


def probe_days(ontology: Ontology, clean: CleanInstances) -> Iterator[tuple[date | None, set[str]]]:
    structure = ontology.structure
    yield None, set(structure.properties)
    first = clean.first_record_day()
    dates: dict[date, set[str]] = defaultdict(set)
    for name, prop in structure.properties.items():
        periods = [prop.period]
        if ontology.governance and sum(structure.sources[s].kind == "records" for s in prop.sources) >= 2:
            periods.extend(rule.period for rule in ontology.governance.precedence_rules.values()
                           if rule.scope_id in (None, name, prop.owner) and not ended_by(rule.period, first))
        for period in periods:
            if period is None:
                continue
            for boundary in (period.start, period.end):
                if boundary is None:
                    continue
                if first <= boundary <= clean.today:
                    dates[boundary].add(name)
                if first < boundary and boundary - timedelta(days=1) <= clean.today:
                    dates[boundary - timedelta(days=1)].add(name)
    yield from sorted(dates.items())


def visible_instances(structure: Structure, clean: CleanInstances, day: date) -> CleanInstances:
    instances = {}
    for key, obj in clean.instances.items():
        dates = {s: d for s, d in obj.dates.items() if d <= day}
        links = {}
        for name, targets in obj.links.items():
            link = structure.links[name]
            if link.period is None or (in_force_on(link.period, day)
                    and any(in_force_on(link.period, dates[s]) for s in dates.keys() & set(link.sources))):
                links[name] = targets
        instances[key] = obj.model_copy(update={"dates": dates, "links": links})
    return CleanInstances(instances=instances, today=day)


def load_clean_instances(path: Path, structure: Structure, plan: ConflictPlan | None = None) -> CleanInstances:
    data = read_document(path)
    try:
        clean = CleanInstances.model_validate(data)
        clean.validate_structure(structure, plan)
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


def draw_clean_instances(structure: Structure, seed: int | Random) -> CleanInstances:
    rng = seed if isinstance(seed, Random) else Random(seed)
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
            instances[identifier] = CleanInstance(object_type=owner, properties=values, links={}, dates={})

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
                obj.dates[source] = DRAW_EPOCH + timedelta(days=int(rng.random() * 365))
    records_sources = {name for name, source_type in structure.sources.items() if source_type.kind == "records"}
    recorded = {name for obj in instances.values() for name in obj.dates}
    if missing := sorted(records_sources - recorded):
        raise ValueError(f"records sources with no property or link to record: {missing}")
    days = [day for obj in instances.values() for day in obj.dates.values()]
    today = max(days) + timedelta(days=1) if days else DRAW_EPOCH
    return CleanInstances(instances=instances, today=today)


def draw_conflict_plan(structure: Structure, clean: CleanInstances, rng: Random) -> ConflictPlan:
    """Move selected multi-source properties from the clean instances into the plan."""
    plan = ConflictPlan(conflicts={})
    for identifier, obj in sorted(clean.instances.items()):
        owner = structure.object_types[obj.object_type]
        for name in sorted(obj.properties.keys() - {owner.key_property, owner.naming_property}):
            prop = structure.properties[name]
            sources = [s for s in prop.sources if structure.sources[s].kind == "records"]
            if len(sources) < 2 or rng.random() >= 0.5:
                continue
            values = {sources[0]: obj.properties[name]}
            for source in sources[1:]:
                values[source] = _draw_value(prop, name, 0, rng, key=False)
            if len(set(values.values())) > 1:
                plan.conflicts.setdefault(identifier, {})[name] = values
                del obj.properties[name]
    return plan
