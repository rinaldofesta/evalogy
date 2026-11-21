"""Resolve named objects and their fields across public records."""

from .formats import StructuredRecord


def named_rows(owner: str, name: str, records: list[StructuredRecord]) -> list[StructuredRecord]:
    named = [r for r in records if name in map(str, r.fields.values())]
    typed = [r for r in named if owner + "_id" in r.fields]
    return typed or named


def joined_rows(owner: str, named: list[StructuredRecord], field: str,
                 records: list[StructuredRecord]) -> list[StructuredRecord]:
    targets = [r for r in records if r.fields.get(field) is not None]
    joins = [{r.id for r in named if field in r.fields}]
    if named:
        object_id = owner.replace(" ", "_") + "_id"
        columns = set.intersection(*(set(r.fields) for r in named)) - {field}
        for column in sorted(columns, key=lambda c: (c != object_id, c)):
            # An inferred key must distinguish objects without assuming a record history.
            identities = [(r.source, r.fields[column]) for r in records
                          if column in r.fields and (r in named or field in r.fields)]
            if column != object_id and len(identities) != len(set(identities)):
                continue
            keys = {r.fields[column] for r in named}
            if len(keys) == 1:
                joins.append({r.id for r in targets if column in r.fields and r.fields[column] in keys})
                if column == object_id:
                    break
    linked = max(joins, key=len)
    rows = {r.source: r for r in sorted(targets, key=lambda r: r.date) if r.id in linked}
    if any(not ids <= linked for ids in joins):
        raise ValueError(f"ambiguous public record join for {owner!r} field {field!r}")
    return list(rows.values())
