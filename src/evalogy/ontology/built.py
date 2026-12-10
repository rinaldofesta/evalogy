"""Load a bounded builder submission from fixed regular files."""

import json
import os
import stat
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from . import _unique_keys
from .alignment import Evidence
from .formats import BuiltLineageEntry, files_digest
from .structure import Function, Ontology

_LINEAGE = TypeAdapter(list[BuiltLineageEntry])
MAX_BYTES = 2_097_152
MAX_ELEMENTS = 128
MAX_ENTRIES = 16_384
MAX_DEPTH = 32
_REQUIRED = ("structure", "public_source_log", "lineage")
_DOCUMENTS = (*_REQUIRED, "governance", "behaviour")
_FILENAMES = {f"{name}.json" for name in _DOCUMENTS}


@dataclass
class BuiltOntology:
    ontology: Ontology
    evidence: Evidence
    digest: str


def _check_depth(value: object, remaining: int) -> None:
    if isinstance(value, (list, dict)):
        if remaining < 1:
            raise ValueError("JSON nesting depth limit exceeded")
        for child in value.values() if isinstance(value, dict) else value:
            _check_depth(child, remaining - 1)


def _parse(names: Collection[str], read: Callable[[str, int], bytes], path: Path, *,
           max_bytes: int, max_elements: int, max_entries: int, max_depth: int,
           known_unit: Callable[[str], bool] | None = None) -> BuiltOntology:
    if min(max_bytes, max_elements, max_entries, max_depth) < 0:
        raise ValueError(f"{path}: loader limits must be nonnegative")
    documents: dict[str, object] = {}
    files: dict[str, bytes] = {}
    location = str(path)
    try:
        for name in names:
            if name not in _DOCUMENTS:
                raise ValueError(f"unexpected document {name!r}")
        for name in _DOCUMENTS:
            location = str(path / f"{name}.json")
            if name not in names:
                if name in _REQUIRED:
                    raise ValueError("missing required document")
                continue
            data = read(name, max_bytes)
            max_bytes -= len(data)
            if max_bytes < 0:
                raise ValueError("total byte limit exceeded")
            files[f"{name}.json"] = data
            value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys)
            _check_depth(value, max_depth)
            if name != "lineage" and not isinstance(value, dict):
                raise ValueError("expected an object")
            documents[name] = value
        location = str(path / "lineage.json")
        raw = documents.pop("lineage")
        if not isinstance(raw, list):
            raise ValueError("expected a list")
        if len(raw) > max_entries:
            raise ValueError("lineage entry limit exceeded")
        entries = _LINEAGE.validate_python(raw)
        location = str(path)
        count = sum(len(group) for layer, doc in documents.items() if layer != "public_source_log"
                    and isinstance(doc, dict) for group in doc.values() if isinstance(group, dict))
        if count > max_elements:
            raise ValueError("element limit exceeded")
        ontology = Ontology.model_validate(documents, context="built")
        location = str(path / "lineage.json")
        evidence: Evidence = {}
        functions = set()
        for _, name, element in ontology.elements():
            if isinstance(element, Function):
                functions.add(name)
            evidence[name] = set()
            for bound in ("start", "end"):
                if element.period and getattr(element.period, bound):
                    evidence[f"{name}@{bound}"] = set()
        for i, entry in enumerate(entries):
            if entry.element not in evidence or entry.element in functions:
                raise ValueError(f"entry {i}.element: undeclared or content-only element {entry.element!r}")
            if known_unit is not None and not known_unit(entry.evidence_unit):
                raise ValueError(f"entry {i}.evidence_unit: unknown unit {entry.evidence_unit!r}")
            evidence[entry.element].add(entry.evidence_unit)
        for name, units in evidence.items():
            if not units and name not in functions and "@" not in name:
                raise ValueError(f"{name}: missing lineage")
        return BuiltOntology(ontology, evidence, files_digest(files))
    except ValidationError as exc:
        issue = exc.errors(include_input=False, include_url=False)[0]
        where = ".".join(map(str, issue["loc"]))
        raise ValueError(f"{location}: {where}: {issue['msg']}") from None
    except (OSError, ValueError, RecursionError, KeyError) as exc:
        raise ValueError(f"{location}: {exc}") from None


def load_built(path: Path, *, max_bytes: int = MAX_BYTES, max_elements: int = MAX_ELEMENTS,
               max_entries: int = MAX_ENTRIES, max_depth: int = MAX_DEPTH) -> BuiltOntology:
    try:
        directory = os.open(path, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            with os.scandir(directory) as children:
                names = set()
                for child in children:
                    if child.name == "sealed" and child.is_file(follow_symlinks=False) and child.stat().st_size == 0:
                        continue
                    if child.name not in _FILENAMES:
                        raise ValueError(f"{path}: unexpected file {child.name!r}")
                    names.add(child.name[:-5])

            def read(name: str, remaining: int) -> bytes:
                fd = os.open(f"{name}.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                with os.fdopen(fd, "rb") as stream:
                    if not stat.S_ISREG(os.fstat(fd).st_mode):
                        raise ValueError("expected a regular file")
                    return stream.read(remaining + 1)

            return _parse(names, read, path, max_bytes=max_bytes, max_elements=max_elements,
                          max_entries=max_entries, max_depth=max_depth)
        finally:
            os.close(directory)
    except OSError as exc:
        raise ValueError(f"{path}: {exc}") from None


def submission_files(value: object, known_unit: Callable[[str], bool]) -> dict[str, bytes]:
    if not isinstance(value, dict):
        raise ValueError("submission: expected an object")
    files = {}

    def encode(name: str, remaining: int) -> bytes:
        encoder = json.JSONEncoder(sort_keys=True, separators=(",", ":"), allow_nan=False)
        buffer = bytearray()
        for chunk in encoder.iterencode(value[name]):
            if len(chunk) + len(buffer) >= remaining:
                raise ValueError("total byte limit exceeded")
            buffer.extend(chunk.encode("ascii"))
        buffer.append(10)
        data = bytes(buffer)
        files[f"{name}.json"] = data
        return data

    _parse(value.keys(), encode, Path("submission"), max_bytes=MAX_BYTES, max_elements=MAX_ELEMENTS,
           max_entries=MAX_ENTRIES, max_depth=MAX_DEPTH, known_unit=known_unit)
    return files
