"""Load a bounded builder submission from fixed regular files."""

import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from . import _unique_keys
from .alignment import Evidence
from .formats import BuiltLineageEntry
from .structure import Function, Ontology

_LINEAGE = TypeAdapter(list[BuiltLineageEntry])
_REQUIRED = {"structure.json", "public_source_log.json", "lineage.json"}
_ALLOWED = _REQUIRED | {"governance.json", "behaviour.json"}


@dataclass
class BuiltOntology:
    ontology: Ontology
    evidence: Evidence


def _check_depth(value: object, remaining: int) -> None:
    if isinstance(value, (list, dict)):
        if remaining < 1:
            raise ValueError("JSON nesting depth limit exceeded")
        for child in value.values() if isinstance(value, dict) else value:
            _check_depth(child, remaining - 1)


def load_built(path: Path, *, max_bytes: int = 2_097_152, max_elements: int = 128,
               max_entries: int = 16_384, max_depth: int = 32) -> BuiltOntology:
    if min(max_bytes, max_elements, max_entries, max_depth) < 0:
        raise ValueError(f"{path}: loader limits must be nonnegative")
    documents: dict[str, object] = {}
    location = str(path)
    try:
        directory = os.open(path, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            with os.scandir(directory) as files:
                for child in files:
                    if child.name not in _ALLOWED:
                        raise ValueError(f"unexpected file {child.name!r}")
            for name in sorted(_ALLOWED):
                location = str(path / name)
                try:
                    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
                except FileNotFoundError:
                    if name in _REQUIRED:
                        raise
                    continue
                with os.fdopen(fd, "rb") as stream:
                    if not stat.S_ISREG(os.fstat(fd).st_mode):
                        raise ValueError("expected a regular file")
                    data = stream.read(max_bytes + 1)
                max_bytes -= len(data)
                if max_bytes < 0:
                    raise ValueError("total byte limit exceeded")
                value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys)
                _check_depth(value, max_depth)
                if name != "lineage.json" and not isinstance(value, dict):
                    raise ValueError("expected an object")
                documents[name[:-5]] = value
        finally:
            os.close(directory)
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
            evidence[entry.element].add(entry.evidence_unit)
        for name, units in evidence.items():
            if not units and name not in functions and "@" not in name:
                raise ValueError(f"{name}: missing lineage")
        return BuiltOntology(ontology, evidence)
    except ValidationError as exc:
        issue = exc.errors(include_input=False, include_url=False)[0]
        where = ".".join(map(str, issue["loc"]))
        raise ValueError(f"{location}: {where}: {issue['msg']}") from None
    except (OSError, ValueError, RecursionError, KeyError) as exc:
        raise ValueError(f"{location}: {exc}") from None
