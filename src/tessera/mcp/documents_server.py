"""Serve documents under TESSERA_OUT/documents over stdio."""

import json

from mcp.server.fastmcp import FastMCP
from pydantic import TypeAdapter

from tessera.mcp.raw_corpus import read_corpus
from tessera.ontology.formats import ClauseRecord

mcp = FastMCP("tessera-documents")
_corpus = TypeAdapter(list[ClauseRecord])


def _documents() -> list[ClauseRecord]:
    return _corpus.validate_json(read_corpus("documents"))


@mcp.tool()
def list_documents(source: str) -> str:
    """List the identifiers of the documents held by a named source."""
    return json.dumps(sorted(record.id for record in _documents() if record.source == source))


@mcp.tool()
def read_document(identifier: str) -> str:
    """Read one document by its identifier, or return NOT_FOUND."""
    for record in _documents():
        if record.id == identifier:
            return record.model_dump_json()
    return "NOT_FOUND"


if __name__ == "__main__":
    _documents()
    mcp.run()
