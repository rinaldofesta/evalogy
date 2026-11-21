"""Clean instances of a structure, keyed by their private identifiers."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from datetime import date, timedelta
from pathlib import Path
from random import Random
from typing import Literal

from pydantic import Field

from evalogy.evals.exact_answers import agreed_value, normalized_text_value, source_value

from . import applicable_precedence_rule, read_document
from .formats import Artifact, Date, Identifier
from .structure import (
    Link,
    OneOf,
    Ontology,
    PrecedenceRule,
    Property,
    Structure,
    ended_by,
    in_force_on,
)

Value = str | int | float
OBJECTS_PER_TYPE = 3
DRAW_EPOCH = date(2026, 1, 1)


class DatedValue(Artifact):
    date: Date
    value: Value


class CleanInstance(Artifact):
    object_type: Identifier
    properties: dict[Identifier, Value]
    links: dict[Identifier, list[Identifier]] = {}
    dates: dict[Identifier, Date]
    history: dict[Identifier, dict[Identifier, list[DatedValue]]] = Field(default_factory=dict, exclude_if=lambda h: not h)

    def record_days(self, source: str) -> list[date]:
        return sorted({self.dates[source], *(v.date for entries in self.history.get(source, {}).values() for v in entries)})

    def dates_on(self, day: date) -> dict[str, date]:
        dates = {s: d for s, d in self.dates.items() if d <= day}
        for source in self.history.keys() - dates.keys():
            if earlier := [d for d in self.record_days(source) if d <= day]:
                dates[source] = earlier[-1]
        return dates

    def value_on(self, source: str, prop: str, day: date, current: Value | None) -> Value | None:
        entries = self.history.get(source, {}).get(prop)
        if entries and day < self.dates[source]:
            return next((v.value for v in reversed(entries) if v.date <= day), None)
        return current

    def values_on(self, prop: str, declaration: Property, dates: dict[str, date],
                  disputed: dict[str, Value | BindingValue]) -> dict[str, Value]:
        values = {}
        for source in declaration.sources:
            day = dates.get(source)
            if day is None or not in_force_on(declaration.period, day):
                continue
            current = planned_value(disputed[source]) if source in disputed else self.properties.get(prop)
            value = self.value_on(source, prop, day, current)
            if value is not None:
                values[source] = value
        return values

    def name_sources(self, structure: Structure) -> set[str]:
        owner = structure.object_types[self.object_type]
        return {s for s in self.dates if structure.sources[s].kind == "messages"
                or owner.naming_property == owner.key_property or s in structure.properties[owner.naming_property].sources}

    def declarations(self, structure: Structure, disputed: Iterable[str]) -> Iterator[Property | Link]:
        yield from (structure.properties[p] for p in self.properties.keys() | set(disputed))
        yield from (structure.links[name] for name in self.links)

    def recording_sources(self, structure: Structure, disputed: Iterable[str] = ()) -> set[str]:
        return {s for decl in self.declarations(structure, disputed) for s in decl.sources
                if structure.sources[s].kind != "documents"}


def _validate_value(prop: Property, value: Value, location: str) -> None:
    if not prop.matches(value):
        raise ValueError(f"{location}: value does not match {prop.value_type}")
    if isinstance(value, str) and normalized_text_value(value) == "cannot determine":
        raise ValueError(f"{location}: value matches the reserved refusal phrase 'cannot determine'")


class BindingValue(Artifact):
    binding: Value


def planned_value(entry: Value | BindingValue) -> Value:
    return entry.binding if isinstance(entry, BindingValue) else entry


class ConflictPlan(Artifact):
    conflicts: dict[Identifier, dict[Identifier, dict[Identifier, Value | BindingValue]]]

    def validate_instances(self, structure: Structure, instances: dict[str, CleanInstance]) -> None:
        for identifier, properties in self.conflicts.items():
            obj = instances.get(identifier)
            if obj is None:
                raise ValueError(f"conflicts.{identifier}: unknown instance")
            marks: dict[str, bool] = {}
            for name, values in properties.items():
                location = f"conflicts.{identifier}.{name}"
                prop = structure.properties.get(name)
                if prop is None or prop.owner != obj.object_type:
                    raise ValueError(f"{location}: unknown property for {obj.object_type!r}")
                if name == structure.object_types[obj.object_type].naming_property:
                    raise ValueError(f"{location}: naming property cannot be in a conflict plan")
                sources = {s for s in prop.sources if structure.sources[s].kind != "documents"}
                if len(sources) < 2:
                    raise ValueError(f"{location}: a disagreement needs at least two records or messages sources")
                if name in obj.properties:
                    raise ValueError(f"{location}: property also present in clean instance")
                for source, entry in values.items():
                    if source not in structure.sources:
                        raise ValueError(f"{location}.{source}: unknown source")
                    if source not in sources:
                        raise ValueError(f"{location}.{source}: source does not record this property")
                    binding = isinstance(entry, BindingValue)
                    if marks.setdefault(source, binding) != binding:
                        raise ValueError(f"{location}.{source}: properties of this record disagree on binding")
                    _validate_value(prop, planned_value(entry), f"{location}.{source}")
                if missing := sorted((sources & obj.dates.keys()) - values.keys()):
                    raise ValueError(f"{location}: missing values for {missing}")
                if len(values) < 2:
                    raise ValueError(f"{location}: a disagreement needs values from at least two records or messages sources")
                if len({planned_value(v) for v in values.values()}) == 1:
                    raise ValueError(f"{location}: values are all equal")


class CleanInstances(Artifact):
    instances: dict[Identifier, CleanInstance]
    today: Date = DRAW_EPOCH

    def materialised(self, structure: Structure, plan: ConflictPlan | None) -> CleanInstances:
        instances = {}
        for identifier, obj in self.instances.items():
            dates = dict(obj.dates)
            disputed = plan.conflicts.get(identifier, {}) if plan else {}
            for source, day in obj.dates.items():
                if structure.sources[source].kind == "messages" and source not in obj.history and not any(
                    source in decl.sources and in_force_on(decl.period, day) for decl in obj.declarations(structure, disputed)
                ):
                    del dates[source]
            instances[identifier] = obj.model_copy(update={"dates": dates})
        return self.model_copy(update={"instances": instances})

    def first_record_day(self) -> date:
        return min((day for obj in self.instances.values() for source in obj.dates for day in obj.record_days(source)), default=self.today)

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
            for source, fields in obj.history.items():
                loc = f"instances.{identifier}.history.{source}"
                if source not in obj.dates or source not in structure.sources or not fields:
                    raise ValueError(f"{loc}: expected a dated recording source and at least one property")
                for name, entries in fields.items():
                    prop = structure.properties.get(name)
                    location = f"{loc}.{name}"
                    if (prop is None or prop.owner != obj.object_type or source not in prop.sources
                            or structure.sources[source].kind == "documents"
                            or (name not in obj.properties and source not in conflicts.get(name, {}))):
                        raise ValueError(f"{location}: source has no current value for this property")
                    if name in (key, structure.object_types[obj.object_type].naming_property):
                        raise ValueError(f"{location}: key and naming properties identify the object across records")
                    if not entries:
                        raise ValueError(f"{location}: expected at least one earlier value")
                    for i, entry in enumerate(entries):
                        if entry.date >= obj.dates[source] or (i and entries[i - 1].date >= entry.date):
                            raise ValueError(f"{location}.{i}.date: dates must increase strictly before the current record")
                        if not all(in_force_on(el.period, entry.date) for el in (prop, structure.sources[source])):
                            raise ValueError(f"{location}.{i}.date: outside the property's or source's existence period")
                        _validate_value(prop, entry.value, f"{location}.{i}.value")
            required: set[str] = set()
            for name, value in obj.properties.items():
                prop = structure.properties.get(name)
                if prop is None or prop.owner != obj.object_type:
                    raise ValueError(f"{identifier}: unknown property {name!r} for {obj.object_type}")
                _validate_value(prop, value, f"{identifier}.{name}")
                if name != key:
                    required.update(s for s in prop.sources if structure.sources[s].kind == "records")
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
                required.update(s for s in link.sources if structure.sources[s].kind == "records")
            required.update(s for values in conflicts.values() for s in values)
            allowed = obj.recording_sources(structure, conflicts)
            if unexpected := sorted(obj.dates.keys() - allowed):
                raise ValueError(f"{identifier}.dates: unexpected recording source {unexpected}")
            if missing := sorted(required - obj.dates.keys()):
                raise ValueError(f"{identifier}.dates: missing recording date for {missing}")


MAX_LOOKUP_HOPS = 2


LinkExclusion = Literal["link_has_multiple_targets", "source_not_materialised", "ambiguous_link_to_type"]
LookupPath = tuple[tuple[str, str], ...]


def link_exclusions(structure: Structure, obj: CleanInstance) -> dict[str, LinkExclusion]:
    public = {name for name in obj.links if set(structure.links[name].sources).intersection(obj.dates)}
    ends = Counter(structure.links[name].to_type for name in public)
    excluded: dict[str, LinkExclusion] = {}
    for name in obj.links:
        link = structure.links[name]
        if name not in public:
            excluded[name] = "source_not_materialised"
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
        if ontology.governance and sum(structure.sources[s].kind != "documents" for s in prop.sources) >= 2:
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
    for obj in clean.instances.values():
        for source, fields in obj.history.items():
            for name, entries in fields.items():
                for boundary in [*(entry.date for entry in entries), obj.dates[source]]:
                    dates[boundary].add(name)
                    if boundary > first:
                        dates[boundary - timedelta(days=1)].add(name)
    yield from sorted(dates.items())


def visible_instances(structure: Structure, clean: CleanInstances, day: date) -> CleanInstances:
    instances = {}
    for key, obj in clean.instances.items():
        dates = obj.dates_on(day)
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
        choices = sorted(kind.one_of)
        return choices[index if key else int(rng.random() * len(choices))]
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


def _draw_date(rng: Random) -> date:
    return DRAW_EPOCH + timedelta(days=int(rng.random() * 365))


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
        for source in sorted(s for s in obj.recording_sources(structure) if structure.sources[s].kind == "records"):
            obj.dates[source] = _draw_date(rng)
    records_sources = {name for name, source_type in structure.sources.items() if source_type.kind == "records"}
    recorded = {name for obj in instances.values() for name in obj.dates}
    if missing := sorted(records_sources - recorded):
        raise ValueError(f"records sources with no property or link to record: {missing}")
    return CleanInstances(instances=instances, today=_day_after_records(instances))


def _day_after_records(instances: dict[str, CleanInstance]) -> date:
    days = [day for obj in instances.values() for day in obj.dates.values()]
    return max(days) + timedelta(days=1) if days else DRAW_EPOCH


def draw_conflict_plan(ontology: Ontology, clean: CleanInstances, rng: Random) -> ConflictPlan:
    """Move selected multi-source properties from the clean instances into the plan."""
    structure = ontology.structure
    plan = ConflictPlan(conflicts={})
    for identifier, obj in sorted(clean.instances.items()):
        owner = structure.object_types[obj.object_type]
        for name in sorted(obj.properties.keys() - {owner.key_property, owner.naming_property}):
            prop = structure.properties[name]
            sources = [s for s in prop.sources if structure.sources[s].kind != "documents"]
            if len(sources) < 2 or rng.random() >= 0.5:
                continue
            values = {sources[0]: obj.properties[name]}
            for source in sources[1:]:
                values[source] = _draw_value(prop, name, 0, rng, key=False)
            if len(set(values.values())) > 1:
                plan.conflicts.setdefault(identifier, {})[name] = dict(values)
                del obj.properties[name]
    if ontology.governance and any(r.criterion == "declared_authority" for r in ontology.governance.precedence_rules.values()):
        for _, properties in sorted(plan.conflicts.items()):
            sources_in_conflict = sorted({s for entries in properties.values() for s in entries})
            binding = {s for s in sources_in_conflict if rng.random() < 0.5}
            for entries in properties.values():
                for source in binding.intersection(entries):
                    entries[source] = BindingValue(binding=planned_value(entries[source]))
    return plan


def fresh_value(prop: Property, token: int, used: set[str]) -> Value | None:
    kind = prop.value_type
    if isinstance(kind, OneOf):
        return next((v for v in sorted(kind.one_of) if normalized_text_value(v) not in used | {"cannot determine"}), None)
    for offset in range(len(used) + 1):
        n = token + offset
        value: Value
        if kind in ("text", "person"):
            value = f"Rowan {n}"
        elif kind == "percent":
            value = n % 101 if offset < 101 else 100 / n
        else:
            value = n
        if normalized_text_value(str(value)) not in used:
            return value
    return None


def held_value(rule: PrecedenceRule | None, values: dict[str, Value], dates: dict[str, date],
               binding: set[str]) -> Value | None:
    agreed = agreed_value(values.values())
    if agreed is not None or not values or rule is None:
        return agreed
    if rule.criterion == "declared_authority":
        return agreed_value(v for s, v in values.items() if s in binding)
    if rule.criterion == "most_recent":
        latest = max(dates[s] for s in values)
        return agreed_value(v for s, v in values.items() if dates[s] == latest)
    return next((values[s] for s in rule.criterion if s in values), None)


def _draw_history(ontology: Ontology, clean: CleanInstances, plan: ConflictPlan) -> None:
    structure = ontology.structure
    names = Counter(str(obj.properties.get(structure.object_types[obj.object_type].naming_property))
                    for obj in clean.instances.values())
    properties = sorted(structure.properties.items(), key=lambda pair: (len(pair[1].sources), pair[0]))
    for prop, declaration in properties:
        owner = structure.object_types[declaration.owner]
        if prop in (owner.key_property, owner.naming_property):
            continue
        governance = ontology.governance
        if governance and governance.roles and governance.roles.keys() <= governance.denied_roles(prop).keys():
            continue
        for identifier, obj in sorted(clean.instances.items()):
            if obj.object_type != declaration.owner or names[str(obj.properties.get(owner.naming_property))] != 1:
                continue
            conflicts = plan.conflicts.get(identifier, {})
            values = obj.values_on(prop, declaration, obj.dates, conflicts.get(prop, {}))
            if not values:
                continue
            binding = {s for entries in conflicts.values() for s, v in entries.items() if isinstance(v, BindingValue)}
            rule = applicable_precedence_rule(ontology, prop, clean.today)
            current = held_value(rule[1] if rule else None, values, obj.dates, binding)
            if not in_force_on(declaration.period, clean.today):
                current = None
            fresh = fresh_value(declaration, 0, {normalized_text_value(str(v)) for v in values.values()})
            for boundary in sorted({obj.dates[s] for s in values}):
                day = boundary - timedelta(days=1)
                if not in_force_on(declaration.period, day):
                    continue
                changing = {s for s in values if obj.dates[s] > day}
                if not any(s in changing or obj.dates[s] <= day for s in obj.name_sources(structure)):
                    continue
                rule = applicable_precedence_rule(ontology, prop, day)
                dates = {s: min(day, obj.dates[s]) for s in values}
                for old in dict.fromkeys([fresh, *values.values()]):
                    if old is None or all(source_value(values[s]) == source_value(old) for s in changing):
                        continue
                    past = held_value(rule[1] if rule else None, {**values, **dict.fromkeys(changing, old)}, dates, binding)
                    if past is not None and (current is None or source_value(past) != source_value(current)):
                        obj.history = {s: {prop: [DatedValue(date=day, value=old)]} for s in sorted(changing)}
                        return


def draw_organisation(ontology: Ontology, seed: int | Random, *, with_history: bool = False) -> tuple[CleanInstances, ConflictPlan, str]:
    rng = seed if isinstance(seed, Random) else Random(seed)
    structure = ontology.structure
    clean = draw_clean_instances(structure, rng)
    plan = draw_conflict_plan(ontology, clean, rng)
    salt = rng.getrandbits(256).to_bytes(32, "big").hex()
    for identifier, obj in sorted(clean.instances.items()):
        for source in sorted(obj.recording_sources(structure, plan.conflicts.get(identifier, {})) - obj.dates.keys()):
            obj.dates[source] = _draw_date(rng)
    for identifier, obj in sorted(clean.instances.items()):
        owner = structure.object_types[obj.object_type]
        conflicts = plan.conflicts.get(identifier, {})
        eligible = (obj.properties.keys() | conflicts.keys()) - {owner.key_property, owner.naming_property}
        for name in sorted(eligible):
            if rng.random() < 0.15:
                obj.properties.pop(name, None)
                conflicts.pop(name, None)
        if not conflicts:
            plan.conflicts.pop(identifier, None)
        for source in obj.dates.keys() - obj.recording_sources(structure, conflicts):
            del obj.dates[source]
    clean.today = _day_after_records(clean.instances)
    if with_history:
        _draw_history(ontology, clean, plan)
    return clean, plan, salt
