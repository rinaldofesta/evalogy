"""Serve structured records under TESSERA_OUT/records over stdio."""

import json

from mcp.server.fastmcp import FastMCP
from pydantic import TypeAdapter

from tessera.mcp.raw_corpus import read_corpus
from tessera.ontology.formats import StructuredRecord

mcp = FastMCP("tessera-records")
_corpus = TypeAdapter(list[StructuredRecord])


def _records() -> list[StructuredRecord]:
    return _corpus.validate_json(read_corpus("records"))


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
