"""Reproducible changes to the public rendering of an organisation."""

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from random import Random
from typing import TYPE_CHECKING

from pydantic import Field

from evalogy.evals.exact_answers import answer_cause, field_words, normalized_text_value
from evalogy.models import AnswerContract

from .formats import Artifact, LineageEntry, StructuredRecord, canonical_bytes
from .instances import (
    CleanInstances,
    ConflictPlan,
    Value,
    draw_organisation,
    planned_value,
    probe_days,
)
from .structure import OneOf, Ontology, Property, Structure, in_force_on

if TYPE_CHECKING:
    from .generate import PrivateManifest

_UNIT_WORDS = frozenset({"days", "hours", "months", "years", "eur", "usd", "gbp", "pct", "percent"})


class Noise(Artifact):
    level: int = Field(ge=1, le=3)
    seed: int | None = None

    def canonical_bytes(self) -> bytes:
        return canonical_bytes(self.model_dump(exclude_none=True))

    def stream(self, ontology: Ontology, salt: str) -> Random:
        if self.seed is None:
            return Random(salt)
        rng = Random(self.seed)
        _, _, expected_salt = draw_organisation(ontology, rng)
        if salt != expected_salt:
            raise ValueError("noise seed differs from the organisation salt")
        return rng


@dataclass
class NoiseEffects:
    canonical: dict[str, Value] = field(default_factory=dict)
    duplicates: dict[str, str] = field(default_factory=dict)
    stale: dict[tuple[str, str], list[tuple[date, str]]] = field(default_factory=dict)


def property_contract(prop: Property, label: str) -> AnswerContract:
    kind = prop.value_type
    return AnswerContract(value_type=kind if isinstance(kind, str) else "one_of", allowed_words=field_words(label))


def _forms(value: Value, contract: AnswerContract) -> list[str]:
    if isinstance(value, str):
        forms = [value.upper(), value.lower(), value.replace(" ", "  ")]
    else:
        forms = [f"{value} {word}" for word in contract.allowed_words if word in _UNIT_WORDS]
        if abs(value) >= 1000:
            forms.append(format(Decimal(str(value)), ",f"))
        if contract.value_type == "money":
            for code in sorted({"eur", "usd", "gbp"}.intersection(contract.allowed_words)):
                forms.extend([f"{code.upper()} {value}", f"{value} {code.upper()}"])
    return [s for s in dict.fromkeys(forms) if s != str(value) and len(s.splitlines()) == 1
            and answer_cause(s, str(value), contract, []) is None]


def _fresh_value(prop: Property, token: int, used: set[str]) -> Value | None:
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


