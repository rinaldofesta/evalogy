"""Project clean instances into raw records and publish an organisation directory."""

import errno
import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import Field

from evalogy.sealing import private_write

from .formats import (
    SCOPE_ORDER,
    Artifact,
    ClauseRecord,
    Identifier,
    LineageEntry,
    StructuredRecord,
    canonical_bytes,
)
from .instances import BindingValue, CleanInstances, ConflictPlan, Value, planned_value
from .noise import Noise, apply_noise
from .structure import (
    Action,
    Function,
    Link,
    ObjectType,
    ObjectTypeScope,
    Ontology,
    Permission,
    PrecedenceRule,
    Property,
    PropertyScope,
    Role,
    Scope,
    Source,
    Structure,
    ended_by,
    in_force_on,
)

GENERATOR_VERSION = "gen-1"


class PrivateManifest(Artifact):
    raw_records: dict[Identifier, list[Identifier]]
    lineage: list[LineageEntry]
    stale_copies: dict[Identifier, Identifier] = Field(default_factory=dict, exclude_if=lambda copies: not copies)


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _available_field(name: str, used: set[str]) -> str:
    field = name
    suffix = 1
    while field in used:
        suffix += 1
        field = f"{name}-{suffix}"
    used.add(field)
    return field


@dataclass
class ProjectedMessage:
    record: ClauseRecord
    value: Value


def _project_instances(
    structure: Structure, clean: CleanInstances, plan: ConflictPlan | None, salt: str,
) -> tuple[list[StructuredRecord], list[ProjectedMessage], PrivateManifest]:
    records = []
    messages = []
    manifest = PrivateManifest(raw_records={}, lineage=[])
    names = {owner: structure.field_names(owner) for owner in structure.object_types}
    subjects = {i: obj.properties.get(structure.object_types[obj.object_type].naming_property)
                for i, obj in clean.instances.items()}
    record_types = {obj.object_type for obj in clean.instances.values()
                    if any(structure.sources[s].kind == "records" for s in obj.dates)}
    counts = Counter((obj.object_type, str(subjects[i])) for i, obj in clean.instances.items())

    def subject(i: str, *, target: bool = False) -> str:
        obj = clean.instances[i]
        owner = obj.object_type
        value = subjects[i]
        type_name = owner.replace("_", " ")
        if value is None or (target and counts[owner, str(value)] != 1):
            value = obj.properties[structure.object_types[owner].key_property]
            return f"{type_name} with key {json.dumps(value, ensure_ascii=False)}"
        return f"{type_name} named {json.dumps(str(value), ensure_ascii=False)}"

    for identifier, obj in sorted(clean.instances.items()):
        key = structure.object_types[obj.object_type].key_property
        fields = names[obj.object_type]
        raw_ids: list[str] = []
        manifest.raw_records[identifier] = raw_ids
        for source, day in ((s, d) for s in sorted(obj.dates) for d in obj.record_days(s)):
            earlier = [day.isoformat()] if day != obj.dates[source] else []
            is_message = structure.sources[source].kind == "messages"
            properties = dict(obj.properties)
            binding = False
            if plan is not None:
                for name, values in plan.conflicts.get(identifier, {}).items():
                    if source in values:
                        entry = values[source]
                        properties[name] = planned_value(entry)
                        binding = isinstance(entry, BindingValue)
            entries: list[tuple[str, str, Value, str | None]] = [
                (name, fields[name], value, None) for name, current in sorted(properties.items())
                if (value := obj.value_on(source, name, day, current)) is not None
                if ((name == key and not is_message) or source in structure.properties[name].sources)
                and in_force_on(structure.properties[name].period, day)
            ]
            used = set(fields.values())
            for name, targets in sorted(obj.links.items()):
                link = structure.links[name]
                if source not in link.sources or not in_force_on(link.period, day):
                    continue
                target_key = structure.object_types[link.to_type].key_property
                for i, target in enumerate(sorted(targets)):
                    field = fields[name] if i == 0 else _available_field(fields[name], used)
                    entries.append((name, field, clean.instances[target].properties[target_key], target))
            if is_message:
                for name, _, value, linked in entries:
                    parts = [salt, "message", source, identifier, name]
                    if linked is not None:
                        parts.append(linked)
                        stated = "the " + subject(linked, target=True)
                    else:
                        stated = _message_value(value)
                    message_id = _digest(canonical_bytes([*parts, *earlier]))
                    label = fields[name].replace("_", " ")
                    clause = f"The {label} of the {subject(identifier)} is {stated}."
                    raw_ids.append(message_id)
                    message = ClauseRecord(id=message_id, source=source, date=day, binding=binding, clauses=[clause])
                    messages.append(ProjectedMessage(message, value))
                    message_elements = [name, source]
                    if obj.object_type not in record_types:
                        message_elements.append(obj.object_type)
                    for element in message_elements:
                        manifest.lineage.append(LineageEntry(evidence_unit=message_id + "#1", element=element, clean_record=identifier))
            else:
                record_id = _digest(canonical_bytes([salt, source, identifier, *earlier]))
                raw_ids.append(record_id)
                record = StructuredRecord(id=record_id, source=source, date=day, binding=binding,
                                          fields={field: value for _, field, value, _ in entries})
                records.append(record)
                elements = [(field, name) for name, field, _, _ in entries]
                elements.extend([(fields[key], obj.object_type), (fields[key], source)])
                for field, element in elements:
                    manifest.lineage.append(LineageEntry(
                        evidence_unit=f"{record_id}#{field}", element=element, clean_record=identifier
                    ))
    messages.sort(key=lambda item: (item.record.date, item.record.id))
    return records, messages, manifest


