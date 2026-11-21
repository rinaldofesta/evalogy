"""Read a computation and discover its joins in the asker's dated public records."""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction

from .formats import StructuredRecord
from .functions import combine, number_text, plural_group
from .instances import Value
from .public_records import field_unit, joined_rows, named_rows, records_field

_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"')
_WORDS = r"[\w -]+?"


@dataclass(frozen=True)
class PublicTerm:
    op: str
    owner: str
    field: str = ""
    far: str = ""
    forward: bool = False


@dataclass(frozen=True)
class PublicFunction:
    words: str
    name: str
    operator: str
    terms: tuple[PublicTerm, ...]


def _term(text: str) -> PublicTerm | None:
    subject = rf'the ({_WORDS}) named "'
    if lookup := re.fullmatch(rf"the value of the ({_WORDS}) of " + subject, text):
        return PublicTerm("lookup", lookup[2], lookup[1].replace(" ", "_"))
    aggregate = rf"the (?:(sum|minimum|maximum) of the ({_WORDS}) of|count of) (the|every) ({_WORDS})"
    outgoing_many = text.endswith(" links to")
    relation = " that " + subject + " links to" if outgoing_many else " linked to " + subject
    match = re.fullmatch(aggregate + relation, text)
    if match is None:
        return None
    op, label, article, far, owner = match.groups()
    reverse = article == "every" or (far.endswith("s") and plural_group(far[:-1]) == "the " + far)
    if reverse and article == "the":
        far = far[:-1]
    return PublicTerm(op or "count", owner, (label or "").replace(" ", "_"), far, outgoing_many or not reverse)


def function_parts(question: str) -> PublicFunction | None:
    match = re.search(r"(?:What is|what was) (the .+)\?$", question)
    if match is None:
        return None
    words = match[1]
    names = _QUOTED.findall(words)
    if not names or len(set(names)) != 1:
        return None
    text = _QUOTED.sub('"', words)
    operator = "lookup"
    operands: tuple[str, ...] = (text,)
    if binary := re.fullmatch(r"the result of \((.+)\) minus \((.+)\)", text):
        operator, operands = "difference", binary.groups()
    elif binary := re.fullmatch(r"the ratio of \((.+)\) to \((.+)\), rounded to six decimals with trailing zeros omitted", text):
        operator, operands = "ratio", binary.groups()
    terms = tuple(term for operand in operands if (term := _term(operand)) is not None)
    if len(terms) != len(operands) or len({term.owner for term in terms}) != 1:
        return None
    return PublicFunction(words, json.loads(names[0]), operator, terms)


def _keys(owner: str, records: list[StructuredRecord]) -> list[str]:
    columns = {field for row in records for field in row.fields}
    usual = owner + "_id"
    if usual in columns:
        return [usual]
    keys = []
    for field in sorted(columns):
        entries = [(r.source, r.fields[field]) for r in records if field in r.fields]
        if len(entries) == len(set(entries)):
            keys.append(field)
    return keys


RecordGroups = dict[Value, list[StructuredRecord]]


def _groups(key: str, records: list[StructuredRecord]) -> RecordGroups:
    groups: dict[Value, dict[str, StructuredRecord]] = {}
    for row in sorted(records, key=lambda r: r.date):
        value = row.fields.get(key)
        if value is not None:
            groups.setdefault(value, {})[row.source] = row
    return {identity: [rows[s] for s in sorted(rows)] for identity, rows in groups.items()}


def _value(rows: list[StructuredRecord], field: str) -> tuple[Fraction, str]:
    found = [r for r in rows if records_field(r, field)]
    if not found or len({r.fields[field] for r in found}) != 1:
        raise ValueError(f"expected one public numeric value for {field!r}")
    return Fraction(str(found[0].fields[field])), field_unit(found[0], field)


def _linked_groups(term: PublicTerm, start: Value, origin_key: str, origins: RecordGroups,
                   targets: RecordGroups) -> Iterator[dict[Value, set[str]]]:
    edges: dict[str, dict[Value, dict[str, str]]] = {}
    for origin, rows in origins.items():
        if term.forward and origin != start:
            continue
        for row in rows:
            for field, target in row.fields.items():
                if not records_field(row, field) or field == origin_key or target is None or target not in targets or (not term.forward and target != start):
                    continue
                base = re.sub(r"-[0-9]+$", "", field)
                link = base if base in row.fields else field
                identity = target if term.forward else origin
                evidence = edges.setdefault(link, {}).setdefault(identity, {})
                evidence.setdefault(field, field_unit(row, field))
    for reached in edges.values():
        yield {identity: set(fields.values()) for identity, fields in reached.items()}


def _readings(term: PublicTerm, records: list[StructuredRecord],
              named: list[StructuredRecord]) -> Iterator[tuple[frozenset[str], Fraction]]:
    owner = term.owner.replace(" ", "_")
    far = term.far.replace(" ", "_")
    for key in _keys(owner, named):
        starts = {r.fields.get(key) for r in named}
        if len(starts) != 1:
            continue
        start, = starts
        if start is None:
            continue
        for far_key in _keys(far, records):
            if key == far_key and owner != far:
                continue
            origin_key, target_key = (key, far_key) if term.forward else (far_key, key)
            target_rows = [r for r in records if owner == far or origin_key not in r.fields]
            targets = _groups(target_key, target_rows)
            origins = _groups(origin_key, records)
            groups = targets if term.forward else origins
            for reached in _linked_groups(term, start, origin_key, origins, targets):
                used = frozenset(u for units in reached.values() for u in units)
                if term.op == "count":
                    yield used, Fraction(len(reached))
                elif all(any(records_field(r, term.field) for r in groups[i]) for i in reached):
                    operands = [_value(groups[i], term.field) for i in reached]
                    yield used.union(unit for _, unit in operands), combine(term.op, [v for v, _ in operands])


def _traversal(term: PublicTerm, records: list[StructuredRecord],
               named: list[StructuredRecord]) -> tuple[Fraction, frozenset[str]]:
    candidates = set(_readings(term, records, named))
    if not candidates:
        raise ValueError(f"no public link between {term.owner!r} and {term.far!r}")
    best, value = max(candidates, key=lambda item: len(item[0]))
    if any(not units < best and (units, number) != (best, value) for units, number in candidates):
        raise ValueError(f"ambiguous public link between {term.owner!r} and {term.far!r}")
    return value, best


def public_function(function: PublicFunction, records: list[StructuredRecord]) -> tuple[str, list[str]]:
    owner = function.terms[0].owner.replace(" ", "_")
    named = named_rows(owner, function.name, records)
    units = set()
    values = []
    for term in function.terms:
        if term.op == "lookup":
            rows = sorted(joined_rows(owner, named, term.field, records), key=lambda r: r.source)
            value, unit = _value(rows, term.field)
            units.add(unit)
        else:
            value, edges = _traversal(term, records, named)
            units.update(edges)
        values.append(value)
    return number_text(combine(function.operator, values)), sorted(units)
