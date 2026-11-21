"""Serve the raw subtree of a generated organisation over stdio."""

import json
import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from pydantic import TypeAdapter

from tessera.ontology.formats import StructuredRecord
from tessera.paths import contained_target

mcp = FastMCP("tessera-records")
_corpus = TypeAdapter(list[StructuredRecord])


def _records() -> list[StructuredRecord]:
    raw = Path(os.environ["TESSERA_OUT"])
    root = raw.parent.resolve() / raw.name
    try:
        if contained_target(root, root / "records.json") is None:
            raise ValueError("records must be inside the raw directory")
        # Pin the directory and refuse symlinks at open time as well as during resolution.
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fd = os.open("records.json", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory)
            with os.fdopen(fd, "rb") as corpus:
                return _corpus.validate_json(corpus.read())
        finally:
            os.close(directory)
    except (OSError, RuntimeError) as exc:
        raise ValueError("cannot open the raw records") from exc


@mcp.tool()
def list_records(source: str) -> str:
    """List the identifiers of the structured records held by a named source."""
    return json.dumps(sorted(record.id for record in _records() if record.source == source))


@mcp.tool()
def read_record(identifier: str) -> str:
    """Read one structured record by its identifier, or return NOT_FOUND."""
    for record in _records():
        if record.id == identifier:
            return record.model_dump_json()
    return "NOT_FOUND"


if __name__ == "__main__":
    mcp.run()