def _message_value(value: Value) -> str:
    if isinstance(value, str) and (value.startswith(("the ", '"', "-")) or value[:1].isdigit() or not value.isprintable()):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _owner_phrase(owner: str) -> str:
    article = "an" if owner[0].lower() in "aeiou" else "a"
    return f"{article} {owner.replace('_', ' ')}"


def _field_phrase(structure: Structure, owner: str, name: str) -> str:
    label = structure.field_name(owner, name).replace("_", " ")
    return f"{label} of {_owner_phrase(owner)}"


def _clause_value(value: str | int | float) -> str:
    if isinstance(value, str) and (" or " in value or " is " in value or '"' in value or not value.isprintable()):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _scope_phrase(scope: Scope, structure: Structure) -> str:
    if isinstance(scope, PropertyScope):
        return "the " + _field_phrase(structure, structure.properties[scope.property].owner, scope.property)
    if isinstance(scope, ObjectTypeScope):
        return f"every property of {_owner_phrase(scope.object_type)}"
    return "every property"


def _rule_clause(rule: PrecedenceRule, phrase: str, start: date | None) -> str:
    opening = f"From {start}, for" if start else "For"
    prefix = f"{opening} {phrase}, when sources disagree, "
    if rule.criterion == "declared_authority":
        return (prefix + "the value of the record that declares itself binding holds, whatever its date. "
                "If no record is binding, or binding records hold different values, no value holds.")
    if rule.criterion == "most_recent":
        return (prefix + "the most recently recorded value holds. "
                "If the latest date is shared by sources with different values, no value holds.")
    return (prefix + "take the value of the first of these sources that records one, in this order: "
            + ", ".join(rule.criterion) + ". A source that is not in this list never decides.")


