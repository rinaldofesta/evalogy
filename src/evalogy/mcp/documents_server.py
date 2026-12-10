"""Serve documents under EVALOGY_OUT/documents over stdio."""

from mcp.server.fastmcp import FastMCP
from pydantic import TypeAdapter

from evalogy.mcp.raw_corpus import list_identifiers, read_corpus, read_identifier
from evalogy.ontology.formats import ClauseRecord

mcp = FastMCP("evalogy-documents")
_corpus = TypeAdapter(list[ClauseRecord])


def _documents() -> list[ClauseRecord]:
    return _corpus.validate_json(read_corpus("documents"))


@mcp.tool()
def list_documents(source: str) -> str:
    """List the identifiers of the documents held by a named source."""
    return list_identifiers(_documents(), source)


@mcp.tool()
def read_document(identifier: str) -> str:
    """Read one document by its identifier, or return NOT_FOUND."""
    return read_identifier(_documents(), identifier)


if __name__ == "__main__":
    _documents()
    mcp.run()
