"""Read function questions using only the field names and records available to the asker."""

import json
import re
from fractions import Fraction

from .formats import StructuredRecord
from .functions import combine, number_text
from .instances import Value

_SUBJECT = re.compile(
    r' the (.+) for the ([\w-]+) named ("(?:[^"\\]|\\.)*") \(name field "([\w-]+)", key "([\w-]+)"\)\?$'
)
_GROUP = re.compile(
    r'(?:(sum|minimum|maximum) of "([\w -]+)" across|(count) of) [\w-]+ objects \(key "([\w-]+)"\) '
    r'(pointed to by this object\'s|pointing here through their) "([\w-]+)" link(?: excluding ([\w, -]+))?'
)


def function_parts(question: str) -> tuple[str, str, str, str, str] | None:
    match = _SUBJECT.search(question)
    if match is None:
        return None
    words, owner, name, naming, key = match.groups()
    return words, owner, json.loads(name), naming, key


def public_function(words: str, name: str, naming: str, key: str,
                    records: list[StructuredRecord]) -> tuple[str, list[str]]:
    keys = {r.fields[key] for r in records if key in r.fields and naming in r.fields and str(r.fields[naming]) == name}
    if len(keys) != 1:
        raise ValueError(f"expected one public key for {name!r}")
    start, = keys
    units = set()

    def rows(column: str, identity: Value | None) -> list[StructuredRecord]:
        latest = {r.source: r for r in sorted(records, key=lambda r: r.date) if column in r.fields and r.fields[column] == identity}
        return [latest[s] for s in sorted(latest)]

    def lookup(column: str, identity: Value | None, label: str) -> Fraction:
        field = label.replace(" ", "_")
        found = [r for r in rows(column, identity) if field in r.fields]
        if not found or len({r.fields[field] for r in found}) != 1:
            raise ValueError(f"expected one numeric value of {field!r} for {identity!r}")
        units.add(f"{found[0].id}#{field}")
        return Fraction(str(found[0].fields[field]))

    def term(text: str) -> Fraction:
        if match := re.fullmatch(r'value of "([\w -]+)"', text):
            return lookup(key, start, match[1])
        match = _GROUP.fullmatch(text)
        if match is None:
            raise ValueError(f"unrecognised function term {text!r}")
        op, label, count, far_key, direction, link, exceptions = match.groups()
        forward = direction.startswith("pointed to")
        column = key if forward else far_key
        origins = {start} if forward else {r.fields[column] for r in records if column in r.fields}
        reached = set()
        excluded = set(exceptions.split(", ")) if exceptions else set()
        for origin in origins:
            for row in rows(column, origin):
                if link not in row.fields:
                    continue
                for field, target in row.fields.items():
                    if field != link and (field in excluded or not re.fullmatch(re.escape(link) + r"-[0-9]+", field)):
                        continue
                    if forward or target == start:
                        units.add(f"{row.id}#{field}")
                        reached.add(target if forward else origin)
                break
        if not reached:
            raise ValueError(f"no records for {text!r}")
        if count:
            return Fraction(len(reached))
        return combine(op, [lookup(far_key, identity, label) for identity in reached])

    if binary := re.fullmatch(r'difference of \((.+)\) minus \((.+)\)', words):
        value = term(binary[1]) - term(binary[2])
    elif binary := re.fullmatch(r'ratio of \((.+)\) to \((.+)\), rounded to six decimals with trailing zeros omitted', words):
        value = round(term(binary[1]) / term(binary[2]), 6)
    else:
        value = term(words)
    return number_text(value), sorted(units)
