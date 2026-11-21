"""The public snapshot exposed to a builder."""

import hashlib
import json
import os
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from pydantic import TypeAdapter

from evalogy.mcp.raw_corpus import read_raw_file

from . import _unique_keys
from .built import MAX_BYTES
from .formats import Artifact, ClauseRecord, Date, RawRecord, StructuredRecord, canonical_bytes

PublicSilo = Literal["records", "documents", "messages"]
SILOS: tuple[PublicSilo, ...] = ("records", "documents", "messages")
_PAGE_BYTES = 8192


class _Today(Artifact):
    today: Date


def files_digest(files: Mapping[str, bytes]) -> str:
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    return hashlib.sha256(canonical_bytes(hashes)).hexdigest()


@dataclass(frozen=True)
class Corpus:
    today: str
    digest: str
    rows: Mapping[str, str]
    selectors: Mapping[str, frozenset[str]]
    listings: Mapping[str, tuple[tuple[str, str], ...]]

    def has_unit(self, unit: str) -> bool:
        identifier, _, selector = unit.partition("#")
        return identifier in self.selectors and selector in self.selectors[identifier]

    def page(self, silo: str, offset: int) -> str:
        listing = self.listings[silo]
        grouped: dict[str, list[str]] = {}
        size = 0
        for representative, identifier in listing[offset:offset + 32]:
            # Identifiers are ASCII and need no JSON escaping.
            size += len(representative) + len(identifier) + 64
            if grouped and size > _PAGE_BYTES - 128:
                break
            copies = grouped.setdefault(representative, [])
            if identifier != representative:
                copies.append(identifier)
            offset += 1
        return json.dumps({"today": self.today, "items": [{"id": r, "copies": c} for r, c in grouped.items()],
                           "next": offset if offset < len(listing) else None})


def load_corpus(raw: Path) -> Corpus:
    directory = os.open(raw, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    files = {}
    try:
        with os.scandir(directory) as children:
            names = set()
            for entry in children:
                if entry.name not in (*SILOS, "today.json"):
                    raise ValueError("expected only raw silos and today.json; pass the raw directory of the organisation")
                names.add(entry.name)
        files["today.json"] = read_raw_file(directory, "today", remaining=MAX_BYTES)
        remaining = MAX_BYTES - len(files["today.json"])
        for silo in SILOS:
            if silo != "records" and silo not in names:
                continue
            data = read_raw_file(directory, silo, remaining=remaining, exact=True)
            files[f"{silo}/{silo}.json"] = data
            remaining -= len(data)
    finally:
        os.close(directory)

    today = _Today.model_validate(json.loads(files["today.json"], object_pairs_hook=_unique_keys)).today
    rows: dict[str, str] = {}
    selectors: dict[str, frozenset[str]] = {}
    listings: dict[str, tuple[tuple[str, str], ...]] = {}
    for silo in SILOS:
        data = files.get(f"{silo}/{silo}.json", b"[]")
        values = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys)
        records: Sequence[RawRecord] = (TypeAdapter(list[StructuredRecord]).validate_python(values) if silo == "records"
                                        else TypeAdapter(list[ClauseRecord]).validate_python(values))
        groups: dict[bytes, list[str]] = defaultdict(list)
        for row in sorted(records, key=lambda item: item.id):
            if row.id in rows:
                raise ValueError(f"raw {silo}: repeated identifier {row.id!r}")
            rows[row.id] = row.model_dump_json()
            selectors[row.id] = frozenset(row.fields if isinstance(row, StructuredRecord)
                                          else (str(i) for i in range(1, len(row.clauses) + 1)))
            groups[canonical_bytes(row.model_dump(mode="json", exclude={"id"}))].append(row.id)
        listings[silo] = tuple((ids[0], identifier) for ids in groups.values() for identifier in ids)
    return Corpus(today.isoformat(), files_digest(files), MappingProxyType(rows),
                  MappingProxyType(selectors), MappingProxyType(listings))
