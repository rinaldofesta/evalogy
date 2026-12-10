"""Serve messages under EVALOGY_OUT/messages over stdio."""

from mcp.server.fastmcp import FastMCP
from pydantic import TypeAdapter

from evalogy.mcp.raw_corpus import list_identifiers, read_corpus, read_identifier
from evalogy.ontology.formats import ClauseRecord

mcp = FastMCP("evalogy-messages")
_corpus = TypeAdapter(list[ClauseRecord])


def _messages() -> list[ClauseRecord]:
    return _corpus.validate_json(read_corpus("messages"))


@mcp.tool()
def list_messages(source: str) -> str:
    """List the identifiers of the messages held by a named source."""
    return list_identifiers(_messages(), source)


@mcp.tool()
def read_message(identifier: str) -> str:
    """Read one message by its identifier, or return NOT_FOUND."""
    return read_identifier(_messages(), identifier)


if __name__ == "__main__":
    _messages()
    mcp.run()
