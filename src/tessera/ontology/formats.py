"""Shared types for ontology artifacts."""

import json
from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict

from tessera.models import SAFE_NAME


def canonical_bytes(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("ascii")


class Artifact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


def _identifier(value: str) -> str:
    if not SAFE_NAME.fullmatch(value):
        raise ValueError("unsafe identifier: expected an ASCII letter or digit followed by letters, digits, '-' or '_'")
    return value


Identifier = Annotated[str, AfterValidator(_identifier)]


def _date(value: object) -> date:
    if type(value) is date:
        return value
    if isinstance(value, str):
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    raise ValueError("expected a calendar date in YYYY-MM-DD format")


Date = Annotated[date, BeforeValidator(_date)]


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


class StructuredRecord(_Record):
    fields: dict[FieldName, str | bool | int | float | None]


class ClauseRecord(_Record):
    clauses: list[str]


RawRecord = StructuredRecord | ClauseRecord


class LineageEntry(Artifact):
    evidence_unit: EvidenceUnit
    element: Identifier
    clean_record: Identifier | None = None
