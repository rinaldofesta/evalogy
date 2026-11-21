"""Typed ontologies for derived evaluation suites."""

import json
from pathlib import Path

from pydantic import ValidationError

from .structure import Ontology


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"repeated identifier or field {key!r}")
        result[key] = value
    return result


def _read_document(path: Path) -> object:
    try:
        if not path.is_file():
            raise ValueError("cannot read: expected a regular file")
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path}: invalid UTF-8 at byte {exc.start}") from exc
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def load_ontology(path: Path) -> Ontology:
    documents = {name: _read_document(path / f"{name}.json") for name in Ontology.model_fields}
    try:
        expected = {f"{name}.json" for name in documents}
        for entry in path.iterdir():
            if entry.name not in expected:
                raise ValueError(f"unexpected file: {entry}")
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc.strerror}") from exc
    try:
        return Ontology.model_validate(documents)
    except ValidationError as exc:
        messages = []
        for issue in exc.errors(include_input=False, include_url=False):
            loc = issue["loc"]
            location = f"{loc[0]}.json: {'.'.join(map(str, loc[1:]))}" if loc else ""
            messages.append(f"{location} {issue['msg']}".strip())
        raise ValueError("\n".join(messages)) from exc
