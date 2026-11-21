"""Serve structured records under TESSERA_OUT/records over stdio."""

import json
import os
from contextlib import ExitStack
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from pydantic import TypeAdapter

from tessera.ontology.formats import StructuredRecord
from tessera.paths import contained_target

mcp = FastMCP("tessera-records")
_corpus = TypeAdapter(list[StructuredRecord])


def _records() -> list[StructuredRecord]:
    out = Path(os.environ["TESSERA_OUT"])
    root = out.parent.resolve() / out.name
    try:
        if contained_target(root, root / "records/records.json") is None:
            raise ValueError("raw records must be inside TESSERA_OUT")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        with ExitStack() as stack:
            root_fd = os.open(root, flags)
            stack.callback(os.close, root_fd)
            records_fd = os.open("records", flags, dir_fd=root_fd)
            stack.callback(os.close, records_fd)
            fd = os.open("records.json", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=records_fd)
            with os.fdopen(fd, "rb") as corpus:
                return _corpus.validate_json(corpus.read())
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
    _records()
    mcp.run()
