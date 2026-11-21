"""Project clean instances into raw records and publish an organisation directory."""

import errno
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

from tessera.models import SAFE_NAME

from .formats import Artifact, Identifier, LineageEntry, StructuredRecord, canonical_bytes
from .instances import CleanInstances
from .structure import Ontology, Structure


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


def _field_names(structure: Structure, owner: str) -> dict[str, str]:
    key = structure.object_types[owner].key_property
    names = {n for n, p in structure.properties.items() if p.owner == owner}
    names.update(n for n, link in structure.links.items() if link.from_type == owner)
    used: set[str] = set()
    fields = {}
    for name in [key, *sorted(names - {key})]:
        field = name if name == key else name.removeprefix(f"{owner}_")
        if field in names or not SAFE_NAME.fullmatch(field) or field.isdigit():
            field = name
        if field.isdigit():
            field = f"field-{field}"
        fields[name] = _available_field(field, used)
    return fields


def project_records(structure: Structure, clean: CleanInstances) -> tuple[list[StructuredRecord], PrivateManifest]:
    records = []
    manifest = PrivateManifest(raw_records={}, lineage=[])
    names = {owner: _field_names(structure, owner) for owner in structure.object_types}
    for identifier, obj in sorted(clean.instances.items()):
        key = structure.object_types[obj.object_type].key_property
        fields = names[obj.object_type]
        raw_ids: list[str] = []
        manifest.raw_records[identifier] = raw_ids
        for source, day in sorted(obj.dates.items()):
            record_id = _digest(canonical_bytes([source, identifier]))
            raw_ids.append(record_id)
            record = StructuredRecord(id=record_id, source=source, date=day, fields={})
            elements: list[tuple[str, str]] = []
            for name, value in sorted(obj.properties.items()):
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


def write_organisation(out: Path, ontology: Ontology, clean: CleanInstances) -> dict[str, str]:
    out = out.absolute()
    if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
        raise ValueError("output must be an empty directory or a new path, never a symbolic link")
    records, manifest = project_records(ontology.structure, clean)
    artifacts = {
        "clean/instances.json": clean.model_dump(mode="json"),
        "raw/records/records.json": [r.model_dump(mode="json") for r in records],
        "private/manifest.json": manifest.model_dump(mode="json"),
    }
    digests = {}
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as directory:
        stage = Path(directory) / "organisation"
        stage.mkdir(mode=0o700)
        for name, artifact in artifacts.items():
            target = stage / name
            target.parent.mkdir(parents=True)
            data = canonical_bytes(artifact)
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
