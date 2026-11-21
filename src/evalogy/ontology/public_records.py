"""Read fixed message clauses alongside public record fields."""

import json
import re
from datetime import date

from .formats import ClauseRecord, StructuredRecord
from .instances import Value

_QUOTED = r'"(?:[^"\\]|\\.)*"'
_NUMBER = r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
_SUBJECT = rf'([\w -]+?) (named|with key) ({_QUOTED}|{_NUMBER})'
_CLAUSE = re.compile(rf"The ([\w -]+?) of the {_SUBJECT} is (.+)\.", re.DOTALL)


class MessageRow(StructuredRecord):
    owner: str
    name: str
    units: dict[str, str]


def records_field(row: StructuredRecord, field: str) -> bool:
    return field in (row.units if isinstance(row, MessageRow) else row.fields)


def field_unit(row: StructuredRecord, field: str) -> str:
    return row.units[field] if isinstance(row, MessageRow) else f"{row.id}#{field}"


def message_rows(messages: list[ClauseRecord], records: list[StructuredRecord]) -> list[MessageRow]:
    groups: dict[tuple[str, str, str, date], MessageRow] = {}
    links: list[tuple[MessageRow, str, str, str, Value, str]] = []
    for message in messages:
        for n, clause in enumerate(message.clauses, 1):
            match = _CLAUSE.fullmatch(clause)
            if match is None:
                raise ValueError(f"invalid message clause in {message.id}")
            label, owner, _, quoted, stated = match.groups()
            field, owner = label.replace(" ", "_"), owner.replace(" ", "_")
            name = str(json.loads(quoted))
            row = groups.setdefault((owner, name, message.source, message.date), MessageRow(
                id=message.id, date=message.date, source=message.source, binding=message.binding,
                owner=owner, name=name, fields={}, units={}))
            unit = f"{message.id}#{n}"
            target = re.fullmatch("the " + _SUBJECT, stated)
            if target:
                far, by, quoted_target = target.groups()
                links.append((row, field, far.replace(" ", "_"), by, json.loads(quoted_target), unit))
            else:
                value = json.loads(stated) if stated.startswith('"') or re.fullmatch(_NUMBER, stated) else stated
                row.fields[field] = value
                row.units[field] = unit

    def public_key(owner: str, name: str) -> Value:
        key = owner + "_id"
        values = {r.fields[key] for r in [*records, *groups.values()] if key in r.fields
                  and (r.name == name and r.owner == owner if isinstance(r, MessageRow) else name in map(str, r.fields.values()))}
        value = next(iter(values)) if len(values) == 1 else None
        return name if value is None else value

    for row, field, far, by, target_name, unit in links:
        value = public_key(far, str(target_name)) if by == "named" else target_name
        suffix = 1
        column = field
        while column in row.fields:
            suffix += 1
            column = f"{field}-{suffix}"
        row.fields[column] = value
        row.units[column] = unit
    for row in groups.values():
        key = row.owner + "_id"
        named = named_rows(row.owner, row.name, records)
        if not named or any(key in r.fields for r in named):
            row.fields.setdefault(key, public_key(row.owner, row.name))
            continue
        for column in set.intersection(*(set(r.fields) for r in named)):
            values = {r.fields[column] for r in named}
            matches = [r.source for r in records if column in r.fields and r.fields[column] in values]
            if len(values) == 1 and len(set(matches)) == len(matches) > 1:
                row.fields.setdefault(column, named[0].fields[column])
    return list(groups.values())


def named_rows(owner: str, name: str, records: list[StructuredRecord]) -> list[StructuredRecord]:
    named = [r for r in records if (r.owner == owner and r.name == name if isinstance(r, MessageRow) else name in map(str, r.fields.values()))]
    typed = [r for r in named if owner + "_id" in r.fields]
    return typed or named


def joined_rows(owner: str, named: list[StructuredRecord], field: str,
                 records: list[StructuredRecord]) -> list[StructuredRecord]:
    targets = [r for r in records if records_field(r, field) and r.fields[field] is not None]
    joins = [{r.id for r in named if records_field(r, field)}]
    anchors = [r for r in named if not isinstance(r, MessageRow)] or named
    if anchors:
        object_id = owner.replace(" ", "_") + "_id"
        columns = set.intersection(*(set(r.fields) for r in anchors)) - {field}
        for column in sorted(columns, key=lambda c: (c != object_id, c)):
            # An inferred key must distinguish objects without assuming a record history.
            identities = [(r.source, r.fields[column]) for r in records
                          if column in r.fields and (r in named or field in r.fields)]
            if column != object_id and len(identities) != len(set(identities)):
                continue
            keys = {r.fields[column] for r in anchors}
            if len(keys) == 1:
                joins.append({r.id for r in targets if column in r.fields and r.fields[column] in keys})
                if column == object_id:
                    break
    linked = max(joins, key=len)
    rows = {r.source: r for r in sorted(targets, key=lambda r: r.date) if r.id in linked}
    if any(not ids <= linked for ids in joins):
        raise ValueError(f"ambiguous public record join for {owner!r} field {field!r}")
    return list(rows.values())
