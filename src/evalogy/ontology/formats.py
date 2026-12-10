"""Shared types for ontology artifacts."""

import hashlib
import json
from collections.abc import Mapping
from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

from evalogy.models import SAFE_NAME, parse_calendar_date


def canonical_bytes(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")


def files_digest(files: Mapping[str, bytes]) -> str:
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    return hashlib.sha256(canonical_bytes(hashes)).hexdigest()


SCOPE_ORDER = ("A rule about one property applies before a rule about every property of an object type, "
               "which applies before a rule about every property. When no rule applies to a property, no source decides.")


class Artifact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


def _identifier(value: str) -> str:
    if not SAFE_NAME.fullmatch(value):
        raise ValueError("unsafe identifier: expected an ASCII letter or digit followed by letters, digits, '-' or '_'")
    return value


Identifier = Annotated[str, AfterValidator(_identifier)]


Date = Annotated[date, BeforeValidator(parse_calendar_date)]


def _field_name(value: str) -> str:
    if value.isdigit():
        raise ValueError("numeric evidence selectors are reserved for clause numbers")
    return value


FieldName = Annotated[Identifier, AfterValidator(_field_name)]


def _evidence_unit(value: str) -> str:
    record, separator, selector = value.partition("#")
    if not separator:
        raise ValueError("expected record#field or document#clause-number")
    _identifier(record)
    _identifier(selector)
    if selector.isdigit() and selector.startswith("0"):
        raise ValueError("clause numbers start at 1 and have no leading zeros")
    return value


EvidenceUnit = Annotated[str, AfterValidator(_evidence_unit)]


class _Record(Artifact):
    id: Identifier
    source: Identifier
    date: Date
    binding: bool = Field(default=False, exclude_if=lambda value: not value)


class StructuredRecord(_Record):
    fields: dict[FieldName, str | bool | int | float | None]


class ClauseRecord(_Record):
    clauses: list[str]


RawRecord = StructuredRecord | ClauseRecord


def _lineage_element(value: str) -> str:
    name, separator, boundary = value.partition("@")
    _identifier(name)
    if separator and boundary not in ("start", "end"):
        raise ValueError("expected an element identifier optionally followed by @start or @end")
    return value


class BuiltLineageEntry(Artifact):
    evidence_unit: EvidenceUnit
    element: Annotated[str, AfterValidator(_lineage_element)]


class LineageEntry(BuiltLineageEntry):
    clean_record: Identifier | None = None
