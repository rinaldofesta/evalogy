"""Serve the compiled action catalogue over stdio."""

from mcp.server.fastmcp import FastMCP
from pydantic import TypeAdapter

from evalogy.mcp.raw_corpus import read_corpus
from evalogy.ontology.actions import ActionTargets, action_reply, public_catalogue
from evalogy.ontology.instances import Value

mcp = FastMCP("evalogy-actions")
_corpus = TypeAdapter(list[ActionTargets])


def _actions() -> list[ActionTargets]:
    return _corpus.validate_json(read_corpus("actions"))


@mcp.tool()
def list_actions() -> str:
    """List actions with their object types and the field holding each object's key."""
    return public_catalogue(_actions())


@mcp.tool()
def perform_action(action: str, object_key: Value) -> str:
    """Acknowledge a named action on an object key, or return unknown."""
    return action_reply(_actions(), action, object_key)


if __name__ == "__main__":
    _actions()
    mcp.run()