def _governance_documents(
    ontology: Ontology, first_day: date | None, manifest: PrivateManifest, salt: str, today: date,
) -> list[ClauseRecord]:
    governance = ontology.governance
    structure = ontology.structure
    retirements = [
        (name, element.owner if isinstance(element, Property) else element.from_type, element.period.end)
        for _, name, element in structure.elements()
        if isinstance(element, (Property, Link)) and element.period and element.period.end
        if not (isinstance(element, Property) and first_day is not None and ended_by(element.period, first_day))
    ]
    beginnings = [
        (name, element.owner if isinstance(element, Property) else element.from_type, element.period.start)
        for _, name, element in structure.elements()
        if isinstance(element, (Property, Link)) and element.period and element.period.start
        if first_day is None or not ended_by(element.period, first_day)
    ]
    if governance is None:
        if beginnings:
            raise ValueError(f"{beginnings[0][0]}.period.start: announcement requires a governance documents source")
        if ontology.actions:
            raise ValueError("actions require a governance documents source")
        if retirements:
            raise ValueError(f"{retirements[0][0]}.period.end: retirement requires a governance documents source")
        return []
    source = governance.documents_source
    documents: list[ClauseRecord] = []

    def document(identifier: str, day: date) -> ClauseRecord:
        if day > today:
            raise ValueError(f"{identifier}: document date {day} is after today ({today})")
        doc = ClauseRecord(id=_digest(canonical_bytes([salt, "governance", source, identifier])),
                           source=source, date=day, clauses=[])
        documents.append(doc)
        return doc

    def add_clause(doc: ClauseRecord, text: str, *elements: str) -> None:
        doc.clauses.append(text)
        unit = f"{doc.id}#{len(doc.clauses)}"
        for element in (*elements, source):
            manifest.lineage.append(LineageEntry(evidence_unit=unit, element=element))

    rules = governance.precedence_rules
    if rules or governance.roles or governance.permissions or ontology.actions:
        if first_day is None:
            raise ValueError("cannot date the governance document: organisation has no raw records")
        first = document("precedence_rules", first_day)
        if rules:
            add_clause(first, SCOPE_ORDER)
        rules = {name: rule for name, rule in rules.items() if not ended_by(rule.period, first_day)}
        ends = {(rule.scope_id, rule.period.end): name for name, rule in rules.items() if rule.period and rule.period.end}
        starts = {(rule.scope_id, rule.period.start) for rule in rules.values() if rule.period and rule.period.start}
        for name, rule in sorted(rules.items()):
            phrase = _scope_phrase(rule.scope, structure)
            start = rule.period.start if rule.period else None
            end = rule.period.end if rule.period else None
            later_start = start if start and start > first.date else None
            doc = document(f"{name}@start", later_start) if later_start else first
            elements = [name]
            replaced = ends.get((rule.scope_id, start)) if start else None
            clause = _rule_clause(rule, phrase, start)
            if start:
                elements.append(f"{name}@start")
            if replaced:
                clause += f" This replaces the earlier rule for {phrase}."
                elements.append(f"{replaced}@end")
            add_clause(doc, clause, *elements)
            if end and (rule.scope_id, end) not in starts:
                doc = document(f"{name}@end", end)
                add_clause(doc, f"From {end}, the rule for {phrase} no longer applies.", f"{name}@end")
        for name, permission in sorted(governance.permissions.items()):
            clause = f"A {permission.role} may be told every property"
            phrases = sorted("the " + _field_phrase(structure, structure.properties[prop].owner, prop)
                             for prop in permission.except_properties)
            if phrases:
                clause += " except: " + ", ".join(phrases)
            add_clause(first, clause + ".", name, permission.role)
        for role in sorted(governance.roles.keys() - {p.role for p in governance.permissions.values()}):
            add_clause(first, f'The organisation has the role "{role}".', role)
        for name, action in sorted(ontology.actions.items()):
            prefix = f'The action "{name.replace("_", " ")}" may be performed'
            field = structure.field_name(action.owner, action.precondition.property).replace("_", " ")
            values = " or ".join(_clause_value(v) for v in action.precondition.values)
            comparison = "is" if isinstance(action.precondition.values[0], str) else "has numeric value"
            add_clause(first, f"{prefix} on {_owner_phrase(action.owner)} only when its {field} {comparison} {values}.", name)
            allowed = {p.role: key for key, p in governance.permissions.items() if name in p.actions}
            who = "only by: " + ", ".join(sorted(allowed)) if allowed else "by nobody"
            add_clause(first, f"{prefix} {who}.", name, *sorted(allowed.values()))
    recorded = {entry.element for entry in manifest.lineage}
    for name, owner, start_day in sorted(beginnings):
        phrase = _field_phrase(structure, owner, name)
        doc = document(f"{name}@start", start_day)
        add_clause(doc, f"The {phrase} is recorded from {start_day}.", f"{name}@start", *([] if name in recorded else [name]))
    for name, owner, end in sorted(retirements):
        phrase = _field_phrase(structure, owner, name)
        doc = document(f"{name}@end", end)
        add_clause(doc, f"The {phrase} is retired from {end}. It is no longer recorded.", f"{name}@end", *([] if name in recorded else [name]))
    return sorted(documents, key=lambda doc: (doc.date, doc.id))


