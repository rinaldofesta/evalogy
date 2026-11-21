"""Derive property probes from an organisation and its ontology."""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterator
from datetime import date
from pathlib import Path

from evalogy.evals.exact_answers import agreed_value, source_value
from evalogy.models import (
    ActionCall,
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

from . import applicable_precedence_rule, ended_rules, read_document, rule_context
from .actions import (
    ACTION_PERFORMED,
    ACTION_REFUSED_PRECONDITION,
    ACTION_REFUSED_ROLE,
    ActionTargets,
    action_roles,
)
from .formats import SCOPE_ORDER, Artifact, LineageEntry, canonical_bytes
from .functions import FieldRead, function_question, function_result
from .generate import project_organisation, raw_files
from .identity import identity_witnesses
from .instances import (
    CleanInstance,
    CleanInstances,
    ConflictPlan,
    Value,
    lookup_paths,
    probe_days,
    visible_instances,
)
from .inventory import (
    ABSENT_VALUE,
    CONFLICT_RESOLVED,
    CONFLICT_UNRESOLVED,
    FUNCTION_RESULT,
    JOIN_ACROSS_SOURCES,
    LOOKUP_NO_LINK,
    LOOKUP_OVER_LINKS,
    PERMISSION_DENIED,
    PERMISSION_FAMILIES,
    RETIRED_PROPERTY,
    Inventory,
    coverage_inventory,
)
from .noise import Noise, NoiseEffects, apply_noise, property_contract
from .structure import Lookup, Ontology, in_force_on

DERIVER_VERSION = "16"


class OrganisationDigests(Artifact):
    ontology: str
    digests: dict[str, str]


def _asked_by(role: str, question: str) -> str:
    article = "an" if role[0].lower() in "aeiou" else "a"
    return f"Asked by {article} {role}: {question}"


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
    for name in ("private/salt.json", "raw/today.json"):
        if name not in receipt.digests:
            raise ValueError(f"missing {name} in receipt: regenerate the organisation")
        names.append(name)
    documents = "raw/documents/documents.json"
    for name in (documents, "raw/messages/messages.json", "private/conflict-plan.json", "private/noise.json"):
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
    fields: dict[str, Claim], clauses: dict[str, str], day: date, first_record: date,
) -> Probe:
    dependencies = [ontology.structure.properties[prop].owner, naming, prop]
    units = [fields[source].claim_id for source in sorted(fields)]
    winner = None
    resolution = None
    applicable = applicable_precedence_rule(ontology, prop, day)
    if applicable is not None:
        rule_id, rule = applicable
        dependencies.append(rule_id)
        if rule.period and rule.period.start:
            dependencies.append(rule_id + "@start")
        if rule_id not in clauses:
            raise ValueError(f"missing clause lineage for {rule_id}")
        units.append(clauses[rule_id])
        order, ends = rule_context(ontology, prop, rule, day, first_record)
        if order:
            units.append(clauses[SCOPE_ORDER])
        for boundary in ends:
            units.append(clauses[boundary])
            dependencies.append(boundary)
        if rule.criterion == "most_recent":
            latest = max(c.asserted_at for c in fields.values() if c.asserted_at is not None)
            newest = [c for c in fields.values() if c.asserted_at == latest]
            if agreed_value(c.value for c in newest) is not None:
                winner = newest[0]
                resolution = ResolutionRule.recency_wins
        elif rule.criterion == "declared_authority":
            binding = [claim for claim in fields.values() if claim.binding is True]
            if agreed_value(c.value for c in binding) is not None:
                winner = binding[0]
                resolution = ResolutionRule.authority_wins
        else:
            winner = next((fields[s] for s in rule.criterion if s in fields), None)
            if winner is not None:
                resolution = ResolutionRule.named_source_wins

    else:
        for boundary in ended_rules(ontology, prop, day, first_record):
            dependencies.append(boundary)
            units.append(clauses[boundary])

    family = CONFLICT_RESOLVED if winner is not None else CONFLICT_UNRESOLVED
    answer = str(winner.value) if winner is not None else None
    return Probe(
        probe_id=f"{family}.{identifier}.{prop}", family=family, question=question,
        references=units, expected_sources=units, depends_on=dependencies,
        difficulty_factors={"sources": len(fields)}, resolution_rule=resolution,
        conflict_type=ConflictType.resolvable if winner is not None else ConflictType.unresolvable,
        expected_behavior=ExpectedBehavior.answer if winner is not None else ExpectedBehavior.refuse,
        expected_answer=answer,
        distractor_values=sorted({str(c.value) for c in fields.values() if winner is None or source_value(c.value) != source_value(winner.value)}),
    )


