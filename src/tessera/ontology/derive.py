"""Derive property probes from an organisation and its ontology."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from tessera.models import (
    AnswerContract,
    Blueprint,
    Claim,
    ConflictType,
    Derivation,
    ExpectedBehavior,
    Probe,
    Render,
    RenderAs,
    ResolutionRule,
)

from . import applicable_precedence_rule, read_document
from .formats import Artifact, canonical_bytes
from .generate import project_organisation, raw_files
from .instances import CleanInstances, ConflictPlan
from .inventory import (
    CONFLICT_RESOLVED,
    CONFLICT_UNRESOLVED,
    LOOKUP_NO_LINK,
    Inventory,
    coverage_inventory,
)
from .structure import Ontology

DERIVER_VERSION = "5"


class OrganisationDigests(Artifact):
    ontology: str
    digests: dict[str, str]


def _dependencies_with_sources(probe: Probe, sources: dict[str, str | None]) -> list[str]:
    if probe.depends_on is None:
        raise ValueError(f"cannot restrict probe {probe.probe_id!r} without depends_on")
    dependencies = probe.depends_on.copy()
    for unit in probe.expected_sources:
        source = sources.get(unit)
        if source is None:
            raise ValueError(f"missing evidence source for {unit!r} in probe {probe.probe_id!r}")
        if source not in dependencies:
            dependencies.append(source)
    return dependencies


def _verified_files(directory: Path, ontology: Ontology) -> tuple[dict[str, bytes], str]:
    receipt = OrganisationDigests.model_validate(read_document(directory / "private/digests.json"))
    if receipt.ontology != ontology.digest():
        raise ValueError("ontology digest differs from the generated organisation")
    files = {}
    digests = {}
    names = ["clean/instances.json", "raw/records/records.json", "private/manifest.json"]
    if "private/salt.json" not in receipt.digests:
        raise ValueError("missing private/salt.json in receipt: regenerate the organisation")
    names.append("private/salt.json")
    documents = "raw/documents/documents.json"
    for name in (documents, "private/conflict-plan.json"):
        path = directory / name
        if name in receipt.digests or path.exists() or path.is_symlink():
            names.append(name)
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


def _conflict_probe(
    ontology: Ontology, identifier: str, prop: str, naming: str, question: str,
    fields: dict[str, Claim], clauses: dict[str, str],
) -> Probe:
    dependencies = [ontology.structure.properties[prop].owner, naming, prop]
    units = [fields[source].claim_id for source in sorted(fields)]
    winner = None
    resolution = None
    applicable = applicable_precedence_rule(ontology, prop)
    if applicable is not None:
        rule_id, rule = applicable
        dependencies.append(rule_id)
        if rule_id not in clauses:
            raise ValueError(f"missing clause lineage for {rule_id}")
        units.append(clauses[rule_id])
        if rule.criterion == "most_recent":
            latest = max(c.asserted_at for c in fields.values() if c.asserted_at is not None)
            newest = [c for c in fields.values() if c.asserted_at == latest]
            if len({c.value for c in newest}) == 1:
                winner = newest[0]
                resolution = ResolutionRule.recency_wins
        else:
            winner = next((fields[s] for s in rule.criterion if s in fields), None)
            if winner is not None:
                resolution = ResolutionRule.named_source_wins

    family = CONFLICT_RESOLVED if winner is not None else CONFLICT_UNRESOLVED
    answer = str(winner.value) if winner is not None else None
    return Probe(
        probe_id=f"{family}.{identifier}.{prop}", family=family, question=question,
        references=units, expected_sources=units, depends_on=dependencies,
        difficulty_factors={"sources": len(fields)}, resolution_rule=resolution,
        conflict_type=ConflictType.resolvable if winner is not None else ConflictType.unresolvable,
        expected_behavior=ExpectedBehavior.answer if winner is not None else ExpectedBehavior.refuse,
        expected_answer=answer,
        distractor_values=sorted({str(c.value) for c in fields.values() if str(c.value) != answer}),
    )


def derive_with_inventory(ontology: Ontology, directory: Path) -> tuple[Blueprint, int, Inventory]:
    files, digest = _verified_files(directory, ontology)
    structure = ontology.structure
    clean = CleanInstances.model_validate_json(files["clean/instances.json"])
    plan_data = files.get("private/conflict-plan.json")
    plan = ConflictPlan.model_validate_json(plan_data) if plan_data is not None else None
    salt = json.loads(files["private/salt.json"])
    if not isinstance(salt, str) or not re.fullmatch(r"[0-9a-f]{64}", salt):
        raise ValueError("private/salt.json: expected a 256-bit hexadecimal salt")
    records, documents, manifest = project_organisation(ontology, clean, plan, salt)
    if raw_files(records, documents) != {path: data for path, data in files.items() if path.startswith("raw/")}:
        raise ValueError("raw data is not what the clean instances and the conflict plan generate")
    if files["private/manifest.json"] != canonical_bytes(manifest.model_dump(mode="json", exclude_none=True)):
        raise ValueError("manifest differs from the generated lineage")
    if not records:
        raise ValueError("organisation has no raw records to derive a suite from")
    claims = [
        Claim(claim_id=f"{record.id}#{field}", subject=record.id, predicate=field, value=value,
              silo="records", source=record.source, asserted_at=record.date.isoformat(), render=Render(as_=RenderAs.field))
        for record in records for field, value in record.fields.items()
    ]
    claims.extend(
        Claim(claim_id=f"{doc.id}#{n}", subject=doc.id, predicate=str(n), value=clause,
              silo="documents", source=doc.source, asserted_at=doc.date.isoformat(),
              render=Render(as_=RenderAs.prose, template="{value}"))
        for doc in documents for n, clause in enumerate(doc.clauses, 1)
    )
    by_unit = {claim.claim_id: claim for claim in claims}
    clauses = {e.element: e.evidence_unit for e in manifest.lineage if e.clean_record is None}
    evidence: dict[str, dict[str, dict[str, Claim]]] = {}
    for entry in manifest.lineage:
        if entry.clean_record is None or entry.element not in structure.properties:
            continue
        claim = by_unit.get(entry.evidence_unit)
        if claim is None or claim.silo != "records" or claim.source is None:
            raise ValueError(f"missing field for {entry.evidence_unit}")
        fields = evidence.setdefault(entry.clean_record, {}).setdefault(entry.element, {})
        previous = fields.get(claim.source)
        if previous is None or (claim.asserted_at or "") > (previous.asserted_at or ""):
            fields[claim.source] = claim
    names = Counter(str(name) for obj in clean.instances.values()
                    if (name := obj.properties.get(structure.object_types[obj.object_type].naming_property)) is not None)

    probes = []
    skipped = 0
    sources_by_unit = {unit: claim.source for unit, claim in by_unit.items()}
    for identifier, obj in sorted(clean.instances.items()):
        owner = obj.object_type
        obj_type = structure.object_types[owner]
        naming = obj_type.naming_property
        name = obj.properties.get(naming)
        if name is None or names[str(name)] != 1:
            skipped += 1
            continue
        properties = evidence.get(identifier, {})
        if naming not in properties:
            continue
        for prop in sorted(obj.properties.keys() | properties.keys()):
            sources = structure.properties[prop].sources
            if prop in (obj_type.key_property, naming):
                continue
            fields = properties.get(prop, {})
            conflict = len({claim.value for claim in fields.values()}) > 1
            if not conflict:
                if len(sources) != 1 or structure.sources[sources[0]].kind != "records":
                    continue
                if naming != obj_type.key_property and sources[0] not in structure.properties[naming].sources:
                    continue
            if not fields:
                raise ValueError(f"missing lineage for {identifier}.{prop}")
            field = next(iter(fields.values()))
            label = field.predicate.replace("_", " ")
            quoted_name = json.dumps(str(name), ensure_ascii=False)
            question = f"What is the {label} of the {owner.replace('_', ' ')} named {quoted_name}?"
            if conflict:
                probe = _conflict_probe(ontology, identifier, prop, naming, question, fields, clauses)
            else:
                unit = field.claim_id
                probe = Probe(
                    probe_id=f"{LOOKUP_NO_LINK}.{identifier}.{prop}", question=question,
                    references=[unit], expected_sources=[unit], conflict_type=ConflictType.none,
                    expected_behavior=ExpectedBehavior.answer, expected_answer=str(obj.properties[prop]),
                    family=LOOKUP_NO_LINK, depends_on=[owner, naming, prop],
                )
            kind = structure.properties[prop].value_type
            probe.answer_contract = AnswerContract(
                value_type=kind if isinstance(kind, str) else "one_of",
                allowed_words=re.findall("[a-z0-9]+", field.predicate.casefold()),
            )
            dependencies = _dependencies_with_sources(probe, sources_by_unit)
            if len(properties[naming]) == 1:
                name_source, = properties[naming]
                if name_source not in dependencies:
                    dependencies.append(name_source)
            probe.depends_on = dependencies
            probes.append(probe)
    derivation = Derivation(ontology_digest=ontology.digest(), organisation_digest=digest, deriver_version=DERIVER_VERSION)
    return Blueprint(claims=claims, probes=probes, derivation=derivation), skipped, coverage_inventory(ontology, clean, plan)


def derive_suite(ontology: Ontology, directory: Path) -> tuple[Blueprint, int]:
    suite, skipped, _ = derive_with_inventory(ontology, directory)
    return suite, skipped