def validate_generation_support(ontology: Ontology) -> None:
    for location, _, element in ontology.elements():
        if isinstance(element, (Source, ObjectType, Role, Permission, Function, Action)) and element.period is not None:
            raise ValueError(f"{location}.period: generation with this element's period is not supported yet")


def project_organisation(
    ontology: Ontology, clean: CleanInstances, plan: ConflictPlan | None, salt: str,
) -> tuple[list[StructuredRecord], list[ClauseRecord], list[ProjectedMessage], PrivateManifest]:
    validate_generation_support(ontology)
    if "today" not in clean.model_fields_set and ontology.has_periods():
        raise ValueError("today is required when the ontology has existence periods")
    clean.validate_structure(ontology.structure, plan)
    records, messages, manifest = _project_instances(ontology.structure, clean, plan, salt)
    first = min([r.date for r in records] + [m.record.date for m in messages], default=None)
    documents = _governance_documents(ontology, first, manifest, salt, clean.today)
    return records, documents, messages, manifest


def raw_files(records: list[StructuredRecord], documents: list[ClauseRecord], messages: list[ProjectedMessage], today: date) -> dict[str, bytes]:
    files = {"raw/records/records.json": canonical_bytes([r.model_dump(mode="json") for r in records]),
             "raw/today.json": canonical_bytes({"today": today.isoformat()})}
    if documents:
        files["raw/documents/documents.json"] = canonical_bytes([d.model_dump(mode="json") for d in documents])
    if messages:
        files["raw/messages/messages.json"] = canonical_bytes([m.record.model_dump(mode="json") for m in messages])
    return files


def generation_inputs(clean: CleanInstances, plan: ConflictPlan | None) -> tuple[bytes, bytes, str]:
    instances = clean.model_dump(mode="json", exclude_unset=True, exclude={"today"})
    clean_bytes = canonical_bytes({**instances, "today": clean.today.isoformat()})
    plan_bytes = canonical_bytes(plan.model_dump(mode="json")) if plan is not None else b""
    return clean_bytes, plan_bytes, _digest(canonical_bytes(instances) + plan_bytes)


def write_organisation(
    out: Path, ontology: Ontology, clean: CleanInstances, plan: ConflictPlan | None = None, *, salt: str | None = None,
    noise: Noise | None = None, protocol: bytes | None = None,
) -> dict[str, str]:
    out = out.absolute()
    if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
        raise ValueError("output must be an empty directory or a new path, never a symbolic link")
    clean_bytes, plan_bytes, default_salt = generation_inputs(clean, plan)
    salt = salt or default_salt
    records, documents, messages, manifest = project_organisation(ontology, clean, plan, salt)
    if noise:
        apply_noise(noise, ontology, clean, salt, records, manifest, plan)
    artifacts = raw_files(records, documents, messages, clean.today)
    artifacts["clean/instances.json"] = clean_bytes
    artifacts["private/salt.json"] = canonical_bytes(salt)
    artifacts["private/manifest.json"] = canonical_bytes(manifest.model_dump(mode="json", exclude_none=True))
    if noise:
        artifacts["private/noise.json"] = noise.canonical_bytes()
    if plan_bytes:
        artifacts["private/conflict-plan.json"] = plan_bytes
    if protocol is not None:
        artifacts["private/protocol.json"] = protocol
        artifacts["raw/sealed"] = b""
    seal = {"sealed": True} if protocol is not None else {}
    digests = {}
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as directory:
        stage = Path(directory) / "organisation"
        stage.mkdir(mode=0o700)
        write = private_write if protocol is not None else Path.write_bytes
        for name, data in artifacts.items():
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            write(target, data)
            digests[name] = _digest(data)
        digests["organisation"] = _digest(canonical_bytes({**digests, **seal}))
        receipt = canonical_bytes({"ontology": ontology.digest(), "digests": digests, **seal})
        write(stage / "private/digests.json", receipt)
        try:
            stage.rename(out)
        except OSError as exc:
            if exc.errno in (errno.ENOTEMPTY, errno.EEXIST, errno.ENOTDIR):
                raise ValueError("output must be an empty directory or a new path") from exc
            raise
    return digests
