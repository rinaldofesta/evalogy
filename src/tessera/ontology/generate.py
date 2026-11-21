"""Project clean instances into raw records and publish an organisation directory."""

import errno
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

from .formats import (
    Artifact,
    ClauseRecord,
    Identifier,
    LineageEntry,
    StructuredRecord,
    canonical_bytes,
)
from .instances import CleanInstances, ConflictPlan
from .structure import ObjectTypeScope, Ontology, PrecedenceRule, PropertyScope, Structure


class PrivateManifest(Artifact):
    raw_records: dict[Identifier, list[Identifier]]
    lineage: list[LineageEntry]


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


def project_records(
    structure: Structure, clean: CleanInstances, plan: ConflictPlan | None, salt: str,
) -> tuple[list[StructuredRecord], PrivateManifest]:
    records = []
    manifest = PrivateManifest(raw_records={}, lineage=[])
    names = {owner: structure.field_names(owner) for owner in structure.object_types}
    for identifier, obj in sorted(clean.instances.items()):
        key = structure.object_types[obj.object_type].key_property
        fields = names[obj.object_type]
        raw_ids: list[str] = []
        manifest.raw_records[identifier] = raw_ids
        for source, day in sorted(obj.dates.items()):
            record_id = _digest(canonical_bytes([salt, source, identifier]))
            raw_ids.append(record_id)
            record = StructuredRecord(id=record_id, source=source, date=day, fields={})
            elements: list[tuple[str, str]] = []
            properties = dict(obj.properties)
            if plan is not None:
                for name, values in plan.conflicts.get(identifier, {}).items():
                    if source in values:
                        properties[name] = values[source]
            for name, value in sorted(properties.items()):
                if name == key or source in structure.properties[name].sources:
                    record.fields[fields[name]] = value
                    elements.append((fields[name], name))
            used = set(fields.values())
            for name, targets in sorted(obj.links.items()):
                link = structure.links[name]
                if source not in link.sources:
                    continue
                target_key = structure.object_types[link.to_type].key_property
                for i, target in enumerate(sorted(targets)):
                    field = fields[name] if i == 0 else _available_field(fields[name], used)
                    record.fields[field] = clean.instances[target].properties[target_key]
                    elements.append((field, name))
            elements.extend([(fields[key], obj.object_type), (fields[key], source)])
            records.append(record)
            for field, element in elements:
                manifest.lineage.append(LineageEntry(
                    evidence_unit=f"{record_id}#{field}", element=element, clean_record=identifier
                ))
    return records, manifest


def _rule_clause(rule: PrecedenceRule, structure: Structure) -> str:
    scope = rule.scope
    phrase = "every property"
    if isinstance(scope, (PropertyScope, ObjectTypeScope)):
        if isinstance(scope, PropertyScope):
            owner = structure.properties[scope.property].owner
            label = structure.field_name(owner, scope.property).replace("_", " ")
            phrase = f"the {label}"
        else:
            owner = scope.object_type
        article = "an" if owner[0].lower() in "aeiou" else "a"
        phrase += f" of {article} {owner.replace('_', ' ')}"
    prefix = f"For {phrase}, when sources disagree, "
    if rule.criterion == "most_recent":
        return (prefix + "the most recently recorded value holds. "
                "If the latest date is shared by sources with different values, no value holds.")
    return (prefix + "take the value of the first of these sources that records one, in this order: "
            + ", ".join(rule.criterion) + ". A source that is not in this list never decides.")


def project_organisation(
    ontology: Ontology, clean: CleanInstances, plan: ConflictPlan | None, salt: str,
) -> tuple[list[StructuredRecord], list[ClauseRecord], PrivateManifest]:
    clean.validate_structure(ontology.structure, plan)
    records, manifest = project_records(ontology.structure, clean, plan, salt)
    documents = []
    governance = ontology.governance
    if governance is not None and governance.precedence_rules:
        if not records:
            raise ValueError("cannot date the governance document: organisation has no raw records")
        source = governance.documents_source
        document_id = _digest(canonical_bytes([salt, "governance", source, "precedence_rules"]))
        document = ClauseRecord(id=document_id, source=source, date=min(r.date for r in records), clauses=[
            "A rule about one property applies before a rule about every property of an object type, "
            "which applies before a rule about every property. When no rule applies to a property, no source decides.",
        ])
        manifest.lineage.append(LineageEntry(evidence_unit=f"{document_id}#1", element=source))
        for number, (name, rule) in enumerate(sorted(governance.precedence_rules.items()), 2):
            document.clauses.append(_rule_clause(rule, ontology.structure))
            for element in (name, source):
                manifest.lineage.append(LineageEntry(evidence_unit=f"{document_id}#{number}", element=element))
        documents.append(document)
    return records, documents, manifest


def raw_files(records: list[StructuredRecord], documents: list[ClauseRecord]) -> dict[str, bytes]:
    files = {"raw/records/records.json": canonical_bytes([r.model_dump(mode="json") for r in records])}
    if documents:
        files["raw/documents/documents.json"] = canonical_bytes([d.model_dump(mode="json") for d in documents])
    return files


def write_organisation(
    out: Path, ontology: Ontology, clean: CleanInstances, plan: ConflictPlan | None = None, *, salt: str | None = None,
) -> dict[str, str]:
    out = out.absolute()
    if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
        raise ValueError("output must be an empty directory or a new path, never a symbolic link")
    clean_bytes = canonical_bytes(clean.model_dump(mode="json", exclude_unset=True))
    plan_bytes = canonical_bytes(plan.model_dump(mode="json")) if plan is not None else b""
    if salt is None:
        salt = _digest(clean_bytes + plan_bytes)
    records, documents, manifest = project_organisation(ontology, clean, plan, salt)
    artifacts = raw_files(records, documents)
    artifacts["clean/instances.json"] = clean_bytes
    artifacts["private/salt.json"] = canonical_bytes(salt)
    artifacts["private/manifest.json"] = canonical_bytes(manifest.model_dump(mode="json", exclude_none=True))
    if plan_bytes:
        artifacts["private/conflict-plan.json"] = plan_bytes
    digests = {}
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as directory:
        stage = Path(directory) / "organisation"
        stage.mkdir(mode=0o700)
        for name, data in artifacts.items():
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            digests[name] = _digest(data)
        digests["organisation"] = _digest(canonical_bytes(digests))
        (stage / "private/digests.json").write_bytes(canonical_bytes({"ontology": ontology.digest(), "digests": digests}))
        try:
            stage.rename(out)
        except OSError as exc:
            if exc.errno in (errno.ENOTEMPTY, errno.EEXIST, errno.ENOTDIR):
                raise ValueError("output must be an empty directory or a new path") from exc
            raise
    return digests
