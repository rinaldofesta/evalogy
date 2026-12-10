"""Verify an organisation against its receipt and regenerate its private lineage."""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field

from evalogy.sealing import organisation_is_sealed

from . import read_document
from .formats import Artifact, ClauseRecord, LineageEntry, StructuredRecord, canonical_bytes
from .generate import PrivateManifest, ProjectedMessage, project_organisation, raw_files
from .instances import CleanInstances, ConflictPlan
from .noise import Noise, NoiseEffects, apply_noise
from .structure import Ontology


class OrganisationDigests(Artifact):
    sealed: Literal[True] | None = Field(default=None, exclude_if=lambda value: value is None)
    ontology: str
    digests: dict[str, str]


def _verified_files(directory: Path, ontology: Ontology, corpus: dict[str, bytes] | None) -> tuple[dict[str, bytes], str]:
    receipt = OrganisationDigests.model_validate(read_document(directory / "private/digests.json"))
    if receipt.ontology != ontology.digest():
        raise ValueError(f"{directory / 'private/digests.json'}: ontology digest differs from the generated organisation")
    files = {f"raw/{name}": data for name, data in (corpus or {}).items()}
    digests = {}
    names = ["clean/instances.json", "raw/records/records.json", "private/manifest.json"]
    if receipt.sealed or (directory / "private/protocol.json").exists():
        names.extend(("private/protocol.json", "raw/sealed"))
    for name in ("private/salt.json", "raw/today.json"):
        if name not in receipt.digests:
            raise ValueError(f"missing {name} in receipt: regenerate the organisation")
        names.append(name)
    documents = "raw/documents/documents.json"
    for name in (documents, "raw/messages/messages.json", "private/conflict-plan.json", "private/noise.json"):
        path = directory / name
        if name in receipt.digests or name in files or path.exists() or path.is_symlink():
            names.append(name)
    for name in names:
        try:
            if name not in files:
                if corpus is not None and name.startswith("raw/"):
                    raise ValueError(f"missing {name} in public corpus")
                files[name] = (directory / name).read_bytes()
        except OSError as exc:
            raise ValueError(f"cannot read {directory / name}: {exc.strerror}") from exc
        digests[name] = hashlib.sha256(files[name]).hexdigest()
        if digests[name] != receipt.digests.get(name):
            raise ValueError(f"digest mismatch: {name}")
    digest = hashlib.sha256(canonical_bytes({**digests, **({"sealed": True} if receipt.sealed else {})})).hexdigest()
    if receipt.digests != {**digests, "organisation": digest}:
        raise ValueError("organisation digest mismatch")
    return files, digest


@dataclass
class VerifiedOrganisation:
    digest: str
    clean: CleanInstances
    plan: ConflictPlan | None
    records: list[StructuredRecord]
    documents: list[ClauseRecord]
    messages: list[ProjectedMessage]
    manifest: PrivateManifest
    original_lineage: list[LineageEntry]
    effects: NoiseEffects
    noise_level: int
    sealed: bool = False


def verify_organisation(ontology: Ontology, directory: Path, *, corpus: dict[str, bytes] | None = None) -> VerifiedOrganisation:
    files, digest = _verified_files(directory, ontology, corpus)
    clean = CleanInstances.model_validate_json(files["clean/instances.json"])
    plan_data = files.get("private/conflict-plan.json")
    plan = ConflictPlan.model_validate_json(plan_data) if plan_data is not None else None
    salt = json.loads(files["private/salt.json"])
    if not isinstance(salt, str) or not re.fullmatch(r"[0-9a-f]{64}", salt):
        raise ValueError("private/salt.json: expected a 256-bit hexadecimal salt")
    records, documents, messages, manifest = project_organisation(ontology, clean, plan, salt)
    if not records and not messages:
        raise ValueError("organisation has no raw records to derive a suite from")
    # Only the original lineage identifies the units that a probe requires at every noise level.
    lineage = list(manifest.lineage)
    noise = Noise.model_validate_json(files["private/noise.json"]) if "private/noise.json" in files else None
    if noise and noise.canonical_bytes() != files["private/noise.json"]:
        raise ValueError("noise settings differ from the canonical generation metadata")
    effects = apply_noise(noise, ontology, clean, salt, records, manifest, plan) if noise else NoiseEffects()
    expected_raw = raw_files(records, documents, messages, clean.today)
    if "private/protocol.json" in files:
        expected_raw["raw/sealed"] = b""
    if expected_raw != {path: data for path, data in files.items() if path.startswith("raw/")}:
        raise ValueError("raw data is not what the clean instances and the conflict plan generate")
    if files["private/manifest.json"] != canonical_bytes(manifest.model_dump(mode="json", exclude_none=True)):
        raise ValueError("manifest differs from the generated lineage")
    return VerifiedOrganisation(digest, clean, plan, records, documents, messages, manifest, lineage,
                                effects, noise.level if noise else 0, organisation_is_sealed(directory))