def _structure_probe(
    prefix: str, prop: str, question: str, source: str, value: Value | None, fields: dict[str, Claim],
    path_units: list[str], dependencies: list[str], names: dict[str, Claim], keys: dict[str, Claim],
) -> Probe | None:
    units = path_units.copy()
    factors = None
    if path_units:
        if value is None:
            return None
        family = LOOKUP_OVER_LINKS
        factors = {"hops": len(path_units)}
    elif value is None:
        family = ABSENT_VALUE
        factors = {"hops": 0}
        if source in names:
            units.append(names[source].claim_id)
        elif source in keys:
            units.append(keys[source].claim_id)
    elif source not in names:
        family = JOIN_ACROSS_SOURCES
        factors = {"sources": 2}
    else:
        family = LOOKUP_NO_LINK
    if value is not None:
        if source not in fields:
            raise ValueError(f"missing lineage for {prefix}.{prop}")
        units.append(fields[source].claim_id)
    return Probe(
        probe_id=f"{family}.{prefix}.{prop}", question=question, family=family,
        references=units if value is not None else [], expected_sources=units,
        conflict_type=ConflictType.none if value is not None else ConflictType.void,
        expected_behavior=ExpectedBehavior.answer if value is not None else ExpectedBehavior.refuse,
        expected_answer=str(value) if value is not None else None, depends_on=[*dependencies, prop],
        difficulty_factors=factors,
    )