def apply_noise(noise: Noise, ontology: Ontology, clean: CleanInstances, salt: str,
                records: list[StructuredRecord], manifest: "PrivateManifest", plan: ConflictPlan | None) -> NoiseEffects:
    rng = noise.stream(ontology, salt)
    structure = ontology.structure
    effects = NoiseEffects()
    originals = records.copy()
    instance = {raw: key for key, ids in manifest.raw_records.items() for raw in ids}
    lineage: dict[str, list[LineageEntry]] = defaultdict(list)
    for entry in manifest.lineage:
        lineage[entry.evidence_unit.partition("#")[0]].append(entry)
    eligible: dict[str, list[tuple[str, str]]] = defaultdict(list)
    values = [v for obj in clean.instances.values() for v in obj.properties.values()]
    if plan:
        values.extend(planned_value(v) for props in plan.conflicts.values() for entries in props.values() for v in entries.values())
    used = {normalized_text_value(str(v)) for v in values}
    used.update(str(int(v)) for v in values if isinstance(v, float) and v.is_integer())
    identities = {str(obj.properties[p]) for obj in clean.instances.values()
                  for p in (structure.object_types[obj.object_type].key_property, structure.object_types[obj.object_type].naming_property)
                  if p in obj.properties}
    spellings: dict[tuple[str, str, Value], str] = {}
    numeric_conditions = {a.precondition.property for a in ontology.actions.values()
                          if structure.properties[a.precondition.property].value_type in ("count", "money", "percent")}
    for row in originals:
        owner = structure.object_types[clean.instances[instance[row.id]].object_type]
        for entry in lineage[row.id]:
            name = entry.element
            if name not in structure.properties or name in (owner.key_property, owner.naming_property):
                continue
            unit = entry.evidence_unit
            label = unit.partition("#")[2]
            value = row.fields[label]
            if value is None:
                continue
            eligible[row.id].append((name, label))
            # One native numeric operand identifies the type of a public action condition.
            if name in numeric_conditions:
                numeric_conditions.remove(name)
                continue
            forms = [form for form in _forms(value, property_contract(structure.properties[name], label)) if form not in identities]
            if forms and rng.random() < 0.5:
                if isinstance(value, str):
                    row.fields[label] = rng.choice(forms)
                else:
                    key = (instance[row.id], name, value)
                    if key not in spellings:
                        spellings[key] = rng.choice(forms)
                    row.fields[label] = spellings[key]
                effects.canonical[unit] = value
    if noise.level < 2:
        return effects

    days = {day for day, _ in probe_days(ontology, clean.materialised(structure, plan))}

    def copy_record(row: StructuredRecord, kind: str, day: date) -> StructuredRecord:
        raw_id = hashlib.sha256(canonical_bytes([salt, kind, row.id])).hexdigest()
        copy = row.model_copy(update={"id": raw_id, "date": day, "fields": dict(row.fields)})
        records.append(copy)
        manifest.raw_records[instance[row.id]].append(raw_id)
        for entry in lineage[row.id]:
            unit = raw_id + "#" + entry.evidence_unit.partition("#")[2]
            manifest.lineage.append(entry.model_copy(update={"evidence_unit": unit}))
        return copy

    for row in originals:
        if rng.random() < 0.5:
            copy = copy_record(row, "exact", row.date)
            effects.duplicates[copy.id] = row.id
        if rng.random() >= 0.3 or not eligible[row.id] or row.date == date.min:
            continue
        day = row.date - timedelta(days=1)
        if day in days or any(not in_force_on(e.period, day) for entry in lineage[row.id]
                              if (e := structure.properties.get(entry.element) or structure.links.get(entry.element))):
            continue
        name, label = rng.choice(eligible[row.id])
        prop = structure.properties[name]
        obj = clean.instances[instance[row.id]]
        current = [obj.properties[name]] if name in obj.properties else []
        if plan:
            current.extend(planned_value(v) for v in plan.conflicts.get(instance[row.id], {}).get(name, {}).values())
        forbidden = {normalized_text_value(str(v)) for v in current} | {normalized_text_value(v) for v in identities}
        value = _fresh_value(prop, rng.randrange(1_000_000, 2_000_000), forbidden if isinstance(prop.value_type, OneOf) else used)
        contract = property_contract(prop, label)
        if value is not None and all(answer_cause(str(value), str(v), contract, []) == "wrong_value" for v in current):
            copy_record(row, "stale", day).fields[label] = value
            effects.stale.setdefault((instance[row.id], name), []).append((day, str(value)))
    if noise.level == 3:
        _unrelated_records(structure, clean.today, salt, records, manifest, used, rng)
    return effects


def _unrelated_records(structure: Structure, today: date, salt: str, records: list[StructuredRecord],
                       manifest: "PrivateManifest", used: set[str], rng: Random) -> None:
    for source in sorted(s for s, declaration in structure.sources.items() if declaration.kind == "records"):
        owners = sorted({p.owner for p in structure.properties.values() if source in p.sources}
                        | {link.from_type for link in structure.links.values() if source in link.sources})
        rng.shuffle(owners)
        for owner_id in owners:
            owner = structure.object_types[owner_id]
            identity: dict[str, Value] = {}
            for name in dict.fromkeys([owner.key_property, owner.naming_property]):
                value = _fresh_value(structure.properties[name], rng.randrange(2_000_000, 3_000_000), used)
                if value is None:
                    break
                identity[name] = value
            else:
                used.update(normalized_text_value(str(v)) for v in identity.values())
                raw_id = hashlib.sha256(canonical_bytes([salt, "unrelated", source, owner_id])).hexdigest()
                row = StructuredRecord(id=raw_id, source=source, date=today, fields={})
                for name, value in identity.items():
                    if name == owner.key_property or source in structure.properties[name].sources:
                        label = structure.field_name(owner_id, name)
                        row.fields[label] = value
                        manifest.lineage.append(LineageEntry(evidence_unit=f"{raw_id}#{label}", element=name))
                records.append(row)
                unit = raw_id + "#" + structure.field_name(owner_id, owner.key_property)
                for element in (owner_id, source):
                    manifest.lineage.append(LineageEntry(evidence_unit=unit, element=element))
                break
        else:
            raise ValueError(f"no fresh key and name available for an unrelated record in {source}")
