"""Derive lookup probes from clean instances and their field-level lineage."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from pydantic import TypeAdapter

from tessera.models import (
    Blueprint,
    Claim,
    ConflictType,
    Derivation,
    ExpectedBehavior,
    Probe,
    Render,
    RenderAs,
)

from . import read_document
from .formats import Artifact, ClauseRecord, StructuredRecord, canonical_bytes
from .generate import PrivateManifest
from .instances import CleanInstances, ConflictPlan
from .structure import Ontology

LOOKUP_NO_LINK = "lookup_no_link"
DERIVER_VERSION = "1"


class OrganisationDigests(Artifact):
    ontology: str
    digests: dict[str, str]


def _verified_files(directory: Path, ontology: Ontology) -> tuple[dict[str, bytes], str]:
    receipt = OrganisationDigests.model_validate(read_document(directory / "private/digests.json"))
    if receipt.ontology != ontology.digest():
        raise ValueError("ontology digest differs from the generated organisation")
    files = {}
    digests = {}
    names = ["clean/instances.json", "raw/records/records.json", "private/manifest.json"]
    documents = "raw/documents/documents.json"
    for name in (documents, "private/conflict-plan.json"):
        path = directory / name
        if name in receipt.digests or path.exists() or path.is_symlink():
            names.append(name)
    if ontology.governance and ontology.governance.precedence_rules and documents not in names:
        raise ValueError(f"missing governance document: {documents}")
    for name in names:
        try:
            files[name] = (directory / name).read_bytes()
        except OSError as exc:
            raise ValueError(f"cannot read {directory / name}: {exc.strerror}") from exc
        digests[name] = hashlib.sha256(files[name]).hexdigest()
        if digests[name] != receipt.digests.get(name):
            raise ValueError(f"digest mismatch: {name}")
    digest = hashlib.sha256(canonical_bytes(digests)).hexdigest()
    if receipt.digests != {**digests, "organisation": digest}:
        raise ValueError("organisation digest mismatch")
    return files, digest


def derive_suite(ontology: Ontology, directory: Path) -> tuple[Blueprint, int]:
    files, digest = _verified_files(directory, ontology)
    structure = ontology.structure
    clean = CleanInstances.model_validate_json(files["clean/instances.json"])
    plan = files.get("private/conflict-plan.json")
    clean.validate_structure(structure, ConflictPlan.model_validate_json(plan) if plan is not None else None)
    records = TypeAdapter(list[StructuredRecord]).validate_json(files["raw/records/records.json"])
    if not records:
        raise ValueError("organisation has no raw records to derive a suite from")
    manifest = PrivateManifest.model_validate_json(files["private/manifest.json"])
    claims = [
        Claim(claim_id=f"{record.id}#{field}", subject=record.id, predicate=field, value=value,
              silo="records", source=record.source, asserted_at=record.date.isoformat(), render=Render(as_=RenderAs.field))
        for record in records for field, value in record.fields.items()
    ]
    if "raw/documents/documents.json" in files:
        documents = TypeAdapter(list[ClauseRecord]).validate_json(files["raw/documents/documents.json"])
        claims.extend(
            Claim(claim_id=f"{doc.id}#{n}", subject=doc.id, predicate=str(n), value=clause,
                  silo="documents", source=doc.source, asserted_at=doc.date.isoformat(),
                  render=Render(as_=RenderAs.prose, template="{value}"))
            for doc in documents for n, clause in enumerate(doc.clauses, 1)
        )
    evidence = {(entry.clean_record, entry.element): entry.evidence_unit for entry in manifest.lineage}
    names = Counter((obj.object_type, obj.properties.get(structure.object_types[obj.object_type].naming_property))
                    for obj in clean.instances.values())

    probes = []
    skipped = 0
    for identifier, obj in sorted(clean.instances.items()):
        owner = obj.object_type
        obj_type = structure.object_types[owner]
        naming = obj_type.naming_property
        name = obj.properties.get(naming)
        if name is None or names[owner, name] != 1:
            skipped += 1
            continue
        for prop, value in sorted(obj.properties.items()):
            sources = structure.properties[prop].sources
            if prop in (obj_type.key_property, naming) or len(sources) != 1:
                continue
            source, = sources
            if structure.sources[source].kind != "records":
                continue
            if naming != obj_type.key_property and source not in structure.properties[naming].sources:
                continue
            unit = evidence.get((identifier, prop))
            if unit is None:
                raise ValueError(f"missing lineage for {identifier}.{prop}")
            label = unit.split("#")[1].replace("_", " ")
            quoted_name = json.dumps(str(name), ensure_ascii=False)
            question = f"What is the {label} of the {owner.replace('_', ' ')} named {quoted_name}?"
            probes.append(Probe(
                probe_id=f"{LOOKUP_NO_LINK}.{identifier}.{prop}", question=question,
                references=[unit], expected_sources=[unit], conflict_type=ConflictType.none,
                expected_behavior=ExpectedBehavior.answer, expected_answer=str(value),
                family=LOOKUP_NO_LINK, depends_on=[owner, naming, prop],
            ))

    derivation = Derivation(ontology_digest=ontology.digest(), organisation_digest=digest, deriver_version=DERIVER_VERSION)
    return Blueprint(claims=claims, probes=probes, derivation=derivation), skipped