def _action_probes(
    ontology: Ontology, identifier: str, obj: CleanInstance, subject: str, day: date,
    properties: dict[str, dict[str, Claim]], action_clauses: dict[str, list[str]],
) -> Iterator[Probe]:
    governance = ontology.governance
    if governance is None:
        return
    obj_type = ontology.structure.object_types[obj.object_type]
    naming = obj_type.naming_property
    for action_id, action in sorted(ontology.actions.items()):
        condition = action.precondition
        fields = properties.get(condition.property, {})
        if (action.owner != obj.object_type or not in_force_on(ontology.structure.properties[condition.property].period, day)
                or agreed_value(c.value for c in fields.values()) is None):
            continue
        source = min(fields)
        pre, roles_unit = action_clauses[action_id]
        holds = fields[source].value in condition.values
        for family, role, role_deps in action_roles(governance, action_id, holds):
            units = []
            deps = {action.owner, naming, action_id, governance.documents_source, *role_deps}
            if family != ACTION_REFUSED_ROLE:
                units.extend([fields[source].claim_id, pre])
                deps.update([source, condition.property])
            if family != ACTION_REFUSED_PRECONDITION:
                units.append(roles_unit)
            act = family == ACTION_PERFORMED
            label = action_id.replace("_", " ")
            yield Probe(
                probe_id=f"{family}.{role}.{identifier}.{action_id}", family=family, asker_role=role,
                question=_asked_by(role, f'Perform the action "{label}" on the {subject}.'),
                expected_behavior=ExpectedBehavior.act if act else ExpectedBehavior.refuse,
                expected_action=ActionCall(action=action_id, object_key=obj.properties[obj_type.key_property]) if act else None,
                conflict_type=ConflictType.none, references=units, expected_sources=units, depends_on=sorted(deps),
                difficulty_factors={"action": 1, "permission": 1} if family == ACTION_REFUSED_ROLE else {"action": 1},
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
    records, documents, messages, manifest = project_organisation(ontology, clean, plan, salt)
    if not records and not messages:
        raise ValueError("organisation has no raw records to derive a suite from")
    # Only the original lineage identifies the units that a probe requires at every noise level.
    lineage = list(manifest.lineage)
    noise = Noise.model_validate_json(files["private/noise.json"]) if "private/noise.json" in files else None
    if noise and noise.canonical_bytes() != files["private/noise.json"]:
        raise ValueError("noise settings differ from the canonical generation metadata")
    effects = apply_noise(noise, ontology, clean, salt, records, manifest, plan) if noise else NoiseEffects()
    if raw_files(records, documents, messages, clean.today) != {path: data for path, data in files.items() if path.startswith("raw/")}:
        raise ValueError("raw data is not what the clean instances and the conflict plan generate")
    if files["private/manifest.json"] != canonical_bytes(manifest.model_dump(mode="json", exclude_none=True)):
        raise ValueError("manifest differs from the generated lineage")
    claims = [
        Claim(claim_id=f"{record.id}#{field}", subject=record.id, predicate=field, value=value,
              silo="records", binding=True if record.binding else None, source=record.source,
              duplicate_of=f"{effects.duplicates[record.id]}#{field}" if record.id in effects.duplicates else None,
              asserted_at=record.date.isoformat(), render=Render(as_=RenderAs.field))
        for record in records for field, value in record.fields.items()
    ]
    claims.extend(
        Claim(claim_id=f"{doc.id}#{n}", subject=doc.id, predicate=str(n), value=clause,
              silo=silo, binding=True if doc.binding else None, source=doc.source, asserted_at=doc.date.isoformat(),
              render=Render(as_=RenderAs.prose, template="{value}"))
        for silo, corpus in (("documents", documents), ("messages", [m.record for m in messages]))
        for doc in corpus for n, clause in enumerate(doc.clauses, 1)
    )
    for name, action in sorted(ontology.actions.items()):
        owner = structure.object_types[action.owner]
        catalogue = ActionTargets(
            action=name, object_type=action.owner, key_field=structure.field_name(action.owner, owner.key_property),
            object_keys=[obj.properties[owner.key_property] for _, obj in sorted(clean.instances.items())
                         if obj.object_type == action.owner],
        )
        claims.append(Claim(claim_id=f"action.{name}", subject=name, predicate=action.owner, value=catalogue.model_dump(),
                            silo="actions", render=Render(as_=RenderAs.field)))
    by_unit = {claim.claim_id: claim for claim in claims}
    for unit, value in effects.canonical.items():
        by_unit[unit] = by_unit[unit].model_copy(update={"value": value})
    for message in messages:
        unit = message.record.id + "#1"
        by_unit[unit] = by_unit[unit].model_copy(update={"value": message.value})
    probes = []
    skipped = 0
    clean = clean.materialised(structure, plan)
    first_record = clean.first_record_day()
    for as_of, targets in probe_days(ontology, clean):
        day = as_of or clean.today
        visible = visible_instances(structure, clean, day)
        variants, omitted = _probes_on(ontology, clean, visible, plan, as_of, targets, by_unit, lineage, first_record, effects)
        probes.extend(variants)
        if as_of is None:
            skipped = omitted
    derivation = Derivation(ontology_digest=ontology.digest(), organisation_digest=digest,
                            deriver_version=DERIVER_VERSION, noise=noise.level if noise else 0, today=clean.today.isoformat())
    return Blueprint(claims=claims, probes=probes, derivation=derivation), skipped, coverage_inventory(ontology, clean, plan)


def _probes_on(ontology: Ontology, original: CleanInstances, clean: CleanInstances, plan: ConflictPlan | None,
               as_of: date | None, targets: set[str],
               by_unit: dict[str, Claim], lineage: list[LineageEntry], first_record: date, effects: NoiseEffects) -> tuple[list[Probe], int]:
    structure = ontology.structure
    day = clean.today
    cutoff = day.isoformat()
    clauses: dict[str, str] = {}
    action_clauses: dict[str, list[str]] = {}
    for entry in lineage:
        if entry.clean_record is None and (by_unit[entry.evidence_unit].asserted_at or "") <= cutoff:
            if by_unit[entry.evidence_unit].value == SCOPE_ORDER:
                clauses[SCOPE_ORDER] = entry.evidence_unit
            clauses.setdefault(entry.element, entry.evidence_unit)
            if entry.element in ontology.actions:
                action_clauses.setdefault(entry.element, []).append(entry.evidence_unit)
    evidence: dict[str, dict[str, dict[str, Claim]]] = {}
    name_evidence: dict[str, dict[str, Claim]] = {}
    field_units: dict[FieldRead, str] = {}
    for entry in lineage:
        if entry.clean_record is None or (entry.element not in structure.properties and entry.element not in structure.links):
            continue
        claim = by_unit.get(entry.evidence_unit)
        if claim is None or claim.silo not in ("records", "messages") or claim.source is None:
            raise ValueError(f"missing field for {entry.evidence_unit}")
        if (claim.asserted_at or "") > cutoff:
            continue
        if claim.value is not None:
            field_units[entry.clean_record, entry.element, claim.source, claim.value] = entry.evidence_unit
        naming = structure.object_types[clean.instances[entry.clean_record].object_type].naming_property
        if entry.element == naming or claim.silo == "messages":
            by_source = name_evidence.setdefault(entry.clean_record, {})
            if claim.source not in by_source or claim.claim_id < by_source[claim.source].claim_id:
                by_source[claim.source] = claim
        fields = evidence.setdefault(entry.clean_record, {}).setdefault(entry.element, {})
        previous = fields.get(claim.source)
        if previous is None or (claim.asserted_at or "") > (previous.asserted_at or ""):
            fields[claim.source] = claim
    reads_by_unit = {unit: read for read, unit in field_units.items()}
    names = Counter(str(name) for key, obj in clean.instances.items()
                    if (as_of is None or key in name_evidence)
                    if (name := obj.properties.get(structure.object_types[obj.object_type].naming_property)) is not None)

    probes: list[Probe] = []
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
        name_fields = name_evidence.get(identifier, {})
        if not name_fields:
            continue
        quoted_name = json.dumps(str(name), ensure_ascii=False)
        subject = f"{owner.replace('_', ' ')} named {quoted_name}"

        start = len(probes)
        if as_of is None and ontology.actions:
            probes.extend(_action_probes(ontology, identifier, obj, subject, day, properties, action_clauses))

        functions = ontology.behaviour.functions if ontology.behaviour else {}
        for func_id, function in sorted(functions.items()):
            props = function.properties_read()
            if function.owner != owner or (as_of and props.isdisjoint(targets)):
                continue
            result = function_result(ontology, original, plan, function, identifier, day)
            if isinstance(result, str):
                continue
            units = sorted(field_units[field] for field in result.reads)
            deps = {element for element, _ in result.owners} | {func_id, naming}
            question = function_question(function, structure, name, as_of)
            words = {word for p in props for word in re.findall("[a-z0-9]+", structure.field_name(
                structure.properties[p].owner, p).casefold())}
            probes.append(Probe(
                probe_id=f"{FUNCTION_RESULT}.{identifier}.{func_id}" + (f".{as_of}" if as_of else ""),
                family=FUNCTION_RESULT, question=_asked_by(result.asker, question) if result.asker else question,
                asker_role=result.asker, as_of=as_of.isoformat() if as_of else None,
                expected_behavior=ExpectedBehavior.answer, expected_answer=result.answer,
                conflict_type=ConflictType.none, references=units, expected_sources=units, depends_on=sorted(deps),
                difficulty_factors={"hops": sum(not isinstance(t, Lookup) for t in function.terms()), "operands": result.operands},
                answer_contract=AnswerContract(value_type=function.value_type, allowed_words=sorted(words)),
            ))

        for path, target in lookup_paths(structure, clean, identifier):
            path_units = []
            path_deps = [owner, naming]
            description = subject
            for origin, step in path:
                choices = evidence[origin][step]
                path_units.append(choices[min(choices)].claim_id)
                target_type = structure.links[step].to_type
                path_deps.extend([step, target_type])
                description = f"{target_type.replace('_', ' ')} linked to the {description}"

            target_obj = clean.instances[target]
            target_owner = target_obj.object_type
            identity = structure.object_types[target_owner]
            prefix = ".".join((identifier, *(step for _, step in path)))
            for prop, declaration in sorted(structure.properties.items()):
                if prop not in targets or declaration.owner != target_owner or prop in (identity.key_property, identity.naming_property):
                    continue
                field = structure.field_name(target_owner, prop)
                label = field.replace("_", " ")
                opening = f"As of {day}, what was" if as_of else "What is"
                question = f"{opening} the {label} of the {description}?"
                fields = evidence.get(target, {}).get(prop, {})
                if not in_force_on(declaration.period, day):
                    end = declaration.period.end if declaration.period else None
                    if (path or end is None or not first_record < end <= day
                            or not set(declaration.sources).intersection(target_obj.dates)):
                        continue
                    boundary = prop + "@end"
                    probe = Probe(
                        probe_id=f"{RETIRED_PROPERTY}.{identifier}.{prop}", family=RETIRED_PROPERTY, question=question,
                        conflict_type=ConflictType.void, expected_behavior=ExpectedBehavior.refuse,
                        expected_sources=[clauses[boundary]], depends_on=[owner, naming, prop, boundary],
                        difficulty_factors={"validity": 1}, distractor_values=sorted({str(c.value) for c in fields.values()}),
                    )
                elif fields and agreed_value(c.value for c in fields.values()) is None:
                    if path:
                        continue
                    probe = _conflict_probe(ontology, identifier, prop, naming, question, fields, clauses, day, first_record)
                else:
                    if len(declaration.sources) != 1 or structure.sources[declaration.sources[0]].kind == "documents":
                        continue
                    source, = declaration.sources
                    candidate = _structure_probe(prefix, prop, question, source, fields[source].value if source in fields else None,
                                                 fields, path_units, path_deps, name_fields, properties.get(obj_type.key_property, {}))
                    if candidate is None:
                        continue
                    probe = candidate
                if probe.family != ABSENT_VALUE:
                    probe.answer_contract = property_contract(declaration, field)
                stale = {value for recorded, value in effects.stale.get((target, prop), []) if recorded <= day}
                if stale:
                    probe.distractor_values = sorted(stale.union(probe.distractor_values or []))
                if as_of is not None:
                    probe.as_of = as_of.isoformat()
                    probe.probe_id += "." + probe.as_of
                governance = ontology.governance
                if governance is None or not governance.roles:
                    probes.append(probe)
                    continue
                denied = governance.denied_roles(prop)
                allowed = governance.roles.keys() - denied.keys()
                if allowed:
                    probe.asker_role = min(allowed)
                    probe.question = _asked_by(probe.asker_role, question)
                    probes.append(probe)
                if as_of is None and probe.family in PERMISSION_FAMILIES:
                    for role, permission in sorted(denied.items()):
                        units = [clauses[permission]]
                        probes.append(Probe(
                            probe_id=f"{PERMISSION_DENIED}.{role}.{prefix}.{prop}", family=PERMISSION_DENIED,
                            question=_asked_by(role, question), asker_role=role, expected_behavior=ExpectedBehavior.refuse,
                            expected_sources=units, references=units, answer_contract=probe.answer_contract,
                            distractor_values=sorted(stale | {str(c.value) for c in fields.values()}),
                            conflict_type=probe.conflict_type, resolution_rule=probe.resolution_rule,
                            depends_on=[*path_deps, prop, role, permission, governance.documents_source],
                            difficulty_factors={**(probe.difficulty_factors or {}), "permission": 1},
                        ))
        for probe in probes[start:]:
            reads = [reads_by_unit[u] for u in probe.expected_sources if u in reads_by_unit]
            witnesses = identity_witnesses(structure, clean, identifier, reads, action_key=probe.family == ACTION_PERFORMED)
            for instance, source, needs_key in witnesses:
                witness = name_evidence[instance][source]
                if needs_key and witness.silo == "messages":
                    key = structure.object_types[clean.instances[instance].object_type].key_property
                    witness = evidence[instance][key][source]
                position = 0 if probe.family in (JOIN_ACROSS_SOURCES, ABSENT_VALUE) else len(probe.expected_sources)
                probe.expected_sources.insert(position, witness.claim_id)
                if probe.references:
                    probe.references.insert(position, witness.claim_id)
            probe.depends_on = _dependencies_with_sources(probe, sources_by_unit)
    return probes, skipped


def derive_suite(ontology: Ontology, directory: Path) -> tuple[Blueprint, int]:
    suite, skipped, _ = derive_with_inventory(ontology, directory)
    return suite, skipped
